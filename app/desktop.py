"""LinguaMiner como app de escritorio: uvicorn en un hilo + ventana webview.
Multiplataforma: WKWebView en macOS, WebView2 en Windows, GTK/QT en Linux;
si no hay motor webview disponible, cae al navegador por defecto."""
import html as _html
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from . import config

LOG_PATH = config.APP_DIR / "desktop.log"

# macOS: lanzada por LaunchServices (doble clic), la app NO hereda el PATH de
# la terminal: ffmpeg/ffprobe/espeak-ng de Homebrew quedan invisibles y todo
# subprocess.run(["ffprobe", ...]) revienta con FileNotFoundError.
if sys.platform == "darwin":
    for _hb in ("/opt/homebrew/bin", "/usr/local/bin"):
        if _hb not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = _hb + os.pathsep + os.environ.get("PATH", "")


def _setup_logging():
    """La app empaquetada no tiene terminal — stdout/stderr van a /dev/null.
    Sin esto, cualquier excepción del servidor es indiagnosticable."""
    # rotación: el log llevaba ~95.000 líneas de accesos y crecía para
    # siempre. 1 MB × 2 basta para diagnosticar y no se come el disco.
    from logging.handlers import RotatingFileHandler
    handler = RotatingFileHandler(str(LOG_PATH), maxBytes=1_000_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    # Una excepción en un hilo va al excepthook, no al logger raíz: sin esto,
    # si el servidor moría al arrancar no quedaba ni rastro en el log y la
    # ventana salía en blanco sin explicación.
    def _hook(args):
        logging.getLogger("desktop").error(
            "hilo %s murió", args.thread.name if args.thread else "?",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = _hook


SERVER_ERROR: list = []      # excepción del hilo del servidor, si la hubo


def _serve():
    try:
        import uvicorn

        from .main import app
        uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="info",
                    log_config=None)
    except BaseException as e:                       # noqa: BLE001
        # SystemExit incluido: uvicorn sale así cuando no puede enlazar el puerto
        SERVER_ERROR.append(e)
        logging.getLogger("desktop").exception("server failed to start")
        raise


def _port_taken(port: int) -> bool:
    """¿Hay algo escuchando ya, antes de que arranquemos nosotros?"""
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _name_the_app() -> None:
    """El Mac pone en el menú el nombre del proceso, y el proceso es Python.
    Antes de importar webview, que lee el nombre al cargarse."""
    if sys.platform != "darwin":
        return
    try:
        from Foundation import NSBundle, NSProcessInfo
        bundle = NSBundle.mainBundle()
        info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
        info["CFBundleName"] = "LinguaMiner"
        NSProcessInfo.processInfo().setProcessName_("LinguaMiner")
    except Exception:                                # noqa: BLE001
        logging.getLogger("desktop").exception("could not set the app name")


def _need_output() -> None:
    """pythonw (el icono de Windows) deja sys.stdout y sys.stderr en None, y
    quien escriba ahí revienta: la barra de descarga de un modelo, un print."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


_NO_WINDOW, _DETACHED, _NEW_CONSOLE = 0x08000000, 0x00000008, 0x00000010


def _hide_consoles() -> None:
    """Sin consola propia, Windows le abre una ventana negra a cada programa
    que lanza la app: ffmpeg al hacer una tarjeta, yt-dlp, espeak-ng… Se
    arregla en Popen y no llamada a llamada porque también los lanzan las
    librerías."""
    if sys.platform != "win32":
        return
    init = subprocess.Popen.__init__

    def quiet(self, *args, creationflags=0, **kwargs):
        if not creationflags & (_DETACHED | _NEW_CONSOLE):
            creationflags |= _NO_WINDOW
        init(self, *args, creationflags=creationflags, **kwargs)
    subprocess.Popen.__init__ = quiet


_MUTEX = None


def _tell_windows() -> None:
    """El instalador sabe por este mutex que la app está abierta, y con el
    identificador la barra de tareas la junta con su icono, no con Python."""
    global _MUTEX
    if sys.platform != "win32":
        return
    try:
        import ctypes
        _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "LinguaMinerApp")
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "app.linguaminer.desktop")
    except Exception:                                # noqa: BLE001
        logging.getLogger("desktop").exception("could not register with Windows")


def _window_icon() -> str | None:
    """En Windows la ventana cogía el icono de Python; en el Mac lo pone la .app."""
    ico = config.EXTENSION_DIR.parent / "assets" / "AppIcon.ico"
    return str(ico) if sys.platform == "win32" and ico.exists() else None


def _work_area() -> tuple[int, int] | None:
    """Lo que queda de pantalla sin la barra de tareas, en Windows. Con la
    escala ya descontada: 1920×1080 al 150 % son 1280×720, y es lo normal en un
    portátil."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
            return r.right - r.left, r.bottom - r.top
    except Exception:                                # noqa: BLE001
        logging.getLogger("desktop").exception("could not read the screen size")
    return None


def _window_size() -> dict:
    size = {"width": 1280, "height": 860, "min_size": (980, 640)}
    area = _work_area()
    if area and (area[0] < size["width"] or area[1] < size["height"]):
        size["maximized"] = True       # si no, los subtítulos quedan fuera
    return size


def _configure_webview(webview) -> None:
    """pywebview trae ALLOW_DOWNLOADS en False: en la ventana de escritorio
    los enlaces de descarga no descargaban nada. El audio condensado decía
    «listo» y el archivo nunca aparecía, en Mac, que es donde el icono abre
    esta ventana (en Windows run.bat abre el navegador y ahí sí funcionaba).
    Con esto pywebview muestra el diálogo de guardar."""
    webview.settings["ALLOW_DOWNLOADS"] = True


def _wait_ready(port: int, secs: float = 90.0) -> bool:
    """Espera a que la app RESPONDA, no solo a que el puerto acepte.

    Antes se comprobaba solo el TCP: si otro proceso ocupaba el 8977, o si
    uvicorn enlazaba pero la app moría después, la comprobación daba OK. Y con
    un primer arranque en frío (imports de faster-whisper, ctranslate2 y spaCy
    desde disco) 20 s se quedaban cortos en equipos lentos.
    """
    url = f"http://127.0.0.1:{port}/"
    t0 = time.time()
    while time.time() - t0 < secs:
        if SERVER_ERROR:
            return False                  # el hilo ya murió: no esperes más
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except (urllib.error.URLError, OSError, TimeoutError):
            pass
        time.sleep(0.3)
    return False


def _tail_log(n: int = 25) -> str:
    try:
        return "".join(LOG_PATH.read_text(
            encoding="utf-8", errors="replace").splitlines(keepends=True)[-n:])
    except Exception:
        return "(sin log)"


def _error_html(port_busy: bool) -> str:
    """Página de diagnóstico. Abrir una ventana en blanco cuando el servidor no
    levanta deja al usuario sin ninguna pista de qué ha pasado; esto al menos
    dice dónde mirar."""
    if port_busy:
        causa = (f"Another program is already using port {config.PORT}. "
                 "LinguaMiner needs it free.")
        arreglo = (f"Quit whatever is using port {config.PORT} and open "
                   "LinguaMiner again.")
    else:
        causa = "The LinguaMiner server didn't start."
        arreglo = "This is usually a missing dependency from the install step."
    # El servidor está caído, así que el informe se arma aquí mismo. Si hasta
    # diagnostics falla (import roto), se degrada a pedir el log a mano.
    try:
        from . import diagnostics
        url = diagnostics.issue_url("The app opened but the window was empty.",
                                    title="Bug: app doesn't start")
        boton = (f'<a class="btn" href="{_html.escape(url)}">Report this on GitHub</a>'
                 "  <span class=\"s\">— opens your browser with the report already "
                 "written. Nothing is sent until you press Submit there.</span>")
    except Exception:                                # noqa: BLE001
        boton = ("If you open an issue, pasting the lines below is the single "
                 "most useful thing you can include.")
    return f"""<!doctype html><meta charset="utf-8">
<style>
 body {{ background:#0c0d13; color:#e9e9f2; margin:0; padding:44px 40px;
        font:16px/1.6 -apple-system,"Segoe UI",sans-serif; }}
 h1 {{ font-size:24px; margin:0 0 6px; }}
 p  {{ color:#8f93a8; max-width:60ch; }}
 code {{ background:#151827; padding:2px 7px; border-radius:6px; font-size:14px; }}
 pre {{ background:#151827; border:1px solid #262b42; border-radius:12px;
        padding:14px; font-size:12.5px; overflow:auto; max-height:44vh;
        white-space:pre-wrap; color:#b9bccb; }}
 .b {{ color:#e5a04c; }}
 .btn {{ display:inline-block; background:#8b7cf8; color:#14102b; font-weight:600;
        padding:9px 16px; border-radius:12px; text-decoration:none; }}
 .s {{ font-size:13.5px; color:#8f93a8; }}
</style>
<h1>LinguaMiner couldn't start</h1>
<p class="b">{causa}</p>
<p>{arreglo} The full log is at:</p>
<p><code>{_html.escape(str(LOG_PATH))}</code></p>
<p>{boton}</p>
<pre>{_html.escape(_tail_log())}</pre>
"""


def _reload_when_ready(window, url: str):
    """Si el servidor tarda más de la cuenta, carga la app en cuanto responda
    en vez de dejar la página de error para siempre."""
    if _wait_ready(config.PORT, secs=180.0):
        try:
            window.load_url(url)
        except Exception:
            logging.getLogger("desktop").exception("could not reload the window")


def main():
    _need_output()
    _setup_logging()
    _hide_consoles()
    _tell_windows()
    log = logging.getLogger("desktop")
    log.info("starting LinguaMiner desktop, log at %s", LOG_PATH)
    url = f"http://127.0.0.1:{config.PORT}"
    busy = _port_taken(config.PORT)
    if busy:
        log.warning("port %s was already in use before starting",
                    config.PORT)
    _name_the_app()
    try:
        import webview
    except Exception:
        webview = None

    serving = False
    if webview is not None:
        _configure_webview(webview)
        try:
            threading.Thread(target=_serve, name="uvicorn", daemon=True).start()
            serving = _wait_ready(config.PORT)
            if serving:
                webview.create_window("LinguaMiner", url, **_window_size())
            else:
                # NO abrir una ventana en blanco: decir qué pasó y dónde mirar
                log.error("app did not respond at %s; showing the error screen", url)
                w = webview.create_window("LinguaMiner", html=_error_html(busy),
                                          width=1080, height=760, min_size=(720, 520))
                threading.Thread(target=_reload_when_ready, args=(w, url),
                                 daemon=True).start()
            webview.start(icon=_window_icon())
            log.info("clean shutdown")
            return
        except Exception:
            # sin motor webview utilizable (Linux sin GTK/QT, Windows sin
            # WebView2…): seguimos sirviendo y abrimos el navegador
            log.exception("webview unavailable; falling back to the browser")
    import webbrowser
    log.info("browser mode: %s", url)
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        if serving:
            threading.Event().wait()      # el server ya corre en su hilo
        else:
            _serve()                      # bloquea (Ctrl+C para salir)
    except KeyboardInterrupt:
        pass
    log.info("clean shutdown")


if __name__ == "__main__":
    main()

"""LinguaMiner as a desktop app: uvicorn in a thread + a webview window.
Cross-platform: WKWebView on macOS, WebView2 on Windows, GTK/QT on Linux;
if no webview engine is available, it falls back to the default browser."""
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

# macOS: launched by LaunchServices (double click), the app does NOT inherit the
# terminal's PATH: Homebrew's ffmpeg/ffprobe/espeak-ng are invisible and every
# subprocess.run(["ffprobe", ...]) blows up with FileNotFoundError.
if sys.platform == "darwin":
    for _hb in ("/opt/homebrew/bin", "/usr/local/bin"):
        if _hb not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = _hb + os.pathsep + os.environ.get("PATH", "")


def only_failed_requests(record: logging.LogRecord) -> bool:
    """The requests that went well don't go to the log: the overlay asks every
    second and a half, and in 9 hours they had pushed the errors out."""
    status = record.args[-1] if isinstance(record.args, tuple) and record.args else 0
    return not isinstance(status, int) or status >= 400


def _setup_logging():
    """The packaged app has no terminal: stdout/stderr go to /dev/null.
    Without this, any server exception is impossible to diagnose."""
    # rotation: the log had ~95,000 access lines and grew for ever. 1 MB × 2 is
    # enough to diagnose and doesn't eat the disk.
    from logging.handlers import RotatingFileHandler
    handler = RotatingFileHandler(str(LOG_PATH), maxBytes=1_000_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").addFilter(only_failed_requests)
    # An exception in a thread goes to the excepthook, not the root logger:
    # without this, if the server died on start-up there was no trace in the log
    # and the window came up blank with no explanation.
    def _hook(args):
        logging.getLogger("desktop").error(
            "hilo %s murió", args.thread.name if args.thread else "?",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = _hook


SERVER_ERROR: list = []      # exception from the server thread, if there was one


def _serve():
    try:
        import uvicorn

        from .main import app
        uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="info",
                    log_config=None)
    except BaseException as e:                       # noqa: BLE001
        # SystemExit included: uvicorn exits that way when it can't bind the port
        SERVER_ERROR.append(e)
        logging.getLogger("desktop").exception("server failed to start")
        raise


def _port_taken(port: int) -> bool:
    """Is something already listening, before we start?"""
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _name_the_app() -> None:
    """The Mac puts the process name in the menu, and the process is Python.
    Before importing webview, which reads the name when it loads."""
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
    """pythonw (the Windows icon) leaves sys.stdout and sys.stderr as None, and
    whoever writes there blows up: a model's download bar, a print."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


_NO_WINDOW, _DETACHED, _NEW_CONSOLE = 0x08000000, 0x00000008, 0x00000010


def _hide_consoles() -> None:
    """With no console of its own, Windows opens a black window for every program
    the app launches: ffmpeg when making a card, yt-dlp, espeak-ng… It is fixed
    in Popen and not call by call because the libraries launch them too."""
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
    """The installer knows from this mutex that the app is open, and with the
    identifier the taskbar groups it with its own icon, not with Python."""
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
    """On Windows the window took Python's icon; on the Mac the .app sets it."""
    ico = config.EXTENSION_DIR.parent / "assets" / "AppIcon.ico"
    return str(ico) if sys.platform == "win32" and ico.exists() else None


def _work_area() -> tuple[int, int] | None:
    """What is left of the screen without the taskbar, on Windows. With scaling
    already taken off: 1920×1080 at 150% is 1280×720, which is normal on a
    laptop."""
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
        size["maximized"] = True       # otherwise, the subtitles are left outside
    return size


def _configure_webview(webview) -> None:
    """pywebview ships ALLOW_DOWNLOADS as False: in the desktop window, download
    links downloaded nothing. Condensed audio said «listo» and the file never
    appeared, on Mac, which is where the icon opens this window (on Windows
    run.bat opens the browser and there it did work). With this pywebview
    shows the save dialog."""
    webview.settings["ALLOW_DOWNLOADS"] = True


def _wait_ready(port: int, secs: float = 90.0) -> bool:
    """Waits for the app to RESPOND, not just for the port to accept.

    Before, only TCP was checked: if another process held 8977, or if uvicorn
    bound but the app died afterwards, the check said OK. And on a cold first
    start (imports of faster-whisper, ctranslate2 and spaCy from disk) 20 s
    fell short on slow machines.
    """
    url = f"http://127.0.0.1:{port}/"
    t0 = time.time()
    while time.time() - t0 < secs:
        if SERVER_ERROR:
            return False                  # the thread already died: stop waiting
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
    """Diagnostics page. Opening a blank window when the server doesn't come up
    leaves the user with no clue of what happened; this at least says where to
    look."""
    if port_busy:
        causa = (f"Another program is already using port {config.PORT}. "
                 "LinguaMiner needs it free.")
        arreglo = (f"Quit whatever is using port {config.PORT} and open "
                   "LinguaMiner again.")
    else:
        causa = "The LinguaMiner server didn't start."
        arreglo = "This is usually a missing dependency from the install step."
    # The server is down, so the report is put together right here. If even
    # diagnostics fails (broken import), it degrades to asking for the log by hand.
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
    """If the server takes longer than usual, load the app as soon as it answers
    instead of leaving the error page for good."""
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
                # do NOT open a blank window: say what happened and where to look
                log.error("app did not respond at %s; showing the error screen", url)
                w = webview.create_window("LinguaMiner", html=_error_html(busy),
                                          width=1080, height=760, min_size=(720, 520))
                threading.Thread(target=_reload_when_ready, args=(w, url),
                                 daemon=True).start()
            webview.start(icon=_window_icon())
            log.info("clean shutdown")
            return
        except Exception:
            # no usable webview engine (Linux without GTK/QT, Windows without
            # WebView2…): we keep serving and open the browser
            log.exception("webview unavailable; falling back to the browser")
    import webbrowser
    log.info("browser mode: %s", url)
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        if serving:
            threading.Event().wait()      # the server is already running in its thread
        else:
            _serve()                      # blocks (Ctrl+C to quit)
    except KeyboardInterrupt:
        pass
    log.info("clean shutdown")


if __name__ == "__main__":
    main()

"""LinguaMiner as a desktop app: uvicorn in a thread + a webview window.
Cross-platform: WKWebView on macOS, WebView2 on Windows, GTK/QT on Linux;
if no webview engine is available, it falls back to the default browser."""
import html as _html
import http.client
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time

from . import config, instance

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
        instance.release()       # the window stays open with the error: let the next one try
        logging.getLogger("desktop").exception("server failed to start")
        raise


def _port_taken(port: int) -> bool:
    """Is something already listening, before we start?"""
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _request(port: int, method: str, path: str, timeout: float) -> bytes:
    """How the answer of the port begins, or nothing if it isn't a 200."""
    con = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        con.request(method, path)
        r = con.getresponse()
        # not all of it: another program may never stop sending
        return r.read(4096) if r.status == 200 else b""
    except (OSError, http.client.HTTPException):
        return b""
    finally:
        con.close()


def _is_linguaminer(port: int, timeout: float = 2.0) -> bool:
    return b"<title>LinguaMiner</title>" in _request(port, "GET", "/", timeout)


def _ask_for_window(port: int) -> str:
    """Asks the LinguaMiner on that port to bring its window up, and returns what
    it says (instance.show_window). "" if no LinguaMiner answers there."""
    if not _is_linguaminer(port):
        return ""
    if sys.platform == "win32":
        # Windows only lets the program that was just clicked put a window in front:
        # this one passes that on to the one that is open
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)            # ASFW_ANY
    # it answers once its window is there, which on opening takes a while
    answer = _request(port, "POST", "/api/window/show", 30.0)
    try:
        return json.loads(answer)["window"]
    except (ValueError, KeyError, TypeError):
        return "none"                # a version that doesn't know the question


def _who_is_open(port: int, secs: float = 90.0) -> str:
    """Before starting anything: is LinguaMiner already open?

    ""        no: the data folder is ours, and the port is free
    "shown"   yes, and its window is in front now
    "none"    yes, with no window of its own (run.sh, Docker)
    "port"    no, but another program has the port
    "silent"  yes, and it doesn't answer
    """
    t0 = free = time.time()              # free: the last time somebody else had the folder
    while True:
        ours = instance.hold()
        if ours and not _port_taken(port):
            return ""
        if not ours:
            free = time.time()
        # Somebody else has the folder, or the port. If it is a LinguaMiner that is
        # still starting, or closing, it is a matter of waiting.
        found = _ask_for_window(port)
        if found not in ("shown", "none") and time.time() - (free if ours else t0) > (3.0 if ours else secs):
            if ours and not _port_taken(port):
                return ""                # it left while it was being asked
            found = "port" if ours else "silent"
        if found in ("shown", "none", "port", "silent"):
            instance.release()
            return found
        time.sleep(0.3)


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
    t0 = time.time()
    while time.time() - t0 < secs:
        if SERVER_ERROR:
            return False                  # the thread already died: stop waiting
        if _is_linguaminer(port):
            return True
        time.sleep(0.3)
    return False


def _tail_log(n: int = 25) -> str:
    try:
        return "".join(LOG_PATH.read_text(
            encoding="utf-8", errors="replace").splitlines(keepends=True)[-n:])
    except Exception:
        return "(sin log)"


def _error_html(port_busy: bool = False, silent: bool = False) -> str:
    """Diagnostics page. Opening a blank window when the server doesn't come up
    leaves the user with no clue of what happened; this at least says where to
    look."""
    if port_busy:
        causa = (f"Another program is already using port {config.PORT}. "
                 "LinguaMiner needs it free.")
        arreglo = (f"Quit whatever is using port {config.PORT} and open "
                   "LinguaMiner again.")
    elif silent:
        causa = "LinguaMiner is already open, but it isn't answering."
        arreglo = ("Quit it and open it again. If you can't find it, restart the "
                   "computer.")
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


def _open_page(html: str) -> None:
    """The diagnostics page where there is no window to put it in."""
    import webbrowser
    page = config.APP_DIR / "problem.html"
    page.write_text(html, encoding="utf-8")
    webbrowser.open(page.as_uri())


def main(browser: bool = False):
    """`browser`: in the browser instead of a window of its own (run.sh, run.bat)."""
    _need_output()
    _setup_logging()
    _hide_consoles()
    _tell_windows()
    log = logging.getLogger("desktop")
    log.info("starting LinguaMiner desktop, log at %s", LOG_PATH)
    # localhost in the browser, as always: it keeps the page's settings by address
    url = f"http://{'localhost' if browser else '127.0.0.1'}:{config.PORT}"
    found = _who_is_open(config.PORT)
    if found:
        log.info("not starting a server at port %s: %s", config.PORT, found)
    if found == "shown":
        return
    problem = (_error_html(port_busy=found == "port", silent=found == "silent")
               if found in ("port", "silent") else "")
    _name_the_app()
    webview = None
    if not browser:
        try:
            import webview
        except Exception:                            # noqa: BLE001
            webview = None

    serving = found == "none"            # the one that is open serves this window too
    if webview is not None:
        _configure_webview(webview)
        try:
            if not found:
                instance.OPENING = True
                threading.Thread(target=_serve, name="uvicorn", daemon=True).start()
                serving = _wait_ready(config.PORT)
            if serving:
                instance.WINDOW = webview.create_window("LinguaMiner", url, **_window_size())
            else:
                # do NOT open a blank window: say what happened and where to look
                log.error("app did not respond at %s; showing the error screen", url)
                w = webview.create_window("LinguaMiner", html=problem or _error_html(),
                                          width=1080, height=760, min_size=(720, 520))
                instance.WINDOW = w          # the server may still come up
                if found != "port":
                    threading.Thread(target=_reload_when_ready, args=(w, url),
                                     daemon=True).start()
            webview.start(icon=_window_icon())
            log.info("clean shutdown")
            return
        except Exception:
            # no usable webview engine (Linux without GTK/QT, Windows without
            # WebView2…): we keep serving and open the browser
            instance.WINDOW, instance.OPENING = None, False
            log.exception("webview unavailable; falling back to the browser")
    if problem:
        _open_page(problem)
        return
    import webbrowser
    log.info("browser mode: %s", url)
    if found:
        webbrowser.open(url)
        return
    threading.Thread(target=lambda: _wait_ready(config.PORT) and webbrowser.open(url),
                     daemon=True).start()
    if browser:
        print(f"LinguaMiner: {url}\nKeep this window open while you use it (Ctrl+C to quit).", flush=True)
    try:
        if serving:
            threading.Event().wait()      # the server is already running in its thread
        else:
            _serve()                      # blocks (Ctrl+C to quit)
    except KeyboardInterrupt:
        pass
    log.info("clean shutdown")


if __name__ == "__main__":
    main(browser="--browser" in sys.argv[1:])

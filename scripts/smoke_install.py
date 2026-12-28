"""The first minute of a new user, after a real install.

install-test.yml uses it right after running install.sh / install.ps1.
The first thing someone new does is install, and no workflow tested it: CI ran
the tests, not the installers. That is how the Windows installer that closed the
window (#2) and Transcribe broken on every new install (#8) slipped through. It
runs with the python the installer has just left.
"""
import importlib.util
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
FAILS = []


def step(name, fn):
    t = time.time()
    try:
        detail = fn()
        print(f"OK    {name} ({time.time() - t:.0f}s) {detail or ''}", flush=True)
    except Exception as e:  # noqa: BLE001
        FAILS.append(name)
        print(f"FAIL  {name}: {type(e).__name__}: {e}", flush=True)


def server():
    # a free port: 8977 may be the real app, already open
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    # uvicorn's output goes to a file, not a pipe: a pipe nobody reads fills up
    # and blocks the process, and if it fails the log is needed
    log = Path(tempfile.gettempdir()) / f"smoke-uvicorn-{port}.log"
    with log.open("w", encoding="utf-8") as out:
        p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                              "--host", "127.0.0.1", "--port", str(port)],
                             stdout=out, stderr=subprocess.STDOUT)
        t = time.time()
        try:
            while time.time() - t < 120:
                try:
                    with urllib.request.urlopen(f"{base}/api/health", timeout=2):
                        break
                except Exception:  # noqa: BLE001
                    if p.poll() is not None:
                        break
                    time.sleep(1)
            else:
                raise TimeoutError("no answer in 120 s" + _tail(log))
            if p.poll() is not None:
                raise RuntimeError(f"uvicorn ended with code {p.returncode}" + _tail(log))
            ready = time.time() - t
            with urllib.request.urlopen(f"{base}/", timeout=5) as r:
                assert r.status == 200
            return f"answers after {ready:.0f}s and serves the interface"
        finally:
            p.terminate()


def _tail(log: Path) -> str:
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
    return "\n      " + "\n      ".join(lines) if lines else " (no output)"


SPEECH = {}
SENTENCE = "Quan vivia a Girona volia aprendre català mirant sèries."


def voice():
    from app import config, piper_tts
    name = piper_tts.speak(SENTENCE)
    assert name, "Piper made no sound (speak() returned '')"
    SPEECH["path"] = str(config.MEDIA_DIR / name)
    return name


def transcription():
    from faster_whisper import decode_audio

    from app import transcribe
    path = SPEECH["path"]
    dur = len(decode_audio(path)) / 16000
    segs = transcribe.transcribe("smoke", path, "small", dur)
    text = " ".join(s["text"] for s in segs).lower()
    # The Piper voice is low quality and comes out different every time, and Whisper
    # small isn't perfect: it heard «xirona», or «vivir hi ergiró na» for «vivia a
    # Girona». What matters is that it recognises speech: any other sentence, or what
    # Whisper makes up when there is only noise, stays below 0.3.
    alike = SequenceMatcher(None, SENTENCE.lower(), text, autojunk=False).ratio()
    assert alike >= 0.6, f"only {alike:.0%} alike: {text!r}"
    return f"«{text[:60]}»"


def youtube():
    spec = importlib.util.spec_from_file_location(
        "canary", Path(__file__).resolve().parent / "youtube_canary.py")
    canary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(canary)
    status, detail = canary.check(canary.VIDEOS[0])
    if status == "broken":
        raise RuntimeError(detail)
    return detail if status == "ok" else f"inconclusive: {detail}"


def closed_port():
    # How long the system takes to give up on a closed local port, with no limit of
    # ours: on Windows it isn't immediate, which is why anki.probe() checks it
    # first with 0.3 s.
    from app import anki
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]            # free, that is: nobody listening
    t = time.time()
    try:
        socket.create_connection(("127.0.0.1", port), timeout=10).close()
    except OSError:
        pass
    raw = time.time() - t
    t = time.time()
    assert anki.probe(port) == "down"
    ours = time.time() - t
    assert ours < 1, f"probe() took {ours:.1f}s on a closed port"
    return f"the system takes {raw:.2f}s to refuse; probe() {ours:.2f}s"


step("Anki port closed", closed_port)
step("server", server)
step("voice (Piper)", voice)
if "path" in SPEECH:
    step("transcription (Whisper small)", transcription)
step("YouTube (Watch online)", youtube)
sys.exit(1 if FAILS else 0)

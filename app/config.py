import json
import os
import re
import sys
import threading
import time
from pathlib import Path

# Another port, for tests only: the extension and asbplayer look for 8977.
PORT = int(os.environ.get("LINGUAMINER_PORT") or 8977)
# AnkiConnect default port is 8765, but on this machine another local
# service can squat it — we probe candidates and remember the winner.
ANKI_PORTS = (8765, 8766, 8767)
# In Docker, Anki runs on the host and 127.0.0.1 is the container itself: the
# image sets host.docker.internal.
ANKI_HOST = os.environ.get("LINGUAMINER_ANKI_HOST", "127.0.0.1")
# In Docker, browser requests arrive from the container network's gateway, never
# from 127.0.0.1, so the guest gate treated everyone as a guest and no one could
# administer. With this, access control becomes the published port
# (-p 127.0.0.1:8977:8977). Only the Docker image turns it on.
TRUST_ALL_CLIENTS = os.environ.get("LINGUAMINER_TRUST_ALL_CLIENTS", "") == "1"


def embed_origins() -> list[str]:
    """Extra origins that may put LinguaMiner in an iframe, besides the extension
    and Netflix. For tests only (the Netflix overlay harness); by default,
    none."""
    raw = os.environ.get("LINGUAMINER_EMBED_ORIGINS", "")
    return [o for o in re.split(r"[,\s]+", raw) if o]


EMBED_ORIGINS = embed_origins()


def default_app_dir(platform: str | None = None) -> Path:
    """Data folder per OS (cross-platform). Earlier installs (when the app was
    called CatalaMiner) are migrated by renaming the folder; if that isn't
    possible (another process is using it), the old one is still used.
    LINGUAMINER_DIR overrides it (tests / portable installs)."""
    plat = platform or sys.platform
    if plat == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif plat.startswith("win"):
        base = Path(os.environ.get("APPDATA")
                    or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME")
                    or Path.home() / ".local" / "share")
    new, old = base / "LinguaMiner", base / "CatalaMiner"
    if not new.exists() and old.exists():
        try:
            old.rename(new)
        except OSError:
            return old
    return new


APP_DIR = Path(os.environ.get("LINGUAMINER_DIR")
               or os.environ.get("CATALAMINER_DIR")    # compat with earlier installs
               or default_app_dir())
# the LinguaMiner extension, in the install folder: the Netflix guide opens it
# so it can be loaded in chrome://extensions
EXTENSION_DIR = Path(__file__).resolve().parent.parent / "extension"
# The extension on the Chrome Web Store. All three are filled in together when
# Google publishes a version; until the first one, empty.
ASBPLAYER_STORE_URL = ("https://chromewebstore.google.com/detail/"
                       "asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab")
EXTENSION_STORE_URL = ""            # https://chromewebstore.google.com/detail/<id>
EXTENSION_STORE_VERSION = ""        # the last version the store published
EXTENSION_STORE_FINGERPRINT = ""    # its fingerprint (scripts/build_extension.py)
MEDIA_DIR = APP_DIR / "media"
SETTINGS_PATH = APP_DIR / "settings.json"    # single source: main and languages share it
DEEPL_PATH = APP_DIR / "deepl.json"          # the DeepL key, kept apart: see deepl.py
EXPLAIN_PATH = APP_DIR / "explain.json"      # who explains the words, and its key: see explain.py
# OpenSubtitles knows each program by a key, the same in every copy: it isn't a secret.
# Without one, looking for subtitles there isn't offered. See opensubs.py.
OPENSUBTITLES_KEY = "ISjMooNBJSRe7AJN8enZFPQxfMFlF07W"
OPENSUBTITLES_KEY_PATH = APP_DIR / "opensubtitles.key"    # another one, for developing
ANKI_DESIGN_PATH = APP_DIR / "anki-design.json"    # what the app last wrote there: see anki.py
ANKI_OWN_DESIGN_PATH = APP_DIR / "anki-own-design.json"    # the person's, once replaced by ours
DL_DIR = APP_DIR / "downloads"
MODELS_DIR = APP_DIR / "models"
# The spaCy models, outside the venv: `uv sync` and recreating the venv wiped
# them (app/spacy_models.py). Downloaded from where `spacy download` gets them.
SPACY_DIR = MODELS_DIR / "spacy"
SPACY_COMPAT_URL = ("https://raw.githubusercontent.com/explosion/spacy-models/"
                    "master/compatibility.json")
SPACY_DOWNLOAD_URL = "https://github.com/explosion/spacy-models/releases/download"
DB_PATH = APP_DIR / "app.db"

for d in (APP_DIR, MEDIA_DIR, DL_DIR, MODELS_DIR):
    d.mkdir(parents=True, exist_ok=True)

# HF models cached inside our app dir, not ~/.cache
os.environ.setdefault("HF_HOME", str(MODELS_DIR / "hf"))

# The fast one comes first and is the default. Measured on a 10-core Mac with
# 77 s of Catalan and the transcribe.py settings: large-v3 runs at 0.17× real
# time (a 45 min episode, ~4 h 30), small at 5.3× (~9 min), with the same
# words. With large-v3 as default, whoever pressed Transcribe waited hours with
# the CPU maxed out and thought the app had hung (issue #3).
WHISPER_MODELS = {
    "small": "small",
    "catala-large": "projecte-aina/faster-whisper-large-v3-ca-3catparla",
    "large-v3": "large-v3",
}
DEFAULT_WHISPER = "small"

TRANSLATE_REPO = "softcatala/translate-cat-spa"
# Bilingual dictionary: the repo ships it as .metadix (same XML structure
# with a few extra tags: <g>, <j/>, <v>) — we parse it directly.
BIDIX_URL = ("https://raw.githubusercontent.com/apertium/apertium-spa-cat/"
             "master/apertium-spa-cat.spa-cat.metadix")
# Softcatalà's inflected-form dictionary (LanguageTool):
# 1.3M lines "form lemma TAG", form->lemma to correct spaCy.
FORMS_URL = ("https://raw.githubusercontent.com/Softcatala/catalan-dict-tools/"
             "master/resultats/lt/diccionari.txt")

NOTE_TYPE = "LinguaMiner"
NOTE_TYPE_LEGACY = "CatalaMiner"      # earlier installs: don't split the collection
NOTE_TYPE_SENTENCE = "LinguaMiner Sentence"      # the cards that ask for a whole sentence
NOTE_FIELDS = ["Paraula", "ParaulaES", "Frase", "FraseES",
               "Audio", "Imatge", "Font", "Freq", "Definicio",
               "Exemples", "Notes"]
# the same ones, with what the card is about first: it is what Anki shows in its lists
NOTE_FIELDS_SENTENCE = ["Frase", "FraseES", "Paraula", "ParaulaES", *NOTE_FIELDS[4:]]
# and, only for Japanese, the word and the sentence with their readings, as Anki writes them:
# «行[い]く» (readings.py). Who studies another language doesn't get them: after a new field
# Anki has to send the whole collection to AnkiWeb.
NOTE_FIELDS_READING = ["Lectura", "FraseLectura"]


# ---------- settings ----------
# Several requests read and save them at once. Written straight over the same
# file, a read could find it half done: a 500 error or, worse, the factory
# language (and the word saved as Catalan).
SETTINGS_LOCK = threading.RLock()


def read_settings() -> dict:
    """Only what was saved, without factory defaults. If the file is broken it is
    set aside, in case it is useful, and the app starts with the defaults."""
    with SETTINGS_LOCK:
        try:
            saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                return saved
        except FileNotFoundError:
            return {}
        except ValueError:
            pass
        SETTINGS_PATH.replace(SETTINGS_PATH.with_name("settings.bad.json"))
        return {}


LOCKED_WAITS = (0.1, 0.3, 1, 2, 4, 8)


def put_in_place(part: Path, path: Path) -> None:
    """Gives a file just written its real name, all at once: a cut halfway never passes
    for a good one. On Windows the antivirus looks at what has just been written, and
    meanwhile it can't be renamed: a moment later, it can."""
    for wait in LOCKED_WAITS:
        try:
            part.replace(path)
            return
        except PermissionError:
            time.sleep(wait)
    part.replace(path)


def write_whole(path: Path, text: str) -> None:
    """Writes the file whole or not at all: one cut halfway passes for installed."""
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    try:
        part.write_text(text, encoding="utf-8")
        put_in_place(part, path)
    finally:
        part.unlink(missing_ok=True)


def write_settings(s: dict) -> None:
    with SETTINGS_LOCK:
        # with the process number: two copies of the app don't clobber the temp file
        tmp = SETTINGS_PATH.with_name(f"{SETTINGS_PATH.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(s), encoding="utf-8")
        tmp.replace(SETTINGS_PATH)

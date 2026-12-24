import json
import os
import re
import sys
import threading
from pathlib import Path

# Otro puerto, solo para pruebas: la extensión y asbplayer buscan el 8977.
PORT = int(os.environ.get("LINGUAMINER_PORT") or 8977)
# AnkiConnect default port is 8765, but on this machine another local
# service can squat it — we probe candidates and remember the winner.
ANKI_PORTS = (8765, 8766, 8767)
# En Docker, Anki corre en el anfitrión y 127.0.0.1 es el propio contenedor:
# la imagen pone host.docker.internal.
ANKI_HOST = os.environ.get("LINGUAMINER_ANKI_HOST", "127.0.0.1")
# En Docker las peticiones del navegador llegan desde la puerta de enlace de
# la red del contenedor, nunca desde 127.0.0.1, así que la puerta de
# invitados trataba a todo el mundo como invitado y nadie podía administrar.
# Con esto el control de acceso pasa a ser el puerto publicado
# (-p 127.0.0.1:8977:8977). Solo lo activa la imagen de Docker.
TRUST_ALL_CLIENTS = os.environ.get("LINGUAMINER_TRUST_ALL_CLIENTS", "") == "1"


def embed_origins() -> list[str]:
    """Orígenes extra que pueden meter LinguaMiner en un iframe, además de la
    extensión y Netflix. Solo para pruebas (el arnés del overlay de Netflix);
    por defecto, ninguno."""
    raw = os.environ.get("LINGUAMINER_EMBED_ORIGINS", "")
    return [o for o in re.split(r"[,\s]+", raw) if o]


EMBED_ORIGINS = embed_origins()


def default_app_dir(platform: str | None = None) -> Path:
    """Directorio de datos según el SO (multiplataforma). Las instalaciones
    previas (cuando la app se llamaba CatalaMiner) se migran renombrando la
    carpeta; si no se puede (otro proceso la usa), se sigue usando la vieja.
    LINGUAMINER_DIR lo sobreescribe (tests / instalaciones portables)."""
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
               or os.environ.get("CATALAMINER_DIR")    # compat instalaciones previas
               or default_app_dir())
# la extensión de LinguaMiner, en la carpeta de la instalación: la
# guía de Netflix la abre para cargarla en chrome://extensions
EXTENSION_DIR = Path(__file__).resolve().parent.parent / "extension"
# La extensión en la Chrome Web Store. Las tres se rellenan juntas cuando Google
# publica una versión; hasta la primera, vacías.
ASBPLAYER_STORE_URL = ("https://chromewebstore.google.com/detail/"
                       "asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab")
EXTENSION_STORE_URL = ""            # https://chromewebstore.google.com/detail/<id>
EXTENSION_STORE_VERSION = ""        # la última versión que la tienda publicó
EXTENSION_STORE_FINGERPRINT = ""    # su huella (scripts/build_extension.py)
MEDIA_DIR = APP_DIR / "media"
SETTINGS_PATH = APP_DIR / "settings.json"    # única fuente: main y languages la comparten
DEEPL_PATH = APP_DIR / "deepl.json"          # la clave de DeepL, aparte: ver deepl.py
DL_DIR = APP_DIR / "downloads"
MODELS_DIR = APP_DIR / "models"
# Los modelos de spaCy, fuera del venv: `uv sync` y recrear el venv se los
# llevaban (app/spacy_models.py). Se bajan de donde los baja `spacy download`.
SPACY_DIR = MODELS_DIR / "spacy"
SPACY_COMPAT_URL = ("https://raw.githubusercontent.com/explosion/spacy-models/"
                    "master/compatibility.json")
SPACY_DOWNLOAD_URL = "https://github.com/explosion/spacy-models/releases/download"
DB_PATH = APP_DIR / "app.db"

for d in (APP_DIR, MEDIA_DIR, DL_DIR, MODELS_DIR):
    d.mkdir(parents=True, exist_ok=True)

# HF models cached inside our app dir, not ~/.cache
os.environ.setdefault("HF_HOME", str(MODELS_DIR / "hf"))

# El rápido va primero y por defecto. Medido en un Mac de 10 núcleos con 77 s
# de catalán y los ajustes de transcribe.py: large-v3 va a 0,17× tiempo real
# (un episodio de 45 min, ~4 h 30), small a 5,3× (~9 min), con las mismas
# palabras. Con large-v3 por defecto, quien pulsaba Transcribir esperaba horas
# con la CPU al máximo y creía que la app se había colgado (issue #3).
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
# Diccionario de formas flexionadas de Softcatalà (LanguageTool):
# 1,3M líneas "forma lema ETIQUETA" — form->lemma para corregir a spaCy.
FORMS_URL = ("https://raw.githubusercontent.com/Softcatala/catalan-dict-tools/"
             "master/resultats/lt/diccionari.txt")

NOTE_TYPE = "LinguaMiner"
NOTE_TYPE_LEGACY = "CatalaMiner"      # instalaciones previas: no partir la colección
NOTE_FIELDS = ["Paraula", "ParaulaES", "Frase", "FraseES",
               "Audio", "Imatge", "Font", "Freq", "Definicio",
               "Exemples", "Notes"]


# ---------- los ajustes ----------
# Varias peticiones los leen y los guardan a la vez. Escritos de golpe sobre el
# mismo archivo, una lectura podía encontrarlo a medias: error 500 o, peor, el
# idioma de fábrica (y la palabra, guardada en catalán).
SETTINGS_LOCK = threading.RLock()


def read_settings() -> dict:
    """Solo lo guardado, sin los valores de fábrica. Si el archivo está roto se
    aparta, por si sirve, y la app arranca con los de fábrica."""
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


def write_settings(s: dict) -> None:
    with SETTINGS_LOCK:
        # con el número del proceso: dos copias de la app no se pisan el temporal
        tmp = SETTINGS_PATH.with_name(f"{SETTINGS_PATH.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(s), encoding="utf-8")
        tmp.replace(SETTINGS_PATH)

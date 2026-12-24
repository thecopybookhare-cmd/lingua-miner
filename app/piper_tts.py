"""Offline neural voice with Piper (ONNX, no torch): natural pronunciation in
Catalan/French. One voice (~20-60 MB) per language is downloaded on demand and
the wav is cached by hash. Everything degrades to '' if Piper or the voice
aren't there, and tts.py falls back to espeak."""
import hashlib
import wave
from pathlib import Path

from . import config, failures

# voices from rhasspy/piper-voices (each voice = a .onnx + its .onnx.json)
_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
_VOICES: dict = {}      # code -> PiperVoice | None


def _dir() -> Path:
    d = config.MODELS_DIR / "piper"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sub(code: str) -> str | None:
    from . import languages
    return languages.PROFILES.get(code, {}).get("piper_voice")


def available(code: str | None = None) -> bool:
    """There is a Piper voice configured for this language (even if not yet
    downloaded)."""
    from . import languages
    return _sub(code or languages.active_code()) is not None


def is_downloaded(code: str | None = None) -> bool:
    from . import languages
    code = code or languages.active_code()
    sub = _sub(code)
    return bool(sub and (_dir() / sub.rsplit("/", 1)[-1]).exists())


def download(code: str | None = None):
    """Downloads the .onnx and its .onnx.json of the language's voice (once)."""
    import requests

    from . import languages
    code = code or languages.active_code()
    sub = _sub(code)
    if not sub:
        return
    name = sub.rsplit("/", 1)[-1]
    for suffix in ("", ".json"):
        dest = _dir() / (name + suffix)
        if dest.exists():
            continue
        r = requests.get(_BASE + sub + suffix, timeout=180)
        r.raise_for_status()
        dest.write_bytes(r.content)


def forget_failure(code: str | None = None) -> None:
    """A voice that didn't load stays None for ever: if it has just been
    downloaded, try again."""
    from . import languages
    code = code or languages.active_code()
    if _VOICES.get(code) is None:
        _VOICES.pop(code, None)


def _voice(code: str):
    if code not in _VOICES:
        try:
            from piper import PiperVoice
            sub = _sub(code)
            if not sub:
                _VOICES[code] = None
            else:
                path = _dir() / sub.rsplit("/", 1)[-1]
                if not path.exists():
                    download(code)
                _VOICES[code] = PiperVoice.load(str(path))
        except Exception as e:  # noqa: BLE001
            # The language HAS a voice but it couldn't be downloaded or loaded.
            # speak() returned "" with nothing else and main.py waited for an
            # exception that never came: text cards came out without audio and
            # nobody knew.
            failures.warn_once(
                f"piper-voice-{code}",
                "no se pudo cargar la voz de Piper: las tarjetas de libros "
                "saldrán sin audio", e)
            _VOICES[code] = None
    return _VOICES[code]


def speak(text: str) -> str:
    """Synthesizes `text` to a wav in MEDIA_DIR (cached by hash). '' if there is
    no Piper voice for the active language or synthesis fails."""
    from . import languages
    text = (text or "").strip()
    if not text:
        return ""
    code = languages.active_code()
    v = _voice(code)
    if v is None:
        return ""
    name = ("piper-" + code + "-"
            + hashlib.md5(text.encode()).hexdigest()[:12] + ".wav")
    out = config.MEDIA_DIR / name
    if out.exists():
        return name
    try:
        with wave.open(str(out), "wb") as wf:
            v.synthesize_wav(text, wf)
        return name if out.exists() else ""
    except Exception as e:  # noqa: BLE001
        failures.warn_once(f"piper-synth-{code}",
                           "Piper no pudo sintetizar una frase: la tarjeta va sin audio", e)
        out.unlink(missing_ok=True)          # a half-written wav isn't audio
        return ""

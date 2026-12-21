"""DeepL con la clave del usuario: opcional, y apagado mientras no la ponga.

Entiende el contexto mejor que los modelos que corren aquí, pero la línea sale
del ordenador y gasta un cupo. Por eso solo se le pide la línea de la palabra
que se abre y la de la tarjeta, con las de alrededor como contexto (que DeepL
no cobra). Cualquier fallo devuelve '' y traduce el modelo de siempre.

La clave va en su propio archivo, que solo puede leer el usuario; ni los
ajustes ni la página la enseñan nunca.
"""
import json
import os
import re
import threading
import time

import requests

from . import config, failures

FREE, PRO = "https://api-free.deepl.com", "https://api.deepl.com"
_KEY_SHAPE = re.compile(r"[A-Za-z0-9:_-]{30,100}")
_TIMEOUT = (3, 6)

_LOCK = threading.Lock()
_MEMO: dict = {}          # (texto, de, a) -> traducción: la tarjeta repite la del popup
_NO_PAIR: set = set()     # pares que DeepL no tiene
_BLOCK = {"until": 0.0, "why": ""}
# La clave rechazada no se vuelve a probar hasta que cambie o se reinicie
_PAUSE = {"key": 1e9, "quota": 3600.0, "net": 60.0}


class BadKey(Exception):
    pass


class Unreachable(Exception):
    pass


def _saved() -> dict:
    try:
        d = json.loads(config.DEEPL_PATH.read_text(encoding="utf-8"))
        return d if d.get("key") and d.get("host") else {}
    except (OSError, ValueError, AttributeError):
        return {}


def enabled() -> bool:
    return bool(_saved())


def _call(method: str, host: str, key: str, path: str, body: dict | None = None):
    # sin seguir redirecciones: la clave no va a otro sitio
    return requests.request(method, host + path, json=body, timeout=_TIMEOUT,
                            allow_redirects=False,
                            headers={"Authorization": f"DeepL-Auth-Key {key}"})


def save(key: str) -> dict:
    """Comprueba la clave con DeepL y la guarda. Devuelve status()."""
    key = key.strip()
    if not _KEY_SHAPE.fullmatch(key):
        raise BadKey
    # las gratuitas acaban en «:fx» y tienen su propia dirección
    hosts = (FREE, PRO) if key.endswith(":fx") else (PRO, FREE)
    for host in hosts:
        try:
            r = _call("GET", host, key, "/v2/usage")
        except requests.RequestException as e:
            raise Unreachable from e
        if r.status_code == 200:
            _write({"key": key, "host": host})
            _unblock()
            return _status(r.json())
        if r.status_code not in (401, 403):
            raise Unreachable
    raise BadKey


def _write(d: dict):
    tmp = config.DEEPL_PATH.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f)
    tmp.replace(config.DEEPL_PATH)


def remove():
    config.DEEPL_PATH.unlink(missing_ok=True)
    _unblock()


def _unblock():
    with _LOCK:
        _BLOCK.update(until=0.0, why="")


def _block(why: str, detail: str):
    with _LOCK:
        _BLOCK.update(until=time.monotonic() + _PAUSE[why], why=why)
    failures.warn_once(f"deepl-{why}", "DeepL no ha traducido; sigue el traductor "
                       "de la app", RuntimeError(detail))


def _status(usage: dict | None) -> dict:
    with _LOCK:
        why = _BLOCK["why"] if time.monotonic() < _BLOCK["until"] else ""
    u = usage or {}
    return {"set": True, "used": u.get("character_count"),
            "limit": u.get("character_limit"), "problem": why}


def status() -> dict:
    """Para Ajustes: si hay clave, lo gastado y qué falla. Nunca la clave."""
    s = _saved()
    if not s:
        return {"set": False}
    try:
        r = _call("GET", s["host"], s["key"], "/v2/usage")
        return _status(r.json() if r.status_code == 200 else None)
    except (requests.RequestException, ValueError):
        return _status(None)


def translate(text: str, context: str = "") -> str:
    """La línea traducida, o '' si no hay clave o DeepL no puede."""
    from . import languages
    s, text = _saved(), text.strip()
    if not s or not text:
        return ""
    src = languages.active_code().upper()
    tgt = {"es": "ES", "en": "EN-US"}.get(languages.base_code(), "")
    memo = (text, src, tgt)
    if memo in _MEMO:
        return _MEMO[memo]
    with _LOCK:
        if not tgt or (src, tgt) in _NO_PAIR or time.monotonic() < _BLOCK["until"]:
            return ""
    body = {"text": [text], "source_lang": src, "target_lang": tgt}
    if context.strip():
        body["context"] = context.strip()
    try:
        r = _call("POST", s["host"], s["key"], "/v2/translate", body)
        if r.status_code == 200:
            out = r.json()["translations"][0]["text"].strip()
            if out:
                if len(_MEMO) > 500:
                    _MEMO.clear()
                _MEMO[memo] = out
            return out
    except (requests.RequestException, ValueError, KeyError, IndexError) as e:
        _block("net", type(e).__name__)
        return ""
    if r.status_code == 400:               # «source_lang not supported»
        _NO_PAIR.add((src, tgt))
    else:
        _block({401: "key", 403: "key", 456: "quota"}.get(r.status_code, "net"),
               f"HTTP {r.status_code}")
    return ""

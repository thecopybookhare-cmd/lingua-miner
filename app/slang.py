"""Argot y lenguaje coloquial, del Wikcionario en inglés (vía kaikki.org).

Las fuentes en español casi no traen lo que se oye en una serie: «vénère»
(verlan de «énervé», cabreado) salía como «venera», del verbo vénérer. El
Wikcionario en inglés sí lo trae y lo marca. De él se guardan solo las
acepciones de argot, coloquiales, vulgares o de verlan, con su etiqueta; la
definición está en inglés y se pasa al español con el traductor en → es.

Se baja una vez, en segundo plano (el extracto francés: 59 MB comprimidos),
y se filtra según llega: en el disco queda solo el índice. Mientras tanto,
lookup() devuelve [] y pending() es cierto.
"""
import json
import re
import sqlite3
import threading
from pathlib import Path

import requests

from . import config, failures, sqlshare, translate

_CONS: dict = {}          # (code, base) -> conexión sqlite (o None: no hay o falló)
_THREADS: dict = {}       # (code, base) -> hilo que lo está bajando
_LOCK = threading.Lock()
_ES: dict = {}            # (definición, categoría) -> español

# De más a menos concreta: «relou» es argot y también verlan.
_LABELS = (("verlan", ("verlan",)),
           ("vulgar", ("vulgar",)),
           ("slang", ("slang", "argot")),
           ("colloquial", ("colloquial", "informal", "familiar")))
_GONE = {"obsolete", "archaic", "dated", "historical"}
# De fuera de Francia: detrás de lo demás, que lo normal es ver cine francés
_ABROAD = {"quebec", "canada", "north-america", "louisiana", "acadian", "belgium",
           "switzerland", "africa", "new-england", "missouri"}
_RESPELLED = re.compile(r"(?:spelling|form) of ([^\W\d_][\w'’-]*)", re.UNICODE)


def _names(sense: dict) -> set[str]:
    """Todo lo que dice de qué registro es una acepción, en minúsculas."""
    cats = [c.get("name", "") if isinstance(c, dict) else c
            for c in sense.get("categories") or []]
    raw = [*(sense.get("tags") or []), *(sense.get("raw_tags") or []),
           sense.get("qualifier") or "", *cats]
    return {str(x).lower() for x in raw if x}


def _label(names: set[str]) -> str:
    text = " | ".join(names)
    return next((label for label, keys in _LABELS
                 if any(re.search(rf"\b{k}", text) for k in keys)), "")


def build(lines, db_path: Path):
    """Índice slang(word, pos, gloss, label, abroad) de un JSONL de kaikki."""
    tmp = db_path.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE slang (word TEXT, pos TEXT, gloss TEXT,"
                " label TEXT, abroad INTEGER)")
    con.execute("CREATE TABLE respelled (word TEXT, target TEXT, pos TEXT)")
    seen: set = set()
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        word, pos = (d.get("word") or "").strip().lower(), d.get("pos") or ""
        if not word:
            continue
        for s in d.get("senses") or []:
            gloss = " ".join(((s.get("glosses") or [""])[-1]).split())
            names = _names(s)
            if not gloss:
                continue
            if "form-of" in names:
                # «vénères», plural de «vénère». Las formas de un verbo, no:
                # llegan por su infinitivo
                to = (s.get("form_of") or [{}])[0].get("word") or ""
                if to and pos in ("noun", "adj"):
                    con.execute("INSERT INTO respelled VALUES (?,?,?)", (word, to.lower(), pos))
                continue
            m = _RESPELLED.search(gloss)
            if m:                        # «Pre-1990 spelling of souler.»
                con.execute("INSERT INTO respelled VALUES (?,?,?)",
                            (word, m[1].lower(), pos))
                continue
            label = "" if names & _GONE else _label(names)
            if label and (word, pos, gloss) not in seen:
                seen.add((word, pos, gloss))
                con.execute("INSERT INTO slang VALUES (?,?,?,?,?)",
                            (word, pos, gloss, label, int(bool(names & _ABROAD))))
    con.execute("CREATE INDEX ix_s ON slang(word)")
    con.execute("INSERT INTO slang SELECT DISTINCT r.word, s.pos, s.gloss, s.label, s.abroad"
                " FROM respelled r JOIN slang s ON s.word = r.target AND s.pos = r.pos"
                " WHERE r.word <> r.target")
    con.execute("DROP TABLE respelled")
    con.commit()
    con.close()
    tmp.replace(db_path)         # atómico: un corte no deja un índice a medias


# ---------- la descarga ----------

def _key() -> tuple[str, str]:
    from . import languages
    return languages.active_code(), languages.base_code()


def _con():
    from . import languages
    key = _key()
    with _LOCK:
        if key in _CONS or key in _THREADS:
            return _CONS.get(key)
        url = (languages.profile().get("slang_url") or {}).get(key[1])
        dbp = config.MODELS_DIR / f"slang-{key[0]}.sqlite"
        if not url:
            _CONS[key] = None
        elif dbp.exists() and translate.english_ready():
            _CONS[key] = sqlshare.connect(dbp)
        else:
            _THREADS[key] = threading.Thread(
                target=_fetch, args=(key, url, dbp), daemon=True, name=f"slang-{key[0]}")
            _THREADS[key].start()
        return _CONS.get(key)


def _fetch(key: tuple, url: str, dbp: Path):
    con = None
    try:
        if not dbp.exists():
            # requests lo pide comprimido y lo descomprime según llega
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                build(r.iter_lines(chunk_size=1 << 16), dbp)
        con = sqlshare.connect(dbp)
    except Exception as e:                             # noqa: BLE001
        failures.warn_once(f"slang-{key}", "sin diccionario de argot: las palabras "
                           "coloquiales saldrán como las da el diccionario normal", e)
    if con is not None:
        translate.prepare_english()
    with _LOCK:
        _CONS[key] = con
        _THREADS.pop(key, None)


def pending() -> bool:
    """¿Se está bajando el del par activo?"""
    return _key() in _THREADS


def prepare():
    """Lo deja listo, esperando a la descarga si hace falta."""
    _con()
    th = _THREADS.get(_key())
    if th:
        th.join()


# ---------- la consulta ----------

# Suelta, la definición se traduce mal («chick» → «polluelo», «to like» →
# «a como»). Dentro de una frase corta se sabe qué palabra es, y luego se
# quita la frase.
_FRAME = {"verb": ("They want to {}.", re.compile(r"^(?:ellos |ellas )?quieren ", re.I)),
          "noun": ("This is a {}.", re.compile(
              r"^(?:est[aeo]|él|ella)? ?es (?:una? |el |la )?", re.I)),
          "adj": ("He is {}.", re.compile(r"^(?:él |ella )?(?:es|está) ", re.I))}
_ASIDE = re.compile(r"^(?:especially|particularly|usually|typically|often|used|as if|e\.g\.)\b",
                    re.I)
_ARTICLE = re.compile(r"^(?:una?|el|la) ", re.I)


def _pieces(gloss: str) -> list[str]:
    """«a terrible task, drudge (hard work); problem» → sus sinónimos sueltos."""
    text = re.sub(r"\([^)]*\)", " ", gloss).rsplit(": ", 1)[-1]
    parts = [" ".join(p.split()).strip(" .") for p in re.split(r"[,;]", text)]
    parts = [re.sub(r"^(?:to|an?|the) ", "", p, flags=re.I) for p in parts]
    return [p for p in parts if p and not _ASIDE.match(p)][:5]


def _spanish(gloss: str, pos: str) -> str:
    """La definición en español, o en inglés si el traductor no está."""
    if (gloss, pos) in _ES:
        return _ES[gloss, pos]
    parts = _pieces(gloss)
    if not parts:
        return gloss
    frame, lead = _FRAME.get(pos, ("{}", None))
    out = translate.from_english(frame.format(", ".join(parts))).strip()
    if out and lead:
        m = lead.match(out)
        out = out[m.end():] if m else translate.from_english(", ".join(parts))
    if not out:
        return gloss
    english = {p.lower() for p in parts}
    items = dict.fromkeys(_ARTICLE.sub("", p.strip(" .")).strip()
                          for p in re.split(r"[,;]", out.lower()))
    # «rozzer», «podunk»: lo que el traductor ha dejado tal cual no ayuda
    good = [i for i in items if i and i not in english] or [i for i in items if i]
    _ES[gloss, pos] = ", ".join(good[:2]) or gloss
    return _ES[gloss, pos]


def lookup(term: str, limit: int = 4) -> list[dict]:
    """[{es, pos, label, en}]: las acepciones coloquiales de la palabra."""
    con = _con()
    if con is None or not term or not term.strip():
        return []
    rows = con.execute("SELECT gloss, pos, label FROM slang WHERE word=?"
                       " ORDER BY abroad, rowid LIMIT ?",
                       (term.strip().lower(), limit)).fetchall()
    return [{"es": _spanish(g, p), "pos": p, "label": label, "en": g}
            for g, p, label in rows]

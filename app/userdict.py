"""Own dictionaries imported by the user (StarDict, Yomitan…) with pyglossary.
Each one is dumped into a word→definition sqlite and looked up in the popup next
to the Wiktionary glosses. Everything degrades to [] if pyglossary or the file
fail."""
import re
import sqlite3
from pathlib import Path

from . import config, jobs, sqlshare

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_CONS: dict = {}


def _dir() -> Path:
    d = config.MODELS_DIR / "userdicts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clean(html: str) -> str:
    """Definition to plain text (StarDict/Yomitan ones usually carry HTML)."""
    return _WS.sub(" ", _TAG.sub(" ", html or "")).strip()


def _close(p: Path):
    """Closes and discards the cached connection. Essential before deleting the
    file: on Windows you can't unlink() a sqlite with the connection open
    (WinError 32); on Unix it wouldn't matter, but this way it is portable."""
    con = _CONS.pop(str(p), None)
    if con is not None:
        try:
            con.close()
        except Exception:
            pass


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-") or "dic"


def import_file(path: str) -> dict:
    """Reads a dictionary with pyglossary and dumps it into an indexed sqlite.
    Returns {name, slug, entries}. Raises ValueError if it can't be read."""
    from pyglossary.glossary_v2 import Glossary
    Glossary.init()
    g = Glossary()
    # pyglossary treats .zip as COMPRESSION, not as a format: it strips the
    # extension and then doesn't know what is inside, so detectInputFormat fails
    # with "unable to detect input format" on any Yomitan, which is exactly what
    # the app says it accepts. For .zip the format has to be named.
    kw = {"formatName": "Yomichan"} if Path(path).suffix.lower() == ".zip" else {}
    if not g.directRead(path, **kw):
        raise jobs.JobError("err.dict_unreadable",
                            "no se pudo leer el diccionario")
    name = g.getInfo("name") or g.getInfo("title") or Path(path).stem
    slug = _slug(name)
    dbp = _dir() / f"{slug}.sqlite"
    _close(dbp)
    if dbp.exists():
        dbp.unlink()
    con = sqlite3.connect(str(dbp))
    con.execute("CREATE TABLE d (word TEXT, defi TEXT)")
    con.execute("CREATE TABLE meta (name TEXT, entries INTEGER)")
    count = 0

    def rows():
        nonlocal count
        for e in g:
            defi = _clean(e.defi)
            if not defi:
                continue
            # pyglossary 5.4 renamed l_word to l_term and warns that l_word will be
            # removed. pyproject allows >=5.0, which doesn't have l_term yet.
            terms = e.l_term if hasattr(e, "l_term") else e.l_word
            for w in terms:
                w = (w or "").strip().lower()
                if w:
                    count += 1
                    yield w, defi
    con.executemany("INSERT INTO d VALUES (?,?)", rows())
    con.execute("CREATE INDEX ix_w ON d(word)")
    con.execute("INSERT INTO meta VALUES (?,?)", (name, count))
    con.commit()
    con.close()
    return {"name": name, "slug": slug, "entries": count}


def list_dicts() -> list[dict]:
    out = []
    for p in sorted(_dir().glob("*.sqlite")):
        try:
            r = _con(p).execute("SELECT name, entries FROM meta").fetchone()
            out.append({"slug": p.stem, "name": r[0] if r else p.stem,
                        "entries": r[1] if r else 0})
        except Exception:
            out.append({"slug": p.stem, "name": p.stem, "entries": 0})
    return out


def remove(slug: str) -> bool:
    p = _dir() / f"{_slug(slug)}.sqlite"
    _close(p)                             # close before deleting (Windows)
    if p.exists():
        p.unlink()
        return True
    return False


def _con(p: Path):
    key = str(p)
    if key not in _CONS:
        _CONS[key] = sqlshare.connect(p)
    return _CONS[key]


def lookup(term: str) -> list[tuple[str, str]]:
    """[(definition, dictionary_name)] from all the own dictionaries."""
    term = (term or "").strip().lower()
    if not term:
        return []
    out: list[tuple[str, str]] = []
    for p in sorted(_dir().glob("*.sqlite")):
        try:
            con = _con(p)
            name = con.execute("SELECT name FROM meta").fetchone()
            name = name[0] if name else p.stem
            for r in con.execute("SELECT defi FROM d WHERE word=? LIMIT 3",
                                 (term,)).fetchall():
                out.append((r[0], name))
        except Exception:
            pass
    return out

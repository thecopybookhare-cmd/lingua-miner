"""Slang and colloquial language, from the English Wiktionary (via kaikki.org).

The Spanish sources barely have what you hear in a series: «vénère» (verlan of
«énervé», pissed off) came out as «venera», from the verb vénérer. The English
Wiktionary does have it and labels it. From it only the slang, colloquial,
vulgar or verlan senses are kept, with their label; the definition is in
English and is turned into Spanish with the en → es translator.

It is downloaded once, in the background (the French extract: 59 MB
compressed), and filtered as it arrives: only the index stays on disk.
Meanwhile, lookup() returns [] and pending() is true.
"""
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

import requests

from . import config, failures, sqlshare, translate
from .slang_es import FIXED

_CONS: dict = {}          # (code, base) -> sqlite connection (or None: there is none or it failed)
_THREADS: dict = {}       # (code, base) -> thread that is downloading it
_FAILED_AT: dict = {}      # (code, base) -> when the last download failed
_LOCK = threading.Lock()
_ES: dict = {}            # (definition, category) -> Spanish

# From most to least specific: «relou» is slang and also verlan.
_LABELS = (("verlan", ("verlan",)),
           ("vulgar", ("vulgar",)),
           ("slang", ("slang", "argot")),
           ("colloquial", ("colloquial", "informal", "familiar")))
_GONE = {"obsolete", "archaic", "dated", "historical"}
# From outside France: behind the rest, since what one watches is French cinema
_ABROAD = {"quebec", "canada", "north-america", "louisiana", "acadian", "belgium",
           "switzerland", "africa", "new-england", "missouri"}
# Grammar notes and explanations ("used to emphasize a statement") aren't
# translations: in «sur» or «dans» they only got in the way
_WORDS = {"noun", "verb", "adj", "adv", "intj", "phrase", "name", "proverb", "num"}
_EXPLAINS = re.compile(r"^(?:used |indicat|introduc|express(?:es|ing) |marks |abbreviation |"
                       r"contraction |initialism |clipping )", re.I)
# «se barrer»: the sense only holds with «me», «te», «se»…
_REFLEXIVE = {"reflexive", "pronominal"}
# Some of the most often heard, which Wiktionary doesn't mark as colloquial
_EXTRA = (("foutre", "to not give a damn, to make fun", "vulgar"),
          ("ficher", "to not give a damn, to make fun", "colloquial"),
          ("planter", "to get it wrong", "colloquial"),
          ("taper", "to get stuck with", "colloquial"),
          ("tirer", "to leave, to clear off", "colloquial"))
_RESPELLED = re.compile(r"(?:spelling|form) of ([^\W\d_][\w'’-]*)", re.UNICODE)


def _names(sense: dict) -> set[str]:
    """Everything that says which register a sense belongs to, in lower case."""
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
    """Index slang(word, pos, gloss, label, abroad, refl) from a kaikki JSONL,
    and verbs(form, verb): the forms of the verbs that appear in it."""
    tmp = db_path.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE slang (word TEXT, pos TEXT, gloss TEXT,"
                " label TEXT, abroad INTEGER, refl INTEGER)")
    con.executemany("INSERT INTO slang VALUES (?,'verb',?,?,0,1)", _EXTRA)
    con.execute("CREATE TABLE verbs (form TEXT, verb TEXT, PRIMARY KEY (form, verb))"
                " WITHOUT ROWID")
    con.execute("CREATE TABLE respelled (word TEXT, target TEXT, pos TEXT)")
    seen: set = set()
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        word, pos = (d.get("word") or "").strip().lower(), d.get("pos") or ""
        if len(word) < 2 or pos not in _WORDS:
            continue
        if pos == "verb":
            forms = {(f.get("form") or "").lower() for f in d.get("forms") or []}
            con.executemany("INSERT OR IGNORE INTO verbs VALUES (?,?)",
                            [(f, word) for f in forms if f.isalpha()])
        for s in d.get("senses") or []:
            gloss = " ".join(((s.get("glosses") or [""])[-1]).split())
            names = _names(s)
            if not gloss:
                continue
            if "form-of" in names:
                # «vénères», plural of «vénère». Verb forms, no:
                # those are reached through their infinitive
                to = (s.get("form_of") or [{}])[0].get("word") or ""
                if to and pos in ("noun", "adj"):
                    con.execute("INSERT INTO respelled VALUES (?,?,?)", (word, to.lower(), pos))
                continue
            m = _RESPELLED.search(gloss)
            if m:                        # "Pre-1990 spelling of souler."
                con.execute("INSERT INTO respelled VALUES (?,?,?)",
                            (word, m[1].lower(), pos))
                continue
            label = "" if names & _GONE else _label(names)
            if label and not _EXPLAINS.match(gloss) and (word, pos, gloss) not in seen:
                seen.add((word, pos, gloss))
                con.execute("INSERT INTO slang VALUES (?,?,?,?,?,?)",
                            (word, pos, gloss, label, int(bool(names & _ABROAD)),
                             int(bool(names & _REFLEXIVE))))
    con.execute("CREATE INDEX ix_s ON slang(word)")
    con.execute("DELETE FROM verbs WHERE verb NOT IN"
                " (SELECT word FROM slang WHERE pos = 'verb')")
    con.execute("INSERT INTO slang SELECT DISTINCT r.word, s.pos, s.gloss, s.label, s.abroad, s.refl"
                " FROM respelled r JOIN slang s ON s.word = r.target AND s.pos = r.pos"
                " WHERE r.word <> r.target")
    con.execute("DROP TABLE respelled")
    con.commit()
    con.execute("VACUUM")
    con.close()
    config.put_in_place(tmp, db_path)         # atomic: an interruption doesn't leave a half-built index


# ---------- the download ----------

def _key() -> tuple[str, str]:
    from . import languages
    return languages.active_code(), languages.base_code()


def _con():
    from . import languages
    key = _key()
    with _LOCK:
        if key in _THREADS or (key in _CONS and not failures.retry_due(_FAILED_AT, _THREADS, key)):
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
            # requests asks for it compressed and decompresses it as it arrives
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                build(r.iter_lines(chunk_size=1 << 16), dbp)
        con = sqlshare.connect(dbp)
        failures.forget(f"slang-{key}")
    except Exception as e:                             # noqa: BLE001
        failures.warn_once(f"slang-{key}", "sin diccionario de argot: las palabras "
                           "coloquiales saldrán como las da el diccionario normal", e)
    if con is not None:
        translate.prepare_english()
    with _LOCK:
        _CONS[key] = con
        if con is None:
            _FAILED_AT[key] = time.time()
        else:
            _FAILED_AT.pop(key, None)
        _THREADS.pop(key, None)


def pending() -> bool:
    """Is the one for the active pair being downloaded?"""
    return _key() in _THREADS


def prepare():
    """Gets it ready, waiting for the download if need be."""
    if _key() in _FAILED_AT:
        _FAILED_AT[_key()] = 0.0            # whoever presses "Download" doesn't wait out the pause
    _con()
    th = _THREADS.get(_key())
    if th:
        th.join()


# ---------- the lookup ----------

# On its own, the definition is translated badly («chick» → «polluelo», «to like» →
# «a como»). Inside a short sentence it's clear which word it is, and the
# sentence is removed afterwards.
_FRAME = {"verb": ("They want to {}.", re.compile(r"^(?:ellos |ellas )?quieren ", re.I)),
          "noun": ("This is a {}.", re.compile(
              r"^(?:est[aeo]|él|ella)? ?es (?:una? |el |la )?", re.I)),
          "adj": ("He is {}.", re.compile(r"^(?:él |ella )?(?:es|está) ", re.I))}
_ASIDE = re.compile(r"^(?:especially|particularly|usually|typically|often|used|as if|e\.g\.)\b",
                    re.I)
_ARTICLE = re.compile(r"^(?:una?|el|la) ", re.I)


def _pieces(gloss: str) -> list[str]:
    """«a terrible task, drudge (hard work); problem» → its synonyms one by one."""
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", gloss).rsplit(": ", 1)[-1]
    parts = [" ".join(p.split()).strip(" .") for p in re.split(r"[,;]", text)]
    parts = [re.sub(r"^(?:to|an?|the) ", "", p, flags=re.I) for p in parts]
    return [p for p in parts if p and not _ASIDE.match(p)][:5]


def _spanish(gloss: str, pos: str) -> str:
    """The definition in Spanish, or in English if the translator isn't there."""
    if (gloss, pos) in _ES:
        return _ES[gloss, pos]
    parts = _pieces(gloss)
    if not parts:
        return gloss
    known = dict.fromkeys(es for p in parts if (es := FIXED.get(pos, {}).get(p.lower())))
    if known:
        _ES[gloss, pos] = ", ".join(list(known)[:2])
        return _ES[gloss, pos]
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
    # «rozzer», «podunk»: what the translator has left as it was doesn't help
    good = [i for i in items if i and i not in english] or [i for i in items if i]
    _ES[gloss, pos] = ", ".join(good[:2]) or gloss
    return _ES[gloss, pos]


def lookup(term: str, limit: int = 4) -> list[dict]:
    """[{es, pos, label, en, refl}]: the colloquial senses of the word."""
    con = _con()
    if con is None or not term or not term.strip():
        return []
    rows = con.execute("SELECT gloss, pos, label, refl FROM slang WHERE word=?"
                       " ORDER BY abroad, rowid LIMIT ?",
                       (term.strip().lower(), limit)).fetchall()
    return [{"es": _spanish(g, p), "pos": p, "label": label, "en": g,
             "refl": bool(refl)} for g, p, label, refl in rows]


# «me», «te», «se»… of the same subject. «Ça me vénère» and «il me casse les pieds»
# aren't, and in «il s'est cassé la jambe» what gets broken is the leg.
_SUBJECT = (r"(?:\bj(?:e\s+(?:n['’]|\w+\s+){0,3}|['’]\s*)(?:me\s+|m['’]\s*)"
            r"|\bt(?:u\s+(?:n['’]|\w+\s+){0,3})(?:te\s+|t['’]\s*)"
            r"|\b(?:se\s+|s['’]\s*)"
            r"|\bnous\s+(?:ne\s+)?nous\s+|\bvous\s+(?:ne\s+)?vous\s+)"
            r"(?:en\s+)?(?:(?:suis|es|est|sommes|êtes|sont|étais|était|étaient|sois|soit)\s+)?")
_OBJECT = r"(?!\s+(?:l[ea]s?|une?|des|du|mon|ma|mes|ton|ta|tes|son|sa|ses)\b|\s+l['’])"


def reflexive(selection: str, sentence: str) -> bool:
    """Does the verb take its own «me», «te», «se»…? «Je me barre», «casse-toi»."""
    word = re.escape(selection.strip())
    if re.search(rf"\b{word}\s?-\s?toi\b", sentence, re.I):
        return True
    if "?" not in sentence and re.search(rf"\b{word}\s?-\s?[nv]ous\b", sentence, re.I):
        return True
    return bool(re.search(rf"{_SUBJECT}{word}\b{_OBJECT}", sentence, re.I))


def infinitive(form: str) -> str:
    """«barre» → «barrer», if it is a verb with colloquial senses."""
    con = _con()
    row = con and con.execute("SELECT verb FROM verbs WHERE form=? ORDER BY EXISTS (SELECT 1"
                              " FROM slang WHERE word=verb AND refl) DESC, length(verb)",
                              (form.strip().lower(),)).fetchone()
    return row[0] if row else ""


def infinitives(form: str) -> list[str]:
    """All the verbs the form can belong to: «suis» → être and suivre."""
    con = _con()
    return [r[0] for r in con.execute("SELECT verb FROM verbs WHERE form=?",
                                      (form.strip().lower(),))] if con else []

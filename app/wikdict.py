"""Wiktionary glosses per language (kaikki.org extracts), in the active base
language: the Spanish ones for base es, the English ones for base en.

There used to be only Spanish ones, so whoever studied with English as base got
no definition at all, only the neural translation of the sentence.

A single download per (language, base) and offline afterwards. Degrades fully to
[] if not available.

There are two source formats. The kaikki JSONL (one per language) and, for
Spanish with an English base, the WikDict sqlite: the English JSONL for Spanish
is ~1 GB and WikDict has the same es→en translations in 11 MB. Chinese and
Cantonese have their own, CC-CEDICT and CC-Canto (CC BY-SA). All end up in the
same glosses(word, pos, gloss) index, so lookup() can't tell where an entry came
from.
"""
import io
import itertools
import json
import re
import sqlite3
import threading
import time
import unicodedata
import zipfile
from pathlib import Path

import requests

from . import config, failures, sqlshare

_CONS: dict = {}          # (code, base) -> sqlite connection (or None if it failed)
_WD: dict = {}            # (code, base) -> connection to the WikDict index, if there is one
_FOLDS: dict = {}         # (code, base) -> {form without accents: [accented entries]}
_FOLDS_LOCK = threading.Lock()
_THREADS: dict = {}       # (code, base) -> thread downloading what is missing
_FOUND: dict = {}         # (code, base) -> {file: connection} of those already there
_FAILED_AT: dict = {}     # (code, base) -> when the last download failed
_LOCK = threading.Lock()
_FIRST_WAIT = 3.0         # seconds the first word waits if there is nothing


def build_from_lines(lines, db_path: Path):
    """Dumps a kaikki JSONL into a word->glosses sqlite index.

    Takes an iterable of lines, not the whole text: the English extracts reach
    153 MB (Chinese) and loading them into memory twice was harmless when there
    were only Spanish ones of 1-8 MB, but not any more.
    """
    tmp = db_path.with_suffix(".part")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")

    def rows():
        seen = set()
        for line in lines:
            try:
                d = json.loads(line)
            except Exception:
                continue
            w = (d.get("word") or "").strip().lower()
            if not w:
                continue
            pos = d.get("pos") or ""
            for s in d.get("senses") or []:
                for g in s.get("glosses") or []:
                    g = " ".join(g.split())
                    key = (w, g.lower())
                    if g and key not in seen:
                        seen.add(key)
                        yield w, pos, g
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", rows())
    con.execute("CREATE INDEX ix_gw ON glosses(word)")
    con.commit()
    con.close()
    # atomic rename: an interruption halfway through building doesn't leave a
    # half index that would later look valid
    config.put_in_place(tmp, db_path)


# WikDict stores the part of speech in Spanish inside the lexentry
# ("spa/gato__sustantivo_masculino__1"); the popup with an English base shows
# kaikki's ("noun", "verb"…), so the ones that matter are translated.
_WIKDICT_POS = {
    "sustantivo_propio": "name", "sustantivo": "noun", "verbo": "verb",
    "adjetivo": "adj", "adverbio": "adv", "locución": "phrase",
    "pronombre": "pron", "preposición": "prep", "conjunción": "conj",
    "artículo": "article", "interjección": "intj", "sufijo": "suffix",
    "prefijo": "prefix", "refrán": "proverb",
    # WikDict's X-es sqlite files come from X's Wiktionary: in German
    # («deu/Hund__Substantiv__1»)
    "Substantiv": "noun", "Eigenname": "name", "Vorname": "name",
    "Nachname": "name", "Toponym": "name", "Verb": "verb", "Adjektiv": "adj",
    "Präposition": "prep", "Konjunktion": "conj", "Subjunktion": "conj",
    "Artikel": "article", "Interjektion": "intj", "Grußformel": "intj",
    "Numerale": "num", "Redewendung": "phrase", "Wortverbindung": "phrase",
    "Sprichwort": "proverb", "Abkürzung": "abbrev", "Suffix": "suffix",
    "Präfix": "prefix",
    # in French («fra/sournois__adjectif__1»); «nom_propre» before «nom»
    "nom_propre": "name", "prénom": "name", "nom_de_famille": "name",
    "nom": "noun", "verbe": "verb", "adjectif": "adj", "adverbe": "adv",
    "pronom": "pron", "préposition": "prep", "conjonction": "conj",
    "interjection": "intj", "article": "article", "locution": "phrase",
    "suffixe": "suffix", "préfixe": "prefix",
    # in English («eng/kind__Noun__1»), with the names kaikki uses
    "Proper_noun": "name", "Noun": "noun", "Adjective": "adj", "Prepositional_phrase": "prep_phrase",
    "Preposition": "prep", "Postposition": "postp", "Phrase": "phrase", "Interjection": "intj",
    "Pronoun": "pron", "Conjunction": "conj", "Determiner": "det", "Article": "article",
    "Numeral": "num", "Number": "num", "Particle": "particle", "Proverb": "proverb", "Prefix": "prefix",
}
# «Personalpronomen», «Lokaladverb», «Modalpartikel»…
_WIKDICT_POS_END = {"pronomen": "pron", "adverb": "adv", "partikel": "particle"}


def _wikdict_pos(lexentry: str | None) -> str:
    parts = (lexentry or "").split("__")
    if len(parts) < 3:
        return ""            # rows without lexentry: they come from translation tables
    raw = parts[1]
    for k, v in _WIKDICT_POS.items():
        if raw.startswith(k):
            return v
    for k, v in _WIKDICT_POS_END.items():
        if raw.lower().endswith(k):
            return v
    return raw.replace("_", " ")


def build_from_wikdict(src: Path, db_path: Path):
    """Converts a bilingual WikDict sqlite into the usual glosses index.

    One row per translation group ("cat | tomcat" → "cat, tomcat"), sorted by
    importance so that lookup()'s LIMIT keeps the main senses. WikDict sometimes
    repeats the same group in another order ("house | home" and "home | house"):
    the duplicate is discarded.
    """
    tmp = db_path.with_suffix(".part")
    if tmp.exists():
        tmp.unlink()
    out = sqlite3.connect(str(tmp))
    out.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    inp = sqlite3.connect(f"file:{src}?mode=ro", uri=True)

    def rows():
        seen = set()
        q = ("SELECT written_rep, lexentry, trans_list FROM translation_grouped "
             "ORDER BY lower(written_rep), lexentry IS NULL, importance DESC")
        for word, lex, trans in inp.execute(q):
            w = (word or "").strip().lower()
            items = [t.strip() for t in (trans or "").split("|") if t.strip()]
            if not w or not items:
                continue
            key = (w, frozenset(i.lower() for i in items))
            if key in seen:
                continue
            seen.add(key)
            yield w, _wikdict_pos(lex), ", ".join(items)
    try:
        out.executemany("INSERT INTO glosses VALUES (?,?,?)", rows())
        out.execute("CREATE INDEX ix_gw ON glosses(word)")
        out.commit()
    finally:
        out.close()
        inp.close()
    config.put_in_place(tmp, db_path)


# «問題 问题 [wen4 ti2] {man6 tai4} /question/problem/ # nota»: traditional,
# simplified, pinyin, the Cantonese pronunciation (CC-Canto only) and the glosses
_CEDICT = re.compile(r"(\S+) (\S+) \[([^\]]*)\](?: \{.*\})? /(.*)/")
_CEDICT_REF = re.compile("([⺀-\U0003ffff]+)\\|([⺀-\U0003ffff]+)")      # «個|个»
_CEDICT_SKIP = re.compile(r"CL:|(?:Taiwan|also) pr\. |Kangxi radical ")
_CEDICT_LAST = re.compile(r"surname |(?:\w+ )?variant of |see (?:also )?\W|used in ")
# Proper nouns have capitalised pinyin, but so do countries, languages, months
# and days: those are words to learn
_CEDICT_NAME = re.compile(r"surname |.*\(.*\d{3}|.*\b(?:city|province|county|prefecture|district|town|township|river|"
                          r"company|newspaper|dynasty|given name|name of)\b")


_PARTICLES = set("的地得了着著")


def build_from_cedict(text: str, db_path: Path, code: str):
    """Converts a CEDICT-format dictionary into the usual glosses index.

    Chinese is looked up in both kinds of characters. Cantonese only in the
    traditional ones, which are those of its subtitles; and what CC-Canto marks
    as specific to Cantonese goes first: «睇» is «mirar» before «despreciar».
    If a word has several readings, the one with most senses comes first («看»,
    to look; not to look after), except for particles."""
    entries: dict[str, dict[str, tuple]] = {}
    for line in text.splitlines():
        m = _CEDICT.match(line)
        if not m:
            continue                                   # the comments («# …»)
        trad, simp, pinyin, rest = m.groups()
        glosses = re.split(r"(?<! )/(?! )", rest)      # «he / she / it» is one
        proper = pinyin[:1].isupper()
        name = "name" if proper and any(map(_CEDICT_NAME.match, glosses)) else ""
        for word in dict.fromkeys([trad] if code == "yue" else [simp, trad]):
            have = entries.setdefault(word, {})
            particle = word in _PARTICLES and pinyin.endswith("5")
            for raw in glosses:
                g = _CEDICT_REF.sub(r"\1" if code == "yue" else r"\2", raw)
                g = " ".join(re.sub(r"\[[^\]]*\]|\(CL:[^)]*\)", "", g).split())
                if not g or _CEDICT_SKIP.match(raw) or re.fullmatch(r"(?:\w+ )?variant of " + re.escape(word), g):
                    continue
                order = (2 if _CEDICT_LAST.match(g) else 1 if proper else 0, "(Cantonese)" not in g,
                         "# adapted" not in line, not particle, -len(glosses))
                old = have.get(g.lower())
                if old is None or order < old[0]:
                    have.pop(g.lower(), None)          # so that it goes with those of its reading
                    have[g.lower()] = (order, name, g)
    tmp = db_path.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", (
        (word, pos, g) for word, have in entries.items()
        for _, pos, g in sorted(have.values(), key=lambda x: x[0])))
    con.execute("CREATE INDEX ix_gw ON glosses(word)")
    con.commit()
    con.close()
    config.put_in_place(tmp, db_path)


_WORDNET_POS = {"n": "noun", "v": "verb", "a": "adj", "s": "adj", "r": "adv"}


def build_from_wordnet(archive: zipfile.ZipFile, db_path: Path):
    """Converts Open English WordNet into the usual glosses index: what each word means, in
    English. Its files are the words (entries-a.json…), with the number of each of their
    senses, the usual one first; and the texts of those (verb.weather.json…). What is written
    with a capital («May», «Monday») goes as a name."""
    names = [n for n in archive.namelist() if n.endswith(".json")]
    words = [n for n in names if n.rsplit("/", 1)[-1].startswith("entries-")]
    texts: dict[str, str] = {}
    for name in names:
        if name not in words and not name.endswith("frames.json"):
            for key, synset in json.loads(archive.read(name)).items():
                if synset.get("definition"):
                    texts[key] = synset["definition"][0]

    def rows():
        for name in words:
            entries = json.loads(archive.read(name))
            for word in sorted(entries, key=lambda w: w != w.lower()):     # «march», then «March»
                same: dict[str, list] = {}       # n-1 and n-2: «lead» the metal and the one ahead
                for pos, entry in entries[word].items():
                    said = [texts[s["synset"]] for s in entry.get("sense") or [] if s["synset"] in texts]
                    same.setdefault(pos[0], []).append(said)
                for letter, each in same.items():
                    pos = "name" if letter == "n" and word != word.lower() else _WORDNET_POS.get(letter, "")
                    for turn in itertools.zip_longest(*each):      # one of each, by turns
                        yield from ((word.lower(), pos, text) for text in turn if text)
    tmp = db_path.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", rows())
    con.execute("CREATE INDEX ix_gw ON glosses(word)")
    con.commit()
    con.close()
    config.put_in_place(tmp, db_path)


def build(jsonl_text: str, db_path: Path):
    """Compat: the same construction from the full text."""
    build_from_lines(jsonl_text.splitlines(), db_path)


_DEFINITIONS = "definitions"      # in place of the base language: explained in its own


def _url_for(code: str, base: str) -> str | None:
    from . import languages
    p = languages.PROFILES.get(code) or {}
    if base == _DEFINITIONS:
        return p.get("definitions_url")
    return p.get("wikdict_url_en") if base == "en" else p.get("wikdict_url")


def _extra_url_for(code: str, base: str) -> str | None:
    """Second source (a WikDict sqlite) for a pair with little coverage."""
    from . import languages
    p = languages.PROFILES.get(code) or {}
    return (p.get("wikdict_extra") or {}).get(base)


def _open(url: str, dbp: Path, code: str = ""):
    """Index of a source, downloading and building it if missing."""
    if not dbp.exists():
        if url.endswith(".zip"):
            with requests.get(url, timeout=600) as r:
                r.raise_for_status()
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    if "wordnet" in url:
                        build_from_wordnet(z, dbp)
                    else:
                        build_from_cedict(z.read(z.namelist()[0]).decode("utf-8-sig"), dbp, code)
        elif url.endswith((".sqlite3", ".sqlite")):
            src = dbp.with_suffix(".src.part")
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                with open(src, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
            try:
                build_from_wikdict(src, dbp)
            finally:
                src.unlink(missing_ok=True)
        else:
            # It is indexed as it arrives, without saving the JSONL: the English
            # extracts weigh hundreds of MB and stayed on disk for ever. Also, a
            # JSONL cut off mid-download was taken as good on the next start.
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                # iter_lines reads 512 bytes at a time by default: with hundreds
                # of MB that is millions of reads.
                build_from_lines(r.iter_lines(chunk_size=1 << 16), dbp)
    return sqlshare.connect(dbp)


def _drop_stale_jsonl():
    """Earlier versions left the downloaded JSONL next to the index (up to ~1 GB
    per language). It is no longer used: delete it. And the Chinese and Cantonese
    indexes taken from Wiktionary, which are no longer read."""
    for p in (*config.MODELS_DIR.glob("wikdict-*.jsonl"),
              *(config.MODELS_DIR / f"wikdict-{c}-en.sqlite" for c in ("zh", "yue"))):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def _end(url: str, end: str = "") -> str:
    """How the index name ends: "-wd", WikDict's; "-cedict"."""
    return "-" + re.split(r"[_-]", url.rsplit("/", 1)[-1])[0] if url.endswith(".zip") else end


def _key() -> tuple[str, str]:
    from . import languages
    return languages.active_code(), languages.base_code()


def _cons(key: tuple[str, str] | None = None) -> list:
    """Connections to the gloss sources of the active pair, in order of preference:
    Wiktionary first (definitions), WikDict after.

    What is missing is downloaded in the background and added when it arrives. It
    used to be downloaded right here, and the words looked up in the meantime
    also went without the sources that were already on disk."""
    key = key or _key()
    th = None
    with _LOCK:
        first = key not in _CONS
        if first or failures.retry_due(_FAILED_AT, _THREADS, key):
            code, base = key
            suffix = f"{code}-{base}" if base != "es" else code   # compat: es has no suffix
            _drop_stale_jsonl()
            sources = [(u, config.MODELS_DIR / f"wikdict-{suffix}{_end(u, end)}.sqlite")
                       for u, end in ((_url_for(code, base), ""),
                                      (_extra_url_for(code, base), "-wd")) if u]
            found = _FOUND[key] = {} if first else _FOUND.get(key, {})
            wrong = None
            for url, dbp in sources:
                if dbp not in found and dbp.exists():
                    wrong = _add(key, found, url, dbp) or wrong
            if wrong:
                _say(key, sources, found, wrong)
            _publish(key, sources, found)
            missing = [s for s in sources if not s[1].exists()]
            if missing:
                th = _THREADS[key] = threading.Thread(
                    target=_fetch, args=(key, sources, missing, found),
                    daemon=True, name=f"wikdict-{suffix}")
                th.start()
    if th and first and not _CONS[key]:
        # with nothing on disk, a moment: the Spanish extracts are 1-8 MB and
        # usually arrive in time for this very word
        th.join(_FIRST_WAIT)
    v = _CONS[key]
    return v if isinstance(v, list) else ([v] if v is not None else [])


def _add(key: tuple, found: dict, url: str, dbp: Path, pauses=()) -> Exception | None:
    """pauses: how long to wait before each new try. Returns what went wrong."""
    for wait in (*pauses, None):
        try:
            found[dbp] = _open(url, dbp, key[0])
            return None
        except Exception as e:                         # noqa: BLE001
            if wait is None:
                return e
            time.sleep(wait)


def _say(key: tuple, sources: list, found: dict, wrong: Exception | None):
    """One notice for the language, whatever number of files are missing."""
    name = f"wikdict-{key}"
    failures.forget(name)
    if wrong is None:
        return
    if key[1] == _DEFINITIONS:
        failures.warn_once(name, f"El diccionario que explica las palabras en su idioma ({key[0]}) no se ha podido "
                           "descargar: mientras, las tarjetas llevan la traducción", wrong,
                           say=["deg.no_definitions", key[0]])
        return
    some = any(dbp in found for _, dbp in sources)
    failures.warn_once(
        name, f"El diccionario ({key[0]}) no se ha podido descargar{' entero' if some else ''}: "
        f"{'algunas' if some else 'las'} palabras salen sin definición", wrong,
        say=["deg.dict_some" if some else "deg.dict_none", key[0]])


def _publish(key: tuple, sources: list, found: dict):
    _CONS[key] = [found[dbp] for _, dbp in sources if dbp in found] or None
    for _, dbp in sources:
        if dbp in found and dbp.stem.endswith("-wd"):
            _WD[key] = found[dbp]


def _fetch(key: tuple, sources: list, missing: list, found: dict):
    wrong = None
    try:
        for url, dbp in missing:
            wrong = _add(key, found, url, dbp, failures.PAUSES) or wrong
            with _LOCK:
                _publish(key, sources, found)
            with _FOLDS_LOCK:
                _FOLDS.pop(key, None)      # the accent-free index was made without this source
        _say(key, sources, found, wrong)
    finally:
        if all(dbp in found for _, dbp in missing):
            _FAILED_AT.pop(key, None)
        else:
            _FAILED_AT[key] = time.time()
        _THREADS.pop(key, None)


def pending() -> bool:
    """Is any source of the active pair being downloaded?"""
    return _key() in _THREADS


def prepare():
    """Gets the sources ready, waiting for the download if need be."""
    if _key() in _FAILED_AT:
        _FAILED_AT[_key()] = 0.0            # whoever presses "Download" doesn't wait out the pause
    _cons()
    th = _THREADS.get(_key())
    if th:
        th.join()


def _apostrophes(term: str) -> tuple[str, str]:
    """WikDict writes «d’accord»; subtitles often «d'accord»."""
    t = term.strip().lower()
    return t.replace("’", "'"), t.replace("'", "’")


def _clean(gloss: str) -> str:
    """WikDict puts a zero-width space next to the slashes («esperar/aguardar»):
    you can't see it, but it ended up on the cards."""
    return gloss.replace("\u200b", "")


def lookup(term: str, limit: int = 6) -> list[tuple[str, str]]:
    """[(gloss, pos)] for the term, in the active base language."""
    from . import languages
    if not term:
        return []
    out: list[tuple[str, str]] = []
    for con in _cons():
        rs = con.execute(
            "SELECT gloss, pos FROM glosses WHERE word IN (?,?) LIMIT ?",
            (*_apostrophes(term), limit)).fetchall()
        have = {g.lower() for g, _ in out}             # CC-Canto copies some from CC-CEDICT
        out += [(_clean(g), p) for g, p in rs if _clean(g).lower() not in have][:limit - len(out)]
        if len(out) >= limit:
            break
    if not out and not term.endswith("다") and languages.active_code() == "ko":
        return lookup(term + "다", limit)    # the model gives the verb's stem: «모르», from «모르다»
    return out


def has_definitions() -> bool:
    """Is there a dictionary that explains the study language in the study language?"""
    return bool(_url_for(_key()[0], _DEFINITIONS))


def forget_definitions() -> None:
    """They aren't wanted any more: that they couldn't be downloaded doesn't matter."""
    for key in [k for k in _CONS if k[1] == _DEFINITIONS]:
        failures.forget(f"wikdict-{key}")


def definitions(term: str) -> list[tuple[str, str]]:
    """[(definition, pos)] of the term in that dictionary, the usual sense first."""
    if not term or not has_definitions():
        return []
    return [(g, p) for con in _cons((_key()[0], _DEFINITIONS)) for g, p in con.execute(
        "SELECT gloss, pos FROM glosses WHERE word IN (?,?) ORDER BY rowid", _apostrophes(term))]


def translations(term: str, pos: str = "") -> list[tuple[str, str]]:
    """[(translation, pos)] from WikDict for the term: one by one, no repeats.
    With pos, those of that part of speech come first: «kind» has «especie»
    before «amable».

    Wiktionary gives definitions («Sonrisa.»); WikDict, groups of translations
    per sense («astuto, marrullero, insidioso»). On their own they serve as
    senses when the bidix doesn't have the word: «sournois» isn't in it, and the
    translator, with the word alone, said «asquerosa»."""
    if not term or not term.strip():
        return []
    from . import languages
    _cons()                       # opens (or downloads) the sources of the active pair
    con = _WD.get((languages.active_code(), languages.base_code()))
    if con is None:
        return []
    rows = con.execute("SELECT gloss, pos FROM glosses WHERE word IN (?,?)",
                       _apostrophes(term)).fetchall()
    if pos:                       # before removing repeats: «atrás» also appears as a verb
        rows.sort(key=lambda r: 0 if r[1] == pos else 2 if r[1] else 1)
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for gloss, p in rows:
        for item in _clean(gloss).split(", "):
            item = item.strip()
            if item and item.lower() not in seen:
                seen.add(item.lower())
                out.append((item, p))
    return out


def all_translations() -> list[tuple[str, str]]:
    """Every translation of the active pair's WikDict, with its part of speech."""
    _cons()
    con = _WD.get(_key())
    rows = con.execute("SELECT gloss, pos FROM glosses") if con else []
    return [(es, pos) for gloss, pos in rows for es in gloss.split(", ")]


def categories(words) -> dict[str, set[str]]:
    """{word: its parts of speech} for those that are in some dictionary."""
    out: dict[str, set[str]] = {}
    words = list(words)
    for con in _cons():
        for i in range(0, len(words), 500):
            part = words[i:i + 500]
            for w, p in con.execute(f"SELECT DISTINCT word, pos FROM glosses WHERE word IN ({','.join('?' * len(part))})", part):
                out.setdefault(w, set()).add(p or "")
    return out


def headwords() -> set[str]:
    """All the words of the open dictionaries."""
    return {w for con in _cons() for w, in con.execute("SELECT DISTINCT word FROM glosses")}


def signature() -> list:
    """Which dictionaries are open: changes when one arrives."""
    out = []
    for con in _cons():
        file = Path(con.execute("PRAGMA database_list").fetchone()[2] or "")
        out.append([file.name, file.stat().st_size if file.is_file() else 0])
    return out


# Latin letters with diacritics (Latin-1, Extended-A/B and Extended Additional):
# only the entries that have one go into the accent-free index.
_ACCENTED = "*[À-ɏḀ-ỿ]*"


def _fold(text: str) -> str:
    """«Adéu» → «adeu»: in lower case and without accents, diaereses or cedillas.

    Only the marks of Latin letters are removed. The Japanese dakuten
    (が = か + ゛) and the breve of the Russian «й» are also combining marks, but
    without them it is a different word."""
    out: list[str] = []
    for ch in unicodedata.normalize("NFD", text.strip().lower()):
        if unicodedata.combining(ch) and out and "a" <= out[-1] <= "z":
            continue
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def _folds() -> dict:
    """{form without accents: [accented entries]} of the active pair.

    Made the first time it is needed, and only with the entries that have some
    accented letter: in Catalan there are about 800 (3 ms); in German with an
    English base, 72,000 out of 345,000 (0.3 s). Nothing is written to the
    downloaded index."""
    from . import languages
    key = (languages.active_code(), languages.base_code())
    with _FOLDS_LOCK:
        if key not in _FOLDS:
            index: dict[str, list[str]] = {}
            for con in _cons():
                rows = con.execute("SELECT DISTINCT word FROM glosses WHERE word GLOB ?",
                                   (_ACCENTED,)).fetchall()
                for (w,) in rows:
                    f = _fold(w)
                    if f != w and w not in index.setdefault(f, []):
                        index[f].append(w)
            _FOLDS[key] = index
        return _FOLDS[key]


def respellings(term: str) -> list[str]:
    """Entries that differ from `term` only in accents: «adeu» → ["adéu"].

    For a word with no entry as is: Netflix writes «Adeu» and the dictionary
    only knows «adéu»; a text from before the 2016 reform writes «sóc» and the
    dictionary has «soc». Returns all there are («italia»: «italià» and
    «itàlia»); the caller chooses."""
    f = _fold(term)
    if not f:
        return []
    out = list(_folds().get(f, ()))
    if lookup(f, limit=1):
        out.insert(0, f)
    return [w for w in out if w != term.strip().lower()]


def respellable(words) -> set[str]:
    """The words respellings() could give an entry to: there is no need to look up
    the others. For a whole line, the accent-free index is consulted only once
    (each dictionary lookup reads the settings from disk)."""
    index = _folds()
    return {w for w in words if (f := _fold(w)) in index or f != w.strip().lower()}


# «plural of Klemme», «Participio pasado de vergehen»: grammar, not meaning.
# «inflection of wellen:» also brings its cases in the following glosses.
_GRAM_EN = ("plural|singular|genitive|dative|accusative|nominative|gerund|participle|imperative|"
            "infinitive|subjunctive|preterite|comparative|superlative|feminine|masculine|neuter")
_FORM_OF = re.compile(
    rf"(?:inflection of .+|(?:[\w/-]+ ){{0,4}}(?:{_GRAM_EN})(?: [\w/]+){{0,3}} of [^,;]+"
    r"|(?:Forma del|Participio|Gerundio|Plural|Singular|Femenino|Masculino|Infinitivo|"
    r"(?:Primera|Segunda|Tercera)(?: y \w+)? persona)\b.* de(?:l verbo)? \S+)", re.I)
_FORM_CASE = re.compile(rf"(?:(?:first|second|third|strong|weak|mixed|past|present)[/ -].*)?\b(?:{_GRAM_EN})\b", re.I)


_VERB_OF = re.compile(r"(?:persona|Participio|Gerundio|Infinitivo)\b.* de(?:l verbo)? ([^\W\d_]+)", re.I)


def verbs_of(form: str) -> list[str]:
    """The verbs it is a form of, if the dictionary says so: «ailles» is «Segunda
    persona del singular (tu) del presente de subjuntivo de aller.»."""
    return [m[1].lower() for gloss, pos in lookup(form, limit=20)
            if pos == "verb" and _FORM_OF.match(gloss) and (m := _VERB_OF.search(gloss))]


def meanings(glosses: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The glosses that say what it means, without those that only say which form it is."""
    out, listing = [], None                 # listing: part of speech of «inflection of X:»
    for g, p in glosses:
        if _FORM_OF.fullmatch(g):
            listing = p if g.endswith(":") else None
        elif listing != p or not _FORM_CASE.match(g):
            listing = None
            out.append((g, p))
    return out

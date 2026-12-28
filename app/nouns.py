"""Nouns: gender and dictionary form (for now, German).

For someone learning German the article is half the word, and spaCy isn't
enough: de_core_news_sm gets the gender right for ~85-90 % of nouns and leaves
many plurals unlemmatized («Handschuhe» stays «Handschuhe», and neuter).
Teaching «das Handschuhe» is worse than teaching nothing.

The table comes from the German Wiktionary via gambolputty/german-nouns
(CC BY-SA 4.0): ~100,000 nouns with their gender and all their declined forms.
Downloaded once (~20 MB) and offline afterwards. Without it, lookup() returns
None and the popup stays as before.
"""
import csv
import sqlite3
from pathlib import Path

import requests

from . import config, failures, sqlshare

_CONS: dict = {}       # language code -> sqlite connection (or None if it failed)

# Rows that are also proper nouns («Hund» is a surname): they go after
_NAMES = ("Toponym", "Vorname", "Nachname", "Eigenname")


def build_from_lines(lines, db_path: Path):
    """Dumps the CSV (iterable of lines) into an index form -> (lemma, gender)."""
    tmp = db_path.with_suffix(".part")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE forms (form TEXT, lemma TEXT, genus TEXT, prio INTEGER, "
                "plural TEXT)")
    reader = csv.reader(lines)
    head = next(reader)
    gi = [i for i, h in enumerate(head) if h.startswith("genus")]
    fi = [i for i, h in enumerate(head) if "singular" in h or "plural" in h]
    # the plural shown: the first of the nominative plural columns
    pi = [i for i, h in enumerate(head) if h.startswith("nominativ plural")]

    def rows():
        for x in reader:
            if len(x) < len(head) or not x[0] or "Substantiv" not in x[1]:
                continue
            # «m/n» for those with two genders (der/das Joghurt); empty if the source
            # doesn't know it, and then no article is made up
            genus = "/".join(dict.fromkeys(x[i] for i in gi if x[i] in ("m", "f", "n")))
            prio = 1 if any(n in x[1] for n in _NAMES) else 0
            plural = next((x[i] for i in pi if x[i]), "")
            for form in dict.fromkeys([x[0]] + [x[i] for i in fi if x[i]]):
                yield form.lower(), x[0], genus, prio, plural
    con.executemany("INSERT INTO forms VALUES (?,?,?,?,?)", rows())
    con.execute("CREATE INDEX ix_form ON forms(form)")
    con.commit()
    con.close()
    config.put_in_place(tmp, db_path)          # atomic: a cut doesn't leave a half-built index


def _con():
    from . import languages
    code = languages.active_code()
    if code in _CONS:
        return _CONS[code]
    _CONS[code] = None
    url = languages.PROFILES.get(code, {}).get("noun_lexicon")
    if not url:
        return None
    try:
        # v2: with the plural. The previous index lacks it: it is rebuilt.
        (config.MODELS_DIR / f"nouns-{code}.sqlite").unlink(missing_ok=True)
        dbp = config.MODELS_DIR / f"nouns-{code}-v2.sqlite"
        if not dbp.exists():
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                r.encoding = "utf-8"
                build_from_lines(r.iter_lines(chunk_size=1 << 16, decode_unicode=True), dbp)
        _CONS[code] = sqlshare.connect(dbp)
    except Exception as e:
        failures.warn_once(f"nouns-{code}", "sin tabla de sustantivos: el popup no "
                           "mostrará el artículo ni el singular", e)
    return _CONS[code]


def forget_failure() -> None:
    """If it couldn't be loaded, the next word tries again."""
    for code in [c for c, con in _CONS.items() if con is None]:
        _CONS.pop(code, None)


def lookup(form: str) -> tuple[str, str, str] | None:
    """(lemma, gender, plural) of a form:
    «Handschuhe» -> ("Handschuh", "m", "Handschuhe")."""
    con = _con()
    f = (form or "").strip().lower()
    if con is None or not f:
        return None
    r = con.execute("SELECT lemma, genus, plural FROM forms WHERE form=? "
                    "ORDER BY prio, lower(lemma)=? DESC LIMIT 1", (f, f)).fetchone()
    return (r[0], r[1], r[2] or "") if r else None


def headword(*forms: str) -> tuple[str, str, str] | None:
    """(dictionary form, lemma, gender):
    («der Handschuh (pl. Handschuhe)», «Handschuh», «m»).

    Whoever learns German memorises article and plural together. Without a
    plural (Milch) only the article goes; if the word only exists in plural
    (Leute), «die Leute (pl.)». Tries the forms in order (the selected one and
    then spaCy's lemma)."""
    from . import languages
    arts = languages.profile().get("noun_articles") or {}
    for form in forms:
        hit = lookup(form)
        if not hit:
            continue
        lemma, genus, plural = hit
        art = "/".join(dict.fromkeys(arts[g] for g in genus.split("/") if g in arts))
        if not art and plural.lower() == lemma.lower():
            return f"{arts.get('pl', 'die')} {lemma} (pl.)", lemma, genus
        hw = f"{art} {lemma}" if art else lemma
        if plural and art:             # also if it doesn't change: das Mädchen (pl. Mädchen)
            hw += f" (pl. {plural})"
        return hw, lemma, genus
    return None

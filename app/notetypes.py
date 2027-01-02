"""The cards in a note type of the person's: which of its fields each thing goes to.

LinguaMiner has two note types of its own (anki.py) and, in Settings, any other one of
that Anki can be chosen. The app only adds notes to it: its design and its fields are the
person's, and nothing here changes them.
"""
import html
import re
import unicodedata

# What a card has, in the order it goes in when several things share a field, and the
# field of our note types where it is
OURS = {"word": "Paraula", "word_reading": "Lectura", "sentence": "Frase", "sentence_reading": "FraseLectura",
        "picture": "Imatge", "audio": "Audio", "word_tr": "ParaulaES", "sentence_tr": "FraseES", "definition": "Definicio",
        "examples": "Exemples", "notes": "Notes", "source": "Font", "freq": "Freq"}
CONTENT = tuple(OURS)
QUESTION = ("word", "sentence", "picture", "audio")
READINGS = ("word_reading", "sentence_reading")          # only Japanese has them

# What people call those fields: the best name first. Without accents, spaces or capitals.
_NAMES = {
    "word": "expression targetword word vocab vocabulary vocabword palabra paraula term termino terme lemma mot wort parola",
    "sentence": "sentence targetsentence frase oracion context contexto phrase satz text examplesentence",
    "word_reading": "expressionfurigana wordfurigana vocabfurigana targetwordfurigana furigana expressionreading "
                    "wordreading vocabreading targetwordreading reading lectura",
    "sentence_reading": "sentencefurigana expressionsentencefurigana contextfurigana sentencereading fraselectura",
    "picture": "picture screenshot image snapshot photo imagen imatge images img foto captura",
    "audio": "sentenceaudio audiosentence audio sound sonido so",
    "word_tr": "wordtranslation wordmeaning targetwordtranslation meaning significado significat english",
    "sentence_tr": "sentencetranslation sentencemeaning sentenceenglish translatedsentence "
                   "frasetraducida traduccionfrase translation traduccion traduccio",
    "definition": "maindefinition primarydefinition definition definitions worddefinition targetworddefinition "
                  "definicion definicio glossary",
    "examples": "examplesentences examples ejemplos exemples",
    "notes": "notes note additionalnotes notas comment comments extra",
    "source": "source miscinfo fuente font origin document",
    "freq": "frequency freq frecuencia frequencia",
}
_CLOZE = re.compile(r"\{\{(?:[^{}:]+:)*cloze:")


def _plain(name: str) -> str:
    bare = unicodedata.normalize("NFD", name.lower())
    return "".join(c for c in bare if c.isalnum())


def guess(fields: list[str], kind: str = "word") -> dict[str, str]:
    """{content: field} for a note type with these fields; "" for what has no place.
    `kind`: what its cards ask, the word or the sentence."""
    known = {}
    for f in fields:
        known.setdefault(_plain(f), f)
    out = {what: next((known[n] for n in names.split() if n in known), "")
           for what, names in _NAMES.items()}
    if not out["word"] and not out["sentence"]:
        # «Front» and «Back», or names that say nothing: the question and the answer
        front, back = fields[0], fields[min(1, len(fields) - 1)]
        asked = set(QUESTION) - ({"word"} if kind == "sentence" else set())
        return {what: "" if what in READINGS else front if what in asked else back for what in CONTENT}
    if kind == "sentence" and not out["sentence"]:      # «Expression», with no field for a sentence
        out["sentence"], out["word"] = out["word"], ""
    # what the word means is what the card is for: it shares a field before being left out
    out["word_tr"] = out["word_tr"] or out["definition"] or out["sentence_tr"]
    out["definition"] = out["definition"] or out["word_tr"]
    if kind == "sentence":
        out["sentence_tr"] = out["sentence_tr"] or out["word_tr"]
    return out


def is_cloze(templates: dict) -> bool:
    """Is it a note type of gaps? Anki refuses its notes if there is none in them."""
    return any(_CLOZE.search(side or "") for card in templates.values() for side in card.values())


def fill(ours: dict[str, str], places: dict[str, str], fields: list[str], kind: str = "word") -> dict[str, str]:
    """The fields of a note of theirs, from the ones it would have in our note type."""
    out: dict[str, str] = {}
    for what in CONTENT:
        field, value = places.get(what), ours.get(OURS[what])
        if value and field in fields:
            out[field] = f"{out[field]}<br>{value}" if field in out else value
    # Anki refuses a note with nothing in the first one
    first = fields[0]
    if not out.get(first):
        by = ("sentence", "word") if kind == "sentence" else ("word", "sentence")
        out[first] = next((ours[OURS[w]] for w in by if ours.get(OURS[w])), "")
    return out


def add(ours: dict[str, str], places: dict[str, str], now: dict[str, str],
        instead: dict[str, str] | None = None) -> dict[str, str]:
    """The fields that change on putting something else into a note that is already there.
    What they have stays: it may be shared with another thing, or edited in Anki. Only what
    is in `instead` ({field of ours: what it had}) makes way for the new."""
    out: dict[str, str] = {}
    for what in CONTENT:
        field, value = places.get(what), ours.get(OURS[what])
        if not value or field not in now:
            continue
        have = out.get(field, now[field])
        old = (instead or {}).get(OURS[what])
        if value in have:
            continue
        if old and old in have:
            out[field] = have.replace(old, value)
        else:
            out[field] = f"{have}<br>{value}" if have.strip() else value
    return out


def where(sentence: str, word: str) -> tuple[int, int] | None:
    """From where to where the word is, to point it out. If it is the whole sentence there
    is nothing to point out."""
    word = word.strip()
    # «faire semblant», in «il fait semblant»: the longest of its words that is there,
    # with another ending too («freaked out», of «freak out»)
    parts = sorted(word.split(), key=len, reverse=True) if " " in word else []
    m = _find(sentence, word) or next(filter(None, (_find(sentence, w, 3) for w in parts)), None)
    return m.span() if m and re.search(r"\w", sentence[:m.start()] + sentence[m.end():]) else None


def mark(sentence: str, word: str) -> str:
    """The sentence, as HTML, with the word in bold."""
    found = where(sentence, word)
    if not found:
        return html.escape(sentence, quote=False)
    a, b, c = (html.escape(x, quote=False) for x in (sentence[:found[0]], sentence[slice(*found)], sentence[found[1]:]))
    return f"{a}<b>{b}</b>{c}"


def readings_for(fields: dict[str, str], places: dict[str, str], templates: dict) -> dict[str, str]:
    """The readings as their design expects them. The usual is «行[い]く», for Anki to put it over
    the kanji; in a field that is shown as it is, only how it is read: «いく»."""
    out, sides = dict(fields), "".join(side or "" for card in templates.values() for side in card.values())
    for what in READINGS:
        field, value = places.get(what), fields.get(OURS[what])
        if field and value and "furigana" not in _plain(field) and not re.search(
                r"\{\{[^{}]*\b(?:furigana|kana|kanji):[^{}]*" + re.escape(field) + r"\}\}", sides):
            out[OURS[what]] = re.sub(r" ?[^ >]+?\[(.+?)\]", r"\1", value)
    return out


def _find(sentence: str, word: str, ending: int = 0) -> re.Match | None:
    if not word:
        return None
    # not inside another word («art» in «start»); Chinese and Japanese have no spaces
    before = r"(?<!\w)" if word[0].isdecimal() or _latin(word[0]) else ""
    after = r"(?!\w)" if word[-1].isdecimal() or _latin(word[-1]) else ""
    more = rf"\w{{0,{ending}}}" if ending and len(word) > 3 and after else ""
    return re.search(before + re.escape(word) + more + after, sentence, re.I)


def _latin(ch: str) -> bool:
    """A letter of an alphabet that separates its words."""
    return ch.isalpha() and unicodedata.name(ch, "").split()[0] in ("LATIN", "CYRILLIC", "GREEK")

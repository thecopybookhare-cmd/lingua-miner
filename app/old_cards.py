"""Cards that are already in Anki, looked up again with today's code.

Earlier versions gave some words a false meaning («vas», of «te'n vas», was «vaso»). Here
is told which cards say something else today, and the change is put into Anki and taken
back. What a card would say today is looked up by main (_card_now), as for a new one.

Only the meaning is touched, and only if it is still what the app wrote: what a person has
edited is theirs. And what was there is kept before writing over it (db.card_changes).
"""
import html
import re
import unicodedata

from wordfreq import zipf_frequency

from . import anki, db, notetypes, spanish

# ---------- is it another meaning? ----------

_WORDS = re.compile(r"[^\W\d_]+")
_SMALL = set("a al de del el la los las lo un una unos unas me te se le les nos os que mi tu su él".split())
# They say nothing alone: «dar» is not «dar cuenta»
_EMPTY = ("dar", "echar", "hacer", "poner", "tener", "venir", "volver", "quedar", "llevar", "tomar", "ir", "ser",
          "estar", "haber")
# The same, said another way
_ALIKE = {"cada cual": "cada uno", "aún": "todavía", "comenzar": "empezar"}
_SHORTENED = {"buen": "bueno", "gran": "grande", "algún": "alguno", "ningún": "ninguno", "primer": "primero",
              "tercer": "tercero", "cualquier": "cualquiera", "quizás": "quizá",
              **{w: "mío" for w in "mi mis mía míos mías".split()},
              **{w: "tuyo" for w in "tu tus tuya tuyos tuyas".split()},
              **{w: "suyo" for w in "su sus suya suyos suyas".split()}}
# Forms that spanish.py doesn't have: there it is enough with the usual ones of a line
_RARER = {verb: set(forms.split()) for verb, forms in {
    "estar": "estemos estéis estad estuviste estuvisteis estuvieras estuviéramos estuvieran estabais estaréis estarías "
             "estaríamos estarían",
    "haber": "hayamos hayáis habré habrás habremos habréis habrías habríamos habrían hube hubieron hubieras hubiéramos "
             "hubieran habíamos habíais",
    "ser": "seáis fuisteis erais seréis serías seríamos fueras fuéramos",
    "ir": "vayáis fuisteis ibais iréis irías iríamos fueras fuéramos",
    "dar": "demos deis disteis daré darás daremos daréis darías daríamos darían dabas dábamos diera dieras dieran",
}.items()}
# «convenga» → convenir: there, only the simple ones
_COMPOUND = ("tener", "venir", "poner", "hacer", "decir", "traer", "salir", "volver", "escribir", "cubrir", "ver")
_NOUN, _VERB = 1, 4                  # as in counterpart._vocabulary


def meaning(text: str) -> str:
    """Without the dictionary form that goes in front («der Handschuh — el guante»)."""
    return (text or "").rsplit(" — ", 1)[-1].strip()


def _synonyms(text: str) -> list[list[str]]:
    """«el vaso, la copa (de vino)» → [[vaso], [copa]]."""
    out = []
    for part in re.split(r"[,;/]", re.sub(r"\([^)]*\)", " ", meaning(text).lower())):
        words = _WORDS.findall(_ALIKE.get(part.strip(), part))
        words = [w for w in words if w not in _SMALL] or words
        if words:
            out.append([_SHORTENED.get(w, w) for w in words])
    return out


def _conjugated(verb: str, form: str) -> bool:
    if not spanish.is_infinitive(verb):
        return False
    verb = verb.removesuffix("se")
    if spanish.says(verb, {form}) or form in _RARER.get(verb, ()):
        return True
    return any(verb.endswith(v) and len(verb) > len(v) + 1 and form.startswith(head := verb[:-len(v)])
               and spanish.says(v, {form[len(head):]}) for v in _COMPOUND)


def _noun(word: str, known: dict[str, int]) -> bool:
    return any(known.get(w, 0) & _NOUN for w in spanish.singular(word))


def _same_word(a: str, b: str, known: dict[str, int]) -> bool:
    x, y = spanish.fold(a), spanish.fold(b)
    if set(spanish.singular(x)) & set(spanish.singular(y)):
        return True
    (x1, x2), (y1, y2) = ((w[:-1], w[-1:]) for w in (x.removesuffix("s"), y.removesuffix("s")))
    if x1 == y1 and len(x1) > 2 and {x2, y2} == {"o", "a"}:
        # «gemelas» and «gemelo»; but «puerta» isn't «puerto»
        return not (_noun(a, known) and _noun(b, known))
    for one, other in ((x, y), (y, x)):
        if other in (one + "mente", one[:-1] + "amente"):
            return True
    return _conjugated(a, b) or _conjugated(b, a)


def same(a: str, b: str, known: dict[str, int]) -> bool:
    """Do they say the same, in another form or with one more synonym? `known`: the Spanish
    words of the dictionaries, with what each can be (counterpart._vocabulary)."""
    def within(short: list[str], long: list[str]) -> bool:
        if not all(any(_same_word(x, y, known) for y in long) for x in short):
            return False
        return len(short) == len(long) or any(
            x not in _SMALL and not any(_conjugated(v, x) for v in _EMPTY) for x in short)
    return any(within(p, q) or within(q, p) for p in _synonyms(a) for q in _synonyms(b))


def _spanish(words: list[str], itself: set[str], known: dict[str, int]) -> bool:
    """Are they words of Spanish? What came back untranslated («xafar») isn't, even if it
    is the name of something there. In doubt, they are: then it isn't ticked."""
    def real(word: str) -> bool:
        there = [*spanish.singular(word), *spanish.infinitives(word)]
        return any(w in known or w + "se" in known for w in there) or (
            spanish.fold(word) not in itself and any(zipf_frequency(w, "es") > 0 for w in there))
    return all(map(real, words))


def _said(text: str, line: str) -> bool:
    """Does the translated sentence say it, all of it?"""
    words = set(_WORDS.findall(line.lower()))
    return any(all(spanish.inflected(w, words) for w in p) for p in _synonyms(text))


def compare(card: dict, today: dict, known: dict[str, int]) -> dict | None:
    """What changes in this card, or None if it says the same as today.

    today: {says: what the card would say, word: what the word alone means, expression: is
    `says` of an expression it is part of?, senses: all the ones the dictionaries have for
    it, line: its sentence, translated}.

    sure: it comes ticked. Only if the word can't mean what the card says and something else
    backs today's: that the translated sentence says it, or that the old one isn't Spanish."""
    old, new, line = card["paraula_es"] or "", today["says"], today["line"]
    itself = {spanish.fold(x) for x in (card["paraula"], card["lema"]) if x}
    if not meaning(old) or not meaning(new) or spanish.fold(meaning(new)) in itself or same(old, new, known):
        return None
    words = [w for p in _synonyms(old) for w in p]
    real = _spanish(words, itself, known)
    right = same(old, today["word"], known)
    if right and today["expression"]:
        # «tenga», of «tener claro»: it is in there as it is
        if all(any(_same_word(w, x, known) for p in _synonyms(new) for x in p) for w in words):
            return None
    elif real and _said(old, line):
        return None
    sure = not right and not any(same(old, s, known) for s in today["senses"]) and (not real or _said(new, line))
    return {"what": "paraula_es", "old": old, "new": new, "sure": sure}


def in_spanish(card: dict) -> bool:
    """Was it made translating into Spanish? Nothing keeps it: its words tell it."""
    words = _WORDS.findall(f"{card['frase_es'] or ''} {meaning(card['paraula_es'])}".lower())
    return sum(zipf_frequency(w, "es") - zipf_frequency(w, "en") for w in words) >= 0


# ---------- with a definition instead of translations ----------

def _lines(text: str) -> list[str]:
    return [x for x in (html.unescape(re.sub(r"<[^>]*>", "", p)).strip() for p in _BR.split(text or "")) if x]


def is_definition(card: dict) -> bool:
    """A card without translations: what would be one is, at most, the dictionary form."""
    said = spanish.fold(card["paraula_es"] or "")
    return bool(card["definicio"] and not card["frase_es"] and (not said or spanish.fold(card["lema"]) in said))


def compare_definition(card: dict, today: dict) -> dict | None:
    """As compare(), for these. today: {definition, and the word (key) and pos it is of}.

    Dictionaries are written again now and then: it is only another meaning if the word is
    taken for another one. No translated sentence backs it, so it never comes ticked."""
    was, now = _lines(card["definicio"]), today["definition"].splitlines()
    if not now or set(was) & {x.strip() for x in now} or (
            today["key"].lower() == (card["lema"] or "").lower() and today["pos"] == card["pos"]):
        return None
    return {"what": "definicio", "old": card["definicio"], "was": "\n".join(was), "new": "\n".join(now), "sure": False}


# ---------- in Anki ----------

_BR = re.compile(r"(<br\s*/?>)")
_PLACE = {"paraula_es": "word_tr", "definicio": "definition"}
# what the card has of each thing that can share a field with the meaning
_OTHERS = {"word": "paraula", "sentence": "frase", "word_tr": "paraula_es", "sentence_tr": "frase_es",
           "definition": "definicio", "examples": "exemples", "notes": "notes", "source": "font", "freq": "freq_rank"}


def _plain(value: str) -> str:
    """To compare: Anki's editor writes «'» where the app wrote «&#x27;»."""
    return unicodedata.normalize("NFC", html.unescape(value)).strip()


def put(value: str, old: str, new: str, what: str, others: list[str]) -> str | None:
    """The field with the new meaning where the old one is, or None if it isn't there as the
    app wrote it. others: what else the card has in that field, if it is a shared one; then
    it has to be a whole line of it, and only one."""
    if what == "paraula_es":                            # the definition is already HTML
        old, new = html.escape(old, quote=False), html.escape(new, quote=False)
    if _plain(value) == _plain(old):
        return new
    if not others:
        return None
    parts, lines = _BR.split(value), [_plain(x) for x in _BR.split(old)[::2]]
    have = [_plain(x) for x in parts[::2]]
    found = [n for n in range(len(have) - len(lines) + 1) if have[n:n + len(lines)] == lines]
    if len(found) != 1 or any(_plain(x) in lines for other in others for x in _BR.split(other)[::2]):
        return None
    at = found[0] * 2
    return "".join([*parts[:at], new, *parts[at + len(lines) * 2 - 1:]])


def _where(card: dict, what: str, model: str, now: dict, theirs: dict | None) -> tuple[str, list[str]]:
    """(the field of its note with the meaning, what else of the card is in it). "" if it has
    no place there, or if nobody knows which one."""
    kinds = [card["kind"], *(k for k in anki.CARD_KINDS if k != card["kind"])]
    places = next((p for k in kinds if (p := anki.places_of(model, theirs, k)) is not None), None)
    if places is None:
        field = notetypes.OURS[_PLACE[what]]
        return (field if field in now else ""), []
    field = places.get(_PLACE[what]) or ""
    shared = [x for x, f in places.items() if f == field and x != _PLACE[what]]
    return (field if field in now else ""), [str(card.get(_OTHERS.get(x, "")) or "") for x in shared]


def change(con, card_id: str, what: str, old: str, new: str, batch: str, theirs: dict | None = None) -> str:
    """Puts the meaning in the card's note, in Anki, and then in the database. "changed", or
    why not: "gone" (the note), "edited" (it says something else), "shared" (its field has
    other things and it can't be told apart, or there is no field for it), "failed".

    If Anki stops answering, its OSError goes on to whoever calls."""
    card = db.get_card(con, card_id)
    model, now = anki.note_now(card["anki_note_id"]) if card and card["anki_note_id"] else ("", {})
    if not model:
        return "gone"
    if (card[what] or "") != old:
        return "edited"
    field, others = _where(card, what, model, now, theirs)
    if not field:
        return "shared"
    after = put(now[field], old, new, what, others)
    if after is None:
        if put(now[field], new, old, what, others) is None:
            return "shared" if others and _plain(old) in _plain(now[field]) else "edited"
        # it was cut short between Anki and here
        db.set_card_meaning(con, card_id, what, new, old)
        return "changed"
    # first of all, what it said
    made = db.add_card_change(con, batch=batch, language=card["language"], card_id=card_id, note_id=card["anki_note_id"],
                              what=what, field=field, old=old, new=new, before=now[field], after=after)
    if not _write(card["anki_note_id"], field, after):
        db.set_card_change(con, made, "failed")
        return "failed"
    db.set_card_meaning(con, card_id, what, new, old)
    return "changed"


def _write(note_id: int, field: str, value: str) -> bool:
    """Only that field: the reviews, the deck, the tags and the rest aren't touched."""
    try:
        anki.invoke("updateNoteFields", note={"id": note_id, "fields": {field: value}})
    except anki.AnkiError:
        return False
    return _plain(anki.note_now(note_id)[1].get(field, "")) == _plain(value)


def undo(con, made: dict, theirs: dict | None = None) -> str:
    """Puts back what a card said before, if it still says what the app put there. Says the
    same as change()."""
    model, now = anki.note_now(made["note_id"])
    what, have = made["what"], now.get(made["field"])
    card = db.get_card(con, made["card_id"])
    if have is None:
        db.set_card_change(con, made["id"], "left")
        return "gone"
    if _plain(have) == _plain(made["after"]):
        back = made["before"]
    else:
        others = _where(card, what, model, now, theirs)[1] if card else []
        back = put(have, made["new"], made["old"], what, others)
    if back is None and _plain(have) != _plain(made["before"]):
        db.set_card_change(con, made["id"], "left")
        return "edited"
    if back is not None and not _write(made["note_id"], made["field"], back):
        return "failed"
    db.set_card_meaning(con, made["card_id"], what, made["old"], made["new"])
    db.set_card_change(con, made["id"], "undone")
    return "changed"

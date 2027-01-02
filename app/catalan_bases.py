"""The base of a Catalan word.

The dictionary of forms gives several for many («cas» is a case, and the plural of a dog;
«voleu» is voler and volar), and the analyser, trained with the news, seldom knows a
«tu»: «penses» is an adjective for it. Which one it is, here."""
import re

from . import catalan_tu, forms

# After these, a noun. After «el» or «la», only if the verb would be a participle: «la
# pintada» is a noun, and «la mates» is «the one you kill»
_ARTICLES = {"el", "la", "els", "les"}
_PARTICIPLE = re.compile(r"(?:da|des)$")
_BEFORE_A_NOUN = set("un una uns unes aquest aquesta aquests aquestes aquell aquella aquells aquelles quin quina "
                     "quins quines molts moltes tants tantes quants quantes cap cada".split())
# What is left of a verb before «'m», «'l»: «digue'm», «coneixe'l»
_CUT = {"digue": "dir", "coneixe": "conèixer", "pareixe": "parèixer", "mereixe": "merèixer", "apareixe": "aparèixer",
        "creixe": "créixer", "se": "ser", "cre": "creure"}
_OPEN = {"NOUN", "ADJ", "ADV", "VERB", "AUX"}
_MUCH_RARER = 1.5          # in the zipf scale: 30 times less


def plain(lemma: str) -> str:
    """«nit1» → «nit»: the dictionary numbers the homographs."""
    return re.sub(r"(?<=\D)\d+$", "", lemma.lower())


def _common(lemma: str, pos: str) -> float:
    from . import nlp
    word = plain(lemma)
    # «pot» (jar) is as common as it is because it is also «he can». Not «mentida» (lie)
    also_a_verb = pos != "VERB" and not _PARTICIPLE.search(word) and any(p == "VERB" for _, p in forms.lookup(word))
    return nlp.zipf(word) - (0.5 if also_a_verb else 0)


def _not_feminine(lemma: str, form: str) -> str:
    """«bandera», which the dictionary has under «bander», a word nobody says."""
    from . import nlp
    word = plain(lemma)
    if form in (word + "a", word + "es") and nlp.zipf(word + "a") >= nlp.zipf(word) + _MUCH_RARER:
        return word + "a"
    return lemma


def correct(form: str, lemma: str, pos: str, before: str = "", after: str = "") -> tuple[str, str]:
    """(base, category) of a form, from what the analyser says of it. before and after: the
    words around it."""
    if said := catalan_tu.verb(form, pos, before, after, _common):
        return said
    said = _correct(form, lemma, pos, before)
    a_name = pos == "PROPN" and form[0].isupper() and not form.isupper() and re.search(r"\w", before)
    return (lemma, pos) if a_name and said[1] == "VERB" else said           # «el senyor Voleu»


def _correct(form: str, lemma: str, pos: str, before: str) -> tuple[str, str]:
    if form.lower() == "boja":                       # not the plant
        return "boig", "ADJ"
    found = [(base.lower(), kind) for base, kind in forms.lookup(form)]
    if not found:
        return _unknown(form, lemma, pos)
    wanted = "VERB" if pos == "AUX" else pos
    same = [x for x in found if x[1] == wanted]
    base = next((b for b, _ in same if plain(b) == lemma), None)
    kinds = {kind for b, kind in found if b == lemma}
    if kinds and not same:
        if pos == "PROPN" and form.islower():        # not a name: something it had never seen
            pos = "VERB" if (lemma, "VERB") in found else "NOUN"
        return _itself(form, lemma, pos, kinds, found)
    if kinds and not base and lemma != form.lower():
        return lemma, pos                            # it knows the base, if not the category
    if same:
        base = base or max(same, key=lambda x: _common(*x))[0]
        return (_not_feminine(base, form.lower()) if pos == "NOUN" else base), pos
    a_noun = before in _BEFORE_A_NOUN or before in _ARTICLES and _PARTICIPLE.search(form.lower())
    nouns = [x for x in found if x[1] == "NOUN"] if a_noun else []
    base, kind = max(nouns or found, key=lambda x: _common(*x))
    return base, kind or pos


def _itself(form: str, lemma: str, pos: str, kinds: set, found: list) -> tuple[str, str]:
    """The analyser gives a base of the dictionary with another category. If it is the form
    itself it may be that it had no idea: «estic» is not an adjective, but estar."""
    if pos not in _OPEN:
        return lemma, pos
    if lemma != form.lower():
        return lemma, next(iter(kinds)) if len(kinds) == 1 else pos
    if pos == "NOUN" and "ADJ" in kinds:
        return lemma, "ADJ"                          # «és un pesat»
    verb = max((x for x in found if x[1] == "VERB"), key=lambda x: _common(*x), default=None)
    if verb and _common(*verb) >= max(_common(lemma, kind) for kind in kinds) + _MUCH_RARER / 2:
        return verb
    if len(kinds) > 1 or verb and pos == "ADJ":      # «vestit», dressed: an adjective is fine
        return lemma, pos
    return lemma, next(iter(kinds))                  # «merda» can only be a noun


def _unknown(form: str, lemma: str, pos: str) -> tuple[str, str]:
    """A word the dictionary doesn't have: the analyser makes its base up by rule
    («raro» → «rarar»). Unless it is a word, the one in the line is better."""
    from . import nlp
    word = form.lower()
    if (cut := word.rstrip("'’")) != word:
        if cut in _CUT:
            return _CUT[cut], "VERB"
        if forms.lookup(cut):
            return correct(cut, lemma.rstrip("'’"), pos)
    if pos == "PROPN" or lemma in (word, word.removesuffix("s")) or forms.lookup(lemma) or nlp.zipf(lemma) >= 2:
        return lemma, pos
    if pos in ("NOUN", "ADJ") and word.endswith("s") and nlp.zipf(word[:-1]) > 0:
        return word[:-1], pos
    return word, pos

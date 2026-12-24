"""Conjugation table of a verb, derived from the Softcatalà/LanguageTool form
dictionary (offline, no dependencies). Reads the Catalan morphological tag
VM<mode><tense><person><number>…

Tag positions (e.g. VMIP3S00):
  [2] mood:    I indicatiu · S subjuntiu · M imperatiu · N infinitiu ·
               G gerundi · P participi
  [3] tense:   P present · I imperfet · F futur · S passat simple · C condicional
  [4] person:  1 · 2 · 3
  [5] number:  S singular · P plural
  [-1] dialect variant: 0 common to all · C central (standard) ·
       V Valencian · B Balearic · digit = alternative form
"""
from . import forms

_MOOD = {"I": "Indicatiu", "S": "Subjuntiu", "M": "Imperatiu"}
_TENSE = {"P": "Present", "I": "Imperfet", "F": "Futur",
          "S": "Passat simple", "C": "Condicional"}
# display order
_MOOD_ORDER = ["Indicatiu", "Subjuntiu", "Imperatiu"]
_TENSE_ORDER = ["Present", "Imperfet", "Passat simple", "Futur", "Condicional"]
_PERSONS = ["1S", "2S", "3S", "1P", "2P", "3P"]
_PRONOUN = {"1S": "jo", "2S": "tu", "3S": "ell/ella",
            "1P": "nosaltres", "2P": "vosaltres", "3P": "ells/elles"}


def _variant_rank(tag: str) -> int:
    """Drops the Valencian (V) and Balearic (B) forms to keep the central/common
    standard (0, C, Y…). Among those left, the first one wins."""
    return 1 if tag and tag[-1] in ("V", "B") else 0


def table(lemma: str) -> dict:
    """{lemma, nonfinite:{...}, moods:[{mood, tenses:[{tense, forms:[6]}]}]}
    or {} if the lemma is not a verb with known forms."""
    rows = forms.verb_forms(lemma)
    if not rows:
        return {}

    nonfinite: dict[str, str] = {}
    # cells[(mood, tense)][person] = (form, variant_rank)
    cells: dict[tuple[str, str], dict[str, tuple[str, int]]] = {}

    for form, tag in rows:
        if len(tag) < 6:
            continue
        mood_c, tense_c, person_c, number_c = tag[2], tag[3], tag[4], tag[5]
        if mood_c == "N":
            nonfinite.setdefault("Infinitiu", form)
            continue
        if mood_c == "G":
            nonfinite.setdefault("Gerundi", form)
            continue
        if mood_c == "P":                       # participi (several genders/numbers)
            nonfinite.setdefault("Participi", form)
            continue
        mood = _MOOD.get(mood_c)
        if not mood:
            continue
        # the imperative has no tense distinction; we treat it as "Present"
        tense = _TENSE.get(tense_c, "Present") if mood != "Imperatiu" else "Imperatiu"
        person = person_c + number_c
        if person not in _PERSONS:
            continue
        key = (mood, tense)
        rank = _variant_rank(tag)
        cur = cells.setdefault(key, {}).get(person)
        if cur is None or rank < cur[1]:        # prefer the standard variant
            cells[key][person] = (form, rank)

    moods = []
    for mood in _MOOD_ORDER:
        tenses = []
        order = ["Imperatiu"] if mood == "Imperatiu" else _TENSE_ORDER
        for tense in order:
            cell = cells.get((mood, tense))
            if not cell:
                continue
            forms6 = [cell.get(p, ("", 0))[0] for p in _PERSONS]
            if any(forms6):
                tenses.append({"tense": tense, "forms": forms6})
        if tenses:
            moods.append({"mood": mood, "tenses": tenses})

    if not moods and not nonfinite:
        return {}
    return {
        "lemma": lemma,
        "pronouns": [_PRONOUN[p] for p in _PERSONS],
        "nonfinite": nonfinite,
        "moods": moods,
    }

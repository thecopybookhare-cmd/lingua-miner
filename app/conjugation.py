"""The table of a verb: who, and the form, tense by tense.

In Catalan it comes from the Softcatalà/LanguageTool form dictionary; in French and Spanish
it is made by rule (french_conjugation.py, spanish_conjugation.py). Always offline.

The morphological tag of the Catalan ones (e.g. VMIP3S00), by position:
  [2] mood:    I indicatiu · S subjuntiu · M imperatiu · N infinitiu ·
               G gerundi · P participi
  [3] tense:   P present · I imperfet · F futur · S passat simple · C condicional
  [4] person:  1 · 2 · 3
  [5] number:  S singular · P plural
  [-1] dialect variant: 0 common to all · C central (standard) ·
       V Valencian · B Balearic · digit = which of the past subjunctives: 1 and 2 «mengés,
       mengessis», 3 «menjara», 5 «mengesses»…
"""
import os.path
import re
import unicodedata

import wordfreq

from . import forms, french_conjugation, languages, spanish_conjugation

_PERSONS = ["1S", "2S", "3S", "1P", "2P", "3P"]
_SIX = tuple[str, str, str, str, str, str]
_WHO: dict[str, _SIX] = {
    "ca": ("jo", "tu", "ell/ella", "nosaltres", "vosaltres", "ells/elles"),
    "fr": ("je", "tu", "il/elle/on", "nous", "vous", "ils/elles"),
    "es": ("yo", "tú", "él/ella/usted", "nosotros", "vosotros", "ellos/ellas/ustedes"),
}
_TO_ONESELF: dict[str, _SIX] = {"fr": ("me", "te", "se", "nous", "vous", "se"), "es": ("me", "te", "se", "nos", "os", "se")}
_ORDER_TO_ONESELF: _SIX = ("", "toi", "", "nous", "vous", "")
_HAVE: dict[str, _SIX] = {"ca": ("he", "has", "ha", "hem", "heu", "han"), "fr": ("ai", "as", "a", "avons", "avez", "ont"),
                          "es": ("he", "has", "ha", "hemos", "habéis", "han")}
_BE: _SIX = ("suis", "es", "est", "sommes", "êtes", "sont")
_GOING: _SIX = ("vaig", "vas", "va", "vam", "vau", "van")      # «vaig menjar»: what Catalan says for the past
_NONFINITE = {"ca": ("Infinitiu", "Gerundi", "Participi"), "fr": ("Infinitif", "Participe présent", "Participe passé"),
              "es": ("Infinitivo", "Gerundio", "Participio")}

# mood -> [(its name, which tense it is)], with the ones most said first. «past» is the simple one
# and «perfect» the one with «to have»; the page explains each by its key (conj.h.* in i18n.js)
_LAYOUT = {
    "ca": [("Indicatiu", [("Present", "present"), ("Passat perifràstic", "going"), ("Perfet", "perfect"), ("Imperfet", "imperfect"),
                          ("Futur", "future"), ("Condicional", "conditional"), ("Passat simple", "past_books")]),
           ("Subjuntiu", [("Present", "subjunctive"), ("Imperfet", "subjunctive_past")]), ("Imperatiu", [("Present", "imperative")])],
    "fr": [("Indicatif", [("Présent", "present"), ("Passé composé", "perfect"), ("Imparfait", "imperfect"), ("Futur", "future"),
                          ("Conditionnel", "conditional"), ("Passé simple", "past_books")]),
           ("Subjonctif", [("Présent", "subjunctive")]), ("Impératif", [("Présent", "imperative")])],
    "es": [("Indicativo", [("Presente", "present"), ("Pretérito indefinido", "past"), ("Imperfecto", "imperfect"), ("Pretérito perfecto", "perfect"),
                           ("Futuro", "future"), ("Condicional", "conditional")]),
           ("Subjuntivo", [("Presente", "subjunctive"), ("Imperfecto", "subjunctive_past")]),
           ("Imperativo", [("Afirmativo", "imperative"), ("Negativo", "dont")])],
}

_CA_TENSE = {"IP": "present", "II": "imperfect", "IF": "future", "IS": "past", "IC": "conditional", "SP": "subjunctive", "SI": "subjunctive_past"}


# What the dictionary can't tell, since it gives them all as equals: «tu vares», «nosaltres havem»
_CA_SAID = {
    "anar": {"present": ["vaig", "vas", "va", "anem", "aneu", "van"]},
    "coure": {"participle": "cuit"},
    "haver": {"present": list(_HAVE["ca"])},
    "tenir": {"imperative": ["", "té, tingues", "tingui", "tinguem", "teniu, tingueu", "tinguin"]},
    "ser": {"gerund": "sent, essent", "participle": "estat, sigut"},
}


def _variant_rank(form: str, tag: str) -> int:
    """The lower, the better: the central/common standard (0, C, Y…) before the Valencian (V)
    and Balearic (B) forms, and «menjaria» before «menjara». Of two alike, the first one wins."""
    if tag[2:4] == "IC" and not re.search("r[ií]", form):
        return 1                               # «jo fora»: books, for «seria»
    return {"V": 8, "B": 8, "C": -1}.get(tag[-1], int(tag[-1]) if tag[-1].isdigit() else 0)


def _zipf(form: str) -> float:
    return wordfreq.zipf_frequency(form, "ca")


def _most_said(alike: list[str]) -> str:
    """Of forms that are all right, the one that is said: «trec» before «trac»."""
    most = max(alike, key=_zipf)
    # «sóc» is written more than «soc» only because it is how it was written until 2016
    return most if _zipf(most) > _zipf(alike[0]) + 0.3 and _bare(most) != _bare(alike[0]) else alike[0]


def _bare(form: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", form) if not unicodedata.combining(c))


def _same_start(a: str, b: str) -> int:
    return len(os.path.commonprefix([_bare(a), _bare(b)]))


def _catalan(lemma: str) -> dict:
    """The same as conjugate() of the other two, out of the form dictionary."""
    found: dict[tuple[str, int], list[tuple[int, str]]] = {}
    for form, tag in forms.verb_forms(lemma):
        if len(tag) < 6:
            continue
        mood, person, rank = tag[2], tag[4:6], _variant_rank(form, tag)
        if mood in "GP":                        # «menjat», and not «menjada»
            if mood == "G" or tag[5:7] == "SM":
                found.setdefault(("gerund" if mood == "G" else "participle", 0), []).append((rank, form))
        elif person in _PERSONS:
            tense = "imperative" if mood == "M" else _CA_TENSE.get(mood + tag[3])
            if tense:
                found.setdefault((tense, _PERSONS.index(person)), []).append((rank, form))
    alike: dict[tuple[str, int], list[str]] = {}
    for cell, some in found.items():
        best = min(rank for rank, _ in some)
        alike[cell] = [form for rank, form in some if rank == best]
    # «trac, treu» no: one way for the whole tense, the one that is said with «ells», which is
    # never another word («veu» is a voice, too, and «consum» a noun)
    way = {tense: _most_said(forms_) for (tense, at), forms_ in alike.items() if at == 5}
    made: dict = {}
    for (tense, at), some in alike.items():
        if tense in ("gerund", "participle"):
            made[tense] = some[0]
            continue
        like = way.get(("present" if at == 1 else "subjunctive") if tense == "imperative" else tense, "")
        keep = tense == "imperative" and (at == 4 or some[0].endswith("es"))         # «mantingues», and not «manté»
        made.setdefault(tense, [""] * 6)[at] = some[0] if keep else max(some, key=lambda form: _same_start(form, like))
    return made | _CA_SAID.get(lemma, {}) if made else {}


def _conjugated(code: str, verb: str) -> dict:
    return {"ca": _catalan, "fr": french_conjugation.conjugate, "es": spanish_conjugation.conjugate}[code](verb) if code in _WHO else {}


def _plain(code: str, name: str) -> tuple[str, bool]:
    """(«lever», True) for «se lever»: the verb, and whether one does it to oneself."""
    if code == "fr" and (m := re.match(r"(?:se |s['’])(.+)", name)):
        return m[1], True
    if code == "es" and re.search(r"[aeií]rse$", name):
        return name[:-2], True
    return name, False


def verb_of(lemma: str, pos: str, itself: bool = False) -> str:
    """The name of its table, «parler» or «se lever», or "" if it has none."""
    code = languages.active_code()
    if pos not in ("VERB", "AUX") or code not in _WHO or not lemma:
        return ""
    verb, already = _plain(code, lemma.strip().lower())
    if not _conjugated(code, verb):
        return ""
    if code == "fr" and (itself or already):
        return ("s'" if french_conjugation.elided(verb, verb) else "se ") + verb
    return verb + "se" if already else verb


def _compound(code: str, verb: str, made: dict, itself: bool) -> list[str]:
    """«ai parlé», «suis allé(e)», «he hablado»."""
    participle = made.get("participle", "")
    if not participle:
        return [""] * 6
    if code != "fr" or not (itself or verb in french_conjugation.ETRE | french_conjugation.BOTH):
        return [", ".join(f"{have} {p}" for p in participle.split(", ")) for have in _HAVE[code]]
    many = participle + ("(es)" if participle.endswith("s") else "(e)s")
    return [f"{be} {participle}(e)" if i < 3 else f"{be} {many}" for i, be in enumerate(_BE)]


def _tense(code: str, verb: str, made: dict, which: str, itself: bool) -> list[list[str]]:
    """[[who, form]] of a tense, without the ones nobody says."""
    who = _WHO[code]
    said = {"perfect": lambda: _compound(code, verb, made, itself), "past_books": lambda: made.get("past", []),
            "going": lambda: [f"{go} {verb}" for go in _GOING] if made.get("present") else [],
            "dont": lambda: made["subjunctive"] if any(made["imperative"]) else []}.get(which, lambda: made.get(which, []))()
    only_he = "present" in made and [i for i, f in enumerate(made["present"]) if f] == [2]
    order, rows = which in ("imperative", "dont"), []
    for i, form in enumerate(said):
        if not form or order and i == 0 or only_he and i != 2:
            continue
        name, one = who[i], _TO_ONESELF[code][i] if itself else ""
        if only_he:                              # «il faut», «llueve»
            name = "il" if code == "fr" else ""
        if order:
            name = {"él/ella/usted": "usted", "ellos/ellas/ustedes": "ustedes"}.get(name, name)
            if which == "dont":
                form = " ".join(x for x in ("no", one, form) if x)
            elif one and code == "fr":
                form = f"{form}-{_ORDER_TO_ONESELF[i]}"
            elif one:
                form = _order_in_spanish(verb, form, one)
            rows.append([f"({name})", form])
            if code == "es" and which == "imperative" and i == 1 and made["vos"][1]:
                vos = made["vos"][1]
                rows.append(["(vos)", _vos_to_oneself(verb, vos) if one else vos])
            continue
        if code == "fr":
            elided = french_conjugation.elided(form, "" if which == "perfect" else verb)
            if one in ("me", "te", "se"):
                name = f"{name} {one[0]}'" if elided else f"{name} {one}"
            elif one:
                name = f"{name} {one}"
            elif name == "je" and elided:
                name = "j'"
            if which == "subjunctive":
                name = f"qu'{name}" if name[0] == "i" else f"que {name}"
        elif one:
            name = f"{name} {one}"
        rows.append([name, form])
        if code == "es" and which == "present" and i == 1 and made["vos"][0]:
            rows.append([f"vos {one}".strip(), made["vos"][0]])
    return rows


def _order_in_spanish(verb: str, order: str, one: str) -> str:
    """«levántate», «levantémonos», «levantaos», «vístanse»."""
    if verb == "ir" and one in ("nos", "os"):
        return {"nos": "vámonos", "os": "idos"}[one]
    if one == "os":                              # «levantad» loses its d, and «vestid» takes an accent
        return re.sub("i$", "í", order[:-1]) + "os"
    return spanish_conjugation.with_pronoun(order.removesuffix("s") if one == "nos" else order, one)


def _vos_to_oneself(verb: str, order: str) -> str:
    return "andate" if verb == "ir" else spanish_conjugation.with_pronoun(order, "te")


def table(name: str) -> dict:
    """{lemma, nonfinite: [{name, form}], moods: [{mood, tenses: [{tense, key, rows: [[who, form]]}]}]}
    of «parler», «se lever» or «levantarse», or {} if it isn't a verb known here. with_object: the
    past of «sortir» when something is taken out, «j'ai sorti»."""
    code = languages.active_code()
    verb, itself = _plain(code, name.strip().lower())
    made = _conjugated(code, verb)
    if not made:
        return {}
    moods = []
    for mood, tenses in _LAYOUT[code]:
        # «j'ai parlé» is «he hablado», and «hablé» too
        shown = [{"tense": label, "key": "spoke" if (code, key) == ("fr", "perfect") else key, "rows": rows} for label, key in tenses if (rows := _tense(code, verb, made, key, itself))]
        if shown:
            moods.append({"mood": mood, "tenses": shown})
    bare = [verb_of(verb, "VERB", itself) if code == "fr" else name.strip().lower(), made.get("gerund", ""), made.get("participle", "")]
    out = {"lemma": bare[0], "nonfinite": [{"name": n, "form": f} for n, f in zip(_NONFINITE[code], bare, strict=True) if f], "moods": moods}
    if code == "fr" and not itself and verb in french_conjugation.BOTH:
        out["with_object"] = f"j'ai {made['participle']}"
    return out

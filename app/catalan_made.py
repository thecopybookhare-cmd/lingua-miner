"""Catalan words made from another one, which no dictionary lists: diminutives
(«estoneta»), superlatives («boníssim») and participles («emprenyat»).

On its own the translator makes them up («cerveseta» → «cervecera», «emprenyat» →
«embuseado»). Here they get the Spanish of the word they come from, in the same shape:
«estona», rato → «estoneta», ratito."""
import re
import unicodedata

from . import forms, nlp

_DIMINUTIVE = re.compile(r"(.{2,})et(?:e?s|a)?$")
_SUPERLATIVE = re.compile(r"(.{2,})íssim(?:e?s|a)?$")
_PARTICIPLES = {"abrir": "abierto", "cubrir": "cubierto", "descubrir": "descubierto", "escribir": "escrito", "hacer": "hecho",
                "deshacer": "deshecho", "romper": "roto", "poner": "puesto", "ver": "visto", "morir": "muerto", "decir": "dicho",
                "freír": "frito", "satisfacer": "satisfecho", "imprimir": "impreso", "resolver": "resuelto"}
_MOST = 3


def senses(word: str, kind: str, lookup) -> list[tuple[str, str]]:
    """[(Spanish, part of speech)] of a word that isn't in the dictionary, or [].
    lookup(word): the senses the dictionary gives for another."""
    word = word.lower()
    if m := _SUPERLATIVE.match(word):
        found, shape = _first(_bases(m[1]), lookup), _very
    elif verb := _verb(word) if kind in ("adj", "verb", "") else "":
        found, shape = lookup(verb), _done
    elif m := _DIMINUTIVE.match(word):
        feminine = word.endswith(("eta", "etes"))
        bases = [w for w in _bases(m[1]) if feminine or not w.endswith("a")]         # «noiet» is not from «noia»
        found = _first([w for w in bases if w.endswith("a")], lookup) or _first(bases, lookup)
        shape = lambda es: _little(es, feminine)  # noqa: E731
    else:
        return []
    out = dict.fromkeys(shape(es.removesuffix("se") if es.endswith("rse") else es) for es, _ in found if " " not in es)
    return [(es, kind) for es in out if es][:_MOST]


def _first(words: list[str], lookup) -> list:
    """The senses of the most common of them that the dictionary has."""
    known = [(w, s) for w in words if (s := [x for x in lookup(w) if x[1][:3] not in ("con", "pr", "cnj")])]
    return max(known, key=lambda x: nlp.zipf(x[0]))[1] if known else []


def _verb(participle: str) -> str:
    """«emprenyat» → «emprenyar»"""
    return next((base for base, _, tag in forms.readings(participle) if tag.startswith("VMP")), "")


def _bases(stem: str) -> list[str]:
    """What the word may be without its ending: «vaqu» → vaca, «racon» → racó."""
    ways = {stem}
    for end, others in (("qu", ("c",)), ("gu", ("g", "c")), ("c", ("ç",)), ("g", ("j",)), ("d", ("t",)), ("b", ("p",))):
        if stem.endswith(end):
            ways |= {stem.removesuffix(end) + x for x in others}
    if stem.endswith("n") and len(stem) > 2:         # «camí», «racó», «mà», and «bo»
        vowel = {"a": "à", "e": "è", "i": "í", "o": "ó", "u": "ú"}.get(stem[-2], "")
        ways |= {stem[:-2] + vowel, stem[:-1]} if vowel else set()
    ways |= {w + end for w in set(ways) for end in "aeo"}
    return sorted(ways | {_ACCENTS[w] for w in ways if w in _ACCENTS})


_ACCENTS = {"facil": "fàcil", "dificil": "difícil", "util": "útil", "debil": "dèbil", "rapid": "ràpid", "simpatic": "simpàtic",
            "practic": "pràctic", "fantastic": "fantàstic", "tipic": "típic", "famos": "famós", "precios": "preciós",
            "curios": "curiós", "nervios": "nerviós", "angles": "anglès", "interes": "interès"}


def _plain(word: str) -> str:
    """Without the accent: «fácil» → «facil». The ñ stays."""
    return "".join(c if c == "ñ" else unicodedata.normalize("NFD", c)[0] for c in word)


def _root(es: str) -> str:
    """«poco» → «poqu», «largo» → «largu», «plaza» → «plac»: what goes before an i."""
    root = _plain(es[:-1] if es[-1] in "aeo" else es)
    for end, other in (("c", "qu"), ("g", "gu"), ("z", "c")):
        if root.endswith(end) and (end == "z" or es[-1] in "ao"):
            return root[:-1] + other
    return root


def _very(es: str) -> str:
    return _root(es) + "ísimo" if len(es) > 2 else ""


def _done(es: str) -> str:
    """The participle: «leer» → «leído»."""
    for verb, done in _PARTICIPLES.items():
        if es == verb or verb in ("poner", "romper") and es.endswith(verb):
            return es.removesuffix(verb) + done
    if es.endswith("olver"):
        return es.removesuffix("olver") + "uelto"
    if es.endswith("ar"):
        return es[:-2] + "ado"
    if es.endswith(("er", "ir", "ír")):
        return es[:-2] + ("ído" if es[-3:-2] in ("a", "e", "o") else "ido")
    return ""


def _little(es: str, feminine: bool) -> str:
    if len(es) < 3:
        return ""
    end = "ita" if feminine else "ito"
    if es[-1] in "oa":
        end = "it" + es[-1]
        return _root(es) + (end if es[-2] != "i" else "ec" + end)
    if es[-1] in "enr" and len(re.findall(r"[aeiouáéíóú]+", es)) <= 2 or es[-1] == "n":
        return _plain(es) + "c" + end
    if es.endswith("z"):
        return es[:-1] + "cec" + end
    return _root(es) + end

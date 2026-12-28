"""Street French, in everyday French, only for the translator.

The local model can't handle verlan: «Mon reuf habite chez moi» came out as
«Mi reuf», and «Cette meuf est trop relou» as «demasiado relou». It is given
the sentence with the ordinary word. The line you see doesn't change, and DeepL
gets it as it is: DeepL does understand them. Only words that can't be anything
else are listed.
"""
import re

from . import languages

_WORDS = {
    "reuf": "frère", "reufs": "frères", "reum": "mère", "reup": "père", "daron": "père", "daronne": "mère", "darons": "parents",
    "keuf": "policier", "keufs": "policiers", "keum": "mec", "keums": "mecs", "teuf": "fête", "teufs": "fêtes",
    "rebeu": "Arabe", "rebeus": "Arabes", "beur": "Arabe", "beurs": "Arabes", "renoi": "Noir", "renois": "Noirs",
    "relou": "énervant", "relous": "énervants", "cheum": "moche", "cheums": "moches", "zarbi": "bizarre", "chelou": "bizarre",
    "chelous": "bizarres", "vénère": "énervé", "vénères": "énervés", "teubé": "stupide", "pécho": "dragué", "thune": "argent",
    "tune": "argent", "thunes": "argent", "taf": "travail", "chuis": "je suis", "chépa": "je ne sais pas",
}
_PHRASES = [(re.compile(p, re.I), to) for p, to in [
    # «J'ai plus de batterie» means there is none left, not that there is more
    (r"\bj['’]ai plus d(?=e\b|['’])", "je n'ai plus d"), (r"\bt['’]as plus d(?=e\b|['’])", "tu n'as plus d"),
    (r"\b(il|elle|on) a plus d(?=e\b|['’])(?!e\s+\d)", r"\1 n'a plus d"),
    (r"\bchais pas\b", "je ne sais pas"), (r"\bchuis pas\b", "je ne suis pas"),
    (r"\b(t['’]es|est|c['’]est|un truc de|de) ouf\b", r"\1 fou"),
]]


def _like(word: str, old: str) -> str:
    """Capitalised if the word it replaces was."""
    return word[:1].upper() + word[1:] if old[:1].isupper() else word


def plain(text: str) -> str:
    """The sentence, with the slang swapped for its ordinary word."""
    if languages.active_code() != "fr" or not text:
        return text
    for rule, to in _PHRASES:
        text = rule.sub(lambda m, to=to: _like(m.expand(to), m[0]), text)
    return re.sub(r"[^\W\d_]+", lambda m: _like(_WORDS[m[0].lower()], m[0]) if m[0].lower() in _WORDS else m[0], text)

"""El francés de la calle, en francés corriente, solo para el traductor.

El modelo de aquí no sabe verlan: «Mon reuf habite chez moi» salía «Mi reuf», y
«Cette meuf est trop relou», «demasiado relou». Se le da la frase con la
palabra de siempre. La línea que se ve no cambia, y a DeepL se le manda tal
cual: él sí las entiende. Solo están las que no pueden ser otra cosa.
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
    # «J'ai plus de batterie» es que no queda, no que haya más
    (r"\bj['’]ai plus d(?=e\b|['’])", "je n'ai plus d"), (r"\bt['’]as plus d(?=e\b|['’])", "tu n'as plus d"),
    (r"\b(il|elle|on) a plus d(?=e\b|['’])(?!e\s+\d)", r"\1 n'a plus d"),
    (r"\bchais pas\b", "je ne sais pas"), (r"\bchuis pas\b", "je ne suis pas"),
    (r"\b(t['’]es|est|c['’]est|un truc de|de) ouf\b", r"\1 fou"),
]]


def _like(word: str, old: str) -> str:
    """Con mayúscula si la llevaba la que sustituye."""
    return word[:1].upper() + word[1:] if old[:1].isupper() else word


def plain(text: str) -> str:
    """La frase, con el argot cambiado por su palabra corriente."""
    if languages.active_code() != "fr" or not text:
        return text
    for rule, to in _PHRASES:
        text = rule.sub(lambda m, to=to: _like(m.expand(to), m[0]), text)
    return re.sub(r"[^\W\d_]+", lambda m: _like(_WORDS[m[0].lower()], m[0]) if m[0].lower() in _WORDS else m[0], text)

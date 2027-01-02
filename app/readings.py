"""How a Japanese word is read, in hiragana: «行く» is «いく».

The tokenizer of spaCy's Japanese model (Sudachi) knows how each piece is read in its line:
«辛い» is «からい» for a curry and «つらい» for a goodbye. It is asked there, and the
dictionary form, the one to learn, takes its beginning from it: «開い» read «あい» is
«開く (あく)», not «ひらく».
"""
import re

from . import nlp

_KANJI = re.compile("[々〆ヶ㐀-䶿一-鿿豈-\ufaff]")


def _hiragana(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def _pieces(text: str) -> list[tuple[str, str]]:
    """[(piece, how it is read, "" if nobody knows)]: only the tokenizer, not the whole model."""
    model = nlp._spacy()
    if model is None or not text:
        return []
    return [(t.text + t.whitespace_, _hiragana(next(iter(t.morph.get("Reading")), ""))) for t in model.tokenizer(text)]


def _span(pieces: list[tuple[str, str]], word: str) -> str | None:
    """How `word` is read in that line. None if it isn't a few whole pieces of it."""
    for i in range(len(pieces)):
        said, kana = "", ""
        for piece, read in pieces[i:]:
            if not read and _KANJI.search(piece):
                kana = None
            elif kana is not None:
                kana += read or piece
            said += piece
            if said.strip() == word:
                return kana or ""
            if not word.startswith(said):
                break
    return None


def kana(word: str, sentence: str = "") -> str:
    """How that word is read in its line. "" if it has no kanji, or it isn't known."""
    word = word.strip()
    if not _KANJI.search(word):
        return ""
    said = _span(_pieces(sentence), word)
    if said is None:
        said = _span(_pieces(word), word) or ""
    return "" if _KANJI.search(said) else said.strip()


def _dictionary_form(word: str, lemma: str, sentence: str) -> str:
    if lemma == word:
        return kana(word, sentence)
    if lemma == "来る":                   # こない, きた, くる: the only one whose beginning changes
        return "くる"
    end = max((m.end() for m in _KANJI.finditer(lemma)), default=0)
    said, rest = kana(word, sentence), _hiragana(word[end:])
    if said and word[:end] == lemma[:end] and said.endswith(rest):
        return said[:len(said) - len(rest)] + _hiragana(lemma[end:])
    return kana(lemma)


def headword(word: str, lemma: str, pos: str, sentence: str) -> str:
    """«行く (いく)», like «der Handschuh (pl. Handschuhe)» in German. "" if it needs none."""
    word = word.strip()
    form = word if pos == "EXPR" else lemma
    said = _dictionary_form(word, form, sentence)
    return f"{form} ({said})" if said else ""

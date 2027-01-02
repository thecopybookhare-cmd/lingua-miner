"""How a Japanese word is read, in hiragana: «行く» is «いく».

The tokenizer of spaCy's Japanese model (Sudachi) knows how each piece is read in its
line. It is asked there, and the dictionary form, the one to learn, takes its beginning
from it: «行っ» read «いっ» is «行く (いく)».

It always gives one reading, even where there are two: «辛い» is «つらい» for it, also in a
curry. What it is known to get wrong is written down here, and where the line doesn't say
which one it is, both are shown.
"""
import re

from . import nlp, nospaces

# What people say, where it gives another one
_USUAL = {"私": "わたし", "明日": "あした", "一昨日": "おととい", "日本": "にほん", "何時": "なんじ",
          "四月": "しがつ", "七月": "しちがつ", "九月": "くがつ",        # piece by piece, «よんがつ»
          "四時": "よじ", "七時": "しちじ", "九時": "くじ", "四人": "よにん"}
# Two words written the same
_SEVERAL = {"開く": "あく, ひらく", "辛い": "からい, つらい", "止める": "とめる, やめる",
            "空く": "あく, すく", "金": "かね, きん"}
_KANJI = re.compile("[々〆ヶ㐀-䶿一-鿿豈-\ufaff]")


def _hiragana(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def _pieces(text: str) -> list[tuple[str, str]]:
    """[(piece, how it is read, "" if nobody knows)]: only the tokenizer, not the whole model."""
    model = nlp._spacy()
    if not text:
        return []
    if model is None:
        return [(p.text + ws, _hiragana(p.reading)) for p, ws in nospaces.pieces(text)]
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


def ambiguous(lemma: str) -> bool:
    return lemma in _SEVERAL


def _what(sentence: str) -> str:
    """«何» is «なん» before some sounds («何ですか», «何の») and «なに» anywhere else."""
    after = sentence.partition("何")[2][:1]
    return "なん" if after and after in "でとのだな" else "なに"


def kana(word: str, sentence: str = "") -> str:
    """How that word is read in its line. "" if it has no kanji, or it isn't known."""
    word = word.strip()
    if not _KANJI.search(word):
        return ""
    if word == "何":
        return _what(sentence)
    if word in _USUAL:
        return _USUAL[word]
    said = _span(_pieces(sentence), word)
    if said is None:
        said = _span(_pieces(word), word) or ""
    return "" if _KANJI.search(said) else said.strip()


def _dictionary_form(word: str, lemma: str, sentence: str) -> str:
    if lemma in _SEVERAL:
        return _SEVERAL[lemma]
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

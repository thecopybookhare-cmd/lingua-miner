"""Splits Japanese and Chinese into words when their spaCy model isn't there.

These languages are written without spaces, so the app's simple splitter took the whole
sentence for one word: pressing it translated the sentence, and no word could be learnt.
spaCy's model does it better, but it has to be downloaded, and that can fail or be skipped.
These two are always installed: wordfreq needs them to know how often a word is used.
"""
import logging
import threading
from typing import NamedTuple

_LOCK = threading.Lock()                 # MeCab's analyser is not for two at once
_TAGGER = None


class Piece(NamedTuple):
    text: str
    lemma: str = ""
    pos: str = ""
    reading: str = ""                    # in katakana, as the dictionary has it


# What MeCab's dictionary calls each kind of word, and some of their own kinds
_KINDS = {"名詞": "NOUN", "動詞": "VERB", "形容詞": "ADJ", "副詞": "ADV", "助詞": "ADP", "助動詞": "AUX",
          "連体詞": "DET", "接続詞": "CCONJ", "感動詞": "INTJ", "フィラー": "INTJ", "接頭詞": "NOUN", "記号": "PUNCT",
          ("名詞", "固有名詞"): "PROPN", ("名詞", "代名詞"): "PRON", ("名詞", "数"): "NUM",
          ("名詞", "形容動詞語幹"): "ADJ", ("助詞", "接続助詞"): "SCONJ", ("助詞", "終助詞"): "PART"}


def _japanese(text: str) -> list[Piece]:
    global _TAGGER
    import ipadic
    import MeCab
    out = []
    with _LOCK:
        if _TAGGER is None:
            _TAGGER = MeCab.Tagger(ipadic.MECAB_ARGS)
        node = _TAGGER.parseToNode(text)
        while node:
            if node.surface:
                # kind, its own kind, …, base [6], how it is read [7]; what it doesn't know has fewer
                f = [x if x != "*" else "" for x in node.feature.split(",")] + [""] * 9
                out.append(Piece(node.surface, f[6], _KINDS.get((f[0], f[1])) or _KINDS.get(f[0], ""), f[7]))
            node = node.next
    return out


def _chinese(text: str) -> list[Piece]:
    from wordfreq.chinese import jieba_tokenize
    return [Piece(w) for w in jieba_tokenize(text)]


_SPLIT = {"ja": _japanese, "zh": _chinese, "yue": _chinese}


def pieces(text: str) -> list[tuple[Piece, str]]:
    """[(piece, the space after it)] of a line, or nothing: the language has spaces, or its
    splitter doesn't work here."""
    from . import languages
    split = _SPLIT.get(languages.active_code())
    if split is None or not text.strip():
        return []
    try:
        found = [p for p in split(text) if p.text.strip()]
    except Exception as e:                # the app goes on with the simple one
        logging.getLogger("nlp").warning("no word splitter for %s: %s", languages.active_code(), e)
        return []
    out, at = [], 0
    for n, p in enumerate(found):
        at = text.find(p.text, at)
        if at < 0:                        # it changed the line: the cards need it as it is
            return []
        at += len(p.text)
        more = n + 1 < len(found)
        out.append((p, " " if more and text[at:at + 1].isspace() else ""))
    return out


def tokenize(text: str) -> list[dict]:
    """Like nlp.tokenize()."""
    from . import nlp
    toks = []
    for p, ws in pieces(text):
        word = p.pos != "PUNCT" and nlp.is_wordlike(p.text)
        lemma = (p.lemma or p.text).lower() if word else ""
        toks.append({"t": p.text, "lemma": lemma, "pos": p.pos if word else "", "is_word": word,
                     "zipf": nlp._zipf_of(p.text, lemma) if word else 0.0, "ws": ws})
    return toks

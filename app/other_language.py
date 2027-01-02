"""Notices that the lines of a video are in another language than the one studied.

A French film opened while studying English gets its words looked up in the English
dictionary: «suis» comes out as an English word, and the card is useless. Nothing said so.

How common its words are in each language tells them apart: in their own one they average
5 or more in wordfreq's scale, in its closest relative about 4, and in the rest less than 3.
Between scripts that share no letters, the letters are enough.

It would rather keep quiet than be wrong: a Catalan film with half its dialogue in
Spanish is a Catalan film.
"""
import math
import re

from . import languages

_LINES = 800              # lines looked at, and words of them, spread over the whole film
_SAMPLE = 400
_WORDS = 40               # with fewer, or the same few again and again (a song), it isn't known
_DIFFERENT = 20
# In a long one they may be only its first minutes, if they are still arriving, and some
# begin with a song in English. Measured with stretches of real films: 1 in 60 was in
# another language with 40 words, and none with 150.
_WORDS_LONG = 150
_SHORT = 300              # seconds
_AHEAD = 1.0              # how much more common its words have to be than in the one studied
_CLEAR = 0.5              # and than in the next one
_AT_LEAST = 4.5           # below it, it is none of ours: in Swedish they look like Dutch, at 2
_SURE = 5.5               # from here on none is that far ahead: no need to look at the others
_ALSO = 0.2               # of the lines in the studied language's letters: it is there as well

# "east": Chinese characters and kana
_SCRIPTS = {"latin": re.compile("[a-z\u00df-\u00f6\u00f8-\u024f\u1e00-\u1eff]+"), "cyrillic": re.compile("[\u0400-\u04ff]+"),
            "hangul": re.compile("[\uac00-\ud7a3]+"), "east": re.compile("[\u3041-\u3096\u30a1-\u30fa\u3400-\u9fff\uf900-\ufaff]")}
_SCRIPT_OF = {"ru": "cyrillic", "ko": "hangul", "ja": "east", "zh": "east", "yue": "east"}
_KANA = re.compile("[\u3041-\u3096\u30a1-\u30fa]")
_CANTONESE = re.compile("[嘅咗唔係喺哋冇佢啲嚟嗰咁噉㗎]")       # hardly ever written in Mandarin


def of_session(s: dict, segs: list[dict]) -> str:
    """What the page is told: the language a session's lines are in, or "" if there is
    nothing to say, or the person said to leave it. Not of a book: the notice is for videos."""
    if s["lang_fine"] or s["source_type"] == "text":
        return ""
    short = 0 < (s.get("duration_secs") or 0) <= _SHORT
    return seems([x["text"] for x in segs], s["language"], _WORDS if short else _WORDS_LONG) or ""


def seems(texts: list[str], studied: str, enough: int = _WORDS) -> str | None:
    """The language these lines are in, if it is clear that it isn't `studied`."""
    text = " ".join(texts[::max(1, len(texts) // _LINES)]).lower()
    found = {script: letters.findall(text) for script, letters in _SCRIPTS.items()}
    size = {script: len(words) for script, words in found.items()}
    size["east"] //= 2                     # without spaces: a word is some two characters
    total, own = sum(size.values()), _SCRIPT_OF.get(studied, "latin")
    script = own if size[own] >= total * _ALSO else max(size, key=size.get)
    if size[script] < enough or (script != own and size[script] < total * (1 - _ALSO)):
        return None
    words = found[script]
    if len(set(words)) < _DIFFERENT:
        return None
    if script == "hangul":
        code = "ko"
    elif script == "east":
        code = _eastern("".join(words), studied)
    else:
        code = _by_words(words, studied, script)
    return code if code != studied and code in languages.activable() else None


def _eastern(text: str, studied: str) -> str | None:
    kana = len(_KANA.findall(text)) / len(text)
    # between the two, there is some of each: Japanese has more than half
    if kana > (0.5 if studied in ("zh", "yue") else 0.2):
        return "ja"
    if kana > 0.05 or studied == "yue":    # a film in Cantonese usually has them in standard Chinese
        return None
    return "yue" if len(_CANTONESE.findall(text)) > 0.05 * len(text) else "zh"


def _by_words(words: list[str], studied: str, script: str) -> str | None:
    n = min(_SAMPLE, len(words))
    words = [words[i * len(words) // n] for i in range(n)]
    ours = [c for c in languages.PROFILES if _SCRIPT_OF.get(c, "latin") == script]
    if studied in ours and _common(words, studied) >= _SURE:
        return None
    score = {c: _common(words, c) for c in ours}
    first, *rest = sorted(score, key=score.get, reverse=True)
    if score[first] < _AT_LEAST or any(score[first] - score[c] < _CLEAR for c in rest):
        return None
    return first if score[first] - score.get(studied, 0) >= _AHEAD else None


def _common(words: list[str], code: str) -> float:
    """How common they are in a language, on average. Straight from the short list: asking
    wordfreq word by word splits them again, and its long lists take up 30 MB each."""
    from wordfreq import get_frequency_dict
    often = get_frequency_dict(code, wordlist="small")
    return sum(math.log10(often[w]) + 9 for w in words if w in often) / len(words)

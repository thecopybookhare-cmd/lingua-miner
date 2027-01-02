"""How a Japanese word is read, in hiragana: «行く» is «いく».

The tokenizer of spaCy's Japanese model (Sudachi) knows how each piece is read in its
line. It is asked there, and the dictionary form, the one to learn, takes its beginning
from it: «行っ» read «いっ» is «行く (いく)».

It always gives one reading, even where there are two: «辛い» is «つらい» for it, also in a
curry. What it is known to get wrong is written down here, and where the line doesn't say
which one it is, both are shown.
"""
import html
import logging
import re

from . import japanese_numbers, languages, nlp, nospaces, notetypes

# What people say, where it gives another one
_USUAL = {"私": "わたし", "明日": "あした", "一昨日": "おととい", "日本": "にほん"}
# Two words written the same
_SEVERAL = {"開く": "あく, ひらく", "辛い": "からい, つらい", "止める": "とめる, やめる",
            "空く": "あく, すく", "金": "かね, きん"}
_KANJI = re.compile("[々〆ヶ㐀-䶿一-鿿豈-\ufaff]")


def _hiragana(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def _said(piece: str, katakana: str) -> str:
    kana = _hiragana(katakana)
    return kana.replace("にっぽん", "にほん") if "日本" in piece else kana       # 日本人, 日本酒…


def _pieces(text: str) -> list[tuple[str, str, str]]:
    """[(piece, how it is read, "" if nobody knows, its dictionary form)]: only the tokenizer,
    not the whole model."""
    model = nlp._spacy()
    if not text:
        return []
    if model is None:
        return [(p.text + ws, _said(p.text, p.reading), p.lemma) for p, ws in nospaces.pieces(text)]
    return [(t.text + t.whitespace_, _said(t.text, next(iter(t.morph.get("Reading")), "")), t.lemma_) for t in model.tokenizer(text)]


def _span(pieces: list[tuple[str, str, str]], word: str) -> str | None:
    """How `word` is read in that line. None if it isn't a few whole pieces of it."""
    for i in range(len(pieces)):
        said, kana = "", ""
        for piece, read, _ in pieces[i:]:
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
    return "なん" if after and after in "でてとのだな" else "なに"


def kana(word: str, sentence: str = "") -> str:
    """How that word is read in its line. "" if it has no kanji, or it isn't known."""
    word = word.strip()
    if not _KANJI.search(word):
        return ""
    if word == "何":
        return _what(sentence)
    if word in _USUAL:
        return _USUAL[word]
    if number := japanese_numbers.read(word):
        return "".join(read or text for text, read in number)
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


# ---------- over the kanji, on the Anki card ----------
# As [(what is written, how it is read or "")], and in Anki's own way: «行[い]く».

def over(text: str, kana: str) -> list[tuple[str, str]]:
    """Each kanji with its part: 取り出す, とりだす is 取 と, り, 出 だ, す. If it can't be shared
    out, or it can in more than one way, it goes over the whole word."""
    parts = re.findall(f"{_KANJI.pattern}+|(?:(?!{_KANJI.pattern}).)+", text, re.S)
    if not kana or not any(_KANJI.match(p) for p in parts):
        return [(text, "")]
    found = [re.fullmatch("".join(f"(.+{few})" if _KANJI.match(p) else re.escape(_hiragana(p)) for p in parts), kana)
             for few in ("?", "")]
    if not found[0] or found[0].groups() != found[1].groups():
        return [(text, kana)]
    each = iter(found[0].groups())
    return [(p, next(each)) if _KANJI.match(p) else (p, "") for p in parts]


def _either(text: str, lemma: str) -> list[tuple[str, str]] | None:
    """開いた, of 開く, is あいた or ひらいた: 開 «あ, ひら», いた."""
    end = max((m.end() for m in _KANJI.finditer(lemma)), default=0)
    if lemma not in _SEVERAL or text[:end] != lemma[:end]:
        return None
    return [(text[:end], ", ".join(r[:len(r) - len(lemma) + end] for r in _SEVERAL[lemma].split(", "))), (text[end:], "")]


def _line(text: str) -> list[tuple[str, str]]:
    """A whole line, with what people say where the tokenizer gives another thing."""
    out, at, i = [], 0, 0
    pieces = [(said.strip(), read, lemma) for said, read, lemma in _pieces(text) if said.strip()]
    while i < len(pieces):
        said, read, lemma = pieces[i]
        known, n = None, 1
        for many in range(min(8, len(pieces) - i), 0, -1):
            together = "".join(p[0] for p in pieces[i:i + many])
            # a number alone, of one piece: 一 can be «hito», and the splitter saw what follows
            known = over(together, _USUAL[together]) if together in _USUAL else (
                japanese_numbers.read(together) if many > 1 or not read else None)
            if known:
                said, n = together, many
                break
        start = text.find(said, at)
        if start < 0:
            return [(text, "")]
        after = text[start + len(said):]
        if said == "何" and not _KANJI.match(after):        # 何人, 何回: there it is right
            read = _what(said + after)
        if said == "一日" and text[:start].endswith("月"):
            known = [(said, "ついたち")]
        out += [(text[at:start], ""), *(known or _either(said, lemma) or over(said, "" if _KANJI.search(read) else read))]
        at, i = start + len(said), i + n
    return [*out, (text[at:], "")]


def written(parts: list[tuple[str, str]], bold: tuple[int, int] | None = None) -> str:
    """For a field that Anki shows with {{furigana:…}}, with that stretch of the text in bold."""
    def plain(s: str) -> str:
        # what is in brackets in the line isn't a reading
        return html.escape(s, quote=False).replace("[", "&#91;").replace("]", "&#93;")
    a, b = bold or (-1, -1)
    out, at, inside = [], 0, False
    for text, kana in parts:
        cuts = [0, len(text)] if kana else sorted({0, *(c - at for c in (a, b) if 0 < c - at < len(text)), len(text)})
        for start, end in zip(cuts, cuts[1:], strict=False):
            if start == end:
                continue
            within = at + start < b and at + end > a
            if within != inside:
                out.append("<b>" if within else "</b>")
                inside = within
            # the space says where what goes under the reading begins: Anki takes it away
            out.append(f" {plain(text[start:end])}[{kana}]" if kana and " " not in text else plain(text[start:end]))
        at += len(text)
    return "".join([*out, "</b>" if inside else ""]).removeprefix(" " if parts and next((k for t, k in parts if t), "") else "")


def card(c: dict) -> dict[str, str]:
    """The fields of an Anki card with the readings, or "" in the ones that need none."""
    word, sentence = (c.get("paraula") or c.get("lema") or "").strip(), c.get("frase") or ""
    with languages.held("ja"):           # the card can be from before changing language
        parts = _either(word, c.get("lema") or "") or over(word, kana(word, sentence))
        line = _line(sentence)
    bold = notetypes.where(sentence, word) if c.get("kind") == "sentence" else None
    return {"Lectura": written(parts) if any(k for _, k in parts) else "",
            "FraseLectura": written(line, bold) if any(k for _, k in line) else ""}


def on_card(c: dict) -> dict[str, str]:
    """The same, for whatever language: nothing if it has none. A card never waits for this."""
    if not languages.PROFILES.get(c.get("language") or "", {}).get("readings"):
        return {}
    try:
        return card(c)
    except Exception as e:               # noqa: BLE001
        logging.getLogger("nlp").warning("no readings for a card: %s", e)
        return {"Lectura": "", "FraseLectura": ""}

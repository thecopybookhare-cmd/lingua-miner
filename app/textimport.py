"""Import text (.txt, .epub, or pasted) as a reading session.

A book is turned into the same segment structure as a subtitle, so everything
that already exists (tokenising, word statuses, i+1 recommendation, dictionary
popup, cards to Anki) works without touching it. The only difference is that
there are no times: `start`/`end` carry the sentence index so that ordering and
indexing stay the same as always.

No new dependencies: an .epub is a zip of XHTML and the stdlib has both pieces
(`zipfile`, `html.parser`).
"""
import html
import html.parser
import re
import unicodedata
import zipfile
from pathlib import Path

MAX_CHARS = 2_000_000        # ~1,400 pages; above that the browser struggles
MAX_FILE = 50_000_000        # read from each file of an .epub: a zip of a few MB
                             # can hold many GB

# End of sentence: Western and CJK punctuation. The full stop after an initial
# ("J. R. R. Tolkien") or an abbreviation shouldn't split, so what follows has to
# start with a capital or a CJK character and what precedes must not be a single
# letter.
#
# The dialogue dash counts as a valid start: in Spanish and Catalan novels
# («—No vinc —va dir ell. —Per què no?») what follows the full stop is a dash,
# not a capital, and without this the whole chapter came out as one sentence.
_APERTURA = "—–\\-«»\"'“”„‘’‚‹›¿¡("
# A quote that closes goes with the sentence it closes. With a space before, as in French
# (« Viens ! » dit-il), it is told from the one that opens in German (»Komm!«) by what
# comes after: another space, or the end. Then the sentence may end after it.
_SIGUE = (rf"(?!\s+[»”›](?:[\s.,;:!?)]|$))"
          rf"(?=\s+[{_APERTURA}]|\s+[^\Wa-zà-öø-ÿ\d_]|\s*$)")
_FIN = "[.!?…。！？]"
# In Japanese and Chinese there are no capitals to tell whether the sentence goes on after
# the quote (「…。」と言った): it only ends there if another one opens.
_CIERRE_CJK = "[」』”’）]"
_ABRE_CJK = "[「『“‘（]"
_SENT = re.compile(
    rf"(?<={_FIN}){_SIGUE}|(?<={_FIN}\s[»”›]){_SIGUE}|(?<={_FIN}\s[»”›]\s[»”›]){_SIGUE}"
    rf"|(?<=[。！？])(?![。！？]{{0,3}}{_CIERRE_CJK})"
    rf"|(?<=[。！？]{_CIERRE_CJK})(?={_ABRE_CJK})|(?<=[。！？]{_CIERRE_CJK}{{2}})(?={_ABRE_CJK})",
    re.UNICODE)
# These don't end a sentence: a lone initial ("J.") or a common abbreviation.
# The list is short on purpose: treating any short word as an abbreviation would
# wrongly split "Sí. Vamos.", and that shows more than a stray "EE. UU.". It
# covers what is frequent in the languages the app supports.
_ABREV = ("ee|uu|sr|sra|srta|dr|dra|prof|av|avda|núm|num|pág|pag|cap|vol|"
          "etc|ej|pp|ss|st|mr|mrs|ms|jr|vs|no|nº|art|fig|máx|mín")
_INICIAL = re.compile(
    rf"(?:^|\s)(?:[^\W\d_]|{_ABREV})\.\s*$", re.UNICODE | re.IGNORECASE)


class _Text(html.parser.HTMLParser):
    """Visible text of an XHTML, with a paragraph break at block elements."""

    _SALTO = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr"}
    _MUDO = {"script", "style", "head", "title"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.trozos: list[str] = []
        self._saltar = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._MUDO:
            self._saltar += 1
        elif tag in self._SALTO:
            self.trozos.append("\n")

    def handle_endtag(self, tag):
        if tag in self._MUDO and self._saltar:
            self._saltar -= 1
        elif tag in self._SALTO:
            self.trozos.append("\n")

    def handle_data(self, data):
        if not self._saltar:
            self.trozos.append(data)

    def texto(self) -> str:
        return "".join(self.trozos)


def _read(z: zipfile.ZipFile, name: str) -> str:
    with z.open(name) as f:
        return f.read(MAX_FILE).decode("utf-8", "replace")


def _epub_text(path: Path) -> str:
    """Chapters of an .epub, in spine order.

    The spine is read, not the zip order: inside the file the chapters can be in
    any order, and reading them as they come jumbles the book.
    """
    with zipfile.ZipFile(path) as z:
        nombres = z.namelist()
        opf = next((n for n in nombres if n.endswith(".opf")), None)
        orden: list[str] = []
        if opf:
            raw = _read(z, opf)
            base = opf.rsplit("/", 1)[0] + "/" if "/" in opf else ""
            ids = dict(re.findall(r'<item\b[^>]*id="([^"]+)"[^>]*href="([^"]+)"', raw))
            ids.update({i: h for h, i in re.findall(
                r'<item\b[^>]*href="([^"]+)"[^>]*id="([^"]+)"', raw)})
            for idref in re.findall(r'<itemref[^>]*idref="([^"]+)"', raw):
                href = ids.get(idref)
                if href:
                    from urllib.parse import unquote
                    orden.append(base + unquote(href.split("#")[0]))
        if not orden:            # no readable opf: all the (x)html, by name
            orden = sorted(n for n in nombres
                           if n.lower().endswith((".xhtml", ".html", ".htm")))
        partes, total = [], 0
        for n in orden:
            if n not in nombres:
                continue
            p = _Text()
            p.feed(_read(z, n))
            partes.append(p.texto())
            total += len(partes[-1])
            if total > MAX_CHARS:        # to_segments drops the rest anyway
                break
        return "\n\n".join(partes)


def read_text(path: Path) -> str:
    """Plain text of a .txt or .epub."""
    if path.suffix.lower() == ".epub":
        return _epub_text(path)
    raw = path.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def split_sentences(text: str) -> list[str]:
    """Just the sentences, without the paragraph mark. See `split_paragraphs`."""
    return [f for f, _ in split_paragraphs(text)]


def split_paragraphs(text: str) -> list[tuple[str, int]]:
    """(sentence, paragraph no.).

    The paragraph matters so that the reader reads like a book: without it, each
    sentence falls on its own line and what comes out is a list of subtitles.
    """
    fuera: list[tuple[str, int]] = []
    for np, parrafo in enumerate(re.split(r"\n\s*\n+", text)):
        parrafo = " ".join(parrafo.split())
        if not parrafo:
            continue
        acum = ""
        for trozo in _SENT.split(parrafo):
            if not trozo:
                continue
            acum += trozo
            # "J. R. R." doesn't end a sentence: the lone initial stays open
            if acum.strip() and not _INICIAL.search(acum):
                fuera.append((acum.strip(), np))
                acum = ""
        if acum.strip():
            fuera.append((acum.strip(), np))
    return fuera


def to_segments(text: str) -> list[dict]:
    """Sentences in the same format as a subtitle.

    `start`/`end` carry the index, not a time: it keeps the ordering and
    indexing that all the code already uses without inventing a second path.
    """
    frases = split_paragraphs(text[:MAX_CHARS])
    return [{"start": float(i), "end": float(i + 1), "text": f, "text_es": "",
             "para": np}
            for i, (f, np) in enumerate(frases)]


def title_from(path: Path, text: str, original: str | None = None) -> str:
    """Title of the book: the epub's if it has one, otherwise the file name.

    `original` is the name the user uploaded: the file on disk has a random
    prefix so as not to overwrite others, and that prefix mustn't be seen.
    """
    if path.suffix.lower() == ".epub":
        try:
            with zipfile.ZipFile(path) as z:
                opf = next((n for n in z.namelist() if n.endswith(".opf")), None)
                if opf:
                    raw = _read(z, opf)
                    m = re.search(r"<dc:title[^>]*>([^<]+)</dc:title>", raw)
                    if m and m.group(1).strip():
                        return html.unescape(m.group(1)).strip()[:120]
        except Exception:
            pass
    del text
    return Path(original or path.name).stem[:120]


# ---------- a text that is pasted ----------

# What isn't seen but splits a word for the dictionary: where a long word may be cut,
# marks of the direction of the text, the place of a picture. The two joiners only go
# between letters: an emoji may need them.
_UNSEEN = re.compile(
    "[\x00-\x08\x0e-\x1f\x7f\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff\ufffc]"
    r"|(?<=[^\W\d_])[\u200c\u200d](?=[^\W\d_])")
_LOOSE_ACCENT = re.compile("\\w[\u0300-\u036f\u3099\u309a]+")
# «[12]», «[1],[2]», «[note 3]». Only right after what they are about: with a space
# before («in case [3]») it may be part of the sentence.
_NOTE = r"\[(?:[^\W\d_]{1,5}\.?\s)?[1-9]\d{0,2}(?:[,–-]\s?\d{1,3})*\]"
_NOTES = re.compile(rf"(?<=[^\s\[]){_NOTE}(?:[,\s]?{_NOTE})*")
# Dashes stay: they are how somebody speaks in a novel. «*» may separate two scenes.
_BULLET = re.compile(
    r"^[^\S\n]*(?:[•‣⁃∙◦▪▫●○■□·](?:[^\S\n]+|$)|[•・][^\S\n]*|\*[^\S\n]+(?!\*))", re.M)
_ENDS = re.compile("[.!?…。！？][»”’\"')\\]」』]*$")
_CUT_CJK = re.compile("(?<=[\u3001-\u30ff\u3400-\u9fff])\n(?=[\u3001-\u30ff\u3400-\u9fff])")


def clean_pasted(text: str) -> str:
    """What is copied from a page or a document, without what gets in the way of reading
    it, and with a blank line between paragraphs, like the files."""
    text = _UNSEEN.sub("", re.sub("\r\n?|[\x0b\x0c\x85\u2028\u2029]", "\n", text))
    text = _LOOSE_ACCENT.sub(lambda m: unicodedata.normalize("NFC", m[0]), text)
    # what goes after a bullet is a paragraph of its own
    return _paragraphs(_BULLET.sub("\n", _NOTES.sub("", text)))


def _paragraphs(text: str) -> str:
    """Which line breaks end a paragraph.

    From Word or Google Docs each paragraph comes in one line, however long. From a PDF or
    an e-mail the lines are cut to a width: there, one that is almost as long as the
    longest and stops in mid sentence goes on in the next. Verses and headlines are like
    that too, but they start with a capital.
    """
    lines = [x.strip() for x in text.split("\n")]
    width = max(map(len, lines))
    cut = {i for i, (x, after) in enumerate(zip(lines, lines[1:], strict=False))
           if after and len(x) > width * 0.75 and not _ENDS.search(x)}
    if not 40 <= width <= 120 or sum(lines[i + 1][0].isupper() for i in cut) * 2 > len(cut):
        cut = set()
    text = "".join(x + ("\n" if i in cut else "\n\n") for i, x in enumerate(lines))
    return _CUT_CJK.sub("", re.sub("\n{3,}", "\n\n", text).strip())


def title_of(text: str) -> str:
    """For a text that comes without a title: its first sentence, cut between words."""
    first = split_sentences(text[:1000])[0]
    if len(first) <= 80:
        return first
    head = first[:81].rpartition(" ")[0]
    return (head if len(head) > 40 else first[:80]).rstrip(" ,;:") + "…"

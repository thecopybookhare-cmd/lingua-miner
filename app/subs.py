import html
import re
import xml.etree.ElementTree as ET
from bisect import bisect_left

_TS = re.compile(
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->\s*"
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})")
_TAG = re.compile(r"<[^>]+>")
# «&nbsp;», «&amp;», «&#39;»: only with their semicolon («AT&T» is just that)
_ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z]\w*);")
# «{\an8}», «{\i1}»: how a line is shown, in an .ass and in some .srt
_CODES = re.compile(r"\{\\[^{}]*\}")
# «some|of you»: how MicroDVD parts the lines, left there by whoever converted it. In
# front or alone it is an «I» that a scanner read wrong
_BAR = re.compile(r"(?<=[^\s|])\|\s*")
_MARKS = re.compile("[\u00ad\u200b\u200e\u200f\ufeff]")   # invisible: soft hyphen, text direction, zero width
# Annotations in subtitles for the deaf: who is speaking or from where
# («(Handy)», «(Lisa, rufend)»), sounds («* leises Schmatzen *», «[Musik]»,
# «♪ … ♪»). They aren't dialogue: they showed up underlined as new words, got
# translated with the sentence and could be mined.
_ANNOT = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|([*♪#])[^*♪#\n]*\1")
_DASHES = re.compile(r"^(?:\s*[-–—]\s*)+|(?:\s*[-–—]\s*)+$")


def strip_annotations(text: str) -> str:
    """The dialogue without annotations: «(Handy) "Nur 19 Euro." * Er lacht. *» →
    «"Nur 19 Euro."». Also removes the dash left dangling."""
    t = " ".join(_ANNOT.sub(" ", text).split())
    t = re.sub(r"(?:\s*[-–—]\s*){2,}", " - ", t)      # «- (Lisa) -» → «-»
    return _DASHES.sub("", t).strip()


_NOTES = re.compile("[♪♫♩♬]")
_SUNG = 8        # fewer songs than this say nothing about the film


def _dialogue(segs: list[dict]) -> list[dict]:
    """The lines without annotations, and without the ones left empty. Songs are
    among what is left out, unless most of the lines are songs (a music video, a
    sung film): without them there would be nothing to read."""
    clean = [{**s, "text": strip_annotations(s["text"])} for s in segs]
    sung = sum(1 for s, c in zip(segs, clean, strict=True) if not c["text"] and _NOTES.search(s["text"]))
    if sung >= _SUNG and sung > sum(1 for c in clean if c["text"]):
        clean = [{**s, "text": strip_annotations(_NOTES.sub(" ", s["text"]))} for s in segs]
    return [c for c in clean if c["text"]]


def one_by_one(segs: list[dict]) -> list[dict]:
    """Rolling captions, like YouTube's automatic ones: each line stays on screen while
    the next one is being said, so nearly all of them end about two seconds after the
    next one starts. The line playing was then the old one, and they all came late.
    Here each ends where the next one starts. Two people who talk at once now and then
    are something else, and keep their times. segs: in time order."""
    starts = [s["start"] for s in segs] + [float("inf")]
    # the next one, not another that starts together with it
    after = [starts[bisect_left(starts, s["start"] + 0.3)] for s in segs]
    rolling = sum(1 for s, t in zip(segs, after, strict=True) if s["end"] > t + 0.1)
    if rolling < 3 or rolling * 2 < len(segs):
        return segs
    return [{**s, "end": min(s["end"], t)} for s, t in zip(segs, after, strict=True)]


def _plain(line: str) -> str:
    """A line of a subtitle file as it is read: without tags, and with the entities
    turned into what they stand for."""
    text = _ENTITY.sub(lambda m: html.unescape(m.group()), _TAG.sub("", _CODES.sub("", line)))
    return _BAR.sub(" ", _MARKS.sub("", text)).strip()


# What files that aren't UTF-8 are written in, by the language they are in: the encoding
# Windows used there. The others, the one of western Europe, like the layer over a page
# (webText, in embed-web.js).
_WINDOWS = {"ru": ("cp1251",), "ja": ("cp932",), "ko": ("cp949",),
            "zh": ("gb18030", "big5hkscs"), "yue": ("big5hkscs", "gb18030")}
# Mainland China and Taiwan each had their own, and what is in one can nearly always be
# read in the other, as characters nobody uses: these are in any conversation.
_EVERYDAY = "的是不我一有在人了他你這这個个們们來来說说會会嗎吗沒没好就係唔"


def read_text(raw: bytes, lang: str) -> str:
    """The text of a subtitle file, whatever its encoding. If it can't be told, the times
    and the plain letters can still be read, as in any of them."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    text = raw.decode("utf-8-sig", errors="replace")
    lost = text.count("\ufffd")
    # with more letters that are right than wrong it is UTF-8, only damaged. Those of the
    # East have three bytes there: two that fit are a coincidence
    last = "\u07ff" if lang in ("zh", "yue", "ja", "ko") else "\x7f"
    if lost <= sum(c > last for c in text) - lost:
        return text
    old = min((raw.decode(e, errors="replace") for e in _WINDOWS.get(lang, ("cp1252",))),
              key=lambda t: (-sum(t.count(c) for c in _EVERYDAY), t.count("\ufffd")))
    return old if old.count("\ufffd") < lost else text


def _secs(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_subtitles(text: str) -> list[dict]:
    """Parse SRT or WebVTT into [{start, end, text}]. Strips markup tags.

    What comes after a blank line isn't text of the previous cue: it is either
    the identifier of the next one (in WebVTT it can be anything, «sub9», not
    just the SRT number) or a NOTE block. It used to be appended to the previous
    sentence: «… gegrillt!" sub9».
    """
    segs = []
    cur = None
    held: list[str] = []       # lines after a blank, waiting to find out what they are
    after_blank = False
    for line in text.splitlines():
        m = _TS.search(line)
        if m:
            held = []          # they were this cue's identifier
            if cur and cur["text"]:
                segs.append(cur)
            g = m.groups()
            cur = {"start": _secs(*g[:4]), "end": _secs(*g[4:]), "text": ""}
            after_blank = False
            continue
        clean = _plain(line)
        if not line.strip():
            held = []          # a standalone block (NOTE, STYLE…): drop it
            after_blank = True
            continue
        if cur is None or not clean or clean.isdigit():
            after_blank = False
            continue
        if (after_blank or held) and cur["text"]:
            # after a blank, text or the next cue's identifier? The line after tells:
            # if it is a time, it was the identifier
            if held:
                held.append(clean)
            else:
                held = [clean]
            after_blank = False
            continue
        cur["text"] = (cur["text"] + " " + clean).strip()
        after_blank = False
    if cur and cur["text"]:
        segs.append(cur)
    out = _dialogue(segs)
    # some files have the on-screen captions first and the dialogue after: "next"
    # and "previous" go by list order, so the list is in time order
    out.sort(key=lambda x: x["start"])
    return one_by_one(out)


# ---------- ASS: what many films carry inside ----------
# Dialogue: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
_EVENT = re.compile(r"Dialogue:[^,]*,\s*(\d+):(\d+):(\d+)\.(\d\d),\s*(\d+):(\d+):(\d+)\.(\d\d),(?:[^,]*,){6}(.*)")
_BRACES = re.compile(r"\{[^{}]*\}")
# from «{\p1}» to «{\p0}» it isn't text but the strokes of a drawing: «m 0 0 l 100 0»
_DRAWN = re.compile(r"\{[^{}]*\\p[1-9][^{}]*\}.*?(?=\{[^{}]*\\p0[^{}]*\}|$)")


def parse_ass(text: str) -> list[dict]:
    """ASS or SSA as ffmpeg writes it → [{start, end, text}], like parse_subtitles, without
    what it draws nor how each word is sung."""
    segs = []
    for line in text.splitlines():
        if not (m := _EVENT.match(line)):
            continue
        said = _BRACES.sub("", _DRAWN.sub("", m[9]))
        said = " ".join(_plain(re.sub(r"\\[Nnh]", " ", said)).split())
        if said:
            start, end = (_secs(*g[:3], int(g[3]) * 10) for g in (m.groups()[:4], m.groups()[4:8]))
            segs.append({"start": start, "end": end, "text": said})
    # a sign can come in several layers, or be an event for each frame it moves
    return one_by_one(_dialogue(merge_split_cues(segs)))


# the files a person can have with subtitles, apart from the video
FILES = (".srt", ".vtt", ".ass", ".ssa")


def read_file(raw: bytes, name: str, lang: str) -> list[dict]:
    """The lines of one of them, or of a track that media.py took out of a video."""
    text = read_text(raw, lang)
    return (parse_ass if name.lower().endswith((".ass", ".ssa")) else parse_subtitles)(text)


# ---------- TTML: what the Netflix player reads (dfxp, imsc, simplesdh) ----------
_CLOCK = re.compile(r"^(\d+):(\d{1,2}):(\d{1,2})(?:([.:])(\d+))?$")
_OFFSET = re.compile(r"^(\d+(?:\.\d+)?)(h|ms|m|s|f|t)$")


def _local(name: str) -> str:
    """«{http://www.w3.org/ns/ttml#styling}ruby» → «ruby»: the namespace changes
    from one profile to another, the names don't."""
    return name.rsplit("}", 1)[-1]


def _attr(el, name: str) -> str:
    return next((v for k, v in el.attrib.items() if _local(k) == name), "")


def _ttml_time(value: str, fps: float, tick: float) -> float | None:
    value = (value or "").strip()
    m = _CLOCK.match(value)
    if m:
        secs = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        if m[4] == ":":
            return secs + int(m[5]) / fps
        return secs + float(f"0.{m[5] or 0}")
    m = _OFFSET.match(value)
    if not m:
        return None
    unit = {"h": 3600, "m": 60, "s": 1, "ms": 0.001, "f": 1 / fps, "t": 1 / tick}
    return float(m[1]) * unit[m[2]]


def _rate(root, name: str, default: float) -> float:
    try:
        return float(_attr(root, name)) or default
    except ValueError:
        return default


def parse_ttml(text: str) -> list[dict]:
    """TTML → [{start, end, text}], like parse_subtitles. [] if it isn't one.

    Two people speaking at once come as two paragraphs with the same times: here
    they are one line, which is how they are seen and how they are studied. The
    reading over Japanese characters (ruby) is left out: it would say each word
    twice."""
    # a subtitle file declares no entities: one that does is not a subtitle file
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        return []
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError:
        return []
    if _local(root.tag) != "tt":
        return []
    fps = _rate(root, "frameRate", 30.0)
    tick = _rate(root, "tickRate", fps)
    readings = {_attr(el, "id") for el in root.iter()
                if _local(el.tag) == "style" and _attr(el, "ruby").startswith("text")}

    def words(el) -> str:
        if _local(el.tag) == "br":
            return " "
        if _attr(el, "ruby").startswith("text") or readings & set(_attr(el, "style").split()):
            return ""
        return (el.text or "") + "".join(words(c) + (c.tail or "") for c in el)

    lines: dict[tuple[float, float], list[str]] = {}
    for p in root.iter():
        if _local(p.tag) != "p":
            continue
        start = _ttml_time(_attr(p, "begin"), fps, tick)
        end = _ttml_time(_attr(p, "end"), fps, tick)
        dur = _ttml_time(_attr(p, "dur"), fps, tick)
        if end is None and start is not None and dur is not None:
            end = start + dur
        if start is None or end is None:
            continue
        lines.setdefault((round(start, 3), round(end, 3)), []).append(" ".join(words(p).split()))
    return one_by_one(_dialogue([{"start": a, "end": b, "text": " ".join(t)} for (a, b), t in sorted(lines.items())]))


def merge_split_cues(segs: list[dict]) -> list[dict]:
    """Chunked subtitles (HLS): a sentence that crosses the cut between two
    chunks arrives in both, with its time trimmed in each. They are sorted and
    adjacent repeats are merged."""
    out: list[dict] = []
    for s in sorted(segs, key=lambda x: (x["start"], x["end"])):
        if out and s["text"] == out[-1]["text"] and s["start"] <= out[-1]["end"] + 0.5:
            out[-1]["end"] = max(out[-1]["end"], s["end"])
            continue
        out.append(dict(s))
    return out


def _strip_overlap(prev: str, cur: str) -> str:
    """Removes from the start of `cur` the longest suffix of `prev` that prefixes it."""
    for k in range(min(len(prev), len(cur)), 3, -1):
        if prev[-k:] == cur[:k]:
            return cur[k:].strip()
    return cur


def clean_auto(segs: list[dict]) -> list[dict]:
    """YouTube automatic subtitles: each cue repeats the previous line (rolling
    window). Merges identical cues and trims the overlap so that each sentence
    appears only once."""
    out: list[dict] = []
    prev_full = ""
    for s in segs:
        text = " ".join((s.get("text") or "").split())
        if not text:
            continue
        if out and text == prev_full:
            out[-1]["end"] = max(out[-1]["end"], s["end"])
            continue
        shown = _strip_overlap(prev_full, text) if prev_full else text
        prev_full = text
        if not shown:
            if out:
                out[-1]["end"] = max(out[-1]["end"], s["end"])
            continue
        out.append({**s, "text": shown})
    return out

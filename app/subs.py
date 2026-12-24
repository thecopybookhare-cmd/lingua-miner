import re

_TS = re.compile(
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->\s*"
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})")
_TAG = re.compile(r"<[^>]+>")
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
        clean = _TAG.sub("", line).strip()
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
    out = []
    for x in segs:
        x["text"] = strip_annotations(x["text"])
        if x["text"]:
            out.append(x)
    # some files have the on-screen captions first and the dialogue after: "next"
    # and "previous" go by list order, so the list is in time order
    out.sort(key=lambda x: x["start"])
    return out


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

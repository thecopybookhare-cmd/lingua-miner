"""Where Whisper hears a film that is playing on some page of the web.

The page's own player has already asked for the film, so its addresses are known: the
extension brings them when the person asks for a transcription. They are only used for
that and never saved, since they can carry the person's session. From them comes the
lightest thing that sounds; if there is nothing, yt-dlp's turn with the page's address.
ffmpeg does the asking, except for the films in pieces it can't follow (`Pieces`).

A protected film (DRM) is not touched: `Protected`, and the app says so."""
import re
from itertools import pairwise
from math import ceil
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

from . import media

MOST = 6                                  # addresses looked at per film
MANY = 20_000                             # pieces: eleven hours, of two seconds
HEAVY = 64_000_000                        # bytes of a piece
_ATTR = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^",]*)')
_SOUND = re.compile(r"mp4a|ac-3|ec-3|opus|flac|vorbis|mp3", re.I)


# ffmpeg refuses an HLS piece whose name ends in anything else
_ORDINARY = re.compile(r"\.(aac|ac3|ec3|mp3|m4a|m4s|m4v|mp4|cmfa|cmfv|fmp4|ts|mpegts|ogg|wav)$", re.I)


class Protected(Exception):
    """The film has DRM."""


class Pieces(media.Remote):
    """A film in pieces that ffmpeg can't follow: DASH, which it may have been built
    without, and lists whose pieces have odd names. first: what goes in front of any of
    them, or None; pieces: [(address, range, start, seconds)]."""

    def __new__(cls, url, headers, first, pieces, public):
        self = super().__new__(cls, url, headers)
        self.first, self.pieces, self.public = first, pieces, public
        return self

    def save(self, out: Path, start: float, length: float) -> float:
        """Writes to `out` the pieces of that stretch (length 0: up to the end), one
        after another, as the player does. Returns the second the file starts at."""
        import requests
        wanted = [p for p in self.pieces if p[2] + p[3] > start and (not length or p[2] < start + length)]
        if not wanted:
            raise OSError("no pieces there")
        with requests.Session() as session, open(out, "wb") as f:
            for url, part in [self.first] * bool(self.first) + [p[:2] for p in wanted]:
                size = 0
                for data in _bytes(url, self.headers | ({"Range": f"bytes={part}"} if part else {}), self.public, session):
                    size += len(data)
                    if size > HEAVY:
                        raise OSError("too large for a piece")
                    f.write(data)
        return wanted[0][2]


def _attrs(line: str) -> dict:
    return {k: v.strip('"') for k, v in _ATTR.findall(line.split(":", 1)[-1])}


def _same_lang(have: str, want: str) -> bool:
    return have.lower().split("-")[0] == want


def _check_hls(text: str):
    """AES-128 with its key at hand is how plenty of open sites send their video; the
    rest of the methods, or a key that belongs to a protection system, is DRM."""
    for line in text.splitlines():
        if line.startswith(("#EXT-X-KEY:", "#EXT-X-SESSION-KEY:")):
            a = _attrs(line)
            if (a.get("METHOD", "NONE") not in ("NONE", "AES-128")
                    or a.get("KEYFORMAT", "identity") != "identity"):
                raise Protected


def _from_hls(text: str, base: str, lang: str) -> str:
    """The address to hear: of a list of versions, the audio in `lang` or the lightest
    version with sound; the list of a film, as it is."""
    if "#EXT-X-STREAM-INF" not in text:
        return base
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    tracks = [a for a in (_attrs(ln) for ln in lines if ln.startswith("#EXT-X-MEDIA:"))
              if a.get("TYPE") == "AUDIO" and a.get("URI")]
    if tracks:
        # without the one that describes the picture for the blind
        best = max(tracks, key=lambda a: ("describes-video" not in a.get("CHARACTERISTICS", ""),
                                          _same_lang(a.get("LANGUAGE", ""), lang), a.get("DEFAULT") == "YES"))
        return urljoin(base, best["URI"])
    versions = []
    for i, ln in enumerate(lines[:-1]):
        if ln.startswith("#EXT-X-STREAM-INF:") and not lines[i + 1].startswith("#"):
            a = _attrs(ln)
            mute = bool(a.get("CODECS")) and not _SOUND.search(a["CODECS"])
            rate = a.get("BANDWIDTH", "")
            versions.append((mute, int(rate) if rate.isdigit() else 0, lines[i + 1]))
    return urljoin(base, min(versions)[2]) if versions else ""


def _hls_pieces(text: str, base: str) -> tuple | None:
    """(first, pieces) of a film's list; None if it isn't as simple as that."""
    if "#EXT-X-ENDLIST" not in text or re.search(r"#EXT-X-KEY:.*METHOD=(?!NONE)", text):
        return None
    first, pieces, secs, part, at, ends = [], [], 0.0, None, 0.0, {}

    def span(said: str, url: str) -> str:
        size, _, begins = said.partition("@")
        begins = int(begins) if begins else ends.get(url, 0)
        ends[url] = begins + int(size)
        return f"{begins}-{ends[url] - 1}"
    try:
        for line in (ln.strip() for ln in text.splitlines()):
            if line.startswith("#EXT-X-MAP:"):
                a = _attrs(line)
                url = urljoin(base, a["URI"])
                first.append((url, span(a["BYTERANGE"], url) if a.get("BYTERANGE") else None))
            elif line.startswith("#EXTINF:"):
                secs = float(line[8:].split(",")[0])
            elif line.startswith("#EXT-X-BYTERANGE:"):
                part = line[17:]
            elif line and not line.startswith("#"):
                url = urljoin(base, line)
                pieces.append((url, span(part, url) if part else None, at, secs))
                at, part = at + secs, None
    except (KeyError, ValueError):
        return None
    if not pieces or len(pieces) > MANY or len(set(first)) > 1:
        return None
    return (first[0] if first else None), pieces


def _seconds(said: str) -> float:
    """PT1H2M3.5S"""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?", said or "")
    return sum(float(n or 0) * k for n, k in zip(m.groups(), (86400, 3600, 60, 1), strict=True)) if m else 0.0


def _dash_pieces(root, period, group, r, base: str) -> tuple | None:
    """(first, pieces) of a DASH version. What it doesn't say, its group or the period do."""
    levels = [x for x in (r, group, period) if x is not None]

    def said(tag: str) -> dict:
        found = {}
        for x in reversed(levels):
            for t in x.findall("{*}" + tag):
                found |= t.attrib
        return found
    names = {"RepresentationID": r.get("id", ""), "Bandwidth": r.get("bandwidth", "0")}

    def name(pattern: str, **more) -> str:
        def put(m):
            v = (names | more).get(m[1])
            return "$" if not m[1] else m[0] if v is None else f"{int(v):0{int(m[2])}d}" if m[2] else str(v)
        return urljoin(base, re.sub(r"\$(\w*)(?:%0?(\d+)d)?\$", put, pattern))
    whole = _seconds(period.get("duration")) or _seconds(root.get("mediaPresentationDuration"))
    kind = "SegmentTemplate" if said("SegmentTemplate") else "SegmentList"
    a = said(kind)
    scale, each = float(a.get("timescale") or 1), float(a.get("duration") or 0)
    if not a or not whole or scale <= 0:
        return None
    if kind == "SegmentList":
        lst = next((x.find("{*}SegmentList") for x in levels if x.find("{*}SegmentList") is not None), None)
        init, files = lst.find("{*}Initialization"), lst.findall("{*}SegmentURL")
        first = None if init is None else (urljoin(base, init.get("sourceURL", "")), init.get("range"))
        if not each or len(files) > MANY:
            return None
        return first, [(urljoin(base, x.get("media", "")), x.get("mediaRange"), i * each / scale, each / scale)
                       for i, x in enumerate(files)]
    first = (name(a["initialization"]), None) if a.get("initialization") else None
    number, zero = int(a.get("startNumber") or 1), float(a.get("presentationTimeOffset") or 0)
    line = next((x.find("{*}SegmentTemplate/{*}SegmentTimeline") for x in levels
                 if x.find("{*}SegmentTemplate/{*}SegmentTimeline") is not None), None)
    times = []                            # [(t, d)], in the film's own units
    if line is not None:
        stretches = [dict(x.attrib) for x in line.findall("{*}S")]
        t = 0
        for s, after in pairwise([*stretches, {}]):
            t, d, again = int(s.get("t", t)), int(s.get("d", 0)), int(s.get("r", 0))
            if d <= 0:
                return None
            if again < 0:                 # up to the next one, or the end
                again = ceil((float(after["t"]) if "t" in after else whole * scale + zero) / d - t / d) - 1
            if len(times) + again > MANY:
                return None
            times += [(t + i * d, d) for i in range(again + 1)]
            t += (again + 1) * d
    elif each > 0 and whole * scale / each <= MANY:
        times = [(int(i * each + zero), each) for i in range(ceil(whole * scale / each))]
    if not times or "media" not in a:
        return None
    return first, [(name(a["media"], Number=number + i, Time=t), None, (t - zero) / scale, d / scale)
                   for i, (t, d) in enumerate(times)]


def _from_dash(text: str, base: str, lang: str) -> str | tuple:
    """The address of the audio, or its pieces: (first, pieces)."""
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        return ""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return ""
    if root.find(".//{*}ContentProtection") is not None:
        raise Protected
    periods = root.findall("{*}Period")
    if root.get("type") == "dynamic" or len(periods) != 1:      # live, or with others in between
        return ""
    period, found = periods[0], []
    for group in period.findall("{*}AdaptationSet"):
        roles = {x.get("value") for x in group.findall("{*}Role")}
        aside = group.find("{*}Accessibility") is not None or bool(roles & {"commentary", "description"})
        for r in group.findall("{*}Representation"):
            kind = f'{group.get("contentType", "")} {group.get("mimeType", "")} {r.get("mimeType", "")}'
            if "audio" in kind:
                rate = r.get("bandwidth", "")
                found.append((aside, not _same_lang(group.get("lang", ""), lang),
                              int(rate) if rate.isdigit() else 0, len(found), group, r))
    if not found:
        return ""
    *_, group, r = min(found)
    for x in (root, period, group, r):
        base = urljoin(base, (x.findtext("{*}BaseURL") or "").strip())
    try:
        pieces = _dash_pieces(root, period, group, r, base)
    except (ValueError, ZeroDivisionError):
        return ""
    return pieces or (base if r.findtext("{*}BaseURL") else "")


def _open(url: str, headers: dict, public, session):
    """The answer of an address. By hand: a redirect may lead somewhere else."""
    for _ in range(4):
        r = session.get(url, timeout=15, headers=headers, stream=True, allow_redirects=False)
        if not r.is_redirect:
            return r
        r.close()
        url = urljoin(url, r.headers["location"])
        if not public(url):
            break
    raise OSError("it leads somewhere else")


def _get(url: str, headers: dict, public) -> str | None:
    import requests
    try:
        with _open(url, headers, public, requests) as r:
            return r.raw.read(3_000_000, decode_content=True).decode("utf-8", errors="replace") if r.ok else None
    except OSError:                       # requests' own ones too
        return None


def _bytes(url: str, headers: dict, public, session):
    with _open(url, headers, public, session) as r:
        r.raise_for_status()
        if "Range" in headers and r.status_code != 206:
            raise OSError("it gave the whole file instead of a piece")
        yield from r.iter_content(65536)


def sources(addresses: list, page: str, agent: str, lang: str, *, public, get=None) -> list[media.Remote]:
    """What ffmpeg can listen to, best first. `public(url)`: whether an address that a
    page brought may be opened."""
    where = urlsplit(page)
    origin = f"{where.scheme}://{where.netloc}"
    headers = {"User-Agent": agent, "Referer": page if page.isprintable() else origin, "Origin": origin}

    def fine(u) -> bool:
        return (isinstance(u, str) and u.startswith(("http://", "https://"))
                and u.isprintable() and " " not in u and public(u))

    def read(u) -> str:
        return ((get(u, headers) if get else _get(u, headers, public)) or "").lstrip("\ufeff \r\n")

    def all_fine(urls) -> bool:
        """The sites a film takes its pieces from."""
        return all(fine(u) for u in {urlsplit(u).netloc: u for u in urls}.values())

    def by_hand(url: str, found: tuple) -> Pieces | None:
        first, pieces = found
        good = all_fine([p[0] for p in pieces] + ([first[0]] if first else []))
        return Pieces(url, headers, first, pieces, public) if good else None
    lists, files = [], []
    for url in [u for u in addresses if fine(u)][:MOST]:
        kind = urlsplit(url).path.lower().rsplit(".", 1)[-1]
        if kind not in ("m3u8", "mpd"):
            files.append(url)
            continue
        text = read(url)
        if kind == "mpd":
            heard = _from_dash(text, url, lang)
            if isinstance(heard, tuple):
                lists.append(by_hand(url, heard))
                continue
        elif text.startswith("#EXTM3U"):
            _check_hls(text)
            heard = _from_hls(text, url, lang)
            if fine(heard):
                film = text if heard == url else read(heard)
                _check_hls(film)
                names = [urljoin(heard, ln.strip()) for ln in film.splitlines() if ln.strip() and not ln.startswith("#")]
                if not all_fine(names):
                    continue
                if not all(_ORDINARY.search(urlsplit(u).path) for u in names) and (found := _hls_pieces(film, heard)):
                    lists += [media.Remote(heard, headers), by_hand(heard, found)]
                    continue
        else:
            continue
        if fine(heard):
            lists.append(heard)
    # the same one can come twice: once by ffmpeg and once by hand
    out, seen = [], set()
    for u in lists + files:
        key = (str(u), isinstance(u, Pieces))
        if u is not None and key not in seen:
            seen.add(key)
            out.append(u if isinstance(u, media.Remote) else media.Remote(u, headers))
    return out

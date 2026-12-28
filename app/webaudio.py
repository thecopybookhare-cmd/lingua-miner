"""Where Whisper hears a film that is playing on some page of the web.

The page's own player has already asked for the film, so its addresses are known: the
extension brings them when the person asks for a transcription. They are only used for
that and never saved, since they can carry the person's session. From them comes the
lightest thing that sounds; if there is nothing, yt-dlp's turn with the page's address.
ffmpeg does the asking, except for the films in pieces it can't follow (`Pieces`).

A protected film (DRM) is not touched: `Protected`, and the app says so."""
import logging
import re
import time
from itertools import pairwise
from math import ceil
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

from . import media

_log = logging.getLogger("webaudio")

MOST = 8                                  # addresses looked at per film
MANY = 20_000                             # pieces: eleven hours, of two seconds
HEAVY = 64_000_000                        # bytes of a piece
WHOLE = 3_000_000_000                     # and of all the ones of a stretch
SITES = 12                                # that one film takes its pieces from
LONG = 4000                               # characters of an address
_ATTR = re.compile(r'(?<![A-Z0-9-])([A-Z0-9-]+)=("[^"]*"|[^",]*)')
_SOUND = re.compile(r"mp4a|ac-3|ec-3|opus|flac|vorbis|mp3", re.I)


# the boxes of a protected mp4: its size, that is never huge, and the name
_LOCKED = re.compile(rb"\0[\0-\xff]{3}(pssh|enca|encv)")
_FILE = re.compile(r"\.(mp4|webm|m4a|mp3)$", re.I)
# ffmpeg refuses an HLS list, or a piece of one, whose name ends in anything else
_LIST = re.compile(r"\.m3u8?$", re.I)
_ORDINARY = re.compile(r"\.(aac|ac3|ec3|mp3|m4a|m4s|m4v|mp4|cmfa|cmfv|fmp4|ts|mpegts|ogg|wav)$", re.I)


class Protected(Exception):
    """The film has DRM."""


class Pieces(media.Remote):
    """A film in pieces that ffmpeg can't follow: DASH, which it may have been built
    without, and lists whose pieces have odd names. first: what goes in front of any of
    them, or None; pieces: [(address, range, start, seconds)]."""

    def __new__(cls, url, headers, first, pieces, public, via=""):
        self = super().__new__(cls, url, headers, via)
        self.first, self.pieces, self.public = first, pieces, public
        return self

    def save(self, out: Path, start: float, length: float, timeout: float = 600,
             told=lambda p: None, stop=None) -> float:
        """Writes to `out` the pieces of that stretch (length 0: up to the end), one
        after another, as the player does. Returns the second the file starts at.
        told(p): how many have come, from 0 to 1; stop: an Event, to leave it halfway."""
        wanted = [p for p in self.pieces if p[2] + p[3] > start and (not length or p[2] < start + length)]
        if not wanted:
            raise OSError("no pieces there")
        whole, until = 0, time.monotonic() + timeout
        with _session(self.via) as session, open(out, "wb") as f:
            every = [self.first] * bool(self.first) + [p[:2] for p in wanted]
            for n, (url, part) in enumerate(every, 1):
                size = 0
                if stop and stop.is_set():
                    raise OSError("nobody is waiting for it any more")
                for data in _bytes(url, self.headers | ({"Range": f"bytes={part}"} if part else {}), self.public, session):
                    size += len(data)
                    whole += len(data)
                    if size > HEAVY or whole > WHOLE:
                        raise OSError("too large")
                    if time.monotonic() > until:
                        raise OSError("too slow")
                    f.write(data)
                told(n / len(every))
        return wanted[0][2]


def _attrs(line: str) -> dict:
    return {k: v.strip('"') for k, v in _ATTR.findall(line.split(":", 1)[-1])}


def _rate(said: str | None) -> int:
    return int(said) if re.fullmatch(r"[0-9]{1,12}", said or "") else 0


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
            versions.append((mute, _rate(a.get("BANDWIDTH")), lines[i + 1]))
    return urljoin(base, min(versions)[2]) if versions else ""


def _named(text: str, base: str) -> tuple[list[str], list[str], list[tuple]]:
    """What a list names: its lists or pieces, its keys, and how its pieces begin."""
    files, keys, begins = [], [], []
    for ln in (x.strip() for x in text.splitlines()):
        if ln.startswith(("#EXT-X-KEY:", "#EXT-X-MAP:")):
            a = _attrs(ln)
            if a.get("URI"):
                url = urljoin(base, a["URI"])
                keys.append(url) if ln[7] == "K" else begins.append((url, a.get("BYTERANGE", "")))
        elif ln and not ln.startswith("#"):
            files.append(urljoin(base, ln) if len(files) <= MANY else "")
    return files, keys, begins


def _hls_secs(text: str) -> float:
    """How long the film of a list is; 0 if it doesn't say, or isn't over (live)."""
    if "#EXT-X-ENDLIST" not in text:
        return 0.0
    return sum(float(x) for x in re.findall(r"^#EXTINF:([0-9.]{1,12})(?=[,\s]|$)", text, re.M) if x.count(".") < 2 and x != ".")


def _hls_pieces(text: str, base: str) -> tuple | None:
    """(first, pieces) of a film's list; None if it isn't as simple as that."""
    if "#EXT-X-ENDLIST" not in text or any(_attrs(ln).get("METHOD") != "NONE" for ln in text.splitlines() if ln.startswith("#EXT-X-KEY:")):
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
    if len(base) > LONG or any(len(x) > 200 for x in names.values()):
        return None

    def name(pattern: str, **more) -> str:
        if len(pattern) > LONG or pattern.count("$") > 20:
            raise ValueError("too long")
        def put(m):
            v = (names | more).get(m[1])
            return "$" if not m[1] else m[0] if v is None else f"{int(v):0{int(m[2])}d}" if m[2] else str(v)
        return urljoin(base, re.sub(r"\$(\w*)(?:%0?(\d{1,2})d)?\$", put, pattern))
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
                found.append((aside, not _same_lang(group.get("lang", ""), lang),
                              _rate(r.get("bandwidth")), len(found), group, r))
    if not found:
        return ""
    *_, group, r = min(found)
    for x in (root, period, group, r):
        base = urljoin(base, (x.findtext("{*}BaseURL") or "").strip())
    try:
        pieces = _dash_pieces(root, period, group, r, base)
    except (ValueError, ArithmeticError):
        return ""
    return pieces or (base if r.findtext("{*}BaseURL") else "")


def _session(via: str = ""):
    """For asking on the internet; via: the proxy to go through (`door`)."""
    import requests
    s = requests.Session()
    if via:
        s.trust_env, s.proxies = False, {"http": via, "https": via}
    return s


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


def _read(url: str, headers: dict, public, via: str, most: int) -> bytes | None:
    # only the site: the rest of an address can carry the person's session there
    where = urlsplit(url).hostname
    try:
        with _session(via) as session, _open(url, headers, public, session) as r:
            got, until = b"", time.monotonic() + 30
            while r.ok and len(got) < most and time.monotonic() < until:
                if not (more := r.raw.read(min(65536, most - len(got)), decode_content=True)):
                    break
                got += more
            if not r.ok:
                _log.warning("%s answered %s to what its page had asked for", where, r.status_code)
            return got if r.ok else None
    except Exception as e:  # noqa: BLE001  (requests' own ones, and urllib3's while reading)
        _log.warning("%s didn't answer (%s)", where, type(e).__name__)
        return None


def _get(url: str, headers: dict, public, via: str = "") -> str | None:
    got = _read(url, headers, public, via, 3_000_000)
    return None if got is None else got.decode("utf-8", errors="replace")


def _head(url: str, headers: dict, part: str, public, via: str = "") -> bytes:
    """How a file begins."""
    return _read(url, headers | {"Range": f"bytes={part or '0-65535'}"}, public, via, 65536) or b""


def _bytes(url: str, headers: dict, public, session):
    with _open(url, headers, public, session) as r:
        r.raise_for_status()
        if "Range" in headers and r.status_code != 206:
            raise OSError("it gave the whole file instead of a piece")
        yield from r.iter_content(65536)


def _fits(secs: float, film: float) -> bool:
    """Whether a list that lasts that is the film's, and not an ad's or the previous one's."""
    return not secs or not film or film * 0.8 < secs < film * 1.1 + 30


def sources(addresses: list, page: str, agent: str, lang: str, *, public, get=None, head=None,
            duration: float = 0, via: str = "") -> list[media.Remote]:
    """What ffmpeg can listen to, best first. `public(url)`: whether an address that a
    page brought may be opened; duration: the film's; via: the proxy to ask through."""
    where = urlsplit(page)
    origin = f"{where.scheme}://{where.netloc}"

    def headers(u: str) -> dict:
        """The ones its player sends: a browser only tells its own site which page it is."""
        own = page.isprintable() and urlsplit(u)[:2] == where[:2]
        return {"User-Agent": agent, "Referer": page if own else origin + "/", "Origin": origin}

    def fine(u) -> bool:
        return (isinstance(u, str) and len(u) <= 2 * LONG and u.startswith(("http://", "https://"))
                and u.isprintable() and " " not in u and public(u))

    def read(u) -> str | None:
        got = get(u, headers(u)) if get else _get(u, headers(u), public, via)
        return None if got is None else got.lstrip("\ufeff \r\n")

    def all_fine(urls) -> bool:
        """The sites a film takes its pieces from."""
        sites = {u.split("/", 3)[2] if u.count("/") > 1 else u: u for u in urls}
        return len(sites) <= SITES and all(fine(u) for u in sites.values())

    def check(url: str, part: str = ""):
        begins = head(url, headers(url), part) if head else _head(url, headers(url), part, public, via)
        if _LOCKED.search(begins):
            raise Protected

    def by_hand(url: str, found: tuple) -> Pieces:
        return Pieces(url, headers(url), *found, public, via)

    def from_mpd(text: str, url: str) -> list:
        heard = _from_dash(text, url, lang)
        if not isinstance(heard, tuple):
            return [heard] if fine(heard) else []
        first, pieces = heard
        if not all_fine([p[0] for p in pieces] + [first[0]] * bool(first)) or not _fits(pieces[-1][2] + pieces[-1][3], duration):
            return []
        if first:
            check(first[0], first[1] or "")
        return [by_hand(url, heard)]

    def from_m3u8(text: str, url: str) -> list:
        _check_hls(text)
        heard, film = _from_hls(text, url, lang), text
        if heard != url:
            if not fine(heard):
                return []
            film = read(heard) or ""
            _check_hls(film)
            # the sound can go in the clear with the picture protected: its list says so
            picture = _from_hls("\n".join(ln for ln in text.splitlines() if not ln.startswith("#EXT-X-MEDIA:")), url, lang)
            if picture not in (heard, "") and fine(picture):
                _check_hls(read(picture) or "")
        files, keys, begins = _named(film, heard)
        if ("#EXT-X-STREAM-INF" in film or len(files) > MANY or not _fits(_hls_secs(film), duration)
                or not all_fine(files + [k for k in keys if not k.startswith("data:")] + [b[0] for b in begins])):
            return []
        if begins:
            size, _, at = begins[0][1].partition("@")
            check(begins[0][0], f"{int(at or 0)}-{int(at or 0) + int(size) - 1}" if _rate(size) and (not at or at == "0" or _rate(at)) else "")
        odd = not all(_ORDINARY.search(urlsplit(u).path) for u in files) or not _LIST.search(urlsplit(heard).path)
        # joined from parts, each with a clock of its own: ffmpeg can't jump beyond the first
        joined = "#EXT-X-DISCONTINUITY" in film.splitlines()
        found = _hls_pieces(film, heard) if odd or joined else None
        listed = media.Remote(heard, headers(heard), via, hls=True)
        both = [listed, by_hand(heard, found)] if found else [listed]
        return both[::-1] if joined else both

    def kind(url: str) -> str:
        """m3u8, mpd, file, or nothing for a page that isn't a film: by its name, or by
        how it begins if the name doesn't say."""
        end = urlsplit(url).path.lower().rsplit(".", 1)[-1]
        if end in ("m3u8", "mpd"):
            return end
        if _FILE.search(urlsplit(url).path):
            return "file"
        begins = (head(url, headers(url), "") if head else _head(url, headers(url), "", public, via)).lstrip(b"\xef\xbb\xbf \r\n")
        if begins.startswith(b"#EXTM3U"):
            return "m3u8"
        if b"<MPD" in begins[:4096]:
            return "mpd"
        return "file" if not begins or b"\0" in begins[:4096] else ""

    asked = list(dict.fromkeys(u for u in addresses if fine(u)))[:MOST]
    kinds = {u: kind(u) for u in asked}
    asked = [u for u in asked if kinds[u]]
    texts = {u: read(u) for u in asked if kinds[u] in ("m3u8", "mpd")}
    # the versions inside a list that is also here: the list says which one sounds
    inside = {v for u, text in texts.items() if text and "#EXT-X-STREAM-INF" in text[:3_000_000]
              for v in _named(text, u)[0] + [urljoin(u, a["URI"]) for a in map(_attrs, text.splitlines()) if a.get("TYPE") == "AUDIO" and a.get("URI")]}
    lists, files, unknown = [], [], False
    for url in asked:
        if url not in texts:
            # after a list that didn't answer, a loose file may be an ad
            if not unknown:
                check(url)
                files.append(url)
        elif texts[url] is None:
            unknown = True
        elif url not in inside:
            lists += (from_mpd if kinds[url] == "mpd" else from_m3u8 if texts[url].startswith("#EXTM3U") else lambda *_: [])(texts[url], url)
    # the same one can come twice: once by ffmpeg and once by hand
    out, seen = [], set()
    for u in lists + files:
        key = (str(u), isinstance(u, Pieces))
        if key not in seen:
            seen.add(key)
            out.append(u if isinstance(u, media.Remote) else media.Remote(u, headers(u), via))
    return out

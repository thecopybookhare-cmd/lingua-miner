"""Where Whisper hears a film that is playing on some page of the web.

The page's own player has already asked for the film, so its addresses are known: the
extension brings them when the person asks for a transcription. They are only used for
that and never saved, since they can carry the person's session. From them comes the
lightest thing that sounds; if there is nothing, yt-dlp's turn with the page's address.

A protected film (DRM) is not touched: `Protected`, and the app says so."""
import re
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

from . import media

MOST = 6                                  # addresses looked at per film
_ATTR = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^",]*)')
_SOUND = re.compile(r"mp4a|ac-3|ec-3|opus|flac|vorbis|mp3", re.I)


class Protected(Exception):
    """The film has DRM."""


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
        best = max(tracks, key=lambda a: (_same_lang(a.get("LANGUAGE", ""), lang), a.get("DEFAULT") == "YES"))
        return urljoin(base, best["URI"])
    versions = []
    for i, ln in enumerate(lines[:-1]):
        if ln.startswith("#EXT-X-STREAM-INF:") and not lines[i + 1].startswith("#"):
            a = _attrs(ln)
            mute = bool(a.get("CODECS")) and not _SOUND.search(a["CODECS"])
            rate = a.get("BANDWIDTH", "")
            versions.append((mute, int(rate) if rate.isdigit() else 0, lines[i + 1]))
    return urljoin(base, min(versions)[2]) if versions else ""


def _from_dash(text: str, base: str, lang: str) -> str:
    """Only when each version is a single file; in pieces, yt-dlp does it."""
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        return ""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return ""
    found = []
    for group in root.findall(".//{*}AdaptationSet"):
        if group.find(".//{*}ContentProtection") is not None:
            raise Protected
        for r in group.findall("{*}Representation"):
            kind = f'{group.get("contentType", "")} {group.get("mimeType", "")} {r.get("mimeType", "")}'
            url = r.findtext("{*}BaseURL")
            if "audio" in kind and url:
                rate = r.get("bandwidth", "")
                found.append((not _same_lang(group.get("lang", ""), lang),
                              int(rate) if rate.isdigit() else 0, url.strip()))
    return urljoin(base, min(found)[2]) if found else ""


def _get(url: str, headers: dict, public) -> str | None:
    import requests
    try:
        for _ in range(4):                # by hand: a redirect may lead somewhere else
            with requests.get(url, timeout=15, headers=headers, stream=True, allow_redirects=False) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    if not public(url):
                        return None
                    continue
                return r.raw.read(3_000_000, decode_content=True).decode("utf-8", errors="replace") if r.ok else None
    except (requests.RequestException, OSError):
        pass
    return None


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

    def pieces_fine(text: str, base: str) -> bool:
        """The sites a film's list takes its pieces from."""
        hosts = {urlsplit(u).netloc: u for u in (urljoin(base, ln.strip()) for ln in text.splitlines()
                                                 if ln.strip() and not ln.startswith("#"))}
        return all(fine(u) for u in hosts.values())
    lists, files = [], []
    for url in [u for u in addresses if fine(u)][:MOST]:
        kind = urlsplit(url).path.lower().rsplit(".", 1)[-1]
        if kind not in ("m3u8", "mpd"):
            files.append(url)
            continue
        text = read(url)
        if kind == "mpd":
            heard = _from_dash(text, url, lang)
        elif text.startswith("#EXTM3U"):
            _check_hls(text)
            heard = _from_hls(text, url, lang)
            if fine(heard):
                film = text if heard == url else read(heard)
                _check_hls(film)
                if not pieces_fine(film, heard):
                    continue
        else:
            continue
        if fine(heard):
            lists.append(heard)
    return [media.Remote(u, headers) for u in dict.fromkeys(lists + files)]

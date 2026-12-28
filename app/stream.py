"""Resolution of playable streams (YouTube, 3cat…) without downloading.

yt-dlp extracts the URLs of the progressive formats (video+audio in a single
file, http proto) that a <video> can play directly and ffmpeg can read for the
cards. The URLs expire and are tied to the IP, so they are resolved again when
the session is opened and when mining."""
import ipaddress
import logging
import re
import socket
import time
from urllib.parse import urlparse

from . import door, failures, net, subs, ytdlp

_log = logging.getLogger("stream")

_DIRECT = re.compile(r"\.(mp4|m3u8|webm|mov|m4v)(\?|$)", re.I)
_VIDEO_EXT = {"mp4", "webm", "mkv", "mov", "m4v", "flv", "ts"}
# The browser is what plays: the checks are made as it would. RTVE's CDN
# answers 403 to the python-requests User-Agent and 206 to a browser.
_BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
# The desktop app's player on macOS (WKWebView) and Safari.
_WEBKIT_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
              "(KHTML, like Gecko) Version/18.0 Safari/605.1.15")

# Opening a streaming session fires several yt-dlp calls in a row
# (resolve + change quality + mine), each ~1-3 s. yt-dlp's URLs expire in
# hours, so caching the result for a few minutes is safe and cuts the latency
# of those bursts.
_CACHE: dict[str, tuple[float, dict]] = {}
_TTL = 240.0


def _cache_get(key: str) -> dict | None:
    now = time.time()
    for k in [k for k, (t, _) in _CACHE.items() if now - t >= _TTL]:
        del _CACHE[k]                     # pruning: so it doesn't grow without limit
    hit = _CACHE.get(key)
    if hit and now - hit[0] < _TTL:
        return hit[1]
    return None


def web_host(url: str) -> str:
    """The site of an http(s) address, or "" if it isn't one."""
    try:
        u = urlparse(url)
        host = (u.hostname or "") if u.scheme in ("http", "https") else ""
    except ValueError:
        return ""
    # a browser ends the site at a backslash, and urlparse doesn't: they would be two
    return host if re.fullmatch(r"[\w.:%-]+", host) and "\\" not in u.netloc else ""


def is_public(url: str) -> bool:
    """Whether a link that a web page brought may be opened: nothing on this computer
    nor on the home network (the router, a NAS). A link pasted by the person may be
    of anywhere."""
    host = web_host(url).rstrip(".")
    if "@" in urlparse(url).netloc or re.search(r"[\x00-\x20]", url):
        return False
    try:
        found = [host] if ipaddress.ip_address(host) else []
    except ValueError:
        if "." not in host or host.endswith((".local", ".localhost", ".internal", ".lan", ".home.arpa", ".ts.net")):
            return False
        try:
            found = [a[4][0] for a in socket.getaddrinfo(host, None)]
        except OSError:
            return True                   # opening it will fail (`door` looks again), and say why
    return all(door.outside(ip) for ip in found)


def is_direct(url: str) -> bool:
    return bool(_DIRECT.search(url or ""))


def _progressive(info: dict) -> list[dict]:
    """Directly playable formats (a single http file with video+audio).

    The reliable distinction is the PROTOCOL: progressive 'https'/'http' vs
    'http_dash_segments' (fragmented) or 'm3u8'. The codecs may come as None
    (3cat doesn't report them), so you can't filter on those."""
    out = []
    for f in info.get("formats", []):
        proto = f.get("protocol") or ""
        if "dash" in proto or "m3u8" in proto or not proto.startswith("http"):
            continue
        if not f.get("url") or not f.get("height"):
            continue
        note = (f.get("format_note") or "").lower()
        if "only" in note:
            continue
        if f.get("acodec") == "none" or f.get("vcodec") == "none":
            continue                     # explicitly a single track
        out.append({"height": f.get("height") or 0,
                    "label": f.get("format_note") or f"{f.get('height')}p",
                    "url": f["url"]})
    # dedupe by height (keep the first)
    seen, uniq = set(), []
    for f in sorted(out, key=lambda x: x["height"]):
        if f["height"] in seen:
            continue
        seen.add(f["height"])
        uniq.append(f)
    return uniq


def _bare_file(f: dict) -> bool:
    """A lone http file with a video extension but no height or codecs.

    It's all RTVE gives outside its region: two mp4s without metadata. Without
    this they counted as "audio only" and the video opened as a podcast, with no
    picture and at 0:00 (the same symptom as issue #4)."""
    proto = f.get("protocol") or ""
    return (proto.startswith("http") and "dash" not in proto
            and "m3u8" not in proto and not f.get("height")
            and f.get("vcodec") is None and f.get("acodec") is None
            and (f.get("ext") or "") in _VIDEO_EXT and bool(f.get("url")))


def _unlabeled_video(info: dict) -> list[dict]:
    """Those mp4s without a height, as a last-resort video.

    ok.ru gives them with the same `quality` as its HLS version, which does
    carry the height: that tells which is which (from 144p to 1080p) and the
    player can offer them all. Without that hint (RTVE outside its region), only
    the best one."""
    fmts = info.get("formats", [])
    bare = [f for f in fmts if _bare_file(f)]
    if not bare:
        return []
    twin = {f["quality"]: f["height"] for f in fmts
            if f.get("height") and f.get("quality") is not None}
    heights = [twin.get(f.get("quality")) for f in bare]
    if all(heights) and len(set(heights)) == len(heights):
        return sorted(({"height": h, "label": f"{h}p", "url": f["url"]}
                       for f, h in zip(bare, heights, strict=True)), key=lambda x: x["height"])
    f = bare[-1]                         # yt-dlp sorts from worst to best
    return [{"height": 0, "label": f.get("format_note") or "MP4", "url": f["url"]}]


def _forbidden(url: str) -> bool:
    """Does the server reject the chosen file (401/403/451)?

    A single byte is requested. Without this, a country-blocked video opened the
    session anyway and the player sat there mute. If the check gets no answer at
    all, the player is left to decide."""
    import requests
    try:
        r = requests.get(url, headers={"Range": "bytes=0-0",
                                       "User-Agent": _BROWSER_UA},
                         timeout=8, stream=True)
        r.close()
    except Exception:  # noqa: BLE001
        return False
    return r.status_code in (401, 403, 451)


def _status(url: str, headers: dict) -> int | None:
    """Status code the server answers with for one byte of the file (None if it
    never answers)."""
    import requests
    try:
        r = requests.get(url, headers={**headers, "Range": "bytes=0-0"},
                         timeout=8, stream=True)
        r.close()
    except Exception:  # noqa: BLE001
        return None
    return r.status_code


def _agent_bound(url: str, headers: dict) -> bool:
    """Is the file only served to the browser it was extracted with?

    ok.ru signs its mp4s for the browser of the extraction (srcAg=CHROME in the
    URL): it gives Chrome a 206 and Safari a 400. The app's player on macOS is
    Safari (WKWebView) and ffmpeg doesn't present itself as any browser, so the
    video stayed black at 0:00. The app requests those files with the headers of
    the extraction (see main.session_media)."""
    other = _status(url, {"User-Agent": _WEBKIT_UA})
    if other is None or other < 400:
        return False
    own = _status(url, headers)
    return own is not None and own < 400


def _headers_for(info: dict, url: str) -> dict:
    """The HTTP headers yt-dlp would request that format with."""
    for f in info.get("formats", []):
        if f.get("url") == url:
            return dict(f.get("http_headers") or {})
    return dict(info.get("http_headers") or {})


def _hls_stream(info: dict) -> tuple[str, int]:
    """(url of a playable HLS manifest, height) or ('', 0).

    Many legitimate sites (and direct links) serve HLS instead of a progressive
    mp4. We prefer the master .m3u8 (it lets the player/hls.js do adaptive
    bitrate); failing that, the best single variant."""
    master = ""
    best = ("", 0)
    for f in info.get("formats", []):
        proto = f.get("protocol") or ""
        if "m3u8" not in proto:
            continue
        mu = f.get("manifest_url") or ""
        if mu and not master:
            master = mu
        if f.get("url"):
            h = f.get("height") or 0
            if h >= best[1]:
                best = (f["url"], h)
    if master:
        return master, best[1]
    return best


def _subs_url(info: dict, lang: str | None = None) -> tuple[str, bool]:
    """(url of the .vtt in the study language, is_automatic) or ('', False).

    It was hard-coded to "ca" since CatalàMiner: with any other language "Watch
    online" never found the video's own subtitles and you had to transcribe with
    Whisper. Regional variants ("es-ES", "pt-BR", "zh-Hans") are accepted too,
    since that is how many sites label them."""
    from . import languages
    if lang is None:
        lang = languages.active_code()
    tags = languages.sub_tags(lang)
    for key, auto in (("subtitles", False), ("automatic_captions", True)):
        found = info.get(key) or {}
        tag = next((t for t in tags if t in found), None) or next(
            (k for k in found for t in tags if k.startswith(t + "-")), None)
        tracks = (found.get(tag) or []) if tag else []
        for t in tracks:
            if (t.get("ext") == "vtt" or "vtt" in (t.get("url") or "")) and t.get("url"):
                return t["url"], auto
        if tracks and tracks[-1].get("url"):
            return tracks[-1]["url"], auto
    return "", False


def _get_text(url: str) -> str:
    import requests
    # WebVTT is always UTF-8, but RTVE serves it as "text/vtt" without a
    # charset and requests then falls back to Latin-1: the accents arrived
    # broken ("SÃ" instead of "Sí").
    return requests.get(url, timeout=20, headers={"User-Agent": _BROWSER_UA}
                        ).content.decode("utf-8", errors="replace")


def subtitle_segments(url: str) -> list[dict]:
    """[{start, end, text}] of a stream's subtitles.

    It can be a .vtt/.srt or an HLS playlist of .vtt chunks: RTVE's radio serves
    them that way, and the playlist was read as if it were the subtitle
    (0 lines, and off to transcribe with Whisper something that already came
    transcribed)."""
    body = _get_text(url)
    if not body.lstrip().startswith("#EXTM3U"):
        return subs.parse_subtitles(body)
    from concurrent.futures import ThreadPoolExecutor
    from urllib.parse import urljoin
    parts = [urljoin(url, ln.strip()) for ln in body.splitlines()
             if ln.strip() and not ln.startswith("#")]
    # Chunks of ~5 s: an hour is ~700 requests, better in parallel.
    # Each chunk has its own WEBVTT header: they are parsed separately.
    with ThreadPoolExecutor(max_workers=12) as ex:
        texts = list(ex.map(_get_text, parts))
    return subs.merge_split_cues([c for t in texts for c in subs.parse_subtitles(t)])


def _first_item(info: dict) -> dict:
    """A page that is a list (a Deutschlandfunk podcast page, with its 100
    episodes) opens the first one, which in those lists is the most recent.
    Before, it ended in "yt-dlp doesn't support that site"."""
    if info.get("formats") or not info.get("entries"):
        return info
    first = next(iter(info["entries"]), None)
    return first if isinstance(first, dict) else info


def _extract(url: str, extractor_args: dict | None = None, via: str = "") -> dict:
    import yt_dlp
    # writesubtitles: some extractors (RTVE) only ask their API for the list of
    # subtitles when it is requested; without this info["subtitles"] comes back
    # empty even if the video has them. With download=False no file
    # is written.
    opts = {**ytdlp.base_opts(), "quiet": True, "no_warnings": True,
            "noplaylist": True, "skip_download": True, "writesubtitles": True}
    if extractor_args:
        opts["extractor_args"] = extractor_args
    if via:
        opts["proxy"] = via
    with yt_dlp.YoutubeDL(opts) as y:
        return y.extract_info(url, download=False)


def _browser_can_load(url: str) -> bool:
    """Will the browser let hls.js load this manifest?

    hls.js fetches the .m3u8 and the segments with XHR, so the server has to
    send Access-Control-Allow-Origin. YouTube doesn't: its HLS answers 200 and
    the browser blocks it all the same. Opening that session meant leaving
    someone in front of a video at 0:00 with no error at all."""
    import requests

    from . import config
    origin = f"http://localhost:{config.PORT}"
    try:
        r = requests.get(url, headers={"Origin": origin, "User-Agent": _BROWSER_UA},
                         timeout=8, stream=True)
        r.close()
    except Exception:  # noqa: BLE001
        return False
    return r.ok and r.headers.get("Access-Control-Allow-Origin", "") in ("*", origin)


def _audio_only(info: dict) -> list[dict]:
    """Audio-only formats (podcasts, radio, talks). They are first-class sources
    for listening to a language, and without this they were left out:
    _progressive() requires a video height and discards lone tracks."""
    out = []
    for f in info.get("formats", []):
        proto = f.get("protocol") or ""
        if "dash" in proto or "m3u8" in proto or not proto.startswith("http"):
            continue
        if not f.get("url") or f.get("vcodec") not in (None, "none"):
            continue
        if f.get("acodec") == "none" or _bare_file(f):
            continue
        out.append({"height": 0, "url": f["url"],
                    "label": f.get("format_note") or "Audio",
                    "abr": f.get("abr") or 0})
    out.sort(key=lambda x: x["abr"])
    return [{k: v for k, v in f.items() if k != "abr"} for f in out[-1:]]


def _has_video(info: dict) -> bool:
    """Does the page have video, even if not in a directly playable format?

    YouTube serves almost everything as DASH and keeps a single progressive one
    (18, 360p); when that is missing, _progressive() and _hls_stream() come back
    empty and the chain fell through to _audio_only(), which does accept the m4a
    track. The session then opened as a podcast: no picture, shrunken window and
    0:00 (issue #4). With this, the audio branch is left for what really is
    audio only."""
    for f in info.get("formats", []):
        if f.get("vcodec") not in (None, "none") or f.get("height") or _bare_file(f):
            return True
    return False


def _resolve_with(url: str, lang: str, args: dict | None) -> dict:
    """One attempt at resolving, with some extractor_args. Returns the full result
    (it has "formats"), {"blocked"}, {"needs_download"} or {}."""
    info = _first_item(_extract(url) if args is None else _extract(url, args))
    formats = _progressive(info)            # ideal: progressive mp4 (better for ffmpeg)
    is_hls = is_audio = False
    has_video = _has_video(info)
    if not formats and not has_video:       # podcast/radio: the audio file
        # Goes before HLS: RTVE's radio serves mp3 and HLS at once, and with HLS
        # first it opened as a video with no picture, not as a podcast.
        formats = _audio_only(info)
        is_audio = bool(formats)
    if not formats:                         # if there is none, fall back to HLS (m3u8)
        hls_url, hls_h = _hls_stream(info)
        if hls_url and _browser_can_load(hls_url):
            formats = [{"height": hls_h, "label": "HLS", "url": hls_url}]
            is_hls = True
    if not formats and has_video:           # mp4 without metadata (RTVE out of region)
        formats = _unlabeled_video(info)
    if not formats:
        # There is video, but none that a <video> can play. Better to say so and
        # send them to the download (which also brings the subtitles) than to
        # open a mute session.
        if has_video:
            return {"needs_download": True, "title": info.get("title") or url}
        return {}
    if not is_hls and _forbidden(formats[-1]["url"]):
        # HLS was already tested in _browser_can_load; this covers mp4 and audio.
        return {"blocked": True, "title": info.get("title") or url}
    headers = _headers_for(info, formats[-1]["url"])
    proxy = not is_hls and _agent_bound(formats[-1]["url"], headers)
    subs_url, subs_auto = _subs_url(info, lang)
    return {"title": info.get("title") or url,
            "duration": float(info.get("duration") or 0),
            "formats": formats,
            "best_url": formats[-1]["url"],
            "best_height": formats[-1]["height"],
            "is_hls": is_hls, "is_audio": is_audio,
            "proxy": proxy, "headers": headers, "listen": _listen_hls(info),
            "subs_url": subs_url, "subs_auto": subs_auto}


def resolve(url: str) -> dict:
    """{title, duration, formats:[{height,label,url}], best_url, subs_url,
    subs_auto}, or {} if it couldn't be resolved. Cached with a TTL.

    The key includes the study language: the chosen subtitles depend on it, and
    with only the URL a change of language reused the previous one's.

    On YouTube several clients are tried (ytdlp.youtube_attempts): the same
    video gives 403, "No video formats found" or an mp4 that works depending on
    the client and on where it is requested from. The idea of the fallback is by
    @ihonomic (PR #16)."""
    from . import languages
    lang = languages.active_code()
    key = f"{lang}|{url}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    fail: dict = {}
    err = None
    for args in ytdlp.youtube_attempts(url):
        try:
            r = _resolve_with(url, lang, args)
        except Exception as e:  # noqa: BLE001
            if net.is_offline(e):       # neither the site nor yt-dlp is to blame
                return {"offline": True, "title": url}
            err = err or e
            r = {"blocked": True, "title": url} if ytdlp.is_blocked(e) else {}
        if r.get("formats"):
            ytdlp.youtube_worked(args)
            _CACHE[key] = (time.time(), r)      # successes only; failures retry
            return r
        fail = fail or r                        # the first failure that says something
    # a page yt-dlp doesn't know isn't something broken
    if not fail and err is not None and "Unsupported URL" not in str(err):
        failures.warn_once("stream-resolve",
                           "yt-dlp no pudo resolver un enlace; «Ver online» "
                           "fallará hasta que se actualice o cambie el sitio", err)
    return fail


def stream_url(url: str, height: int = 0) -> tuple[str, list[dict], bool]:
    """Fresh URL for the requested height (or the best) + heights + whether it is HLS."""
    r = resolve(url)
    if not r or r.get("needs_download") or r.get("blocked"):
        return "", [], False
    fmts = r["formats"]
    chosen = r["best_url"]
    if height:
        exact = [f for f in fmts if f["height"] == height]
        if exact:
            chosen = exact[0]["url"]
    heights = [{"height": f["height"], "label": f["label"]} for f in fmts]
    return chosen, heights, bool(r.get("is_hls"))


def _listen_hls(info: dict) -> dict | None:
    """The HLS version Whisper takes the audio from, if the site offers it: the
    lightest one at 240p or more (see listen_height), with its audio inside.

    Measured on 14 Dec on ok.ru: its mp4 arrives at playback speed after the
    first 25 MB, and the audio of a film took an hour. HLS, which its own web
    player requests in chunks, reached 11× real time (about 8 min for an hour
    and a half). Chunks are requested one after another, as a player does."""
    hls = sorted((f for f in info.get("formats", [])
                  if "m3u8" in (f.get("protocol") or "") and f.get("height")
                  and f.get("url") and f.get("acodec") != "none"),
                 key=lambda f: f["height"])
    if not hls:
        return None
    f = next((f for f in hls if f["height"] >= 240), hls[-1])
    return {"url": f["url"], "headers": _headers_for(info, f["url"])}


def heard(page: str, lang: str, via: str = "") -> list[tuple[str, dict]]:
    """[(address, headers)] Whisper can listen to in a web page, best first; [] if yt-dlp
    finds nothing. A single extraction, through the proxy `via`, and nothing else is
    asked for: `resolve` also checks whether a browser could play it."""
    try:
        info = _first_item(_extract(page, via=via))
    except Exception as e:  # noqa: BLE001
        # whoever asked says so where it was asked for: it isn't something broken
        _log.warning("yt-dlp found nothing to listen to in a page (%s: %s)", type(e).__name__, str(e)[:300])
        return []
    found = []
    alone = [f for f in info.get("formats", []) if "m3u8" in (f.get("protocol") or "") and f.get("url")
             and f.get("vcodec") == "none" and f.get("acodec") != "none"]
    if alone:                             # yt-dlp leaves the best one last
        found.append(max(enumerate(alone), key=lambda x: ((x[1].get("language") or "").split("-")[0] == lang, x[0]))[1]["url"])
    if listen := _listen_hls(info):
        found.append(listen["url"])
    files = _progressive(info) or _audio_only(info) or _unlabeled_video(info)
    height = pick_listen_height(files)
    found += [f["url"] for f in files if f["height"] == height][:1]
    return [(u, _headers_for(info, u)) for u in dict.fromkeys(found)]


def listen_height(url: str) -> int:
    """The version Whisper takes the audio from: the lightest at 240p or more.

    Measured on 14 Dec with a film on ok.ru: the 144p one carries the audio at
    32 kbps and Whisper lost words (67 % match with what it hears in the 1080p
    one); the 240p one, at 48 kbps, reaches 76 % and weighs 205 MB instead of
    2.9 GB. Downloading the 1080p one at ok.ru's speed was about 40 min."""
    return pick_listen_height(resolve(url).get("formats") or [])


def pick_listen_height(formats: list[dict]) -> int:
    """listen_height on formats already resolved (without extracting again)."""
    heights = sorted(f["height"] for f in formats)
    if not heights:
        return 0
    return next((h for h in heights if h >= 240), heights[-1])


def forget(url: str) -> None:
    """Forgets what `resolve` stored for that page: next time it extracts again."""
    for k in [k for k in _CACHE if k.endswith("|" + url)]:
        del _CACHE[k]


# (page, height) → (file URL, headers) that worked last time.
_UPSTREAM: dict[tuple[str, int], tuple[str, dict]] = {}


def upstream(url: str, height: int = 0, fresh: bool = False) -> tuple[str, dict]:
    """(file URL, extraction headers), to request it on behalf of the player.
    The last one that worked is reused: ok.ru's are valid for 24 h, and
    extracting again on every seek in the video makes ok.ru stop answering
    ("Unable to extract player"). fresh=True extracts it again."""
    key = (url, height)
    if not fresh and key in _UPSTREAM:
        return _UPSTREAM[key]
    if fresh:                       # resolve()'s cache would have the same URL
        forget(url)
    chosen, _, _ = stream_url(url, height)
    if not chosen:
        _UPSTREAM.pop(key, None)
        return "", {}
    _UPSTREAM[key] = (chosen, dict(resolve(url).get("headers") or {}))
    return _UPSTREAM[key]

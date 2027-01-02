"""Subtitles that other people uploaded to OpenSubtitles.com, for a film that brings none.

Only when the person asks: what they look for goes to that site. It lets each connection
have a few a day without an account, so one that was brought stays at hand. Their API:
https://opensubtitles.stoplight.io/docs/opensubtitles-api/
"""
import re
import struct
import threading
from datetime import UTC, datetime
from pathlib import Path

import requests

from . import config, languages
from .diagnostics import _version

API = "https://api.opensubtitles.com/api/v1"
_TIMEOUT = (5, 20)
MOST = 5_000_000          # bytes: a film's subtitles are a hundred times less
_ROWS, _EACH = 12, 4      # how many are shown, and of the same film

# The ones it names in another way. It has none for Cantonese: what is written in Hong
# Kong isn't what is said.
_NAMES = {"pt": "pt-br,pt-pt", "zh": "zh-cn,zh-tw", "yue": ""}

_YEAR = re.compile(r"\s*\((\d{4})\)\s*$")
_IMDB = re.compile(r"tt0*(\d{1,10})", re.I)

_LOCK = threading.Lock()
_GOT: dict[int, bytes] = {}       # the last ones brought: asking again would use up another


class Trouble(Exception):
    """Why it couldn't be, as a key of i18n.js."""
    def __init__(self, key: str, *args, code: int = 502):
        super().__init__(key)
        self.key, self.args_, self.code = key, args, code


def key() -> str:
    """The person's own, if they have put one; or the app's."""
    try:
        own = config.OPENSUBTITLES_KEY_PATH.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        own = ""
    return own or config.OPENSUBTITLES_KEY


def _code(lang: str) -> str:
    return _NAMES.get(lang, lang if lang in languages.PROFILES else "")


def enabled(lang: str) -> bool:
    return bool(_code(lang) and key())


def _ask(method: str, path: str, **more) -> dict:
    k = key()
    if not k:
        raise Trouble("err.os_key")
    try:
        r = requests.request(method, API + path, timeout=_TIMEOUT, **more, headers={
            "Api-Key": k, "User-Agent": f"LinguaMiner v{_version()}", "Accept": "application/json"})
    except requests.RequestException as e:
        raise Trouble("err.os_down") from e
    try:
        d = r.json()
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    if r.status_code == 200:
        return d
    if r.status_code == 406:
        raise _no_more(d)
    raise Trouble({401: "err.os_key", 403: "err.os_key", 429: "err.os_busy"}.get(
        r.status_code, "err.os_down" if r.status_code >= 500 else "err.os_failed"))


def _no_more(d: dict) -> Trouble:
    """The ones of today are used up. It says until when."""
    try:
        until = datetime.fromisoformat(str(d.get("reset_time_utc")).replace("Z", "+00:00"))
        left = -(-(until - datetime.now(UTC)).total_seconds() // 60)
    except (ValueError, TypeError):
        left = 0
    if not 0 < left <= 24 * 60:
        return Trouble("err.os_quota_day", code=429)
    return Trouble("err.os_quota", int(left // 60), int(left % 60), code=429)


def fingerprint(path: Path) -> str:
    """What tells this file from any other copy of the film: its size plus the numbers of
    its first and last 64 KB. "" if it has none."""
    bit = 65536
    try:
        size = path.stat().st_size
        if size < 2 * bit:
            return ""
        n = size
        with path.open("rb") as f:
            for at in (0, size - bit):
                f.seek(at)
                n += sum(struct.unpack("<8192Q", f.read(bit)))
    except (OSError, struct.error):
        return ""
    return f"{n % 2**64:016x}"


def search(query: str, lang: str, season: int | None = None, episode: int | None = None,
           imdb: str = "", film: str = "") -> list[dict]:
    """The ones there are, the best first. film: the fingerprint of the file."""
    code = _code(lang)
    if not code:
        return []
    # Those a machine translated don't say what is heard; the others only have the signs
    ask = {"ai_translated": "exclude", "foreign_parts_only": "exclude", "languages": code}
    if season:
        ask["season_number"] = season
    if episode:
        ask["episode_number"] = episode
    if film:
        ask["moviehash"] = film
    query = " ".join(query.split())
    number = _IMDB.fullmatch(imdb) or _IMDB.fullmatch(query)
    if number:
        rows = _search({**ask, "parent_imdb_id" if season or episode else "imdb_id": number[1]})
        if rows or _IMDB.fullmatch(query):
            return rows
    year = _YEAR.search(query)
    if year and (name := query[:year.start()].strip()):
        query = name
        if not (season or episode):              # an episode has its own, and not the series'
            ask["year"] = year[1]
    return _search({**ask, "query": query.lower()})


def _search(ask: dict) -> list[dict]:
    # sorted: otherwise it answers with the address of the ones that are
    data = _ask("GET", "/subtitles", params=sorted(ask.items())).get("data")
    rows, order = [], {}
    for x in data if isinstance(data, list) else []:
        a = x.get("attributes") if isinstance(x, dict) else None
        files = a.get("files") if isinstance(a, dict) else None
        # with two, each one has half of the film
        if not isinstance(files, list) or len(files) != 1 or not isinstance(files[0], dict) or not files[0].get("file_id"):
            continue
        show = a.get("feature_details") if isinstance(a.get("feature_details"), dict) else {}
        which = show.get("feature_id") or show.get("title")
        order.setdefault(which, len(order))
        rows.append((which, {
            "file_id": files[0]["file_id"], "title": _title(show),
            "release": str(a.get("release") or files[0].get("file_name") or ""),
            "downloads": int(a.get("download_count") or 0), "deaf": bool(a.get("hearing_impaired")),
            "match": bool(a.get("moviehash_match"))}))
    rows.sort(key=lambda r: (not r[1]["match"], order[r[0]], -r[1]["downloads"]))
    out, seen = [], {}
    for which, row in rows:
        seen[which] = seen.get(which, 0) + 1
        if seen[which] <= _EACH:
            out.append(row)
    return out[:_ROWS]


def _title(show: dict) -> str:
    title, parent = str(show.get("title") or ""), str(show.get("parent_title") or "")
    season, episode = show.get("season_number"), show.get("episode_number")
    if parent and season and episode:
        return f"{parent} S{season:02d}E{episode:02d}" + (f" · {title}" if title else "")
    return f"{title} ({show['year']})" if title and show.get("year") else title


def fetch(file_id: int) -> tuple[bytes, int | None]:
    """(the .srt, how many more can be brought today, or None if it isn't known)."""
    with _LOCK:
        if file_id in _GOT:
            return _GOT[file_id], None
        d = _ask("POST", "/download", json={"file_id": file_id, "sub_format": "srt"})
        raw = _bring(str(d.get("link") or ""))
        while len(_GOT) >= 20:
            del _GOT[next(iter(_GOT))]
        _GOT[file_id] = raw
    left = d.get("remaining")
    return raw, left if isinstance(left, int) else None


def _bring(link: str) -> bytes:
    if not link.startswith(("https://", API)):
        raise Trouble("err.os_failed")
    try:
        with requests.get(link, timeout=_TIMEOUT, stream=True) as r:
            r.raise_for_status()
            raw = b""
            for bit in r.iter_content(65536):
                raw += bit
                if len(raw) > MOST:
                    raise Trouble("err.os_failed")
    except requests.RequestException as e:
        raise Trouble("err.os_down") from e
    if b"-->" not in raw:
        raise Trouble("err.os_failed")
    return raw

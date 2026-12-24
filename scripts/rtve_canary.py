"""Weekly RTVE Play canary: does "Watch online" still work in Spanish?

It takes whatever is on the front page of RTVE Play and of its radio today (the
links expire, so they aren't pinned) and checks the same things the app needs:
playable format, subtitles in Spanish and a video URL that responds.

It runs on GitHub's machines, in the US: if RTVE restricts something to Spain,
it shows here as "blocked". It only reports, it opens no issues: RTVE is one more
source, not what holds the app up.

Exit: 0 works · 1 broken · 2 inconclusive (everything blocked by country).
"""
import re
import sys
import urllib.request

sys.path.insert(0, ".")
import yt_dlp  # noqa: E402

from app import stream, ytdlp  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"


def _links(page: str, kind: str, n: int) -> list[str]:
    req = urllib.request.Request(page, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    pat = rf"https://www\.rtve\.es/play/{kind}/[a-z0-9-]+/[a-z0-9-]+/\d{{6,}}/"
    return list(dict.fromkeys(re.findall(pat, html)))[:n]


def check(url: str) -> tuple[str, str]:
    stream._CACHE.clear()
    try:
        info = stream._extract(url)          # resolve() swallows the error; here it shows
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if ytdlp.is_blocked(e):
            return "blocked", f"geo-restricted from this runner: `{msg[:200]}`"
        return "broken", f"yt-dlp could not extract it: `{msg[:300]}`"
    subs, _ = stream._subs_url(info, "es")
    r = stream.resolve(url)
    if r.get("blocked"):
        return "blocked", "geo-restricted from this runner (the app now says so instead of opening it)"
    if not r or r.get("needs_download"):
        return "broken", "no format the player can load"
    req = urllib.request.Request(r["best_url"], headers={"Range": "bytes=0-1023",
                                                         "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            code = resp.status
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None) or str(e)[:120]
    if code == 403:
        return "blocked", "the media URL answered 403 (geo-restricted CDN?)"
    if code not in (200, 206):
        return "broken", f"the URL the player would get answered `{code}`"
    kind = "audio" if r.get("is_audio") else ("HLS" if r.get("is_hls") else "MP4")
    # The lines the app manages to read, not just whether there is a track: the
    # radio brings subtitles split into HLS chunks and for a while they came out 0.
    lines = len(stream.subtitle_segments(subs)) if subs else 0
    return "ok", (f"{kind}, {int(r.get('duration') or 0)} s, URL answers {code}, "
                  f"Spanish subtitle lines: {lines}")


def main() -> int:
    lines = ["## RTVE Play canary (Spanish)", "",
             f"- yt-dlp `{yt_dlp.version.__version__}`", ""]
    try:
        urls = (_links("https://www.rtve.es/play/", "videos", 3)
                + _links("https://www.rtve.es/play/radio/", "audios", 1))
    except Exception as e:  # noqa: BLE001
        print("\n".join(lines + [f"- ❌ could not read RTVE Play's front page: `{e}`"]))
        return 1
    if not urls:
        print("\n".join(lines + ["- ❌ no video links on RTVE Play's front page "
                                 "(the page layout changed?)"]))
        return 1
    results = []
    for url in urls:
        status, detail = check(url)
        results.append(status)
        mark = {"ok": "✅", "broken": "❌", "blocked": "⚠️"}[status]
        lines.append(f"- {mark} {url} — {detail}")
    print("\n".join(lines))
    if "ok" in results:
        return 0
    return 1 if "broken" in results else 2


if __name__ == "__main__":
    sys.exit(main())

"""yt-dlp download: video (<=720p mp4) + subtitles in the language being studied."""
import glob
from pathlib import Path

from . import config, jobs


def progress_of(d: dict) -> tuple[float | None, str, tuple]:
    """(fraction 0-0.9 or None, translation key, arguments) from yt-dlp.

    Fragment downloaders (3cat's DASH/HLS, and much of YouTube) don't give
    `total_bytes`: you have to use fragment_index/count. If there is no total to
    refer to at all, we return None but ALWAYS a message with the MB downloaded
    so far, so that the bar is never left mute."""
    status = d.get("status")
    if status == "finished":
        return 0.9, "job.preparing", ()
    if status != "downloading":
        return None, "job.downloading", ()
    done = d.get("downloaded_bytes") or 0
    fi, fc = d.get("fragment_index"), d.get("fragment_count")
    if fc:
        frac = 0.9 * min(fi or 0, fc) / fc
        return frac, "job.dl_frag", (round(frac / 0.9 * 100), fi or 0, fc)
    total = d.get("total_bytes") or d.get("total_bytes_estimate")
    if total:
        frac = 0.9 * min(done, total) / total
        return frac, "job.dl_pct", (round(frac / 0.9 * 100),)
    return None, "job.dl_mb", (f"{done / 1e6:.1f}",)


def download(jid: str, url: str) -> dict:
    import yt_dlp

    def hook(d):
        frac, clave, args = progress_of(d)
        if frac is not None:
            jobs.set_progress(jid, frac, key=clave, args=args)
        else:
            # no reliable fraction: keep the bar where it is, but update the message
            # (MB downloaded) so there are signs of life
            jobs.set_message(jid, "", key=clave, args=args)

    # The subtitle language was hard-coded to "ca" since the app was called
    # CatalàMiner: whoever studied something else downloaded the video without
    # subtitles and ended up transcribing with Whisper for no reason. The active
    # language is requested, and also its regional variants (pt-BR, zh-Hans…),
    # which is how YouTube labels a good part of its catalogue.
    from . import languages
    try:
        lang = languages.active_code() or "en"
    except Exception:                                  # noqa: BLE001
        lang = "en"
    from . import ytdlp
    opts = {
        **ytdlp.base_opts(),
        "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "outtmpl": str(config.DL_DIR / "%(title).80s-%(id)s.%(ext)s"),
        "writesubtitles": True,
        "writeautomaticsub": True,   # fallback: YouTube's auto-generated subs
        "subtitleslangs": [x for t in languages.sub_tags(lang) for x in (t, f"{t}-.*")],
        "subtitlesformat": "vtt",
        "noplaylist": True,
        # A page that is a list (Deutschlandfunk podcast) would be downloaded
        # whole: 100 episodes. Only the first, the most recent one.
        "playlist_items": "1",
        "progress_hooks": [hook],
        "quiet": True,
        "noprogress": True,          # the bar is already fed by the hook; on the console it was noise
    }
    # Merging video and audio (bv*+ba) needs ffmpeg. Without one on the PATH, the
    # app uses static-ffmpeg's, but yt-dlp didn't find it by itself: "requested
    # merging of multiple formats but ffmpeg is not installed".
    from . import media
    ff = media._exe("ffmpeg")
    if Path(ff).is_absolute():
        opts["ffmpeg_location"] = ff
    # On YouTube, the same video downloads or gives 403 depending on the client it
    # is requested with (see ytdlp.py): they are tried in order, as in "Watch
    # online".
    last = None
    for args in ytdlp.youtube_attempts(url):
        try:
            with yt_dlp.YoutubeDL({**opts, **({"extractor_args": args} if args else {})}) as ydl:
                info = ydl.extract_info(url, download=True)
                if info.get("entries") and not info.get("formats"):
                    info = next(iter(info["entries"]), None) or info
                media = Path(ydl.prepare_filename(info))
            ytdlp.youtube_worked(args)
            break
        except yt_dlp.utils.DownloadError as e:
            last = e
    else:
        # Without this you got "ERROR: unable to download video data: HTTP
        # Error 403: Forbidden", which doesn't say what to do.
        if ytdlp.is_blocked(last):
            raise jobs.JobError("err.geo_blocked", ytdlp.BLOCKED_MSG) from last
        raise last
    # yt-dlp names the file with the exact tag YouTube served ("ja", "pt-BR"…), so
    # any one starting with the language is looked for.
    stem = media.with_suffix("")
    tags = languages.sub_tags(lang)          # ARD labels them «deu», not «de»
    vtt = next((q for t in tags
                for q in stem.parent.glob(f"{glob.escape(stem.name)}.{t}*.vtt")), None)
    manual = any(k == t or k.startswith(t + "-")
                 for k in (info.get("subtitles") or {}) for t in tags)
    return {"media_path": str(media),
            "title": info.get("title") or media.stem,
            "subtitles": str(vtt) if vtt else None,
            "subs_kind": "youtube_subs" if manual else "youtube_auto",
            "duration": float(info.get("duration") or 0)}

"""ffmpeg helpers: card audio cut, video frame, browser-safe remux."""
import functools
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import jobs

FFMPEG = "ffmpeg"
BROWSER_OK = {".mp4", ".m4v", ".mov", ".webm", ".mp3", ".m4a", ".wav", ".aac", ".ogg"}

# Cross-platform resolution of ffmpeg/ffprobe: first the PATH (brew/apt/
# winget); if not there, static-ffmpeg downloads static binaries once (key on
# Windows, where installing ffmpeg by hand was the biggest friction).
_EXES: dict[str, str] = {}


def _exe(name: str) -> str:
    if name in _EXES:
        return _EXES[name]
    path = shutil.which(name)
    if not path:
        try:
            from static_ffmpeg import run as _sf
            ff, fp = _sf.get_or_fetch_platform_executables_else_raise()
            path = ff if name == "ffmpeg" else fp
        except Exception:
            path = name                   # so the error mentions "ffmpeg"
    _EXES[name] = path
    return path


def _static_ready() -> bool:
    """Is the ffmpeg the app brings already downloaded? Without downloading it."""
    try:
        from static_ffmpeg import run as _sf
        return (Path(_sf.get_platform_dir()) / "installed.crumb").exists()
    except Exception:
        return False


def _fetch_static() -> None:
    from static_ffmpeg import run as _sf
    _sf.get_or_fetch_platform_executables_else_raise()


_FETCH: dict = {"thread": None}


def ffmpeg_available() -> bool:
    """Is there ffmpeg? If missing, it downloads in the background and the answer
    comes at once: it's 42-72 MB, and the first-day guide waits for this
    response to show."""
    if shutil.which("ffmpeg") or _static_ready():
        return True

    def work():
        try:
            _fetch_static()
        except Exception as e:                          # noqa: BLE001
            logging.getLogger("media").warning("ffmpeg no se pudo bajar: %s", e)
    t = _FETCH["thread"]
    if t is None or not t.is_alive():
        _FETCH["thread"] = t = threading.Thread(target=work, daemon=True)
        t.start()
    return False


# Trims leading and trailing silence leaving ~0.1 s of air (ffmpeg threshold
# VAD, no dependencies). areverse lets the end be treated as if it were the
# start. Conservative threshold (-40 dB) so as not to eat soft speech.
_SILENCEREMOVE = (
    "silenceremove=start_periods=1:start_silence=0.1:start_threshold=-40dB:"
    "detection=peak,areverse,"
    "silenceremove=start_periods=1:start_silence=0.1:start_threshold=-40dB:"
    "detection=peak,areverse"
)


class Remote(str):
    """A URL that ffmpeg has to request with the extraction's headers.

    Some sites only serve the file to the browser it was extracted with (ok.ru
    signs its mp4 files with srcAg=CHROME), and answer 400 to ffmpeg, which
    presents itself as "Lavf". It is a str so that it reaches ffmpeg through
    the same functions as always, without changing their signatures.

    via: the proxy to ask for it through (`door.url()`, what a web page brings).
    hls: it was seen to be a list of pieces (HLS), whatever it is called."""

    headers: dict
    via: str
    hls: bool

    def __new__(cls, url: str, headers: dict, via: str = "", hls: bool = False):
        obj = super().__new__(cls, url)
        obj.headers = dict(headers)
        obj.via = via
        obj.hls = hls
        return obj


class Gap(OSError):
    """The sound came, but with a stretch missing: a piece that didn't arrive. What there
    is stays written, each thing at its time and silence in the hole."""


def _remote(src) -> bool:
    return isinstance(src, Remote) or str(src).startswith(("http://", "https://"))


_HOLE = 60           # a jump of the clock up to this long is a piece that didn't come
_LEAD = 3.0          # seconds asked for before the stretch and thrown away: the first ones have no clock


_INTERNET = "http,https,httpproxy,tls,tcp,crypto,data"


def _is_list(src) -> bool:
    """Whether it is a list of pieces of the internet (HLS)."""
    return _remote(src) and (getattr(src, "hls", False) or urlsplit(str(src)).path.lower().endswith(".m3u8"))


@functools.cache
def _picky() -> bool:
    """Whether this ffmpeg refuses the pieces whose name doesn't end like a film's, which
    no browser looks at. It does it so that a list can't lead it to a file of the
    computer: the list is left with the internet only (_INTERNET) and told not to look at
    names. An ffmpeg that doesn't know the option (the app's own, 7.0) opens nothing with it."""
    try:
        said = subprocess.run([_exe("ffmpeg"), "-hide_banner", "-h", "demuxer=hls"], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return b"extension_picky" in said.stdout


def _input(src) -> list[str]:
    """«-i src», with the HTTP headers in front if src carries them.

    From ten seconds on, ffmpeg takes a jump of the clock for a film that starts counting
    again, and joins both sides. In a list it is a piece that didn't arrive, or the start
    of a long one."""
    clock = ["-dts_delta_threshold", str(_HOLE)] if _remote(src) else []
    if _is_list(src):
        clock += ["-f", "hls", "-protocol_whitelist", _INTERNET, *(["-extension_picky", "0"] if _picky() else [])]
    headers = getattr(src, "headers", None)
    if not headers:
        return [*clock, "-i", src]
    return [*clock, "-headers", "".join(f"{k}: {v}\r\n" for k, v in headers.items()),
            "-i", str(src)]


def _by_the_clock(start: float) -> tuple[list[str], str]:
    """How to begin at `start` in a list of sound only (_sound_only): what goes before the
    input, and the filter that throws away what comes before."""
    return (["-copyts", "-start_at_zero", "-ss", f"{max(0.0, start - _LEAD):.3f}"],
            f"asetpts=PTS-{start:.3f}/TB,atrim=start=0")


def audio_cmd(src: str, start: float, end: float, out: str,
              pad: float = 0.25, trim: bool = False, sound_only: bool = False) -> list[str]:
    s = max(0.0, start - pad)
    dur = round(end + pad - s, 3)
    # "-ss 0" isn't nothing: in a list it can leave out the first moment
    seek, only = (["-ss", str(round(s, 3))] if s > 0 else []), []
    if sound_only and s > 0:
        seek, by_the_clock = _by_the_clock(s)
        only = [by_the_clock]
    if trim:                 # the end is measured before: if not, the next sentence would fill what was taken away
        only += [f"atrim=end={dur}", _SILENCEREMOVE]
    return [_exe("ffmpeg"), "-y", *seek, *_input(src), "-t", str(dur), *(["-af", ",".join(only)] if only else []),
            "-vn", "-c:a", "libmp3lame", "-q:a", "4", out]


# The sizes of a card's picture, by the card_picture setting
PICTURES = {"light": 420, "sharp": 720, "hd": 1280}
STILL = 640
CLIP_FPS = 12


def _fit(width: int) -> str:
    """That wide, or as the film if it is narrower. In even numbers, for yuv420p."""
    return f"scale='trunc(min({width},iw)/2)*2':-2:flags=lanczos"


def frame_cmd(src: str, ts: float, out: str, width: int = STILL) -> list[str]:
    return [_exe("ffmpeg"), "-y", "-ss", str(round(ts, 3)), *_input(src),
            "-frames:v", "1", "-vf", _fit(width), "-q:v", "3", out]


def clip_cmd(src: str, start: float, end: float, out: str,
             max_dur: float = 6.0, width: int = PICTURES["light"]) -> list[str]:
    """The pictures of a line for its card, silent (the audio field carries the
    sound) and capped to max_dur seconds. Without losing anything: _animated_webp
    compresses them.

    `-t` goes BEFORE `-i`: after it, it limits what is written and not what is
    read. A card at minute 1 of a 76-minute video took 70 seconds."""
    dur = round(min(end - start, max_dur), 3)
    return [_exe("ffmpeg"), "-y", "-ss", str(round(start, 3)),
            "-t", str(dur), *_input(src), "-an",
            "-vf", f"fps={CLIP_FPS},{_fit(width)},format=yuv420p", "-c:v", "ffv1", out]


def _animated_webp(src: str, out: str) -> None:
    """Homebrew's ffmpeg can't write WebP, and a GIF weighs three times as much. PyAV
    can, and it is in every install: it comes with faster-whisper."""
    from fractions import Fraction

    import av
    with av.open(src) as film, av.open(out, "w", format="webp", options={"loop": "0"}) as webp:
        to = None
        for i, frame in enumerate(film.decode(video=0)):
            if to is None:
                to = webp.add_stream("libwebp_anim", rate=CLIP_FPS)
                to.width, to.height, to.pix_fmt = frame.width, frame.height, "yuv420p"
                to.options = {"quality": "70"}
            frame.pts, frame.time_base = i, Fraction(1, CLIP_FPS)
            webp.mux(to.encode(frame))
        if to is None:
            raise ValueError("no pictures in that line")
        webp.mux(to.encode(None))


def animated_clip(src, start, end, out, max_dur=6.0, timeout=90, width=PICTURES["light"]):
    whole = Path(f"{out}.mkv")
    try:
        _run(clip_cmd(src, start, end, str(whole), max_dur, width), timeout=timeout)
        _animated_webp(str(whole), str(out))
    finally:
        whole.unlink(missing_ok=True)


def merge_ranges(ranges, gap: float = 0.6, pad: float = 0.15):
    """Merges nearby stretches of dialogue (and adds air) so the condensed audio
    sounds natural and the ffmpeg command isn't miles long."""
    out: list[list[float]] = []
    for a, b in sorted((float(a), float(b)) for a, b in ranges):
        if b <= a:
            continue                       # degenerate stretch: not dialogue
        a, b = max(0.0, a - pad), b + pad
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def condensed_audio(src: str, ranges, out: str, timeout: float = 1800) -> float:
    """Condensed audio: only the stretches with dialogue, concatenated into an mp3.

    It is the immersion method's passive listening: a 50 min episode becomes
    ~20 min of pure dialogue for the phone. `aselect` in a single pass (no
    thousands of temporary files). Returns the resulting duration.
    """
    rs = merge_ranges(ranges)
    if not rs:
        raise jobs.JobError("err.no_dialogue", "sin tramos de diálogo")
    sel = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in rs)
    _run([_exe("ffmpeg"), "-y", *_input(src),
          "-af", f"aselect='{sel}',asetpts=N/SR/TB",
          "-vn", "-c:a", "libmp3lame", "-q:a", "5", out], timeout=timeout)
    return sum(b - a for a, b in rs)


def download_window(src: str, start: float, dur: float, out: str,
                    timeout: float = 120) -> None:
    """Copies (without re-encoding) the window [start, start+dur] to a local mp4.

    For streaming sources: it makes a SINGLE network seek and leaves the
    material on disk. Without this, the clip (which decodes several seconds of
    HD video from the stream) took minutes and used up the timeout, falling
    back to image only.
    Without re-encoding it has to begin at a whole picture, seconds before. ffmpeg writes in
    the file that those don't count (an edit list), and its t=0 is `start`. That is why
    there is no -avoid_negative_ts here: with make_zero they did count, and the card's
    picture was that of a moment before.
    """
    ran = _run([_exe("ffmpeg"), "-y", "-ss", str(round(max(0.0, start), 3)),
          *_input(src), "-t", str(round(dur, 3)), "-c", "copy",
          "-movflags", "+faststart", out],
         timeout=timeout)
    if ran and _in_pieces(src):        # what it carries, for cut_audio: already known here
        _note_kinds(src, ran.stderr.decode("utf-8", "replace"))


def listen_cmd(src, out: str, start: float = 0.0, length: float = 0.0, sound_only: bool = False,
               jump: bool = True) -> list[str]:
    """Only the audio, as Whisper hears it (16 kHz, mono), reporting progress on
    standard output. With start/length, only that stretch. What comes is written at once:
    it gets listened to meanwhile (feed.py). sound_only: what _sound_only says. jump: False
    for a few pieces put together, whose clock may start again halfway: what goes before
    `start` is read and thrown away."""
    # a piece that doesn't arrive is only a warning for ffmpeg: async=1 leaves its hole in
    # silence. If not, from there on every line would be early
    far, fill = _remote(src), "aresample=async=1:first_pts=0"
    seek = ["-ss", f"{start:.3f}"] if start > 0 else []
    if sound_only and start > 0:
        seek, by_the_clock = _by_the_clock(start)
        fill = f"{by_the_clock},{fill}"
    cut = ["-t", f"{length:.3f}"] if length > 0 else []
    return [_exe("ffmpeg"), "-y", "-nostdin", "-v", "warning" if far else "error",
            *(seek if jump else []), *_input(src), *([] if jump else seek), *cut,
            "-vn", *(["-af", fill] if far else []), "-ac", "1", "-ar", "16000",
            "-progress", "pipe:1", "-nostats", "-flush_packets", "1", out]


def silent(wav: str) -> bool:
    """Whether nothing at all sounds in a wav of extract_audio (16 bits)."""
    import array
    import wave
    with wave.open(wav, "rb") as w:
        heard = array.array("h", w.readframes(w.getnframes()))
    return not heard or max(max(heard), -min(heard)) < 33          # -60 dB


def extract_audio(src, out: str, duration: float = 0, progress=None,
                  timeout: float = 3600, start: float = 0.0, length: float = 0.0, stop=None) -> None:
    """Downloads a stream's audio to a local wav for Whisper. stop: an Event that leaves
    it halfway (then it raises, like any other failure).

    progress(p) receives progress from 0 to 1. A film from ok.ru in its 240p
    version is 205 MB: a couple of minutes without notice would look hung."""
    if hasattr(src, "save"):              # in pieces: only those of the stretch (webaudio.Pieces)
        part = Path(out).with_suffix(".part")
        try:
            begins = src.save(part, start, length, timeout, told=progress or (lambda p: None), stop=stop)
            rc, err, _ = _ffmpeg(listen_cmd(str(part), out, max(0.0, start - begins), length, jump=False), part,
                                 time.monotonic() + timeout, stop)
            if rc != 0:
                raise subprocess.CalledProcessError(rc, "ffmpeg", stderr=err[-4000:])
            return
        finally:
            part.unlink(missing_ok=True)
    until = time.monotonic() + timeout
    only = start > 0 and _in_pieces(src) and _sound_only(src, until, stop)
    rc, err, last = _ffmpeg(listen_cmd(src, out, start, length, only), src, until, stop, duration, progress)
    if rc != 0:
        raise subprocess.CalledProcessError(rc, "ffmpeg", stderr=err[-4000:])
    if progress and last < 1.0:
        progress(1.0)
    if _remote(src) and length and (_LOST.search(err) or _wav_secs(out) < length - 3):
        raise Gap("a stretch of the sound didn't come")


def _ffmpeg(cmd: list[str], src, until: float, stop=None, duration: float = 0, progress=None) -> tuple[int, str, float]:
    """Runs it to the end, to `until` or to `stop`. (how it ended, what it said, the last
    thing told to progress)"""
    import tempfile
    import threading
    # by the environment and not with -http_proxy: this way it also reaches the pieces
    # of a list and its keys, in every version of ffmpeg
    via = getattr(src, "via", "")
    env = {**{k: v for k, v in os.environ.items() if k.lower() != "no_proxy"}, "http_proxy": via} if via else None
    said = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")  # noqa: SIM115
    with said:                            # not a pipe: with much to say, it would fill up
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=said, text=True, encoding="utf-8", errors="replace", env=env)
        over = threading.Event()

        def watch():                      # ffmpeg waiting for a site says nothing and hears nothing
            while not over.wait(0.1):
                if time.monotonic() > until or (stop and stop.is_set()):
                    return proc.kill()
        threading.Thread(target=watch, daemon=True).start()
        try:
            last = _follow(proc.stdout, duration, progress)
            rc = proc.wait()
        finally:
            over.set()
        said.seek(0)
        return rc, said.read(200_000), last


_ONLY: dict[str, bool] = {}               # what was found out about each list


def _in_pieces(src) -> bool:
    return _remote(src) and (getattr(src, "hls", False) or ".m3u8" in str(src).lower())


def _sound_only(src, until: float, stop=None) -> bool:
    """Whether a list of pieces carries sound and no picture. Jumping into one of those,
    ffmpeg is left without the film's clock and takes the start of the piece for the second
    it was asked for: everything would come late, up to a whole piece (ten seconds), and
    each stretch by a different amount. It has to be told to go by the clock (_by_the_clock).
    With picture it knows, and it is better left alone: the sound may begin after it."""
    if str(src) not in _ONLY:
        rc, said, _ = _ffmpeg([_exe("ffmpeg"), "-nostdin", "-v", "info", *_input(src)], src, until, stop)
        if not _note_kinds(src, said):    # the site doesn't give it: no need to ask again
            raise subprocess.CalledProcessError(rc or 1, "ffmpeg", stderr=said[-4000:])
    return _ONLY[str(src)]


def _note_kinds(src, said: str) -> bool:
    """Keeps what ffmpeg said that a list carries. False: it didn't say."""
    if kinds := set(_KIND.findall(said)):
        _ONLY.pop(str(src), None)
        while len(_ONLY) >= 50:
            del _ONLY[next(iter(_ONLY))]
        _ONLY[str(src)] = kinds == {"Audio"}
    return bool(kinds)


_KIND = re.compile(r"Stream #\S+: (Audio|Video)\b")
_LOST = re.compile(r"Failed to open segment|Error when loading first segment|Stream ends prematurely", re.I)


def _wav_secs(path: str) -> float:
    """What a wav of the ones for Whisper lasts."""
    return max(0, Path(path).stat().st_size - 44) / 32000


def _follow(lines, duration: float, progress) -> float:
    """Reads what ffmpeg says of how far it is, up to the end. Returns the last thing told."""
    last = 0.0
    for line in lines:
        if not (progress and duration and line.startswith("out_time_us=")):
            continue
        try:
            p = int(line.split("=", 1)[1]) / 1e6 / duration
        except ValueError:                # "N/A" before the first packet
            continue
        p = min(1.0, max(0.0, p))
        if p > last:
            last = p
            progress(p)
    return last


# Without a timeout, an expired stream URL leaves ffmpeg hung for minutes and
# blocks the library (thumbnails) or the whole mining.
def _run(cmd: list[str], timeout: float = 90):
    return subprocess.run(cmd, check=True, capture_output=True, timeout=timeout)


def cut_audio(src, start, end, out, pad=0.25, trim=False):
    only = start > pad and _in_pieces(src) and _sound_only(src, time.monotonic() + 45)
    _run(audio_cmd(src, start, end, out, pad, trim, only))


def cut_recording(src, start, end, out, pad=0.25):
    """The line's sound out of what the extension recorded. The browser writes a
    webm with no index and no length: -ss goes after -i, reading from the start
    (it is a few seconds long) instead of jumping."""
    s = max(0.0, start - pad)
    _run([_exe("ffmpeg"), "-y", "-i", str(src), "-ss", str(round(s, 3)),
          "-t", str(round(end + pad - s, 3)), "-vn", "-c:a", "libmp3lame", "-q:a", "4", str(out)])


def snapshot(src, ts, out, width=STILL):
    _run(frame_cmd(src, ts, out, width), timeout=45)


def duration(src: str) -> float:
    try:
        p = subprocess.run(
            [_exe("ffprobe"), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", src],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        return float(p.stdout.strip())
    except (ValueError, subprocess.TimeoutExpired):
        return 0.0


# ---------- what a video carries inside ----------
# Subtitles that are text, and the file each kind goes to. They are taken as they come: the
# encoding and the commands of an .ass are for subs.py. Those of an mp4 aren't a file by
# themselves, and ffmpeg has to make one.
_LINES = {"subrip": ".srt", "ass": ".ass", "ssa": ".ass", "webvtt": ".vtt", "mov_text": ".srt", "text": ".srt"}
_REWRITTEN = ("mov_text", "text")
_PICTURES = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}
# sound that every browser plays inside an mp4
_HEARD = {"aac", "mp3", "opus", "flac"}
# what isn't marked in the file, but said in the track's title
_TITLED = {"forced": re.compile(r"\b(forced|forc[eé]e?s?|for[çz]a[dt]\w+|signs)\b", re.I),
           "deaf": re.compile(r"\b(sdh|cc|hearing|sourds|malentendants|s[ou]rdos|sords|udenti|hörgesch\w+)\b", re.I),
           "comment": re.compile(r"comm?ent|audio ?descri", re.I)}


def inside(src: Path) -> tuple[list[dict], float]:
    """(the tracks of a file, the seconds it lasts). Nothing if it can't be told: a file
    opens all the same without knowing it."""
    try:
        p = subprocess.run(
            [_exe("ffprobe"), "-v", "error", "-show_entries",
             "stream=index,codec_type,codec_name,channels:stream_tags=language,title,name:stream_disposition:format=duration",
             "-of", "json", str(src)], capture_output=True, timeout=30)
        found = json.loads(p.stdout.decode("utf-8", "replace"))
        return [_track(x) for x in found.get("streams", [])], float(found.get("format", {}).get("duration") or 0)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        logging.getLogger("media").warning("no se pudo mirar dentro del vídeo: %s", e)
        return [], 0.0


def _track(x: dict) -> dict:
    tags, marks = x.get("tags", {}), x.get("disposition", {})
    lang = tags.get("language", "").strip().lower()
    title = " ".join((tags.get("title") or tags.get("name") or "").split())[:80]
    marked = {"forced": marks.get("forced"), "deaf": marks.get("hearing_impaired"),
              "comment": marks.get("comment") or marks.get("visual_impaired")}
    return {"index": x["index"], "type": x.get("codec_type", ""), "codec": x.get("codec_name", ""),
            "lang": "" if lang in ("und", "mis", "zxx") else lang, "title": title, "default": bool(marks.get("default")),
            "channels": x.get("channels") or 0,
            **{k: bool(on or _TITLED[k].search(title)) for k, on in marked.items()}}


def in_language(track: dict, tags: list[str]) -> bool:
    """tags: languages.sub_tags. «fr-CA» counts as «fr»."""
    return re.split("[-_]", track["lang"])[0] in tags


def readable(tracks: list[dict]) -> list[dict]:
    return [t for t in tracks if t["type"] == "subtitle" and t["codec"] in _LINES]


def only_pictures(tracks: list[dict]) -> bool:
    """Its subtitles are images, like those of a DVD or a Blu-ray: there is no text to read."""
    return not readable(tracks) and any(t["codec"] in _PICTURES for t in tracks)


def lines_in(tracks: list[dict], tags: list[str]) -> list[dict]:
    """The subtitles that can be put on without asking, the best first: in the language
    studied, and of the whole film. The forced ones are only its signs, and with those on it
    would look as if it already had subtitles."""
    good = [t for t in readable(tracks) if in_language(t, tags) and not t["forced"] and not t["comment"]]
    return sorted(good, key=lambda t: (t["deaf"], not t["default"]))[:4]


def sound_in(tracks: list[dict], tags: list[str]) -> dict | None:
    """The sound track to keep when converting: the one in the language studied. None, and
    ffmpeg takes one by its own rule: there is a single one, or none says so."""
    heard = [t for t in tracks if t["type"] == "audio"]
    good = sorted((t for t in heard if in_language(t, tags)), key=lambda t: (t["comment"], t["deaf"], not t["default"]))
    return good[0] if good and len(heard) > 1 else None


def unheard(tracks: list[dict], chosen: dict | None) -> bool:
    """Whether the sound that is kept is one the browser would leave in silence, like the AC3
    and the DTS of many films. chosen: sound_in; without it, the one ffmpeg takes: the
    one marked, and then the one with more channels."""
    kept = chosen or max((t for t in tracks if t["type"] == "audio"),
                         key=lambda t: (t["default"], t["channels"]), default=None)
    return bool(kept) and kept["codec"] not in _HEARD


def lines_files(tracks: list[dict], base: Path) -> dict[Path, dict]:
    """Where to write each of these tracks."""
    return {base.with_name(f"{base.name}-{t['index']}{_LINES[t['codec']]}"): t for t in tracks}


def _lines_args(files: dict[Path, dict]) -> list[str]:
    return [x for path, t in files.items() for x in (
        "-map", f"0:{t['index']}", "-c:s", "srt" if t["codec"] in _REWRITTEN else "copy", str(path))]


def _ask(src: Path) -> list[str]:
    return [_exe("ffmpeg"), "-y", "-nostdin", "-progress", "pipe:1", "-nostats", "-i", str(src)]


def read_lines(src: Path, files: dict[Path, dict], secs: float = 0, progress=None) -> None:
    """Writes these tracks (lines_files). To find them the whole file has to be read. What a
    damaged one gives is good up to where it gets, and none is no reason to stop."""
    try:
        rc, err, _ = _ffmpeg([*_ask(src), *_lines_args(files)], src, time.monotonic() + 1800, None, secs, progress)
    except OSError as e:
        rc, err = 1, str(e)
    if rc != 0:
        logging.getLogger("media").warning("subtítulos del vídeo a medias: %s", err[-400:])


def ensure_browser_playable(src: Path, out_dir: Path, sound: dict | None = None, files: dict[Path, dict] | None = None,
                            secs: float = 0, progress=None, silent: bool = False) -> Path:
    """Remux (or transcode) into mp4 if the browser can't play `src`.

    sound: the track to keep (sound_in). files: the subtitles to write on the way
    (lines_files), because each reading of a film of several gigabytes counts.
    silent: its sound has to be made into another (unheard)."""
    if src.suffix.lower() in BROWSER_OK:
        if files:
            read_lines(src, files, secs, progress)
        return src
    out = out_dir / (src.stem + ".mp4")
    if out.exists():
        return out
    # V: a picture, and not the cover some files bring as if it were one
    maps = ["-map", "0:V:0?", "-map", f"0:{sound['index']}"] if sound else []
    copy = ["-c", "copy"]
    # two channels: from the six of a cinema, the voice goes to both sides
    voiced = [*copy, "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac"]
    # remux/transcode of large local files: legitimately slow
    for how, limit in (*([(voiced, 1800)] if silent else []), (copy, 1800), (encode, 3600)):
        for lines in ([_lines_args(files), []] if files else [[]]):     # the video matters more than its lines
            until = time.monotonic() + limit
            rc, err, _ = _ffmpeg([*_ask(src), *maps, *how, "-movflags", "+faststart", str(out), *lines],
                                 src, until, None, secs, progress)
            if rc == 0:
                return out
            if time.monotonic() > until:
                raise subprocess.TimeoutExpired("ffmpeg", limit)
    raise subprocess.CalledProcessError(rc, "ffmpeg", stderr=err[-4000:])

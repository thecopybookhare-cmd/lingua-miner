"""ffmpeg helpers: card audio cut, video frame, browser-safe remux."""
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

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

    via: the proxy to ask for it through (`door.url()`, what a web page brings)."""

    headers: dict
    via: str

    def __new__(cls, url: str, headers: dict, via: str = ""):
        obj = super().__new__(cls, url)
        obj.headers = dict(headers)
        obj.via = via
        return obj


class Gap(OSError):
    """The sound came, but with a stretch missing: a piece that didn't arrive. What there
    is stays written, each thing at its time and silence in the hole."""


def _remote(src) -> bool:
    return isinstance(src, Remote) or str(src).startswith(("http://", "https://"))


_HOLE = 60           # a jump of the clock up to this long is a piece that didn't come
_LEAD = 3.0          # seconds asked for before the stretch and thrown away: the first ones have no clock


def _input(src) -> list[str]:
    """«-i src», with the HTTP headers in front if src carries them.

    From ten seconds on, ffmpeg takes a jump of the clock for a film that starts counting
    again, and joins both sides. In a list it is a piece that didn't arrive, or the start
    of a long one."""
    clock = ["-dts_delta_threshold", str(_HOLE)] if _remote(src) else []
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


def frame_cmd(src: str, ts: float, out: str) -> list[str]:
    return [_exe("ffmpeg"), "-y", "-ss", str(round(ts, 3)), *_input(src),
            "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "3", out]


def clip_cmd(src: str, start: float, end: float, out: str,
             max_dur: float = 6.0) -> list[str]:
    """Animated GIF clip of the segment for the flashcard (silent — the
    audio field carries sound). Palette pass keeps size/quality sane.
    GIF over WebP: Homebrew's ffmpeg ships without libwebp, and GIF
    plays everywhere Anki runs. Capped to max_dur seconds.

    `-t` goes BEFORE `-i`: after it, it limits what is written and not what is
    read, and palettegen waits for the end of the file. A card at minute 1 of a
    76-minute video took 70 seconds."""
    dur = round(min(end - start, max_dur), 3)
    vf = ("fps=8,scale=420:-2:flags=lanczos,split[s0][s1];"
          "[s0]palettegen=max_colors=128[p];"
          "[s1][p]paletteuse=dither=bayer:bayer_scale=4")
    return [_exe("ffmpeg"), "-y", "-ss", str(round(start, 3)),
            "-t", str(dur), *_input(src), "-an", "-filter_complex", vf,
            "-loop", "0", out]


def animated_clip(src, start, end, out, max_dur=6.0, timeout=90):
    _run(clip_cmd(src, start, end, out, max_dur), timeout=timeout)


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
    material on disk. Without this, the GIF (which decodes several seconds of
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
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=said, text=True, env=env)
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
    return _remote(src) and ".m3u8" in str(src).lower()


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


def snapshot(src, ts, out):
    _run(frame_cmd(src, ts, out), timeout=45)


def duration(src: str) -> float:
    try:
        p = subprocess.run(
            [_exe("ffprobe"), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", src],
            capture_output=True, text=True, timeout=30)
        return float(p.stdout.strip())
    except (ValueError, subprocess.TimeoutExpired):
        return 0.0


def ensure_browser_playable(src: Path, out_dir: Path) -> Path:
    """Remux (or transcode) into mp4 if the browser can't play `src`."""
    if src.suffix.lower() in BROWSER_OK:
        return src
    out = out_dir / (src.stem + ".mp4")
    if out.exists():
        return out
    # remux/transcode of large local files: legitimately slow
    try:
        _run([_exe("ffmpeg"), "-y", "-i", str(src), "-c", "copy",
              "-movflags", "+faststart", str(out)], timeout=1800)
    except subprocess.CalledProcessError:
        _run([_exe("ffmpeg"), "-y", "-i", str(src), "-c:v", "libx264", "-preset",
              "veryfast", "-crf", "23", "-c:a", "aac",
              "-movflags", "+faststart", str(out)], timeout=3600)
    return out

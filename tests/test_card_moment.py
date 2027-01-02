"""A card's picture, clip and sound are those of its line, not of a moment before. With the
real ffmpeg, and a film whose picture says the second it is at."""
import shutil
import subprocess
from unittest.mock import patch

import pytest

from app import media
from tests.test_listen_gaps import SAID, _loud, _serve, long, long_server  # noqa: F401

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")
W, H = 160, 32


@pytest.fixture(scope="module")
def bars(tmp_path_factory):
    """Thirty seconds, ten pictures each: which one it is, in black and white bars. In
    pieces of twelve seconds, as film.m3u8, and whole, as film.mp4."""
    d = tmp_path_factory.mktemp("bars")
    number = f"color=black:s={W}x{H}:r=10:d=30,format=gray,geq=lum='if(bitand(floor(T*10+0.01),pow(2,floor(X/16))),235,16)',format=yuv420p"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", number, "-f", "lavfi", "-i", "sine=440:duration=30",
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "60", "-c:a", "aac", str(d / "film.mp4")], check=True, timeout=30)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(d / "film.mp4"), "-c", "copy", "-f", "hls", "-hls_time", "12",
                    "-hls_playlist_type", "vod", "-hls_segment_filename", str(d / "s%d.ts"), str(d / "film.m3u8")], check=True, timeout=30)
    return d


@pytest.fixture
def bars_server(bars):
    yield from _serve(bars)


def _seconds(path) -> list[float]:
    """The second each picture of a file says."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                         check=True, capture_output=True, timeout=30).stdout
    middle = [k + W * (H // 2) for k in range(0, len(raw), W * H)]
    return [sum((raw[row + 16 * bit + 8] > 120) << bit for bit in range(W // 16)) / 10 for row in middle]


@pytest.mark.parametrize("start", [0.4, 13.4, 23.5])
@pytest.mark.parametrize("name", ["film.m3u8", "film.mp4"])
def test_the_picture_is_the_one_of_the_line(bars, bars_server, tmp_path, name, start):
    """It began at the start of the piece, up to ten seconds before (27 Dec 2026)."""
    src = media.Remote(bars_server[0], {}) if name == "film.m3u8" else str(bars / name)
    win, still, clip = (str(tmp_path / x) for x in ("w.mp4", "p.jpg", "c.mkv"))
    media.download_window(src, start, 3.0, win)
    media.snapshot(win, 1.2, still)
    with patch.object(media, "_animated_webp", shutil.copy):      # not every ffmpeg reads an animated WebP
        media.animated_clip(win, 0.0, 2.5, clip)
    assert _seconds(still) == pytest.approx([start + 1.2], abs=0.11)
    seen = _seconds(clip)
    assert (seen[0], seen[-1]) == pytest.approx((start, start + 2.4), abs=0.21)


@pytest.mark.parametrize("trim", [False, True])
@pytest.mark.parametrize("start", [0, 2, 15, 23, 33])
@pytest.mark.parametrize("name", ["long", "seen"])
def test_the_sound_is_the_one_of_the_line(long_server, tmp_path, name, start, trim):  # noqa: F811
    """A radio programme comes in a list without picture: it began at the start of the piece."""
    out, wav = str(tmp_path / "a.mp3"), str(tmp_path / "a.wav")
    media.cut_audio(media.Remote(long_server[0].replace("film", name), {}), start, start + 12, out, pad=0.0, trim=trim)
    subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-ar", "16000", "-ac", "1", wav], check=True, timeout=30)
    said = SAID[start:start + 12]
    if trim:
        assert _loud(wav).strip(".") == said.strip(".")
    else:
        assert _loud(wav)[:12] == said and media._wav_secs(wav) == pytest.approx(12, abs=0.2)


def test_what_the_window_said_is_not_asked_again(long_server, tmp_path):  # noqa: F811
    """A piece of film can weigh ten megas: it isn't brought only to know what it is."""
    url, _, asked = long_server
    src = media.Remote(url.replace("film", "seen"), {})
    media.download_window(src, 15.0, 2.0, str(tmp_path / "w.mp4"))
    media.cut_audio(src, 15.0, 17.0, str(tmp_path / "a.mp3"))
    assert asked.count("seen.m3u8") == 2

"""The sound that gets heard while it is still coming. No ffmpeg: a thread writes the wav
as slowly as the test says."""
import threading
import time
import wave

import pytest

from app import feed

SEC = b"\1\0" * 16000


class Site:
    """fetch(a, w, out, told, stop): `pace` seconds of sound each time it is let through."""

    def __init__(self, *, wait=0.0, step=0.01, fail=None):
        self.asked, self.wait, self.step, self.fail, self.stopped = [], wait, step, fail, 0

    def __call__(self, a, w, out, told, stop):
        self.asked.append((a, w))
        if stop.wait(self.wait):
            self.stopped += 1
            return
        if self.fail:
            raise self.fail
        with open(out, "wb", buffering=0) as f:
            f.write(b"RIFF\xff\xff\xff\xffWAVEfmt " + b"\0" * 20 + b"LIST" + b"\0" * 12 + b"data\xff\xff\xff\xff")
            for n in range(round(w - a)):
                f.write(int(a + n).to_bytes(2, "little") * 16000)
                told((n + 1) / (w - a))
                if self.step and stop.wait(self.step):
                    self.stopped += 1
                    return


@pytest.fixture
def fed(tmp_path, monkeypatch):
    monkeypatch.setattr(feed, "PATIENCE", 0.1)
    monkeypatch.setattr(feed, "_LOOK", 0.02)
    (tmp_path / "f").mkdir()
    made = []

    def make(site):
        made.append(feed.Feed(site, tmp_path / "f" / "whisper-x"))
        return made[-1]
    yield make
    for f in made:
        f.close()


def _seconds(path) -> list[int]:
    """The second of the film each second of the wav is of."""
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        data = w.readframes(w.getnframes())
    return [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data) - 31999, 32000)]


def test_a_quick_site_gives_the_whole_window(fed):
    site = Site(step=0)
    f = fed(site)
    assert f.reach(100.0, 145.0, 415.0) == 145.0
    assert f.file.exists() and site.asked == [(100.0, 145.0)]
    assert f.reach(130.0, 235.0, 445.0) == 235.0
    assert site.asked[1:] == [(130.0, 235.0)], "each window asks for its own, as long as it comes at once"


def test_a_slow_site_is_heard_while_it_comes(fed):
    site = Site()
    f = fed(site)
    got = f.reach(100.0, 160.0, 415.0)
    assert 100.0 + feed.ENOUGH <= got < 160.0
    assert _seconds(f.file) == list(range(100, 100 + len(_seconds(f.file)))) and len(_seconds(f.file)) >= int(got - 100)
    more = f.reach(got - 4, got + 41, 415.0)
    assert more > got and _seconds(f.file)[0] == int(got - 4), "from the same download, where it had got to"
    assert len(site.asked) == 1


def test_a_slow_site_is_asked_for_a_long_stretch_from_then_on(fed):
    """Every new request makes it wait again for the index of the film."""
    site = Site()
    f = fed(site)
    a = 100.0
    while len(site.asked) < 2:
        a = f.reach(a, a + 45.0, a + 315.0) - 2
    assert site.asked[1][1] - site.asked[1][0] == 315.0


def test_a_jump_leaves_what_was_coming(fed):
    site = Site()
    f = fed(site)
    f.reach(100.0, 160.0, 415.0)
    f.reach(1000.0, 1045.0, 1315.0)
    assert [a for a, _ in site.asked] == [100.0, 1000.0] and site.stopped == 1, "one download at a time"


def test_whoever_waits_can_leave(fed):
    class Enough(Exception):
        pass

    def waiting(have, asked):
        raise Enough
    site = Site(wait=30)
    f = fed(site)
    t = time.monotonic()
    with pytest.raises(Enough):
        f.reach(0.0, 45.0, 315.0, waiting)
    f.close()
    assert time.monotonic() - t < 2 and site.stopped == 1


def test_it_says_how_far_it_is(fed):
    said = []
    fed(Site()).reach(100.0, 130.0, 415.0, lambda have, waited: said.append(have))
    assert said == sorted(said) and said[0] < 105 and said[-1] > 110


def test_what_fails_there_is_raised_here(fed):
    with pytest.raises(OSError, match="nothing"):
        fed(Site(fail=OSError("nothing"))).reach(0.0, 45.0, 315.0)


def test_nothing_is_left_on_disk(fed, tmp_path):
    f = fed(Site())
    f.reach(100.0, 160.0, 415.0)
    f.close()
    assert not list((tmp_path / "f").iterdir()) and threading.active_count() < 10


def test_a_download_that_starts_over_is_not_taken_by_halves(fed):
    """A source that dies halfway gives way to the next one, which begins the file again."""
    go = threading.Event()

    def fetch(a, w, out, told, stop):
        out.write_bytes(b"data\0\0\0\0" + SEC * 20)
        go.wait(5)
        out.write_bytes(b"data\0\0\0\0")
        stop.wait(0.3)
        out.write_bytes(b"data\0\0\0\0" + SEC * int(w - a))
    f = fed(fetch)
    assert f.reach(0.0, 60.0, 315.0) == pytest.approx(20.0, abs=0.1)
    go.set()
    time.sleep(0.1)
    assert f.reach(18.0, 63.0, 315.0) == 60.0
    assert len(_seconds(f.file)) == 42


def test_a_few_seconds_do_not_throw_away_what_is_coming(fed):
    """The arrow keys while one waits: starting over would mean waiting from scratch."""
    f = fed(Site())
    assert not f.near(100.0)
    f.reach(100.0, 160.0, 415.0)
    assert f.near(95.0) and f.near(130.0) and not f.near(40.0) and not f.near(300.0)

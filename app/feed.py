"""The sound of a film, heard while it is still coming.

Some sites give a film hardly faster than it lasts. Waiting there for a whole window
before listening means a minute without a line, and by then the film is further on."""
import threading
import time
import wave
from pathlib import Path

PATIENCE = 10.0     # seconds waited for a whole window before making do with what there is
ENOUGH = 15.0       # seconds of sound worth listening to on their own
NEAR = 20.0         # a jump this short doesn't throw away what is coming
_SECOND = 32000     # bytes of a second of the wavs for Whisper
_LOOK = 0.2


class _Run:
    """A download under way: [start, end] of the film, to `file`."""

    def __init__(self, fetch, start: float, end: float, file: Path):
        self.start, self.end, self.file = start, end, file
        self.told, self.error, self.spent = 0.0, None, False
        self.done, self.stop = threading.Event(), threading.Event()

        def work():
            try:
                fetch(start, end, file, self._tell, self.stop)
            except Exception as e:  # noqa: BLE001 — it is raised where it is waited for
                self.error = e
            finally:
                self.done.set()
        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def _tell(self, p: float):
        self.told = p

    def have(self) -> float:
        """The second of the film up to which there is sound to read."""
        try:
            return self.start + max(0, self.file.stat().st_size - 100) / _SECOND
        except OSError:
            return self.start

    def read(self, a: float, w: float) -> bytes:
        """The samples of [a, w]; fewer if they aren't there."""
        try:
            with open(self.file, "rb") as f:
                begins = f.read(4096).find(b"data") + 8          # ffmpeg puts its name before
                f.seek(begins + round((a - self.start) * _SECOND / 2) * 2)
                return f.read(round((w - a) * _SECOND / 2) * 2)
        except OSError:
            return b""


class Feed:
    """fetch(a, w, out, told, stop) writes to `out` the wav of that stretch, or raises;
    told(p): how far it is, from 0 to 1; stop: an Event, to leave it halfway.
    name: the path, without its ending, of the files it uses. One download at a time."""

    def __init__(self, fetch, name: Path):
        self.fetch, self.name, self.slow = fetch, Path(name), False
        self.run, self.count = None, 0
        self.file = self.piece = self.name.with_name(self.name.name + "-piece.wav")

    def reach(self, a: float, w: float, longest: float, waiting=lambda have, waited: None) -> float:
        """Waits for the sound of [a, w] and leaves in `self.file` what is to be heard:
        all of it or, if it comes slowly, what there is. Returns the second it gets to.
        longest: how far a slow site is asked for at once.
        waiting(have, waited) is called meanwhile; what it raises gets out of here."""
        run, began = self._under_way(a, w), time.monotonic()
        if not run:
            self.count += 1
            run = self.run = _Run(self.fetch, a, longest if self.slow else w,
                                  self.name.with_name(f"{self.name.name}-{self.count}.wav"))
        while True:
            over = run.done.wait(_LOOK)
            if run.error:
                self.close()
                raise run.error
            have, waited = run.have(), time.monotonic() - began
            if over:
                got = min(w, run.end)
            else:
                waiting(min(w, max(have, run.start + run.told * (run.end - run.start))), waited)
                if have >= w and w < run.end:
                    got = w
                elif waited >= PATIENCE and have - a >= ENOUGH:
                    got, self.slow = min(have, w), True
                else:
                    continue
            if over and (a, got) == (run.start, run.end):
                self.file, run.spent = run.file, True
                return got
            data = run.read(a, got)
            if not over and len(data) < (got - a) * _SECOND - 2:
                continue                      # it is starting over, from another source
            with wave.open(str(self.piece), "wb") as out:
                out.setparams((1, 2, 16000, 0, "NONE", ""))
                out.writeframes(data)
            self.file, run.spent = self.piece, got >= run.end
            return got

    def _under_way(self, a: float, w: float) -> _Run | None:
        """The download that [a, w] is in, if there is one."""
        run = self.run
        if run and not run.spent and run.start <= a and (w <= run.end or run.end - a >= ENOUGH):
            return run
        self.close()
        return None

    def near(self, t: float) -> bool:
        """Whether something is still coming from around there."""
        run = self.run
        return bool(run and not run.spent and run.start - NEAR <= t <= run.have() + NEAR)

    def close(self):
        """Leaves what was coming, and its files."""
        run, self.run = self.run, None
        if run:
            run.stop.set()
            run.thread.join(5)
            run.file.unlink(missing_ok=True)
        self.piece.unlink(missing_ok=True)

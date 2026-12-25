"""Windowed transcription: which stretch to hear, which lines to keep and where
to carry on.

Pure logic, no threads or disk: `run` only calls the functions it receives."""
import threading
import time
from contextlib import contextmanager

CHUNK = 300.0     # seconds each window advances
PAD = 15.0        # extra audio at the end, so as not to cut the last sentence
LEAD = 2.0        # start a bit before where the video is
MIN_GAP = 1.0     # smaller gaps count as done
_MERGE = 0.5      # stretches closer than this are merged
EDGE = 2.0        # what is heard again after a window cut where the sound had got to


class Moved(Exception):
    """The person jumped somewhere else: that window no longer matters."""


def add(cov, lo, hi):
    """New list of stretches with [lo, hi] mixed in, sorted and merged."""
    out = []
    for a, b in sorted([list(map(float, c)) for c in cov] + [[float(lo), float(hi)]]):
        if out and a - out[-1][1] < _MERGE:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def done(cov, dur):
    """Seconds covered within [0, dur]."""
    return sum(max(0.0, min(b, dur) - max(a, 0.0)) for a, b in cov)


def is_covered(cov, t):
    return any(a <= t < b for a, b in cov)


def _gaps(cov, dur):
    out, pos = [], 0.0
    for a, b in sorted(cov):
        if a > pos:
            out.append((pos, a))
        pos = max(pos, b)
    if dur > pos:
        out.append((pos, dur))
    return [(lo, min(hi, dur)) for lo, hi in out if min(hi, dur) - lo >= MIN_GAP]


def gap_at(cov, t, dur):
    """The gap that contains t, or the next one, or the first from 0."""
    gaps = _gaps(cov, dur)
    for lo, hi in gaps:
        if lo <= t < hi:
            return lo, hi
    for lo, hi in gaps:
        if lo > t:
            return lo, hi
    return gaps[0] if gaps else None


def keep(segs, a, w, last, chunk=CHUNK):
    """The lines kept from window [a, w] and where the next one starts."""
    if last:
        return [s for s in segs if s["start"] < w - 0.3], w
    kept, dropped = [], []
    for s in segs:
        ok = s["start"] < a + chunk and s["end"] < w - 1.0
        (kept if ok else dropped).append(s)
    hi = min([a + chunk] + [s["start"] for s in dropped])
    if kept:
        hi = max(hi, kept[-1]["end"])
    if hi < a + 1.0:                   # a single line fills it: better cut than lost
        return list(segs), w
    return kept, hi


class Bar:
    """What the bar says meanwhile. First, how far off the first lines are, which is what is
    being waited for; then, how much of the whole film there is.

    tell(key, p, args): p, from 0 to 1, or -1 while there is nothing to measure. site: the
    one that is asked for the sound, or nothing."""

    def __init__(self, tell, dur: float, done: float, site: str, clock=time.monotonic):
        self.tell, self.dur, self.done, self.site, self.clock = tell, dur, done / dur, site, clock
        self.first, self.best = not done, 0.0
        # what part of a window's time goes in waiting for its sound: learnt from the last one
        self.share, self.began, self.came = 0.5, None, None
        self.pace, self.tick = 5.0, 0.5       # seconds of film heard per second: learnt too

    def sound(self, a, w, have, waited):
        """Of [a, w], there is sound up to `have`."""
        if self.began is None:
            self.began = self.clock()
        if self.first and self.site and have <= a:
            return self.tell("job.asking" if waited < 8 else "job.asking_slow", -1, [self.site])
        # for the first lines, a little is enough (feed.ENOUGH)
        part = min(1.0, (have - a) / (min(w - a, 15.0) if self.first else w - a))
        self._say("job.first_sound", self.share * part, w - a)

    def heard(self, a, w, end):
        """[a, w] has been listened to up to `end`."""
        if self.came is None:
            self.came = self.clock()
            self.began = self.came if self.began is None else self.began
        self._say("job.first_listen", self.share + (1 - self.share) * (end - a) / (w - a), w - a)

    @contextmanager
    def listening(self, a, w):
        """Around what listens to [a, w]; gives the function to say how far it has got.
        Whisper hands over the text of half a minute at once: meanwhile the bar goes on by
        the pace of the previous window."""
        over, began, upto = threading.Event(), time.monotonic(), [a]

        def now():
            guess = a + min(0.9 * (w - a), self.pace * (time.monotonic() - began))
            self.heard(a, w, max(guess, upto[0]))

        def go():
            while not over.wait(self.tick):
                now()
        self.heard(a, w, a)
        ticker = threading.Thread(target=go, daemon=True)
        ticker.start()
        try:
            def heard(end):
                upto[0] = end
                now()
            yield heard
        finally:
            over.set()
            ticker.join()
        self.pace = (w - a) / max(time.monotonic() - began, 0.01)

    def saved(self, done):
        self.best = done if self.first else max(self.best, done)
        self.first, self.done = False, done
        if self.came is not None:
            self.share = min(0.95, (self.came - self.began) / max(self.clock() - self.began, 1e-6))
        self.began = self.came = None
        self._say("", 0.0, 0.0)

    def _say(self, key, part, secs):
        part = min(1.0, max(0.0, part))
        if not self.first:
            key, part = "job.live", min(1.0, self.done + part * secs / self.dur)
        self.best = max(self.best, part)
        self.tell(key, self.best, [round(self.best * 100)])


def run(*, dur, start, cov, listen, save, focus=lambda: None, progress=lambda p: None,
        first=CHUNK, reach=lambda a, w: w, clock=time.monotonic):
    """Goes through the gaps from `start`, window by window. Returns the
    stretches done.

    listen(a, w) gives the stretch's lines in absolute time; save(lines, cov)
    receives those that are kept and the stretches already covered.

    first: how much the first window advances, there and after each jump. Short ones bring
    the first lines sooner; the ones after it double, up to CHUNK, as long as whoever has
    been watching from there doesn't run out of lines meanwhile.

    reach(a, w): waits for the sound of the stretch and says how far there is. All of it,
    or less if it comes slowly: then what there is gets heard already. It can raise Moved."""
    cov = [list(c) for c in cov]
    chunk, ahead = first, 0.0          # ahead: seconds of lines there are in front of the film
    cursor = max(0.0, start - LEAD)
    while True:
        f = focus()
        # only jump to a real gap: not to a remainder under MIN_GAP nor to the end
        if (f is not None and f < dur and not cursor <= f < cursor + chunk
                and not is_covered(cov, f)):
            hole = gap_at(cov, f, dur)
            if hole and hole[0] <= f < hole[1]:
                cursor, chunk, ahead = max(0.0, f - LEAD), first, 0.0
        gap = gap_at(cov, cursor, dur)
        if gap is None:
            return cov
        lo, hi_gap = gap
        a = cursor if lo <= cursor < hi_gap else lo
        if hi_gap - a < MIN_GAP:       # minimum tail: taken as done without hearing it
            cov = add(cov, a, hi_gap)
            save([], cov)
            progress(min(1.0, done(cov, dur) / dur))
            cursor = hi_gap
            continue
        w, began = min(a + chunk + PAD, hi_gap), clock()
        try:
            got = min(w, reach(a, w))
        except Moved:
            continue
        kept, nxt = keep(listen(a, got), a, got, got >= hi_gap, chunk if got == w else got - a - EDGE)
        took = clock() - began
        ahead += nxt - a - took
        if got == w and took * 2 < ahead:
            chunk = min(chunk * 2, CHUNK)
        cov = add(cov, a, nxt)
        save(kept, cov)
        progress(min(1.0, done(cov, dur) / dur))
        cursor = nxt

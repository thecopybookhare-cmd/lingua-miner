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
EARLY = 0.25      # up to this part of the film, what went before is wanted soon too
AHEAD = 600.0     # with lines for this long in front of the film, there is time for it
SOON = 60.0       # lines missing this close in front of the film are being waited for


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


def turn(cov, play, dur):
    """The second to go on from with the film at `play`, or None if there is nothing left.

    What is coming goes first, up to the end: whoever is halfway through wants what is left
    of the film, and what they have already watched goes after it. Except near the beginning
    (EARLY), where that is little: there it goes in as soon as there are lines for a while."""
    gaps = _gaps(cov, dur)
    if not gaps:
        return None
    ahead = next((max(lo, play - LEAD) for lo, hi in gaps if hi > play or hi >= dur), None)
    if ahead is None or gaps[0][0] < play - LEAD and play < EARLY * dur and ahead - play >= AHEAD:
        return gaps[0][0]
    return ahead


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
    being waited for; then, how much there is of what goes first (`turn`): the whole film,
    or from where it is to the end, and after that the rest.

    tell(key, p, args): p, from 0 to 1, or -1 while there is nothing to measure. site: the
    one that is asked for the sound, or nothing. play: where the film is."""

    def __init__(self, tell, dur: float, cov: list, site: str, play: float = 0.0, clock=time.monotonic):
        self.tell, self.dur, self.site, self.clock = tell, dur, site, clock
        self.first, self.best = not cov, 0.0
        self.key, self.base, self.done = "", play, 0.0
        self._count(cov, play)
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

    def _count(self, cov, play) -> bool:
        """What is counted from here on, and how much of it there is. Whether it is the
        same as until now."""
        was = self.key, self.base
        gaps = _gaps(cov, self.dur)
        if play < EARLY * self.dur:
            self.key = "job.live"
        elif any(hi > play for _, hi in gaps):
            self.key = "job.live_end"
            # it has jumped: back, or over something that isn't done
            if play < self.base or any(self.base < hi <= play for _, hi in gaps):
                self.base = play
        else:
            self.key = "job.live_before"
        start = self.base if self.key == "job.live_end" else 0.0
        self.size = self.dur - start
        self.done = min(1.0, done([[max(a, start), b] for a, b in cov if b > start], self.dur) / self.size)
        return (self.key, self.base) == was

    def saved(self, cov, play):
        """`cov` is what there is now, with the film at `play`."""
        same = self._count(cov, play) and not self.first
        self.best = max(self.best, self.done) if same else self.done
        self.first = False
        if self.came is not None:
            self.share = min(0.95, (self.came - self.began) / max(self.clock() - self.began, 1e-6))
        self.began = self.came = None
        self._say("", 0.0, 0.0)

    def _say(self, key, part, secs):
        part = min(1.0, max(0.0, part))
        if not self.first:
            key, part = self.key, min(1.0, self.done + part * secs / self.size)
        self.best = max(self.best, part)
        self.tell(key, self.best, [round(self.best * 100)])


def run(*, dur, start, cov, listen, save, focus=lambda: None, where=lambda: None,
        progress=lambda cov, play: None, first=CHUNK, reach=lambda a, w: w, clock=time.monotonic):
    """Goes through the gaps window by window, in the order that suits whoever is watching
    (`turn`). Returns the stretches done.

    listen(a, w) gives the stretch's lines in absolute time; save(lines, cov)
    receives those that are kept and the stretches already covered; progress(cov, play),
    the same with where the film is.

    start: where the film is on beginning. focus(): where it has just jumped to; where():
    where it is as it plays. None if it isn't known.

    first: how much the first window advances, there and after each jump. Short ones bring
    the first lines sooner; the ones after it double, up to CHUNK, as long as whoever has
    been watching from there doesn't run out of lines meanwhile.

    reach(a, w): waits for the sound of the stretch and says how far there is. All of it,
    or less if it comes slowly: then what there is gets heard already. It can raise Moved."""
    cov = [list(c) for c in cov]
    chunk, ahead = first, 0.0          # ahead: seconds of lines there are in front of the film
    play, cursor = start, None         # cursor: where the last window got to
    while True:
        for t in (focus(), where()):
            if t is not None and t < dur:
                play = t
        a = turn(cov, play, dur)
        if a is None:
            return cov
        hole = gap_at(cov, a, dur)
        # on the way to where the film is, a little behind it: there, nothing is skipped
        if cursor is not None and hole[0] <= cursor <= play < cursor + chunk and play < hole[1]:
            a = cursor
        if a != cursor:
            chunk, ahead = first if play - LEAD <= a < play + SOON else CHUNK, 0.0
        lo, hi_gap = hole
        if hi_gap - a < MIN_GAP:       # minimum tail: taken as done without hearing it
            cov = add(cov, a, hi_gap)
            save([], cov)
            progress(cov, play)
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
        progress(cov, play)
        cursor = nxt

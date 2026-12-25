"""Windowed transcription: which stretch to hear, which lines to keep and where
to carry on.

Pure logic, no threads or disk: `run` only calls the functions it receives."""
CHUNK = 300.0     # seconds each window advances
PAD = 15.0        # extra audio at the end, so as not to cut the last sentence
LEAD = 2.0        # start a bit before where the video is
MIN_GAP = 1.0     # smaller gaps count as done
_MERGE = 0.5      # stretches closer than this are merged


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
    if hi < a + 1.0:
        hi = a + chunk
    return kept, hi


def run(*, dur, start, cov, listen, save, focus=lambda: None, progress=lambda p: None,
        first=CHUNK):
    """Goes through the gaps from `start`, window by window. Returns the
    stretches done.

    listen(a, w) gives the stretch's lines in absolute time; save(lines, cov)
    receives those that are kept and the stretches already covered.

    first: how much the first window advances, there and after each jump; each one
    after it doubles, up to CHUNK. Short ones bring the first lines sooner."""
    cov = [list(c) for c in cov]
    chunk = first
    cursor = max(0.0, start - LEAD)
    while True:
        f = focus()
        # only jump to a real gap: not to a remainder under MIN_GAP nor to the end
        if (f is not None and f < dur and not cursor <= f < cursor + chunk
                and not is_covered(cov, f)):
            hole = gap_at(cov, f, dur)
            if hole and hole[0] <= f < hole[1]:
                cursor, chunk = max(0.0, f - LEAD), first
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
        w = min(a + chunk + PAD, hi_gap)
        kept, nxt = keep(listen(a, w), a, w, w >= hi_gap, chunk)
        chunk = min(chunk * 2, CHUNK)
        cov = add(cov, a, nxt)
        save(kept, cov)
        progress(min(1.0, done(cov, dur) / dur))
        cursor = nxt

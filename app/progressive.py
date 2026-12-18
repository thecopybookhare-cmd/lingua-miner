"""Transcripción por ventanas: qué tramo oír, qué líneas guardar y por dónde seguir.

Lógica pura, sin hilos ni disco: `run` solo llama a las funciones que recibe."""
CHUNK = 300.0     # segundos que avanza cada ventana
PAD = 15.0        # audio extra al final, para no cortar la última frase
LEAD = 2.0        # empezar un poco antes de donde está el vídeo
MIN_GAP = 1.0     # huecos menores cuentan como hechos
_MERGE = 0.5      # tramos más cerca que esto se unen


def add(cov, lo, hi):
    """Lista nueva de tramos con [lo, hi] mezclado, ordenada y unida."""
    out = []
    for a, b in sorted([list(map(float, c)) for c in cov] + [[float(lo), float(hi)]]):
        if out and a - out[-1][1] < _MERGE:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def done(cov, dur):
    """Segundos cubiertos dentro de [0, dur]."""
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
    """El hueco que contiene t, o el siguiente, o el primero desde 0."""
    gaps = _gaps(cov, dur)
    for lo, hi in gaps:
        if lo <= t < hi:
            return lo, hi
    for lo, hi in gaps:
        if lo > t:
            return lo, hi
    return gaps[0] if gaps else None


def keep(segs, a, w, last):
    """Las líneas que se guardan de la ventana [a, w] y dónde empieza la siguiente."""
    if last:
        return [s for s in segs if s["start"] < w - 0.3], w
    kept, dropped = [], []
    for s in segs:
        ok = s["start"] < a + CHUNK and s["end"] < w - 1.0
        (kept if ok else dropped).append(s)
    hi = min([a + CHUNK] + [s["start"] for s in dropped])
    if kept:
        hi = max(hi, kept[-1]["end"])
    if hi < a + 1.0:
        hi = a + CHUNK
    return kept, hi


def run(*, dur, start, cov, listen, save, focus=lambda: None, progress=lambda p: None):
    """Recorre los huecos desde `start`, ventana a ventana. Devuelve los tramos hechos.

    listen(a, w) da las líneas del tramo en tiempo absoluto; save(líneas, cov)
    recibe las que se guardan y los tramos ya cubiertos."""
    cov = [list(c) for c in cov]
    cursor = max(0.0, start - LEAD)
    while True:
        f = focus()
        # solo salta a un hueco de verdad: no a un resto menor que MIN_GAP ni al final
        if (f is not None and f < dur and not cursor <= f < cursor + CHUNK
                and not is_covered(cov, f)):
            hole = gap_at(cov, f, dur)
            if hole and hole[0] <= f < hole[1]:
                cursor = max(0.0, f - LEAD)
        gap = gap_at(cov, cursor, dur)
        if gap is None:
            return cov
        lo, hi_gap = gap
        a = cursor if lo <= cursor < hi_gap else lo
        if hi_gap - a < MIN_GAP:       # cola mínima: se da por hecha sin oírla
            cov = add(cov, a, hi_gap)
            save([], cov)
            progress(min(1.0, done(cov, dur) / dur))
            cursor = hi_gap
            continue
        w = min(a + CHUNK + PAD, hi_gap)
        kept, nxt = keep(listen(a, w), a, w, w >= hi_gap)
        cov = add(cov, a, nxt)
        save(kept, cov)
        progress(min(1.0, done(cov, dur) / dur))
        cursor = nxt

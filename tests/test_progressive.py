"""Ventanas de transcripción: qué tramo oír, qué líneas guardar, por dónde seguir."""
from app import progressive as P


def _film(dur):
    """Una línea de 4 s cada 10 s, y el `listen` que haría el audio cortado."""
    lines = [{"start": float(s), "end": s + 4.0, "text": f"l{s}", "words": []}
             for s in range(0, int(dur) - 4, 10)]
    heard = []

    def listen(a, w):
        heard.append((a, w))
        out = []
        for ln in lines:
            if ln["start"] < w and ln["end"] > a:
                out.append({**ln, "start": max(ln["start"], a), "end": min(ln["end"], w)})
        return out
    return lines, listen, heard


def _seg(s, e):
    return {"start": float(s), "end": float(e), "text": "x", "words": []}


def test_add_merges_and_sorts():
    cov = P.add([[100.0, 200.0]], 0.0, 50.0)
    assert cov == [[0.0, 50.0], [100.0, 200.0]]
    assert P.add(cov, 50.2, 100.0) == [[0.0, 200.0]]          # < 0.5 s se une
    assert P.add(cov, 40.0, 120.0) == [[0.0, 200.0]]          # solapa
    assert cov == [[0.0, 50.0], [100.0, 200.0]], "no toca la lista de entrada"
    assert P.done([[0.0, 50.0], [100.0, 200.0]], 300.0) == 150.0
    assert P.is_covered(cov, 0.0) and P.is_covered(cov, 49.9)
    assert not P.is_covered(cov, 50.0) and not P.is_covered(cov, 99.0)


def test_gap_at_wraps_to_the_start():
    cov = [[0.0, 100.0], [200.0, 300.0]]
    assert P.gap_at(cov, 150.0, 400.0) == (100.0, 200.0)       # el que contiene t
    assert P.gap_at(cov, 50.0, 400.0) == (100.0, 200.0)        # el siguiente
    assert P.gap_at(cov, 350.0, 400.0) == (300.0, 400.0)
    cov = [[100.0, 400.0]]
    assert P.gap_at(cov, 399.0, 400.0) == (0.0, 100.0)         # da la vuelta
    assert P.gap_at([[0.0, 400.0]], 10.0, 400.0) is None


def test_small_gaps_count_as_done():
    cov = [[0.0, 100.0], [100.8, 200.0]]
    assert P.gap_at(cov, 0.0, 200.0) is None
    assert P.gap_at([[0.0, 199.5]], 0.0, 200.0) is None


def test_keep_cuts_before_the_window_end():
    segs = [_seg(0, 4), _seg(250, 254), _seg(280, 315)]
    kept, hi = P.keep(segs, 0.0, 315.0, False)
    assert [s["start"] for s in kept] == [0.0, 250.0]
    assert hi == 280.0, "la siguiente empieza en el inicio de la línea cortada"


def test_keep_last_window_keeps_up_to_the_edge():
    segs = [_seg(0, 4), _seg(300, 304), _seg(310, 314.8), _seg(314.8, 315)]
    kept, hi = P.keep(segs, 0.0, 315.0, True)
    assert [s["start"] for s in kept] == [0.0, 300.0, 310.0]
    assert hi == 315.0


def test_silence_moves_one_chunk():
    assert P.keep([], 600.0, 915.0, False) == ([], 900.0)
    # una línea que acaba pronto y nada más: avanza al menos hasta a + CHUNK
    kept, hi = P.keep([_seg(0, 4)], 0.0, 315.0, False)
    assert len(kept) == 1 and hi == 300.0


def _run(dur, start, cov=None, focus=None):
    lines, listen, heard = _film(dur)
    saved, prog = [], []
    kw = {"focus": focus(heard)} if focus else {}
    cov = P.run(dur=dur, start=start, cov=cov or [], listen=listen,
                save=lambda segs, c: saved.extend(segs), progress=prog.append, **kw)
    return lines, saved, cov, heard, prog


def test_run_starts_where_you_are_and_wraps():
    _, _, cov, heard, prog = _run(1800.0, 902.0)
    assert heard[0][0] == 900.0
    starts = [a for a, _ in heard]
    fwd = [a for a in starts if a >= 900]
    assert fwd == sorted(fwd) and starts.index(0.0) > starts.index(fwd[-1])
    assert cov == [[0.0, 1800.0]]
    assert prog == sorted(prog) and prog[-1] == 1.0


def _union_covers(saved, line):
    t = line["start"]
    for s in sorted(saved, key=lambda s: s["start"]):
        if s["start"] <= t + 0.01 and s["end"] > t:
            t = s["end"]
    return t >= line["end"] - 0.01


def test_run_lines_never_overlap_and_cover_every_word():
    for start in (0.0, 902.0, 13.0, 1203.0):
        lines, saved, cov, _, _ = _run(1800.0, start)
        saved.sort(key=lambda s: s["start"])
        for x, y in zip(saved, saved[1:], strict=False):
            assert y["start"] >= x["end"] - 0.01, (start, x, y)
        assert all(_union_covers(saved, ln) for ln in lines), start
        assert cov == [[0.0, 1800.0]]


def test_run_resumes_from_what_is_done():
    _, _, cov, heard, _ = _run(1800.0, 0.0, cov=[[0.0, 600.0]])
    assert heard[0][0] == 600.0
    assert cov == [[0.0, 1800.0]]


def test_focus_jumps_to_an_untranscribed_part():
    _, _, _, heard, _ = _run(1800.0, 0.0,
                             focus=lambda h: (lambda: 1500.0 if h else None))
    assert heard[0][0] == 0.0 and heard[1][0] == 1498.0


def test_focus_on_done_part_is_ignored():
    _, _, _, heard, _ = _run(1800.0, 0.0,
                             focus=lambda h: (lambda: 100.0 if h else None))
    assert heard[1][0] == 300.0

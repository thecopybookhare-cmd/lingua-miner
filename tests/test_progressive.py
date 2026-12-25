"""Transcription windows: which stretch to listen to, which lines to keep, where to go
on."""
from app import progressive as P


def _film(dur, period=10, length=4):
    """A line of `length` s every `period` s, and the `listen` the cut audio would
    do."""
    lines = [{"start": float(s), "end": float(s + length), "text": f"l{s}", "words": []}
             for s in range(0, int(dur) - length, period)]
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
    assert P.add(cov, 50.2, 100.0) == [[0.0, 200.0]]          # < 0.5 s is joined
    assert P.add(cov, 40.0, 120.0) == [[0.0, 200.0]]          # overlaps
    assert cov == [[0.0, 50.0], [100.0, 200.0]], "no toca la lista de entrada"
    assert P.done([[0.0, 50.0], [100.0, 200.0]], 300.0) == 150.0
    assert P.is_covered(cov, 0.0) and P.is_covered(cov, 49.9)
    assert not P.is_covered(cov, 50.0) and not P.is_covered(cov, 99.0)


def test_gap_at_wraps_to_the_start():
    cov = [[0.0, 100.0], [200.0, 300.0]]
    assert P.gap_at(cov, 150.0, 400.0) == (100.0, 200.0)       # the one containing t
    assert P.gap_at(cov, 50.0, 400.0) == (100.0, 200.0)        # the next one
    assert P.gap_at(cov, 350.0, 400.0) == (300.0, 400.0)
    cov = [[100.0, 400.0]]
    assert P.gap_at(cov, 399.0, 400.0) == (0.0, 100.0)         # wraps around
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
    # a line that ends soon and nothing else: it advances at least to a + CHUNK
    kept, hi = P.keep([_seg(0, 4)], 0.0, 315.0, False)
    assert len(kept) == 1 and hi == 300.0


def _run(dur, start, cov=None, focus=None, film=(10, 4), **kw):
    lines, listen, heard = _film(dur, *film)
    saved, prog = [], []
    kw |= {"focus": focus(heard)} if focus else {}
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
    cases = [(st, (10, 4)) for st in (0.0, 902.0, 13.0, 1203.0)]
    # with 7 s / 5 s the window at a + 315 falls mid-line
    cases += [(st, (13, 6)) for st in (0.0, 902.0, 13.0, 1203.0, 8.0)]
    cases += [(st, (7, 5)) for st in (0.0, 902.0, 13.0, 1203.0, 8.0, 456.5)]
    for start, film, first in [(*c, f) for c in cases for f in (P.CHUNK, 45.0)]:
        lines, saved, cov, _, _ = _run(1800.0, start, film=film, first=first)
        saved.sort(key=lambda s: s["start"])
        for x, y in zip(saved, saved[1:], strict=False):
            assert y["start"] >= x["end"] - 0.01, (start, film, x, y)
        assert all(_union_covers(saved, ln) for ln in lines), (start, film)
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


def test_run_cuts_a_line_at_the_window_end():
    _, _, _, heard, _ = _run(1800.0, 0.0, film=(13, 6))
    a, w = heard[0]
    assert 0 < w % 13 < 6, "la ventana cae dentro de una línea"
    assert heard[1][0] == 305.0, "la siguiente empieza donde acaba la última guardada"


def test_focus_at_or_after_the_end_is_ignored():
    for f in (1800.0, 2500.0):
        _, _, _, heard, _ = _run(1800.0, 0.0, focus=lambda h, f=f: (lambda: f if h else None))
        assert heard[1][0] == 300.0, f


def test_focus_inside_a_sliver_is_ignored():
    cov = [[0.0, 100.0], [100.8, 200.0]]          # the 0.8 s gap counts as done
    _, _, _, heard, _ = _run(1800.0, 500.0, cov=cov,
                             focus=lambda h: (lambda: 100.3 if h else None))
    assert heard[0][0] == 498.0 and heard[1][0] == 798.0


def test_no_window_shorter_than_min_gap_is_heard():
    for start in (0.0, 5.5, 902.0, 999.5 + 2.0, 1500.0):
        for film in ((10, 4), (7, 5)):
            _, _, cov, heard, _ = _run(1800.0, start, cov=[[0.0, 600.0], [1000.0, 1800.0]],
                                       film=film)
            assert all(w - a >= P.MIN_GAP for a, w in heard), (start, film, heard)
            assert cov == [[0.0, 1800.0]]
    # the cursor falls 0.5 s before the end of the gap: taken as done without listening
    _, _, cov, heard, prog = _run(1800.0, 1001.5, cov=[[0.0, 999.0], [1000.0, 1800.0]])
    assert heard == [] or all(w - a >= P.MIN_GAP for a, w in heard)


def test_short_windows_first_and_again_after_a_jump():
    jumps, heard = [None, None, 2000.0], []

    def listen(a, w):
        heard.append((a, w - a))
        return []
    P.run(dur=5000.0, start=0.0, cov=[], listen=listen, save=lambda kept, cov: None,
          focus=lambda: jumps.pop(0) if jumps else None, first=45.0)
    assert heard[:5] == [(0.0, 60.0), (45.0, 105.0), (1998.0, 60.0), (2043.0, 105.0), (2133.0, 195.0)]
    assert max(n for _, n in heard) == P.CHUNK + P.PAD

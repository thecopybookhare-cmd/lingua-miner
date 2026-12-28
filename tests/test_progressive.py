"""Transcription windows: which stretch to listen to, which lines to keep, where to go
on."""
import pytest

from app import progressive as P


def _film(dur, period=10, length=4):
    """A line of `length` s every `period` s, and the `listen` the cut audio would
    do."""
    lines = [{"start": float(s), "end": float(s + length), "text": f"l{s}", "words": []}
             for s in range(0, int(dur - length), period)]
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
                save=lambda segs, c: saved.extend(segs), progress=lambda c, play: prog.append(P.done(c, dur) / dur), **kw)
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


def test_focus_inside_a_sliver_does_not_listen_to_it():
    cov = [[0.0, 100.0], [100.8, 200.0]]          # the 0.8 s gap counts as done
    _, _, _, heard, _ = _run(1800.0, 500.0, cov=cov,
                             focus=lambda h: (lambda: 100.3 if h else None))
    assert heard[0][0] == 498.0 and heard[1][0] == 200.0, "the next thing missing from there"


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


# ---------- what goes first ----------

def _order(dur, start, speed=6.0, plays=True, reach=None, **kw):
    """Where each window begins with the film playing meanwhile, and where the film is."""
    now, seen = [0.0], []

    def listen(a, w):
        seen.append((a, start + now[0] * plays))
        now[0] += (w - a) / speed
        return []
    P.run(dur=dur, start=start, cov=[], listen=listen, save=lambda kept, cov: None, first=30.0, clock=lambda: now[0],
          where=lambda: start + now[0] * plays, **kw)
    return seen


@pytest.mark.parametrize("start", [2000.0, 3600.0, 7000.0])
def test_past_the_first_quarter_what_is_coming_goes_first(start):
    """Whoever is halfway through, or near the end, wants what is left of the film. What
    they have already watched goes after it."""
    begins = [a for a, _ in _order(7200.0, start)]
    back = next(i for i, a in enumerate(begins) if a < start - P.LEAD)
    assert begins[:back] == sorted(begins[:back]) and begins[0] == start - P.LEAD
    assert begins[back - 1] + P.CHUNK + P.PAD >= 7200.0, "up to the end before going back"
    assert begins[back] == 0.0


def test_near_the_beginning_it_goes_both_ways():
    """There, what went before is little: it goes in as soon as there are lines for a while."""
    seen = _order(7200.0, 900.0)
    back = next(i for i, (a, _) in enumerate(seen) if a < 898.0)
    before, film = seen[back - 1][0], seen[back][1]
    assert seen[0][0] == 898.0 and film + P.AHEAD <= before + P.CHUNK + P.PAD < 7200.0 / 2
    assert sorted(a for a, _ in seen if a < 898.0) == [0.0, 300.0, 600.0]


def test_the_beginning_never_leaves_the_film_without_lines():
    """With a site, or a computer, that goes hardly faster than the film."""
    for speed in (1.1, 1.5, 3.0):
        upto = 0.0
        for a, film in _order(7200.0, 900.0, speed=speed):
            if a >= 898.0:
                upto = a
            else:
                assert upto + P.CHUNK >= min(7200.0, film + P.AHEAD / 2), f"at {speed}x"


def test_if_the_film_gets_ahead_of_the_lines_it_goes_where_the_film_is():
    """Lines for what has already gone by are no use to anyone."""
    seen = _order(3000.0, 1000.0, speed=0.5)
    late = [film - a for a, film in seen if a >= 998.0 and film < 2900.0]
    assert max(late) < 150.0 and any(b - a > 40.0 for (a, _), (b, _) in zip(seen, seen[1:], strict=False))


def test_a_jump_to_what_is_already_there_goes_on_from_there():
    """Back to minute 5, with lines up to 10: 10 goes first, and not the end of the film."""
    _, _, _, heard, _ = _run(7200.0, 5000.0, cov=[[0.0, 600.0]], focus=lambda h: (lambda: 300.0 if len(h) == 1 else None))
    assert heard[0][0] == 4998.0 and heard[1][0] == 600.0


# ---------- when the sound comes slowly ----------

def test_with_slow_sound_it_hears_what_has_come():
    """Short windows one after another, and not a line lost or twice where they meet."""
    for film in ((10, 4), (7, 5), (13, 6), (9, 8.5)):
        lines, saved, cov, heard, _ = _run(600.0, 200.0, film=film, first=30.0, reach=lambda a, w: min(w, a + 20.0))
        assert max(w - a for a, w in heard) == 20.0 and cov == [[0.0, 600.0]]
        saved.sort(key=lambda s: s["start"])
        assert all(x["end"] <= y["start"] + 0.01 for x, y in zip(saved, saved[1:], strict=False))
        assert all(_union_covers(saved, ln) for ln in lines), film


def test_a_line_that_fills_a_window_is_cut_and_not_lost():
    assert P.keep([_seg(0, 20)], 0.0, 20.0, False, 18.0) == ([_seg(0, 20)], 20.0)


def test_the_film_does_not_overtake_the_lines():
    """Windows grow only as far as the lines stay ahead of whoever has been watching
    since the start, also with a computer that transcribes at three times the speed."""
    longest = {}
    for speed in (3, 4, 6, 15):
        now, sizes = [0.0], []

        def listen(a, w, now=now, sizes=sizes, speed=speed):
            if a:
                assert a >= now[0], f"at {speed}x, at second {now[0]:.0f} there are lines only up to {a:.0f}"
            now[0] += (w - a) / speed
            assert not a or a >= now[0], f"at {speed}x, the lines of {a:.0f} come at second {now[0]:.0f}"
            sizes.append(w - a)
            return []
        P.run(dur=4000.0, start=0.0, cov=[], listen=listen, save=lambda kept, cov: None, first=30.0, clock=lambda now=now: now[0])
        longest[speed] = max(sizes)
    assert set(longest.values()) == {P.CHUNK + P.PAD}, "and in time they are the long ones"


def test_a_jump_does_not_wait_for_the_sound():
    jumps, asked = [None, 1000.0], []

    def reach(a, w):
        asked.append(a)
        if len(asked) == 1:
            raise P.Moved
        return w
    P.run(dur=2000.0, start=0.0, cov=[], listen=lambda a, w: [], save=lambda kept, cov: None,
          focus=lambda: jumps.pop(0) if jumps else None, first=30.0, reach=reach)
    assert asked[:2] == [0.0, 998.0]


# ---------- what the bar says ----------

def _bar(dur=1000.0, done=0.0, site="films.example", play=0.0, cov=None):
    said = []
    return P.Bar(lambda *what: said.append(what), dur, cov or ([[0.0, done]] if done else []), site, play), said


def test_the_bar_counts_first_what_is_left_for_the_first_lines():
    bar, said = _bar()
    bar.sound(100.0, 145.0, 100.0, 1.0)
    bar.sound(100.0, 145.0, 100.0, 9.0)
    assert said == [("job.asking", -1, ["films.example"]), ("job.asking_slow", -1, ["films.example"])]
    said.clear()
    for have in (104.0, 110.0, 115.0):
        bar.sound(100.0, 145.0, have, 12.0)
    bar.heard(100.0, 115.0, 107.5)
    bar.heard(100.0, 115.0, 115.0)
    assert [k for k, _, _ in said] == ["job.first_sound"] * 3 + ["job.first_listen"] * 2
    ps = [p for _, p, _ in said]
    assert ps == sorted(ps) and 0 < ps[0] < 0.2 and ps[-1] == 1.0


def test_then_it_counts_the_whole_film_and_never_goes_back():
    bar, said = _bar()
    bar.heard(0.0, 45.0, 45.0)
    bar.saved([[0.0, 30.0]], 0.0)
    assert said[-1] == ("job.live", 0.03, [3])
    said.clear()
    for have in (40.0, 60.0, 90.0):
        bar.sound(30.0, 135.0, have, 1.0)
    bar.heard(30.0, 135.0, 80.0)
    bar.saved([[0.0, 120.0]], 0.0)
    ps = [p for _, p, _ in said]
    assert ps == sorted(ps) and ps[0] < 0.05 and 0.12 <= ps[-1] < 0.14
    assert {k for k, _, _ in said} == {"job.live"}


def test_late_in_the_film_the_bar_counts_what_is_left_of_it():
    """At 2:03 of 2:18 it said «2 %, 126 min left»: that was the whole film, when what was
    wanted was a quarter of an hour."""
    bar, said = _bar(dur=8000.0, play=7000.0)
    bar.heard(7000.0, 7045.0, 7045.0)
    bar.saved([[7000.0, 7250.0]], 7010.0)
    assert said[-1] == ("job.live_end", 0.25, [25])
    bar.heard(7250.0, 7565.0, 7500.0)
    assert said[-1][0] == "job.live_end" and 0.25 < said[-1][1] < 0.6
    bar.saved([[7000.0, 8000.0]], 7100.0)
    assert said[-1] == ("job.live_before", 0.125, [12]), "and then, the rest of it"
    bar.saved([[0.0, 1000.0], [7000.0, 8000.0]], 7400.0)
    assert said[-1] == ("job.live_before", 0.25, [25])


def test_the_bar_starts_again_after_a_jump():
    bar, said = _bar(dur=8000.0, play=4000.0)
    bar.saved([[4000.0, 5000.0]], 4100.0)
    assert said[-1] == ("job.live_end", 0.25, [25])
    bar.saved([[4000.0, 5000.0], [6000.0, 6200.0]], 6000.0)
    assert said[-1] == ("job.live_end", 0.1, [10]), "from where it is now"
    bar.saved([[3000.0, 3500.0], [4000.0, 5000.0], [6000.0, 6200.0]], 3000.0)
    assert said[-1] == ("job.live_end", 0.34, [34])


def test_the_bar_goes_on_from_where_it_was():
    bar, said = _bar(done=600.0)
    bar.sound(600.0, 645.0, 600.0, 9.0)
    assert said == [("job.live", 0.6, [60])]


def test_a_file_of_ones_own_is_not_asked_for_to_anyone():
    bar, said = _bar(site="")
    bar.sound(0.0, 315.0, 0.0, 9.0)
    assert said == [("job.first_sound", 0.0, [0])]


def test_the_bar_learns_what_takes_longer():
    """On a slow site nearly all the time goes in the sound: with half and half, it would
    crawl up to the middle and leap at the end of each stretch."""
    now, said = [0.0], []
    bar = P.Bar(lambda *what: said.append(what), 1000.0, [], "films.example", clock=lambda: now[0])

    def window(a):
        bar.sound(a, a + 45.0, a, 0.0)
        now[0] += 18
        bar.sound(a, a + 45.0, a + 40.0, 18.0)
        bar.heard(a, a + 40.0, a)
        now[0] += 2
        bar.heard(a, a + 40.0, a + 40.0)
        bar.saved([[0.0, a + 40]], 0.0)
    window(0.0)
    said.clear()
    window(40.0)
    ps = [p for _, p, _ in said]
    assert ps[1] - ps[0] > 0.03 and ps[3] - ps[2] < 0.01, ps


def test_the_bar_moves_while_whisper_says_nothing():
    """It hands over the text of half a minute at once: until then, by its own pace."""
    import time
    bar, said = _bar(dur=100.0)
    bar.pace, bar.tick, began = 20.0, 0.02, time.monotonic()
    with bar.listening(0.0, 30.0) as heard:
        # by what is seen and not by the clock: a busy computer takes its time
        while len({p for _, p, _ in said}) < 6 and time.monotonic() - began < 20:
            time.sleep(0.01)
        heard(29.0)
    took = time.monotonic() - began
    ps = [p for _, p, _ in said]
    assert len(set(ps)) > 5 and ps == sorted(ps) and ps[-1] <= 1.0
    assert bar.pace == pytest.approx(30 / took, rel=0.5) and bar.pace != 20.0, "and it learns it for the next one"
    n = len(said)
    time.sleep(0.06)
    assert len(said) == n, "it stops with it"


def test_the_bar_does_not_promise_what_has_not_been_heard():
    import time
    bar, said = _bar(dur=100.0)
    bar.pace, bar.tick = 10000.0, 0.01
    with bar.listening(0.0, 30.0):
        time.sleep(0.05)
    assert said[-1][1] < 0.97

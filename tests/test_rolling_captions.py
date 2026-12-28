"""Rolling captions: YouTube's automatic ones keep a line on screen while the next one
is already being said. The line that is playing was taken to be the old one, so all of
them came about two seconds late, and some never came (seen on 26 Dec 2026)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app import main, subs

SEGMAP = Path(__file__).parents[1] / "static" / "segmap.js"

# the times of a real video: each line ends when the one after the next starts
TIMES = [(1.16, 4.56), (2.68, 6.44), (4.56, 8.76), (6.44, 10.48), (8.76, 12.4), (10.48, 13.72),
         (12.4, 16.24), (13.72, 18.2), (16.24, 19.44), (18.2, 22.44), (19.44, 22.44), (24.88, 28.28)]


def stamp(t):
    return f"00:00:{t:06.3f}"


def vtt(times):
    return "WEBVTT\n\n" + "\n".join(f"{stamp(a)} --> {stamp(b)}\nline number {'abcdefghijklmnop'[i]}\n"
                                    for i, (a, b) in enumerate(times))


def ttml(times):
    lines = "".join(f'<p begin="{a}s" end="{b}s">line {"abcdefghijklmnop"[i]}</p>' for i, (a, b) in enumerate(times))
    return f'<tt xmlns="http://www.w3.org/ns/ttml"><body><div>{lines}</div></body></tt>'


def spans(segs):
    return [(s["start"], s["end"]) for s in segs]


@pytest.mark.parametrize("read", [lambda t: subs.parse_subtitles(vtt(t)), lambda t: subs.parse_ttml(ttml(t))])
def test_each_line_ends_where_the_next_one_starts(read):
    got = spans(read(TIMES))
    assert [a for a, _ in got] == pytest.approx([a for a, _ in TIMES])
    assert all(end == pytest.approx(start) for (_, end), (start, _) in zip(got[:10], got[1:11], strict=True))
    assert got[10:] == [pytest.approx(x) for x in TIMES[10:]]                 # before a silence, and the last one: as they were


def test_two_who_talk_at_once_now_and_then_keep_their_times():
    times = [(1, 3), (4, 7), (6, 8), (9, 11), (12, 15), (14, 16), (17, 19), (20, 24), (22, 25), (26, 28)]
    assert spans(subs.parse_subtitles(vtt(times))) == times


def test_two_lines_that_start_together_are_seen_together():
    """The same sentence in two languages, each in its own line."""
    times = [(float(a), a + 2.0) for a in range(1, 13, 2) for _ in range(2)]
    assert spans(subs.parse_subtitles(vtt(times))) == times
    rolling = [(float(a), a + 4.0) for a in range(1, 13, 2) for _ in range(2)]
    assert spans(subs.parse_subtitles(vtt(rolling)))[:10] == [(a, a + 2.0) for a, _ in rolling[:10]]


def test_a_couple_of_lines_say_nothing_about_the_file():
    times = [(1, 4), (3, 6)]
    assert spans(subs.parse_subtitles(vtt(times))) == times


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_line_is_on_screen_when_it_is_said():
    segs = subs.parse_subtitles(vtt(TIMES))
    js = f"""const M = require({json.dumps(str(SEGMAP))}), L = {json.dumps(segs)}, seen = {{}};
      for (let t = 0, cur = -1; t < 30; t += 0.05) {{ cur = M.at(L, t, cur); if (cur >= 0 && !(cur in seen)) seen[cur] = t; }}
      console.log(JSON.stringify(L.map((s, i) => i in seen ? seen[i] - s.start : null)));"""
    late = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert None not in late and max(late) < 0.11


def test_the_lines_of_asbplayer_too():
    segs = main._asb_cues_to_segs([{"start": a * 1000, "end": b * 1000, "text": f"line {i}"} for i, (a, b) in enumerate(TIMES)])
    assert segs[0]["end"] == pytest.approx(2.68) and segs[1]["end"] == pytest.approx(4.56)

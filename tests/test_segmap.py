"""segmap.js: relocating a line's index when new lines arrive."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SEGMAP = ROOT / "static" / "segmap.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="sin node")


def _run(old, new, probes):
    js = (
        f"const {{remap}} = require({json.dumps(str(SEGMAP))});"
        f"const f = remap({json.dumps(old)}, {json.dumps(new)});"
        f"console.log(JSON.stringify({json.dumps(probes)}.map(f)));"
    )
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


def _segs(*starts):
    return [{"start": s, "end": s + 1, "text": "x"} for s in starts]


def test_same_list_maps_to_itself():
    s = _segs(1, 5, 9)
    assert _run(s, s, [0, 1, 2]) == [0, 1, 2]


def test_lines_added_before_shift_the_index():
    old = _segs(300, 305, 310)
    new = _segs(1, 2, 3, 300, 305, 310)
    assert _run(old, new, [0, 1, 2]) == [3, 4, 5]


def test_missing_line_is_minus_one():
    old = _segs(1, 5, 9)
    new = _segs(1, 9)
    assert _run(old, new, [0, 1, 2, -1, 7]) == [0, -1, 1, -1, -1]


def test_duplicate_starts_map_to_themselves_in_order():
    s = _segs(1, 1, 5)
    assert _run(s, s, [0, 1, 2]) == [0, 1, 2]
    new = _segs(0, 1, 1, 5)
    assert _run(s, new, [0, 1, 2]) == [1, 2, 3]


# ---------- which line is playing and which is next ----------
# Overlapping subtitles: 2 starts before 1 ends, and 4 fits entirely inside 3.
# D went back to the start of 2 again and again (Dec 2026).
OVERLAP = [
    {"start": 2.0, "end": 4.0}, {"start": 4.5, "end": 7.0}, {"start": 6.5, "end": 9.0},
    {"start": 9.5, "end": 14.0}, {"start": 10.5, "end": 11.5}, {"start": 14.5, "end": 16.5}]


def _call(fn, segs, *args):
    js = (f"const m = require({json.dumps(str(SEGMAP))});"
          f"console.log(m.{fn}({json.dumps(segs)}, ...{json.dumps(args)}));")
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True)
    return int(out.stdout)


def test_the_line_you_jumped_to_stays_the_current_one():
    # just arrived at 2 (6.51 s), 1 hasn't finished yet
    assert _call("at", OVERLAP, 6.51, 2) == 2
    assert _call("at", OVERLAP, 10.51, 4) == 4


def test_without_a_current_line_the_first_one_that_sounds():
    assert _call("at", OVERLAP, 6.6, -1) == 1
    assert _call("at", OVERLAP, 7.2, 1) == 2
    assert _call("at", OVERLAP, 4.2, 0) == -1


def test_landing_just_before_the_line_is_still_that_line():
    # some players jump a few hundredths before what was asked
    segs = [{"start": 1, "end": 5}, {"start": 5, "end": 8}]
    assert _call("at", segs, 4.97, 1) == 1
    assert _call("at", segs, 4.5, 1) == 0


def test_next_goes_through_overlapping_lines_and_ends():
    cur, t, seen = -1, 0.0, []
    while (cur := _call("next", OVERLAP, t, cur)) >= 0:
        seen.append(cur)
        t = OVERLAP[cur]["start"] + 0.01
        cur = _call("at", OVERLAP, t, cur)
        assert len(seen) < 10, f"la D no avanza: {seen}"
    assert seen == [0, 1, 2, 3, 4, 5]


def test_next_skips_a_line_that_already_sounded_inside_this_one():
    # at 12 s, 4 (10.5–11.5) is already over: going back to it would be a repeat
    assert _call("next", OVERLAP, 12.0, 3) == 5


def test_next_from_a_gap_and_after_the_last_line():
    assert _call("next", OVERLAP, 4.2, -1) == 1
    assert _call("next", OVERLAP, 15.0, 5) == -1
    assert _call("next", OVERLAP, 20.0, -1) == -1
    assert _call("next", [], 1.0, -1) == -1

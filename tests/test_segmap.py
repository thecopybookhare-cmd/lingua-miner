"""segmap.js: recolocar el índice de una línea cuando llegan líneas nuevas."""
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
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True)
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

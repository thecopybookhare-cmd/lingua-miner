"""The calculations behind the Statistics charts (static/charts.js), in node."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "static" / "charts.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")


def charts(expr, tz="Europe/Madrid"):
    code = (f"const C = require({json.dumps(str(JS))}); "
            f"process.stdout.write(JSON.stringify({expr}))")
    # the whole environment: on Windows, node doesn't start without SYSTEMROOT
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True,
                         timeout=30, env={**os.environ, "TZ": tz})
    return json.loads(out.stdout)


def test_every_day_has_its_place():
    """A day with no cards is a gap, not a missing day."""
    assert charts('C.perDay({"2026-03-01":2,"2026-02-27":1}, "2026-03-02", 5)') == [
        {"date": "2026-02-26", "n": 0}, {"date": "2026-02-27", "n": 1},
        {"date": "2026-02-28", "n": 0}, {"date": "2026-03-01", "n": 2},
        {"date": "2026-03-02", "n": 0}]


@pytest.mark.parametrize("tz", ["Europe/Madrid", "America/Santiago", "Pacific/Auckland"])
def test_clock_changes_do_not_repeat_or_skip_days(tz):
    days = charts('C.perDay({}, "2026-11-10", 60).map((d) => d.date)', tz)
    assert len(set(days)) == 60 and days == sorted(days) and days[-1] == "2026-11-10"


def test_running_total_includes_what_came_before():
    assert charts('C.running({"2025-01-01":100,"2026-03-01":5,"2026-03-03":1}, "2026-03-03", 3)') == [
        {"date": "2026-03-01", "n": 5, "total": 105},
        {"date": "2026-03-02", "n": 0, "total": 105},
        {"date": "2026-03-03", "n": 1, "total": 106}]


def test_axis_numbers_are_round_and_whole():
    assert charts("C.ticks(0, 7)") == [0, 2, 4, 6, 8]
    assert charts("C.ticks(0, 1)") == [0, 1]
    assert charts("C.ticks(0, 0)") == [0, 1]
    assert charts("C.ticks(0, 23)") == [0, 10, 20, 30]
    for lo, hi in ((404, 416), (0, 416), (1990, 2340), (5, 5)):
        ts = charts(f"C.ticks({lo}, {hi})")
        assert ts[0] <= lo and ts[-1] >= hi and 2 <= len(ts) <= 6
        assert all(isinstance(t, int) for t in ts)
        assert len({b - a for a, b in zip(ts, ts[1:], strict=False)}) == 1


def test_the_scale_starts_at_zero_unless_growth_would_vanish():
    """From 404 to 416 over zero is a flat line: there the axis starts higher up
    (and the line has no fill, which only makes sense from zero)."""
    assert charts("C.domain([0, 30, 60])")["zero"] is True
    d = charts("C.domain([404, 410, 416])")
    assert d["zero"] is False and d["ticks"][0] >= 380


def test_date_labels_do_not_crowd():
    assert charts("C.labelled(14, 7)") == [1, 3, 5, 7, 9, 11, 13]
    for n, most in ((14, 5), (30, 6), (90, 6), (30, 3), (2, 6)):
        ix = charts(f"C.labelled({n}, {most})")
        assert len(ix) <= most and ix[-1] == n - 1          # today always carries a date


def test_loaded_before_the_app():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    sw = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")
    for f in ("charts.js", "pages.js"):
        assert html.index(f'src="/{f}') < html.index('src="/app.js')
        assert f'"/{f}"' in sw


def test_no_script_redefines_a_function_of_another():
    """The page's scripts share the global scope: a function with the same name in
    two files ends up being the one from the last file loaded."""
    import re
    seen = {}
    for f in ("i18n.js", "pages.js", "app.js"):
        src = (ROOT / "static" / f).read_text(encoding="utf-8")
        for name in re.findall(r"^(?:async )?(?:function|const|let) ([\w$]+)", src, re.M):
            assert seen.setdefault(name, f) == f, f"{name}: {seen[name]} y {f}"

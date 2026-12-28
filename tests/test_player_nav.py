"""Player keys: moving between lines and hiding the subtitles.

The two bugs came from a Windows machine (Dec 2026): D went back to the start of
the same line, and the subtitles vanished without saying anything.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "static"
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="sin node")


def _src(name):
    m = re.search(rf"^function {name}\(.*?^\}}$", APP_JS, re.M | re.S)
    assert m, name
    return m.group(0)


def _run(names, script):
    code = "\n".join([
        f"const SegMap = require({json.dumps(str(STATIC / 'segmap.js'))});",
        "const els = {}; const $ = (id) => els[id] || (els[id] = {id, hidden: false, over: false,"
        " classList: {toggle(){}}, setAttribute(){}, matches(){ return this.over; },"
        " contains(e){ return e === this; }});",
        "const document = {activeElement: null};",
        "const V = {currentTime: 0, plays: 0, play(){ this.plays++; }};",
        "const said = []; const t = (k, ...a) => [k, ...a].join(' ');",
        "function lineToast(m){ said.push(m); } function hideLineToast(){ said.push('-'); }",
        "function renderOverlay(){} function fillDual(){}",
        "let SEGS = [{start:2,end:4},{start:4.5,end:7},{start:6.5,end:9}], CUR = -1, OFFSET = 0, RATE = 1;",
        *re.findall(r"^const (?:filmAt|lineAt) = .*$", (STATIC / "sync.js").read_text(encoding="utf-8"), re.M),
        "let RECS = [], LIVE = null, SESSION = {id: 's'}, SETTINGS = {keymap: {subs: 'x'}};",
        "let DUAL = false, HIDE_CA = false, HIDE_ES = false, PANEL_MODE = 'subs', DICT = null;",
        "function setCur(i){ CUR = i; }",
        *[_src(n) for n in names],
        script,
    ])
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_next_reaches_the_end_and_says_so():
    r = _run(["gotoSeg", "nextSeg"], """
      const seen = [];
      for (let n = 0; n < 4; n++) { nextSeg(); seen.push([CUR, V.currentTime]); CUR = SegMap.at(SEGS, V.currentTime, CUR); }
      LIVE = {sid: 's'}; nextSeg();
      console.log(JSON.stringify({seen, said, plays: V.plays}));
    """)
    # on the last one it doesn't go back: it says so
    assert r["seen"] == [[0, 2.01], [1, 4.51], [2, 6.51], [2, 6.51]]
    assert r["said"] == ["ts.last_line", "ts.more_lines_soon"] and r["plays"] == 3


def test_hiding_the_lines_says_how_to_bring_them_back():
    r = _run(["toggleHidden", "setDual"], """
      toggleHidden(false); const hidden = HIDE_CA; toggleHidden(false);
      toggleHidden(true);                         // sin traducción a la vista no hay nada que esconder
      const es = HIDE_ES;
      setDual(true); toggleHidden(true); const esc = $('overlay-es').hidden;
      setDual(false); setDual(true);              // E la enseña siempre
      console.log(JSON.stringify({hidden, shown: !HIDE_CA, es, esc, back: !$('overlay-es').hidden, said}));
    """)
    assert r == {"hidden": True, "shown": True, "es": False, "esc": True, "back": True,
                 "said": ["ts.subs_hidden X", "-", "ts.subs_es_hidden X"]}


def test_arrows_over_the_list_scroll_it():
    r = _run(["arrowsScrollList"], """
      const p = $('side-panel'), out = [];
      out.push(arrowsScrollList({key: 'ArrowUp'}));
      p.over = true; out.push(arrowsScrollList({key: 'ArrowUp'}), arrowsScrollList({key: 'ArrowLeft'}));
      p.over = false; document.activeElement = p; out.push(arrowsScrollList({key: 'ArrowDown'}));
      PANEL_MODE = 'words'; out.push(arrowsScrollList({key: 'ArrowDown'}));
      console.log(JSON.stringify(out));
    """)
    assert r == [False, True, False, False, True]


def test_next_recommended_uses_the_subtitle_clock():
    r = _run(["gotoSeg", "nextRec"], """
      OFFSET = 3; RECS = [0, 1, 2]; V.currentTime = 5.02; CUR = 0;   // en la 0 con los subtítulos 3 s tarde
      nextRec(); console.log(JSON.stringify(CUR));
    """)
    assert r == 1


def test_every_jump_to_a_line_goes_through_goto():
    # with auto-pause, an unannounced jump to the new line bounced back to the old one
    assert re.search(r'querySelector\("\.time"\)\.onclick = \(\) => gotoSeg\(i\)', APP_JS)
    replay = APP_JS[APP_JS.index('$("wp-replay").onclick'):]
    assert "else gotoSeg(POP.segIndex);" in replay[:replay.index("\n};")]
    assert not re.search(r"findIndex\(\(s\) => te >=", APP_JS)


def test_another_video_starts_with_the_lines_in_sight():
    body = APP_JS[APP_JS.index("async function openSession("):]
    assert "if (!opts.reload) HIDE_CA = false;" in body[:body.index("\n}\n")]

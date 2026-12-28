"""The dictation (static/dictation.js): the film says a line, with its text hidden, and it
is written. In the app's player and over a page."""
import json
import re
import shutil
from pathlib import Path

import pytest

import app.main as main
from tests.fakebrowser import run_page
from tests.test_embed_web import SESSION, SETTINGS, START
from tests.test_player_layout import _base, _by_id

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

TEXTS = ["Il ne reste plus rien.", "♪ ♪", "Je sais.", "[Porte]", "Vous savez, déjà ?"]
LINES = [{"start": 10 * i, "end": 10 * i + 4, "text": s, "tokens": [], "para": i} for i, s in enumerate(TEXTS, 1)]
FILM = {**SESSION, "transcript": LINES, "source_type": "local", "media_url": "/media-file/A", "srt_source": "srt"}
KEYS = dict(main.DEFAULT_SETTINGS["keymap"])

# a film that says what it is told, the clock by hand, and a box to write in
MORE = """
  const did = [], notes = [];
  if (!EMBED) Object.assign(V, { currentTime: 11, duration: 300, paused: false, playbackRate: 1,
    play: () => { V.paused = false; did.push('play ' + V.currentTime.toFixed(2)); return Promise.resolve(); },
    pause: () => { V.paused = true; did.push('pause ' + V.currentTime.toFixed(2)); } });
  document.hasFocus = () => true;
  let timers = [];
  setTimeout = (f, ms) => { timers.push({ f, ms }); return timers.length; };
  clearTimeout = () => { timers = []; };
  lineToast = (m) => notes.push(m);
  const box = $('dict-in'), player = $('player');
  box.setRangeText = (s) => { box.value += s; }; box.closest = () => null;
  let focus = ''; window.top = { focus: () => { focus = 'page'; } }; for (const id of ['dict-in', 'dict-next']) $(id).focus = () => { focus = id; };
  const tick = (t) => { V.currentTime = t; dictTick(); };
  const key = (k, target = {}, more = {}) => { let stopped = false;
    const took = dictKey({ key: k, target, preventDefault: () => { stopped = true; }, ...more }); return [took, stopped]; };
  const write = (s) => { box.value = s; box.oninput(); };
  const now = () => [DICT && DICT.i, player.dataset.dict || '', $('dict-box').hidden];
"""


def page(tmp_path, code, *, settings=None, site="", session=FILM, start="", **responses):
    answers = {"/api/settings": {**SETTINGS, "ui_lang": "es", "language": "fr", "keymap": KEYS, **(settings or {})},
               "/api/sessions/A": session, "/api/streaming/session": {"session_id": "A", "own": False},
               "POST /api/streaming/open": {"session_id": "A"}, "POST /api/streaming/film": {"session_id": "A"}} | responses
    r = run_page(tmp_path, [{"eval": start + MORE + code}], search=f"?embed={site}&ticket=t" if site else "", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


OPEN = "await openSession('A'); V.currentTime = 11; setCur(0); did.length = 0;\n"
ON = OPEN + "startDict(); did.length = 0;\n"


# ---------- where it is ----------

def test_the_switch_is_next_to_auto_pause():
    items = [n.attrs.get("id") for n in _by_id("more-menu").children]
    assert items.index("dictation-btn") == items.index("autopause-btn") + 1
    b, like = _by_id("dictation-btn"), _by_id("autopause-btn")
    for a in ("class", "role", "aria-checked"):
        assert b.attrs.get(a) == like.attrs.get(a), a
    assert "nf-dict" in [n.attrs.get("id") for n in _by_id("nf-tools").children], "over a page there is no menu"
    assert KEYS["dictation"] == "t"


def test_its_files_are_loaded_and_kept_for_offline():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    order = re.findall(r'<script src="/([\w.-]+\.js)', html)
    for f in ("compare.js", "dictation.js"):
        assert order.index(f) < order.index("app.js")
        assert f'"/{f}"' in sw


# ---------- a line ----------

@needs_node
def test_it_plays_the_line_with_its_text_hidden_and_stops_at_its_end(tmp_path):
    got = page(tmp_path, OPEN + """const before = now(); $('dictation-btn').onclick(); const on = now();
      const played = did.splice(0); tick(12); tick(13.9); const still = did.length, wait = timers.map((x) => Math.round(x.ms));
      tick(14.2); tick(14.2); return [before, on, played, focus, still, wait, did, CUR];""")
    before, on, played, focus, still, wait, did, cur = got
    assert before == [None, "", True] and on == [0, "write", False]
    assert played == ["play 10.01"] and focus == "dict-in"
    assert (still, wait) == (0, [300]), "close to the end, to the hundredth"
    assert did == ["pause 14.20"] and cur == 0, "it waits there, on its line"


@needs_node
def test_the_end_is_that_of_the_line_and_not_the_next_one(tmp_path):
    """A bit after it, for the last sound; none of the next line."""
    close = [{**LINES[0], "end": 14}, {**LINES[2], "start": 14.1, "end": 16}]
    got = page(tmp_path, ON + "const a = dictEnd(); setSync(5, 2); return [a, dictEnd(), dictFrom()];", session={**FILM, "transcript": close})
    assert got == pytest.approx([14.05, 33.1, 25.01])
    over = [{**LINES[0], "end": 14}, {**LINES[2], "start": 13, "end": 16}]
    assert page(tmp_path, ON + "return dictEnd();", session={**FILM, "transcript": over}) == 14
    assert page(tmp_path, ON + "V.duration = 14; return dictEnd();") == pytest.approx(13.95), "at the very end play starts the film over"


@needs_node
def test_enter_checks_and_enter_goes_on(tmp_path):
    got = page(tmp_path, ON + """const empty = [key('Enter', box), DICT.seen, $('dict-check').disabled];
      write('il reste plus <rien> tien'); const ready = $('dict-check').disabled; const enter = key('Enter', box);
      const seen = [now(), $('dict-score').textContent, $('dict-wrote').innerHTML, $('overlay-ca').innerHTML, focus];
      const again = key('Enter', {}, { repeat: true }), same = DICT.i;
      const next = key('Enter'); return [empty, ready, enter, seen, again, same, next, now(), did, box.value, focus];""")
    empty, ready, enter, seen, again, same, nxt, after, did, value, focus = got
    assert empty == [[True, True], False, True] and ready is False and enter == [True, True]
    state, score, wrote, line, focused = seen
    assert state == [0, "seen", False] and "4 de 5" in score and focused == "dict-next"
    assert "&lt;" in wrote and '<span class="dict-extra">tien</span>' in wrote
    assert '<span class="dict-missing">ne<svg' in line
    assert again == [True, True] and same == 0, "a key held down doesn't skip what came out"
    assert nxt == [True, True] and after == [2, "write", False], "a line without words is passed over"
    assert did == ["play 30.01"] and (value, focus) == ("", "dict-in")


@needs_node
def test_giving_up_and_skipping(tmp_path):
    got = page(tmp_path, ON + """write('il'); $('dict-show').onclick();
      const shown = [now(), $('dict-score').textContent, $('overlay-ca').innerHTML.includes('dict-')];
      dictNext(); $('dict-skip').onclick(); const skipped = now(); $('dict-skip').onclick();
      return [shown, skipped, now(), notes];""")
    shown, skipped, last, notes = got
    assert shown == [[0, "seen", False], "", False], "nothing to correct"
    assert skipped == [4, "write", False] == last
    assert len(notes) == 1, "there are no more"


@needs_node
def test_again_slower_and_back(tmp_path):
    got = page(tmp_path, ON + """V.playbackRate = 1.25; tick(14.2); did.length = 0;
      key('ArrowDown', box); const again = [did.splice(0), V.playbackRate]; key('ArrowUp', box); const slow = V.playbackRate;
      tick(12); tick(14.2); const after = V.playbackRate; $('dict-slow').onclick(); dictNext(); const next = V.playbackRate;
      write('je sais'); dictCheck(); did.length = 0; replaySeg(); gotoSeg(2); const kept = [now(), did.splice(0)];
      prevSeg(); return [again, slow, after, next, kept, now()];""")
    assert got == [[["play 10.01"], 1.25], 0.75, 1.25, 1.25,
                   [[2, "seen", False], ["play 30.01", "play 30.01"]], [0, "write", False]]


@needs_node
def test_a_speed_chosen_meanwhile_stays(tmp_path):
    assert page(tmp_path, ON + "dictPlay(true); V.playbackRate = 1.5; tick(14.2); return V.playbackRate;") == 1.5
    assert page(tmp_path, ON + "V.playbackRate = 0.75; dictPlay(true); const a = V.playbackRate; stopDict(); return [a, V.playbackRate];") == [0.5625, 0.75]


@needs_node
def test_play_goes_on_from_where_it_makes_sense(tmp_path):
    """The space bar or the film's own button: writing, the line again; seen, the next one."""
    got = page(tmp_path, ON + """V.currentTime = 12; dictOnPlay(); const middle = did.length; V.currentTime = 14.2; dictOnPlay();
      const again = [now()[0], did.splice(0)]; write('x'); dictCheck(); V.currentTime = 14.2; dictOnPlay(); return [middle, again, now()[0], did];""")
    assert got == [0, [0, ["play 10.01"]], 2, ["play 30.01"]]


@needs_node
def test_the_film_moved_by_hand_takes_the_dictation_with_it(tmp_path):
    got = page(tmp_path, ON + """tick(200); const onItsWay = now()[0]; tick(11); tick(31); const line = [now()[0], did.splice(0)];
      tick(31); V.paused = true; tick(38); const paused = [now()[0], did.splice(0)]; V.paused = false; dictOnPlay(); return [onItsWay, line, paused, did];""")
    assert got == [0, [2, ["play 30.01"]], [4, []], ["play 50.01"]]


# ---------- the keys ----------

@needs_node
@pytest.mark.parametrize("k", list("asdqwgc12345 ?[f") + ["ArrowLeft", "Backspace"])
def test_what_is_written_is_nobody_elses(tmp_path, k):
    got = page(tmp_path, ON + f"const r = key({k!r}, box); return [r, now(), did];")
    assert got == [[True, False], [0, "write", False], []], "it is the browser that writes it"


@needs_node
def test_out_of_the_box_letters_go_into_it(tmp_path):
    got = page(tmp_path, ON + """focus = ''; const a = [key('q'), key('é'), key('3')], space = key(' ')[0], to = focus;
      const field = key('a', { tagName: 'INPUT' })[0]; return [a, box.value, to, space, field, did];""")
    assert got == [[[True, True]] * 3, "qé3", "dict-in", False, False, []]


@needs_node
def test_an_accent_half_made_is_not_an_answer(tmp_path):
    """Enter chooses among the characters, in Chinese or Japanese."""
    assert page(tmp_path, ON + "write('ni'); key('Enter', box, { isComposing: true }); key('Enter', box, { keyCode: 229 }); return DICT.seen;") is False


@needs_node
def test_with_the_line_on_view_the_keys_are_the_player_s(tmp_path):
    got = page(tmp_path, ON + """write('x'); dictCheck(); const free = ['a', 's', 'd', 'q', '1', 'v', ' '].map((k) => key(k)[0]);
      const w = [key('w')[0], V.playbackRate, HIDE_CA]; $('card-panel').hidden = false; return [free, w, key('Enter')[0]];""")
    assert got == [[False] * 7, [True, 0.75, False], False]


@needs_node
def test_escape_leaves_unless_something_is_on_top(tmp_path):
    got = page(tmp_path, ON + "$('word-pop').hidden = false; const a = [key('Escape')[0], now()[0]]; $('word-pop').hidden = true; key('Escape', box); return [a, now()];")
    assert got == [[False, 0], [None, "", True]]


# ---------- leaving ----------

@needs_node
def test_leaving_it_everything_is_as_it_was(tmp_path):
    state = "[HIDE_CA, HIDE_ES, DUAL, AUTOPAUSE, CONDENSED, V.playbackRate]"
    got = page(tmp_path, OPEN + f"""setDual(true); setAutopause(true); setCondensed(true); toggleHidden(); V.playbackRate = 1.5; const a = {state};
      startDict(); dictPlay(true); tick(14.2); write('il'); dictCheck(); dictNext(); dictPlay(true); $('dictation-btn').onclick(); return [a, {state}, now(), CUR];""")
    assert got[0] == got[1] == [True, False, True, True, True, 1.5]
    assert got[2:] == [[None, "", True], 2], "and the line it was on, on view"


@needs_node
def test_another_film_ends_it(tmp_path):
    for leave in ("await openSession('A');", "closeSession();", "openSync();"):
        assert page(tmp_path, ON + leave + "return now();") == [None, "", True], leave


# ---------- without lines, or with more on their way ----------

@needs_node
def test_without_lines_it_says_what_is_missing(tmp_path):
    for lines in ([], [LINES[1], LINES[3]]):
        got = page(tmp_path, OPEN + "$('dictation-btn').onclick(); return [now(), $('toast').textContent];", session={**FILM, "transcript": lines})
        assert got[0] == [None, "", True]
        assert "subtítulos" in got[1]


@needs_node
def test_lines_that_arrive_meanwhile_dont_move_it(tmp_path):
    more = {**FILM, "transcript": [{**LINES[0], "start": 1, "end": 2, "text": "Avant."}, *LINES]}
    got = page(tmp_path, ON + "write('il ne'); fetch = async () => ({ json: async () => (MORE_LINES) }); await refreshTranscript(); return [now(), CUR, box.value];"
               .replace("MORE_LINES", json.dumps(more)))
    assert got == [[1, "write", False], 1, "il ne"]


def test_the_best_words_do_not_show_their_lines():
    """The list of best words (best.js) quotes lines that may still have to be written."""
    assert _base("#player[data-dict] .bw-line", "display") == "none"


# ---------- over a page ----------

@needs_node
def test_a_line_being_recorded_for_a_card_is_left_alone(tmp_path):
    got = page(tmp_path, ON + """write('x'); dictCheck(); NF_CAPTURING = true; const a = ['Enter', 's', 'd'].map((k) => key(k)); tick(200); dictOnPlay();
      const during = [now(), did.splice(0)]; NF_CAPTURING = false; V.paused = true; tick(14.2); return [a, during, now(), did];""")
    assert got == [[[True, True]] * 3, [[0, "seen", False], []], [0, "seen", False], []]


LAYER = START + "await start(); await embedShow('A'); await wait(); V.onState({ t: 11, paused: false, dur: 300, rate: 1 }); setCur(0); \n"


@needs_node
def test_over_a_page_what_is_typed_is_not_the_film_s(tmp_path):
    got = page(tmp_path, """$('nf-dict').onclick({}); const w = embedKeys(); write('x'); dictCheck(); const seen = embedKeys(); stopDict();
      const left = focus; const ups = []; document.addEventListener = (type, f) => ups.push([type, f]); startDict(); key('Escape', box); const down = focus; ups[0][1]();
      return [w, seen.list.includes('Enter'), seen.fsKey, embedKeys().list.includes('Enter'), [left, down, ups[0][0], focus], EMBED_ZONES.includes('dict-box')];""",
               site="web", start=LAYER)
    w, seen, fs, off, focus, zone = got
    for k in ("a", "f", "m", "é", "ñ", "ж", "0", "9", ",", "'", "-", "Enter", "Backspace", "Dead", "Escape", " "):
        assert k in w["list"], k
    assert w["fsKey"] not in w["list"] and len(w["fsKey"]) > 1, "the page's own full screen doesn't take a letter"
    assert (seen, fs, off, zone) == (True, "f", False, True)
    assert focus == ["page", "dict-in", "keyup", "page"], "left with a key, the page has the keyboard when it comes up"

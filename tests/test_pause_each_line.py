"""Stopping at the end of each line, to go over it as many times as needed.

Over a page the film is far away: it says where it is every 100 ms, and what it is asked
for takes a moment to arrive. In the app's own player it is every 250 ms.
"""
import json

import pytest

from tests.fakebrowser import ROOT, needs_node, run_page
from tests.test_dictation import FILM as FILM_SESSION
from tests.test_dictation import LAYER, page
from tests.test_player_layout import _by_id

LINES = [[10, 12], [12.08, 15], [20, 22], [22.05, 22.35], [22.4, 25]]
# A film that runs on its own clock, and timers that go by it.
FILM = """
  let clock = 1000, film = { t: 10.3, paused: false, rate: 1 }, seeks = [], timers = [], n = 0;
  performance.now = () => clock;
  setTimeout = (f, ms) => { timers.push({ f, at: clock + (ms || 0), id: ++n }); return n; };
  clearTimeout = (id) => { timers = timers.filter((x) => x.id !== id); };
  SEGS = LINES.map(([start, end], i) => ({ start, end, text: String(i), tokens: [], para: 0 }));
  SESSION = { id: "A" }; SETTINGS = { ...SETTINGS, keymap: DEFAULT_KEYMAP }; CUR = -1;
  const later = (f) => setTimeout(f, LAG);
  const order = { play: () => { film.paused = false; }, pause: () => { film.paused = true; },
                  seek: (m) => { seeks.push(m.t); film.t = m.t; }, rate: (m) => { film.rate = m.r; } };
  const stops = [];                       // up to where it was heard, and with which line on view
  let stopped = film.paused, heard = 0;
  const near = NEARBY;
  const go = (ms) => { for (let k = 0; k < ms; k += 10) {
    clock += 10;
    if (near) take();
    for (const x of timers.filter((x) => x.at <= clock)) { clearTimeout(x.id); x.f(); }
    if (near) take();
    if (!film.paused) heard = film.t += 0.01 * film.rate;
    if (near) V.currentTime = put = film.t;
    if (film.paused && !stopped) stops.push([Math.round(heard * 100) / 100]);
    stopped = film.paused;
    if (clock % TICK === 0) tell();
    if (film.paused && stops.length && stops.at(-1).length === 1 && clock % TICK === 0) stops.at(-1).push(CUR);
  } };
"""
# over a page: orders and answers by messages
FAR = """
  for (const [k, v] of Object.entries(new RemoteVideo())) V[k] = v;     // as if just opened
  EMBED_ORIGIN = "x"; window.parent = { postMessage: (m) => { if (order[m.op]) later(() => order[m.op](m)); } };
  const tell = () => V.onState({ t: film.t, paused: film.paused, dur: 6000, rate: film.rate });
"""
# the app's own: a <video>, whose properties are read and written at once
NEAR = """
  let put = film.t;
  Object.assign(V, { rest: undefined, duration: 6000, currentTime: put, playbackRate: 1, paused: false,
    play: async () => { take(); if (film.paused) { film.paused = V.paused = false; later(filmPlays); } },
    pause: () => { film.paused = V.paused = true; } });
  const take = () => { film.rate = V.playbackRate; if (V.currentTime !== put) { seeks.push(V.currentTime); film.t = put = V.currentTime; } };
  const tell = () => { if (!film.paused) filmMoves(); };
"""


def _run(tmp_path, code, site="web", lag=40):
    code = FILM + (FAR if site else NEAR) + "setAutopause(true); go(500); \n" + code
    for name, value in (("LINES", json.dumps(LINES)), ("LAG", str(lag)), ("TICK", "100" if site else "250"), ("NEARBY", "false" if site else "true")):
        code = code.replace(name, value)
    r = run_page(tmp_path, [{"eval": code}], search=f"?embed={site}" if site else "")
    assert not r["errors"], r["errors"]
    return r["results"][0]


WHERE = pytest.mark.parametrize("site, lag", [("web", 40), ("web", 120), ("netflix", 60), ("", 0)])


@needs_node
@WHERE
def test_it_stops_before_the_next_line_is_heard(tmp_path, site, lag):
    """With 250 ms between one look and the next, the start of the next line was heard."""
    (at, line), = _run(tmp_path, "go(8000); return stops;", site, lag)
    assert 12 <= at <= 12.05 + lag / 1000 + 0.03 and line == 0


@needs_node
@WHERE
def test_the_end_of_the_word_is_not_cut(tmp_path, site, lag):
    """With room until the next line, the last sound goes on a little after it."""
    (at, line), = _run(tmp_path, "V.currentTime = 20.1; setCur(2); SEGS.length = 3; go(8000); return stops;", site, lag)
    assert 22.15 <= at <= 22.25 + lag / 1000 and line == 2


@needs_node
@WHERE
def test_play_goes_on_to_the_end_of_the_next_one(tmp_path, site, lag):
    stops = _run(tmp_path, "for (let k = 0; k < 4; k++) { go(9000); V.play(); } go(9000); return stops;", site, lag)
    assert [line for _, line in stops] == [0, 1, 2, 3, 4], stops


@needs_node
@pytest.mark.parametrize("site", ["web", "netflix"])
def test_the_page_s_own_play_button_too(tmp_path, site):
    stops = _run(tmp_path, "for (let k = 0; k < 4; k++) { go(9000); film.paused = false; } go(9000); return stops;", site)
    assert [line for _, line in stops] == [0, 1, 2, 3, 4], stops


@needs_node
@WHERE
def test_again_and_again_the_same_line(tmp_path, site, lag):
    """What it is for: hearing one line until it is understood."""
    for line in (0, 3):                                             # the second one lasts 0.3 s
        stops = _run(tmp_path, f"gotoSeg({line}); for (let k = 0; k < 4; k++) {{ go(5000); replaySeg(); }} go(5000); return stops;", site, lag)
        assert [x for _, x in stops] == [line] * 5, stops


@needs_node
@WHERE
def test_next_and_previous_play_that_one_and_stop(tmp_path, site, lag):
    stops = _run(tmp_path, "go(5000); nextSeg(); go(6000); nextSeg(); go(6000); prevSeg(); go(6000); return stops;", site, lag)
    assert [line for _, line in stops] == [0, 1, 2, 1], stops


@needs_node
def test_repeating_it_just_after_going_on(tmp_path):
    """Told to go on, and at once to repeat: it stops at its end again."""
    stops = _run(tmp_path, "go(5000); V.play(); go(60); replaySeg(); go(6000); return stops;")
    assert [line for _, line in stops] == [0, 0], stops


@needs_node
def test_over_a_page_stopping_moves_nothing(tmp_path):
    """On Netflix every seek loads the video again."""
    assert _run(tmp_path, "go(5000); V.play(); go(6000); return seeks;", "netflix", 120) == []


@needs_node
def test_the_page_s_own_bar_is_not_undone(tmp_path):
    """Moving the film by its bar took it back to the line it was on."""
    stops, seeks = _run(tmp_path, "film.t = 20.4; go(5000); return [stops, seeks];")
    assert [line for _, line in stops] == [2] and seeks == []


@needs_node
@pytest.mark.parametrize("rate", [0.5, 2])
def test_at_another_speed(tmp_path, rate):
    (at, line), = _run(tmp_path, f"V.playbackRate = {rate}; go(9000); return stops;")
    assert 12 <= at <= 12.2 and line == 0


@needs_node
@pytest.mark.parametrize("busy", ["NF_CAPTURING = true;", "SYNC_EAR = {};", "setAutopause(false);"])
def test_when_it_does_not_stop(tmp_path, busy):
    assert _run(tmp_path, busy + "go(9000); return stops;") == []


# ---------- finding it ----------

@needs_node
def test_over_a_page_there_is_a_button(tmp_path):
    """There it was only a key, P, and nothing said so."""
    assert "nf-pause" in [n.attrs.get("id") for n in _by_id("nf-tools").children]
    got = _run(tmp_path, """setAutopause(false); const b = $("nf-pause"), m = $("autopause-btn"), says = {}; let left = 0; b.blur = () => { left++; };
      b.setAttribute = m.setAttribute = (k, v) => { says[k] = String(v); };
      const on = () => [AUTOPAUSE, says["aria-pressed"], says["aria-checked"]];
      b.onclick({ detail: 1, currentTarget: b }); const a = on(); b.onclick({ detail: 1, currentTarget: b }); return [a, on(), left];""")
    assert got == [[True, "true", "true"], [False, "false", "false"], 2]


@needs_node
def test_the_key_says_what_it_did_and_how_to_go_on(tmp_path):
    got = _run(tmp_path, """setAutopause(false); const said = []; lineToast = (x) => said.push(x);
      SETTINGS.keymap = { ...DEFAULT_KEYMAP, replay: "x" }; setAutopause(true, true); setAutopause(false, true); return [said, AUTOPAUSE];""", "")
    (on, off), now = got
    assert "D" in on and "X" in on and on != off and now is False


@needs_node
def test_the_next_episode_keeps_it(tmp_path):
    """It went off on its own at the next episode."""
    got = page(tmp_path, """const a = AUTOPAUSE; setAutopause(true); EMBED_EP = "2"; await embedShow("B"); await wait(); return [a, AUTOPAUSE, SESSION.id];""",
               site="web", start=LAYER, **{"/api/sessions/B": {**FILM_SESSION, "id": "B"}})
    assert got == [False, True, "B"]


def test_the_bar_does_not_cover_the_question():
    """The question about the subtitles is up on the left, and the bar came down over it."""
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    beside = css.split("@media (min-width: 761px) {")[-1].split("\n}")[0]
    assert "body.embed:has(:is(#embed-ask, #sync-box):not([hidden])) #nf-bar { left:" in beside

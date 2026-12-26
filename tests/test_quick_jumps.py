"""Pressing "next" again before the film has arrived at the line.

The film is far away and slow: it says where it is every 100 ms, and a seek takes from
a moment to a couple of seconds. Asking for a second one meanwhile showed the old line
again, and "next" from there went to the same one (Dec 2026).
"""
import json

import pytest

from tests.fakebrowser import needs_node, run_page

# What each player does with a seek asked for during another: "last", the last one wins;
# "busy", it is lost; "queue", one after the other. `early`: how short of the target it lands.
FILM = """
  let clock = 1000; performance.now = () => clock;
  function film(kind, slow, early) {
    const f = { t: 10.5, going: null, queue: [], asks: [], over: 0, runs: true };
    f.ask = (t) => {
      f.asks.push(t); if (f.going) f.over++;
      if (f.going && kind === "busy") return;
      if (f.going && kind === "queue") { f.queue.push(t); return; }
      f.going = { t, at: clock + slow }; };
    f.step = () => {
      if (!f.going) { f.t += 0.1; return; }
      if (clock < f.going.at) { if (f.runs === "on") f.t += 0.1; return; }
      f.t = f.going.t - early; f.going = f.queue.length ? { t: f.queue.shift(), at: clock + slow } : null; };
    return f;
  }
  function start(secs, kind, slow, early, from = 10.5) {
    SEGS = Array.from({ length: 60 }, (_, i) => ({ start: 10 + i * secs, end: 10 + i * secs + secs - 0.08, text: String(i), tokens: [], para: 0 }));
    SESSION = { id: "A" }; CUR = -1; AUTOPAUSE = false; clock += 60000;
    for (const [k, v] of Object.entries(new RemoteVideo())) V[k] = v;     // as if just opened
    const f = film(kind, slow, early), seen = []; f.t = from;
    EMBED_ORIGIN = "x"; window.parent = { postMessage: (m) => { if (m.op === "seek") f.ask(m.t); } };
    const wait = (ms) => { for (let k = 0; k < ms; k += 100) { clock += 100; f.step(); V.onState({ t: f.t, paused: false, dur: 6000, rate: 1 }); seen.push(CUR); } };
    wait(300);
    return { f, seen, wait };
  }
"""
# Three presses, `gap` ms apart. Each one goes to the line after the last one shown, and
# none of the lines already passed shows again.
PRESSES = FILM + """
  const wrong = []; let all = 0;
  for (const secs of [0.9, 3, 7]) for (const kind of KINDS) for (const slow of [100, 500, 1200, 2200])
    for (const early of [0, 0.25]) for (const on of [false, "on"]) for (const gap of [100, 200, 300, 500, 800, 1500])
    for (const from of [10.1, 10 + secs - 0.5]) {               // at the start of a line, and about to end
      if (on && slow > secs * 800) continue;      // the film itself plays the next line and goes back to it
      const { f, seen, wait } = start(secs, kind, slow, early, from); f.runs = on;
      let line = CUR, ok = line === 0; seen.length = 0;
      for (let n = 0; n < 3; n++) {
        nextSeg(); ok = ok && CUR === line + 1; seen.push(CUR); if (n < 2) wait(gap);
        line = Math.max(...seen); }
      wait(9000);
      let top = 0; for (const s of seen) if (s >= 0) { ok = ok && s >= top; top = Math.max(top, s); }
      all++; if (!ok) wrong.push([secs, kind, slow, early, on, gap, from, seen.join(' ').slice(0, 150)]);
    }
  return [all, wrong.length, wrong.slice(0, 6)];"""


def _run(tmp_path, site, code):
    r = run_page(tmp_path, [{"eval": code}], search=f"?embed={site}")
    assert not r["errors"], r["errors"]
    return r["results"][0]


@needs_node
@pytest.mark.parametrize("site", ["netflix", "disney", "web"])
@pytest.mark.parametrize("kind", ["last", "busy", "queue"])
def test_next_again_before_arriving_never_repeats(tmp_path, site, kind):
    total, wrong, some = _run(tmp_path, site, PRESSES.replace("KINDS", json.dumps([kind])))
    assert total and wrong == 0, some


@needs_node
@pytest.mark.parametrize("site", ["netflix", "disney", "web"])
def test_one_jump_at_a_time_and_the_last_one_wins(tmp_path, site):
    code = FILM + """const { f, wait } = start(3, "busy", 500, 0); for (let n = 0; n < 4; n++) { nextSeg(); wait(100); }
      wait(3000); return [f.over, f.asks.map(Math.round), CUR];"""
    over, asks, line = _run(tmp_path, site, code)
    assert over == 0 and asks == [13, 22] and line >= 4


@needs_node
def test_a_failed_jump_leaves_room_for_the_next(tmp_path):
    """The film couldn't go to one, and "next" had been pressed again: it goes to that one."""
    code = FILM + """const { f, wait } = start(3, "last", 1200, 0); nextSeg(); wait(200); nextSeg(); f.going = null;
      const a = V.seekFailed(); const b = [a, f.asks.map(Math.round), CUR]; wait(2000); return [...b, CUR, V.seekFailed()];"""
    assert _run(tmp_path, "disney", code) == [False, [13, 16], 2, 2, True]


@needs_node
@pytest.mark.parametrize("site", ["netflix", "web"])
def test_a_film_still_loading_is_not_back_in_the_old_line(tmp_path, site):
    code = FILM + """const { f, seen, wait } = start(3, "last", 8000, 0); seen.length = 0; nextSeg(); wait(7500); nextSeg(); wait(12000);
      return [seen.includes(0), f.asks.map(Math.round), f.over];"""
    assert _run(tmp_path, site, code) == [False, [13, 16], 0]


@needs_node
def test_their_bar_still_wins_after_two_quick_jumps(tmp_path):
    code = FILM + """const { f, wait } = start(3, "last", 1200, 0); nextSeg(); wait(200); nextSeg(); wait(200);
      f.going = null; f.t = 100; wait(500); return Math.round(V.currentTime);"""
    assert _run(tmp_path, "disney", code) == 100

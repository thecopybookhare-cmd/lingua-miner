"""The box that puts the subtitles on their time (static/sync.js), over a page and in the
app's own player."""
import json
import shutil

import pytest

from tests.fakebrowser import run_page
from tests.test_embed_web import SESSION, SETTINGS, START

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

LINES = [{"start": 10 * i, "end": 10 * i + 4, "text": f"Línia <{i}>.", "tokens": [], "para": i} for i in range(1, 9)]
FILM = {**SESSION, "transcript": LINES, "sub_offset": 0, "sub_rate": 1}
SYNC, AUTO = "/api/sessions/A/sync", "/api/sessions/A/autosync"
OK = {"status": "done", "progress": 1, "key": "", "args": [], "message": "", "result": {"offset": -3.2, "rate": 1, "whole": True}}

# the film, playing at that second; and what the box says
MORE = """
  const now = (t, paused = false) => V.onState({ t, paused, dur: 5400, rate: 1 });
  $('sync-lines').matches = () => false;
  // what waits, waits until later() is asked for
  let timers = [];
  setTimeout = (f, ms) => { const id = timers.length + 1; timers.push({ id, f, ms }); return id; };
  clearTimeout = (id) => { timers = timers.filter((x) => x.id !== id); };
  const later = async () => { const go = timers.filter((x) => x.ms === 400); timers = timers.filter((x) => x.ms !== 400); for (const x of go) await x.f(); };
  const said = () => $('sync-says').textContent;
"""


def page(tmp_path, code, *, site="web", session=None, js=START + MORE, **responses):
    answers = {"/api/settings": SETTINGS, "/api/sessions/A": session or FILM,
               "/api/streaming/session": {"session_id": "A", "own": False},
               "POST /api/streaming/open": {"session_id": "A"}, "POST /api/streaming/film": {"session_id": "A"},
               "POST /api/streaming/title": {"ok": True}, f"POST {SYNC}": {"ok": True},
               f"POST {AUTO}": {"job_id": "J"}, "/api/jobs/J": OK} | responses
    r = run_page(tmp_path, [{"eval": js + code}], search=f"?embed={site}&ticket=t" if site else "", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


OPEN = "await start(); await embedShow('A'); await wait(); sent.length = posts.length = 0;\n"


def test_a_film_opens_as_it_was_left(tmp_path):
    late = {**FILM, "sub_offset": 5, "sub_rate": 1.05}
    assert page(tmp_path, OPEN + "now(26.5); return [OFFSET, RATE, CUR, at('" + SYNC + "').length];", session=late) == [5, 1.05, 1, 0]


def test_everything_goes_by_the_time_of_the_film(tmp_path):
    """Jumps, what is recorded for a card, and the marks: a line at 20 is said at 26."""
    late = {**FILM, "sub_offset": 5, "sub_rate": 1.05}
    got = page(tmp_path, OPEN + """now(1); gotoSeg(1); const jump = V.currentTime; now(jump);
      nextSeg(); const next = V.currentTime;
      nfOwn(SEGS[1], false); const rec = sent.find((m) => m.op === 'record');
      return [jump, next, rec.start, rec.end];""", session=late)
    assert got == pytest.approx([26.01, 36.51, 26, 30.2])


def test_the_keys_move_it_and_it_is_remembered(tmp_path):
    got = page(tmp_path, OPEN + """now(20.5, true); const a = CUR; for (let i = 0; i < 8; i++) bumpOffset(0.1);
      const b = CUR, before = at('SYNC').length; await later(); return [a, b, OFFSET, before, at('SYNC')];""".replace("SYNC", SYNC))
    assert got == [1, -1, 0.8, 0, [{"offset": 0.8, "rate": 1}]], "seen at once, and saved a single time"


def test_two_lines_pressed_far_apart_say_how_fast_they_go(tmp_path):
    lines = [{**LINES[0], "start": 10 * i, "end": 10 * i + 4, "para": i} for i in range(1, 200)]
    go = "const press = (i, r, o) => { now(SEGS[i].start * r + o + 0.2); syncHere(i); }, eu = 25 / (24000 / 1001); openSync();"
    long = {**FILM, "transcript": lines}
    got = page(tmp_path, OPEN + go + """press(3, eu, -3); const one = [OFFSET, RATE]; press(12, eu, -3);
      return [one, [OFFSET, RATE], said(), SEGS.length];""", session=long)
    assert got[0] == [pytest.approx(-1.3, abs=.06), 1] and got[1] == [pytest.approx(-3, abs=.06), pytest.approx(1.0427, abs=1e-4)]
    assert "velocidad" in got[2] or "speed" in got[2] or "velocitat" in got[2]
    # the same delay, or the first one pressed by mistake: no speed explains it
    assert page(tmp_path, OPEN + go + "press(3, 1, 5); press(60, 1, 5.4); return [OFFSET, RATE];", session=long) == [5.4, 1]
    assert page(tmp_path, OPEN + go + "press(3, 1, 5); press(12, 1, 30); return [OFFSET, RATE];", session=long) == [30, 1]
    # and what was undone says nothing
    assert page(tmp_path, OPEN + go + "press(3, eu, -3); syncUndo(); press(12, eu, -3); return RATE;", session=long) == 1


def test_pressing_a_line_when_it_is_heard(tmp_path):
    got = page(tmp_path, OPEN + """openSync(); now(16.7); syncHere(1); const one = [OFFSET, CUR, $('sync-undo').hidden];
      await later(); syncUndo(); const two = [OFFSET, $('sync-undo').hidden]; await later();
      return [one, two, at('SYNC').map((b) => b.offset)];""".replace("SYNC", SYNC))
    assert got == [[-3.5, 1, False], [0, True], [-3.5, 0]], "0.2 s is what it takes to press it"


def test_pressing_a_line_keeps_the_speed(tmp_path):
    got = page(tmp_path, OPEN + "now(30.2); syncHere(1); return [OFFSET, RATE];", session={**FILM, "sub_offset": 0, "sub_rate": 1.05})
    assert got == [9, 1.05]


def test_the_list_follows_the_film_but_not_under_the_pointer(tmp_path):
    got = page(tmp_path, OPEN + """const on = () => ($('sync-lines').innerHTML.match(/class="now" data-i="(\\d+)"/) || [])[1];
      now(21); openSync(); const a = on(); now(41); const b = on();
      $('sync-lines').matches = () => true; now(61); const c = on();
      return [a, b, c, $('sync-lines').innerHTML.includes('Línia &lt;2&gt;.')];""")
    assert got == ["1", "3", "3", True]


def test_whisper_puts_them_on_time(tmp_path):
    got = page(tmp_path, OPEN + """now(20.5); openSync(); await syncAuto(); await later();
      return [OFFSET, at('/api/streaming/film').map((b) => b.media), at("AUTO").map((b) => Math.floor(b.t)), at('SYNC'),
        said(), $('sync-auto').disabled];""".replace("SYNC", SYNC).replace("AUTO", AUTO))
    assert got[:4] == [-3.2, [["https://cdn.example/a.m3u8?k=secret"]], [20], [{"offset": -3.2, "rate": 1}]]
    assert "Done" in got[4] and got[5] is False


@pytest.mark.parametrize(("result", "says"), [
    ({"offset": 0.1, "rate": 1, "whole": True}, "already"),
    ({"offset": 4, "rate": 1, "whole": False}, "this part"),
    ({"offset": 1, "rate": 1.0427, "whole": True}, "speed")])
def test_what_it_did_is_said(tmp_path, result, says):
    got = page(tmp_path, OPEN + "now(20.5); openSync(); await syncAuto(); return [OFFSET, RATE, said()];",
               **{"/api/jobs/J": {**OK, "result": result}})
    assert says in got[2]
    assert got[:2] == ([0, 1] if says == "already" else [result["offset"], result["rate"]])


def test_when_it_can_not_it_says_why_and_the_other_way_stays(tmp_path):
    lost = {**OK, "status": "error", "result": None, "key": "err.web_audio", "args": ["ok.example"]}
    got = page(tmp_path, OPEN + "now(20.5); openSync(); await syncAuto(); return [OFFSET, said(), at('" + SYNC + "').length];",
               **{"/api/jobs/J": lost})
    assert got[0] == 0 and got[2] == 0
    assert "ok.example" in got[1] and "chrome://extensions" in got[1], "an extension from before can't hear the tab"
    got = page(tmp_path, OPEN + "now(20.5); openSync(); await syncAuto(); return said();", **{f"POST {AUTO}": {"error": "x", "error_key": "err.sync_lost"}})
    assert "match" in got


# ---------- a page that doesn't say where its sound is ----------

DEAF = {**OK, "status": "error", "result": None, "key": "err.web_audio", "args": ["ok.example"]}
TAB = f"{AUTO}/heard"
# the extension, which hears the tab: what the app asks it for, and its answer
EAR = """
  const form = {}; FormData = class { append(k, v) { form[k] = typeof v === 'object' ? 'file' : v; } };
  atob = () => 'x'; EMBED_CAN = new Set(['subs', 'record', 'hear']);
  const hears = () => sent.filter((m) => m.op === 'hear');
  const ext = (type, d) => embedOnMessage({ source: window.parent, origin: 'x', data: { type, id: hears().at(-1).id, ...d } });
  const heard = { audio: 'QQ==', from: 0.4, until: 40.4, at: 21 };
"""


def by_ear(tmp_path, code, **responses):
    return page(tmp_path, OPEN + EAR + "now(20.5); openSync();" + code, **{"/api/jobs/J": DEAF, "/api/jobs/K": OK, f"POST {TAB}": {"job_id": "K"}} | responses)


def test_it_hears_the_tab_when_the_page_does_not_say_where_its_sound_is(tmp_path):
    got = by_ear(tmp_path, """const p = syncAuto(); await wait(); const wants = hears().map((m) => [m.type, m.secs]), says = [said()];
      ext('hearing', { left: 12 }); says.push(said()); ext('heard', heard); await p; await later();
      return [wants, says, form, OFFSET, at('SYNC'), said()];""".replace("SYNC", SYNC))
    asked, says, form, offset, saved, end = got
    assert asked == [["cmd", 40]] and "40" in says[0] and "12" in says[1]
    assert form == {"audio": "file", "at": 21, "start": .4, "end": 40.4}
    assert offset == -3.2 and saved == [{"offset": -3.2, "rate": 1}] and "Done" in end


def test_the_next_time_it_goes_straight_to_the_tab(tmp_path):
    """Without asking the site again for what it didn't give."""
    got = by_ear(tmp_path, """let p = syncAuto(); await wait(); ext('heard', heard); await p; const films = at('/api/streaming/film').length;
      p = syncAuto(); await wait(); ext('heard', heard); await p; return [films, at('/api/streaming/film').length, at('AUTO').length, at('TAB').length];"""
                 .replace("AUTO", AUTO).replace("TAB", TAB))
    assert got == [1, 1, 1, 2]


# ---------- made for the film at another speed ----------

# 60 lines timed on the frames of a film at 25 per second, and the one that plays, at 23.976
EU = 25 / (24000 / 1001)
FRAMES = [{"start": round(int(25 * (10 + 9.37 * i)) / 25 + .013, 3), "end": round(int(25 * (13 + 9.37 * i)) / 25 + .013, 3),
           "text": f"Línia {i}.", "tokens": [], "para": i} for i in range(1, 61)]
PAL = {**FILM, "transcript": FRAMES}
TELLS = "webMore({ page: WEB.page, duration: 5400, locked: false, fps: FPS });"


# what each bit says, one after the other: the last one goes on
GIVES = """const gives = (...all) => { const f = fetch; fetch = (u, o) => (String(u) !== '/api/jobs/K' ? f(u, o)
    : Promise.resolve({ ok: true, json: async () => ({ status: 'done', result: all.length > 1 ? all.shift() : all[0] }) })); };
  const PART = { offset: -3.2, rate: 1, whole: false };
  // the notices: [what it says, its button, what the button does]
  const toasts = [], notices = () => { const by = document.getElementById;
    const box = { parentNode: document.body, set textContent(m) { toasts.push([m]); }, appendChild: (b) => toasts.at(-1).push(b.textContent, () => b.onclick()) };
    document.getElementById = (id) => (id === 'toast' ? box : by(id)); };"""


def drifting(tmp_path, code, *, fps=24000 / 1001, session=PAL, **responses):
    return page(tmp_path, OPEN + EAR + GIVES + TELLS.replace("FPS", repr(fps)) + "EMBED_CAN.add('again');" + code, session=session,
                **{"/api/jobs/J": DEAF, "/api/jobs/K": OK, f"POST {TAB}": {"job_id": "K"}} | responses)


@pytest.mark.parametrize(("fps", "rate"), [(24000 / 1001, EU), (24, 25 / 24), (25, 1), (50, 1), (30, None), (0, None)])
def test_the_frames_say_how_fast_they_go(tmp_path, fps, rate):
    got = drifting(tmp_path, "return syncFrames();", fps=fps)
    assert got == (None if rate is None else pytest.approx(rate, abs=1e-9))


def test_lines_timed_by_ear_say_nothing(tmp_path):
    """Neither do those rounded to a tenth, nor a handful of them, nor what LinguaMiner wrote."""
    ear = [{**s, "start": round(s["start"] * 1.0137 + .003, 3), "end": round(s["end"] * 1.0137, 3)} for s in FRAMES]
    tenth = [{**s, "start": round(s["start"], 1), "end": round(s["end"], 1)} for s in FRAMES]
    for lines in (ear, tenth, FRAMES[:20]):
        assert drifting(tmp_path, "return syncFrames();", session={**PAL, "transcript": lines}) is None
    assert drifting(tmp_path, "SESSION.srt_source = 'whisper'; return syncFrames();") is None


def test_what_the_frames_say_goes_with_the_sound(tmp_path):
    got = drifting(tmp_path, """now(20.5); openSync(); const p = syncAuto(); await wait(); ext('heard', heard); await p;
      return [at('AUTO')[0].frames, form.frames];""".replace("AUTO", AUTO))
    assert got == [pytest.approx(EU), pytest.approx(EU)]


def test_it_says_so_before_they_drift_and_only_once(tmp_path):
    """One click, at the beginning, and not when the film is already half an hour in."""
    got = drifting(tmp_path, """notices(); now(20.5); now(21); const [m, label, go] = toasts[0]; const n = toasts.length; go(); await wait();
      ext('heard', heard); await wait(); now(22); SYNC_TOLD = ''; now(23);
      return [m, label, n, $('sync-box').hidden, OFFSET, toasts.length];""")
    assert "another speed" in got[0] and got[1:] == ["Sync", 1, False, -3.2, 1]


@pytest.mark.parametrize("change", ["setSync(0, 1.0427);", "setSync(2, 1);", "webMore({ page: WEB.page, duration: 5400, fps: 25 });",
                                    "webMore({ page: WEB.page, duration: 5400, fps: 24000 / 1001 }); SESSION.srt_source = 'whisper';", "AUTOPAUSE = false; WEB_CHOOSING = true;"])
def test_it_says_nothing_when_there_is_no_need(tmp_path, change):
    assert drifting(tmp_path, "notices();" + change + "now(20.5); now(21); return toasts;") == []


def test_a_line_pressed_by_hand_takes_the_speed_of_the_frames(tmp_path):
    """Where nothing can be heard. With a second one, what was pressed says it."""
    got = drifting(tmp_path, """const press = (i, r, o) => { now(SEGS[i].start * r + o + 0.2); syncHere(i); };
      press(3, 1, 5); const one = [RATE, said()]; press(50, 1, 5); return [one, RATE];""")
    assert got[0][0] == pytest.approx(EU, abs=1e-6) and "speed" in got[0][1] and got[1] == 1


# ---------- and what one bit doesn't settle ----------

FIRST = "now(20.5); openSync(); let p = syncAuto(); await wait(); ext('heard', heard); await p; closeSync(); notices();"


def test_it_is_looked_at_again_by_itself_further_on(tmp_path):
    got = drifting(tmp_path, "gives(PART);" + FIRST + """const says = said(); now(100); const early = hears().length; now(210); await wait(); const both = hears().map((m) => !!m.quiet);
      now(400); await wait(); const twice = hears().length; ext('heard', heard); await wait();
      return [says, early, both, twice, $('sync-box').hidden, toasts];""")
    assert "by itself" in got[0] and "press" not in got[0]
    assert got[1:] == [1, [False, True], 2, True, []], "without a click, and without a word if all is well"


def test_when_it_is_settled_it_does_not_listen_any_more(tmp_path):
    assert drifting(tmp_path, FIRST + "now(210); now(2000); await wait(); return hears().length;") == 1


def test_what_it_puts_right_by_itself_is_said_and_can_be_undone(tmp_path):
    got = drifting(tmp_path, "gives(PART, { ...PART, offset: -1.2 });" + FIRST + """now(210); await wait(); ext('heard', heard); await wait();
      const now1 = [OFFSET, toasts.map((x) => [x[0].includes('again'), x[1]])]; syncUndo(); now(3000); await wait(); return [now1, OFFSET, hears().length];""")
    assert got == [[-1.2, [[True, "Undo"]]], -3.2, 2], "and undone, it leaves it alone"


def test_the_last_touch_of_the_person_stays(tmp_path):
    """They moved them a little to their taste: a new bit that says almost the same doesn't touch it,
    and if it only brings the speed, the line of now stays where it is."""
    got = drifting(tmp_path, "gives(PART);" + FIRST + "bumpOffset(0.3); now(210); await wait(); ext('heard', heard); await wait(); return [OFFSET, toasts];")
    assert got == [pytest.approx(-2.9), []]
    got = drifting(tmp_path, "gives(PART, { offset: -6.8, rate: 1.001, whole: true });" + FIRST +
                   "bumpOffset(0.3); now(3600); const line = lineAt(3600); await wait(); ext('heard', heard); await wait(); return [filmAt(line), RATE, toasts];")
    assert got == [pytest.approx(3600, abs=.06), 1.001, []]


@pytest.mark.parametrize("busy", ["AUTOPAUSE = true;", "CONDENSED = true;", "NF_CAPTURING = true;", "EMBED_CAN.delete('again');", "V.onState({ t: 300, paused: true, dur: 5400, rate: 1 });"])
def test_it_does_not_get_in_the_way(tmp_path, busy):
    end = "" if "paused: true" in busy else "now(300);"
    assert drifting(tmp_path, "gives(PART);" + FIRST + busy + end + "await wait(); return hears().length;") == 1


def test_a_page_that_does_not_answer_is_not_asked_all_the_time(tmp_path):
    got = drifting(tmp_path, "gives(PART);" + FIRST + """SYNC_DEAF = ''; let films = 0; webFilm = async () => { films++; return null; };
      for (let t = 201; t < 260; t++) { now(t); await wait(); } const minute = films; for (let t = 260; t < 5000; t += 20) { now(t); await wait(); }
      return [minute, films, toasts];""")
    assert got == [1, 8, []]


def test_when_it_can_not_hear_it_tries_a_bit_later_and_says_nothing(tmp_path):
    got = drifting(tmp_path, "gives(PART);" + FIRST + """now(210); await wait(); ext('heard', { error: 'later' }); await wait(); now(230); await wait(); const soon = hears().length;
      now(280); await wait(); const n = hears().length; ext('heard', { error: 'moved' });
      for (let t = 400; t < 5000; t += 70) { now(t); await wait(); if (SYNC_EAR) ext('heard', { error: 'moved' }); await wait(); }
      return [soon, n, hears().length, toasts];""")
    assert got[:2] == [2, 3] and 5 < got[2] < 12 and got[3] == [], "and one day it stops"


def test_a_player_without_an_address_is_heard_from_the_tab(tmp_path):
    got = by_ear(tmp_path, """WEB.page = 'about:srcdoc'; openSync(); const offered = !$('sync-auto').hidden; const p = syncAuto(); await wait();
      ext('heard', heard); await p; return [offered, at('/api/streaming/film').length, OFFSET];""")
    assert got == [True, 0, -3.2]


@pytest.mark.parametrize(("error", "says"), [("muted", "No sound"), ("moved", "without pauses"), ("not-allowed", "icon"), ("taken", "Another extension"), ("x", "Heard now")])
def test_when_the_tab_can_not_be_heard_it_says_what_to_do(tmp_path, error, says):
    got = by_ear(tmp_path, f"""const p = syncAuto(); await wait(); ext('heard', {{ error: '{error}' }}); await p;
      return [said(), OFFSET, at('{TAB}').length, $('sync-auto').disabled];""")
    assert says in got[0] and got[1:] == [0, 0, False]


def test_a_transcription_of_ours_is_put_right_by_the_tab(tmp_path):
    """Asking the site for the sound again would say that all is well: it came from there."""
    got = by_ear(tmp_path, """SESSION.srt_source = 'whisper'; openSync(); const offered = [!$('sync-auto').hidden, said()];
      const p = syncAuto(); await wait(); ext('heard', heard); await p; await later();
      return [offered, at('AUTO').length, OFFSET, at('SYNC').length];""".replace("AUTO", AUTO).replace("SYNC", SYNC))
    assert got == [[True, ""], 0, -3.2, 1]


def test_nothing_stops_the_film_while_it_is_heard(tmp_path):
    """Pausing after each line would leave it with a line."""
    got = by_ear(tmp_path, """AUTOPAUSE = true; now(20.5); const stops = () => sent.filter((m) => m.op === 'pause').length;
      const p = syncAuto(); await wait(); now(25); const during = stops(); ext('heard', heard); await p;
      setSync(0, 1); now(20.5); now(25); return [during, stops() > 0];""")
    assert got == [0, True]


def test_another_film_opened_meanwhile_is_left_alone(tmp_path):
    got = page(tmp_path, OPEN + """now(20.5); openSync(); const p = syncAuto(); SESSION = { ...SESSION, id: 'B' }; await p;
      return [OFFSET, at('/api/sessions/B/sync').length, at('SYNC').length];""".replace("SYNC", SYNC))
    assert got == [0, 0, 0]


def test_lines_replaced_meanwhile_too(tmp_path):
    got = page(tmp_path, OPEN + """now(20.5); openSync(); const p = syncAuto(); SESSION.srt_source = 'whisper'; await p; return OFFSET;""")
    assert got == 0


@pytest.mark.parametrize("site", ["netflix", "disney"])
def test_a_protected_film_only_by_ear(tmp_path, site):
    js = START.replace("EMBED_CAN = new Set(['subs', 'record']);", "EMBED_CAN = new Set();")
    got = page(tmp_path, "await openSession('A'); openSync(); return [$('sync-auto').hidden, said(), $('sync-box').hidden];",
               site=site, js=js + MORE)
    assert got[0] is True and got[2] is False
    assert {"netflix": "Netflix", "disney": "Disney+"}[site] in got[1] and "Heard now" in got[1]


@pytest.mark.parametrize(("change", "why"), [("WEB.locked = true;", "ok.example"), ("SESSION.srt_source = 'whisper';", "listening")])
def test_when_there_is_nothing_to_hear_the_button_is_not_offered(tmp_path, change, why):
    got = page(tmp_path, OPEN + change + "openSync(); return [$('sync-auto').hidden, said()];")
    assert got[0] is True and why in got[1]


def test_over_a_page_it_has_its_key_and_its_place(tmp_path):
    got = page(tmp_path, OPEN + """const has = () => embedKeys().list.includes('y'); $('sync-box').getBoundingClientRect = () => ({ left: 5, top: 6, width: 7, height: 8 });
      getComputedStyle = () => ({ display: 'block', visibility: 'visible' });
      const there = () => embedZones().rects.some((r) => r.x === 5 && r.w === 7);
      const a = there(); toggleSync(); const b = there(), modal = embedZones().modal; toggleSync(); return [has(), a, b, modal, $('sync-box').hidden];""")
    assert got == [True, False, True, False, True], "and the film's own controls go on working"


def test_a_letter_the_person_chose_goes_first(tmp_path):
    keys = {**SETTINGS, "keymap": {"prev": "y", "next": "d", "replay": "s", "mine": "q", "subs": "w", "browser": "g", "copy": "c",
                                   "dual": "e", "autopause": "p", "fullscreen": "f", "recommended": "r"}}
    got = page(tmp_path, OPEN + "return [syncKey(), helpFixed().some((r) => r[0] === 'Y')];", **{"/api/settings": keys})
    assert got == ["", False]
    assert page(tmp_path, OPEN + "return [syncKey(), helpFixed().some((r) => r[0] === 'Y')];") == ["y", True]


def test_without_lines_there_is_nothing_to_move(tmp_path):
    assert page(tmp_path, OPEN + "SEGS = []; toggleSync(); return $('sync-box').hidden;") is True


def test_what_was_recorded_before_is_let_go(tmp_path):
    done = {**FILM, "transcript": [{**s, "audio_file": "a.mp3", "image_file": "a.webp"} for s in LINES]}
    got = page(tmp_path, OPEN + "now(25); syncHere(1); await later(); await wait(); return SEGS.map((s) => !!s.audio_file || !!s.image_file);",
               session=done, **{f"POST {SYNC}": {"ok": True, "again": [20, 40]}})
    assert got == [True, False, True, False] + [True] * 4


def test_other_lines_bring_their_own(tmp_path):
    """Loaded again with a transcription: the server put it back to zero."""
    got = page(tmp_path, OPEN + """for (const id of ['card-panel', 'word-pop']) $(id).hidden = true; const a = OFFSET;
      const before = fetch; fetch = (u, o) => (String(u).endsWith('/api/sessions/A') ? Promise.resolve({ ok: true, status: 200, json: async () => (NEW) }) : before(u, o));
      const ok = await refreshTranscript(); return [a, ok, OFFSET, RATE];""".replace("NEW", json.dumps({**FILM, "srt_source": "whisper"})),
               session={**FILM, "sub_offset": 5, "sub_rate": 1.05})
    assert got == [5, True, 0, 1]


def test_in_the_apps_own_player(tmp_path):
    local = {**FILM, "source_type": "local", "media_url": "/media-file/A", "srt_source": "srt"}
    got = page(tmp_path, """await openSession('A'); V.currentTime = 33; openSync(); await syncAuto();
      return [OFFSET, $('sync-auto').hidden, posts.filter((p) => p[0].includes('streaming')).length];""", site="",
               session=local, js=MORE + """const posts = []; const f = fetch;
      fetch = (u, o) => { if (o && o.method === 'POST') posts.push([String(u), o.body]); return f(u, o); };""")
    assert got == [-3.2, False, 0]


def test_cards_are_cut_with_it(tmp_path):
    from pathlib import Path
    app = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text(encoding="utf-8")
    assert app.count("offset: OFFSET, rate: RATE") == 2

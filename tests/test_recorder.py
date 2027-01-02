"""The extension's recording: record.js (in the show's page), background.js and
recorder.js talking to each other, with a fake Chrome and a fake film."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

# The three scripts share one message bus, as in Chrome. The clock runs 20 times
# faster than the real one, so that waiting costs nothing.
CHROME = r"""
const fs = require("fs"), vm = require("vm");
const [ext, plan] = [process.argv[2], JSON.parse(process.argv[3])];
const FAST = 20, t0 = Date.now();
const now = () => t0 + (Date.now() - t0) * FAST;
const later = (f, ms) => setTimeout(f, (ms || 0) / FAST);
const log = [], listeners = [], clicks = [];
let granted = !!plan.granted, recorder = false, streaming = false, api = plan.api !== false;

const send = (from, m) => new Promise((ok, no) => {
  let open = false, done = false;
  const reply = (r) => { if (!done) { done = true; ok(r === undefined ? undefined : JSON.parse(JSON.stringify(r))); } };
  for (const [who, f] of listeners) {
    if (who === from || (who === "recorder" && !recorder)) continue;
    if (f(m, from === "page" ? { tab: { id: 7 } } : {}, reply) === true) open = true;
  }
  if (!open) later(() => reply(undefined), 1);
});
const runtime = (who) => ({
  sendMessage: (m) => send(who, m), lastError: null, onInstalled: { addListener() {} }, onStartup: { addListener() {} },
  onMessage: { addListener: (f) => listeners.push([who, f]) },
  getContexts: async () => (recorder ? [{}] : []) });
const base = { console, setTimeout: later, clearTimeout, Promise, Object, JSON, Math, Uint8Array, DataView,
  Date: class extends Date { static now() { return now(); } } };
const run = (who, files, extra) => {
  const box = vm.createContext({ ...base, ...extra });
  box.globalThis = box;
  for (const f of files) vm.runInContext(fs.readFileSync(`${ext}/${f}`, "utf8"), box, { filename: f });
  return box;
};

// ---------- background ----------
const bg = { runtime: runtime("background"),
  tabs: { create() {}, onRemoved: { addListener() {} },
          sendMessage: async (id, m) => { if (m.type === "toggle") log.push("toggle"); return send("background", m); } },
  action: { setBadgeText: async ({ text }) => { log.push("badge " + text); },
            onClicked: { addListener: (f) => clicks.push(f) } },
  permissions: { request: async () => {
    if (api) return true;
    log.push("asked");
    await new Promise((ok) => later(ok, plan.thinks));
    api = plan.answer !== false;
    return api; } },
  offscreen: { createDocument: async () => { recorder = true; log.push("open"); },
               closeDocument: async () => { recorder = streaming = false; log.push("closed"); } } };
Object.defineProperty(bg, "tabCapture", { get: () => (api ? {
  getMediaStreamId(_o, cb) {
    const taken = streaming || plan.taken === true || now() - t0 < plan.taken;      // by another extension, or ms
    const ok = granted && !taken;
    bg.runtime.lastError = ok ? null : { message: granted ? "Cannot capture a tab with an active stream."
      : "Extension has not been invoked for the current page (see activeTab permission). Chrome pages cannot be captured." };
    cb(ok ? "stream-1" : undefined);
    bg.runtime.lastError = null;
  } } : undefined) });
run("background", ["background.js"], { chrome: bg });
const click = () => { if (api || !plan.lateGrant) granted = true; clicks.forEach((f) => f({ id: 7 })); };

// ---------- recorder: what it gets, without a real recording ----------
listeners.push(["recorder", (m, _s, reply) => {
  if (!m || m.dest !== "recorder") return;
  log.push(m.type + (m.cancel ? " cancel" : ""));
  if (m.type === "open") { streaming = true; reply({ at: now() }); }
  else reply(m.cancel ? { cancelled: true } : { audio: "QQ==", image: "", got: [m.from, m.until] });
  return true;
}]);

// ---------- the page: a film that runs with the clock ----------
const film = { t: plan.at ?? 50, paused: !!plan.paused, rate: plan.rate || 1, last: now(), stuck: !!plan.stuck };
const tick = () => { const n = now(); if (n < film.last) return; if (!film.paused) film.t += ((n - film.last) / 1000) * film.rate; film.last = n; };
const io = {
  clock: () => { tick(); return { t: film.t }; }, ready: () => true,
  paused: () => film.paused, play: () => { tick(); film.paused = false; if (plan.slow) film.last += plan.slow; }, pause: () => { tick(); film.paused = true; },
  seek: (t) => { log.push("seek " + t.toFixed(1)); if (!film.stuck) later(() => { tick(); film.t = t; }, 200); },
  rate: (r) => { tick(); const b = film.rate; film.rate = r; return b; },
  crop: () => ({ x: 0, y: 0, w: 1, h: 1 }), alone: (on) => log.push(on ? "alone" : "with the rest"),
  ask: (s) => log.push("sign " + s + (s ? (film.paused ? " paused" : " running") : "")),
  quiet: () => !!plan.quiet, left: (n) => left.push(n) };
const left = [];
// what the person does with the film meanwhile: [ms, what, second]
for (const [ms, what, t] of plan.does || []) later(() => {
  tick();
  if (what === "pause") film.paused = true;
  if (what === "play") film.paused = false;
  if (what === "jump") film.t = t;
  if (what === "speed") film.rate = t;
}, ms);
// what tells the recorder that the page is still there: how many it opened and closed
const links = [0, 0];
const connect = () => { if (!recorder) throw new Error("nobody there"); links[0]++; return { disconnect: () => { links[1]++; } }; };
const mine = runtime("page");
// the extension was reloaded: this script stays in the tab, and Chrome throws at once
const gone = { ...mine, sendMessage: (m) => { if (now() - t0 >= plan.gone) throw new Error("Extension context invalidated."); return mine.sendMessage(m); } };
const page = run("page", ["record.js"], { chrome: { runtime: { ...(plan.gone === undefined ? mine : gone), connect } } });
page.io = io;
(async () => {
  const out = [], took = [];
  (plan.hearClicks || []).forEach((ms) => later(click, ms));
  const hears = (plan.hears || []).map(([secs, wait]) => vm.runInContext(`LMRecord.hear(io, ${secs}, ${!!wait})`, page));
  if (plan.lineAt) await new Promise((ok) => later(ok, plan.lineAt));
  for (const [start, end, wait] of plan.lines || []) {
    const clicks = plan.clicks || [];
    (Array.isArray(clicks[0]) ? clicks[out.length] : clicks).forEach((ms) => later(click, ms));
    const at = now();
    out.push(await vm.runInContext(`LMRecord.line(io, ${start}, ${end}, ${!!wait})`, page));
    took.push((now() - at) / 1000);
  }
  const heard = await Promise.all(hears);
  await new Promise((ok) => later(ok, plan.after));
  if (plan.last) await runtime("recorder").sendMessage(plan.last);
  tick();
  console.log(JSON.stringify({ out, heard, left, log, took, links, film: { ...film, last: 0 } }));
  process.exit(0);
})();
"""


def record(tmp_path, **plan):
    script = tmp_path / "chrome.js"
    script.write_text(CHROME, encoding="utf-8")
    r = subprocess.run(["node", str(script), str(EXT), json.dumps(plan)],
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_records_the_line_and_leaves_the_film_as_it_was(tmp_path):
    r = record(tmp_path, granted=True, rate=1.5, lines=[[10, 12.5]])
    got = r["out"][0]
    assert "error" not in got, got
    # where the line is inside the recording: after the bit of air before it
    assert 0 <= got["from"] < 1.5
    assert abs((got["until"] - got["from"]) - 2.5) < 0.2
    assert got["got"] == [got["from"], got["until"]], "the recorder has to receive the same cut"
    assert r["log"] == ["alone", "seek 9.8", "open", "open", "close", "closed", "with the rest"]
    assert r["film"]["rate"] == 1.5 and not r["film"]["paused"]


@needs_node
def test_a_second_line_can_be_recorded_right_after(tmp_path):
    """Chrome doesn't record a tab that is already being recorded: the first one has
    to be closed."""
    r = record(tmp_path, granted=True, paused=True, lines=[[10, 12], [20, 23]])
    assert [o.get("error") for o in r["out"]] == [None, None]
    assert r["log"].count("closed") == 2
    assert r["film"]["paused"], "it was paused before"


@needs_node
def test_waits_for_the_click_with_the_film_paused(tmp_path):
    r = record(tmp_path, lines=[[10, 12, True]], clicks=[3000])
    assert "error" not in r["out"][0], r
    assert "sign click paused" in r["log"]
    assert r["log"].index("sign ") < r["log"].index("open"), "the notice can't be in the image"
    assert not r["film"]["paused"]


@needs_node
def test_without_permission_it_does_not_ask_unless_told_to(tmp_path):
    """Whoever uses asbplayer isn't asked for anything."""
    r = record(tmp_path, lines=[[10, 12]])
    assert r["out"] == [{"error": "not-allowed"}]
    assert not [x for x in r["log"] if x.startswith(("sign", "seek", "badge", "asked"))]


@needs_node
@pytest.mark.parametrize("wait", [False, True])
def test_without_permission_the_speed_stays(tmp_path, wait):
    """Every card put the film back at normal speed."""
    r = record(tmp_path, rate=0.75, lines=[[10, 12, wait]])
    assert r["out"] == [{"error": "not-allowed"}]
    assert r["film"]["rate"] == 0.75


@needs_node
def test_the_first_time_chrome_asks_and_may_need_another_click(tmp_path):
    r = record(tmp_path, api=False, lateGrant=True, lines=[[10, 12, True]], clicks=[2000, 6000])
    assert "error" not in r["out"][0], r
    signs = [x for x in r["log"] if x.startswith("sign ")]
    assert signs == ["sign click paused", "sign again paused", "sign "]


@needs_node
@pytest.mark.parametrize("plan", [{"api": False, "answer": False, "clicks": [2000]}, {"clicks": []}])
def test_if_it_is_not_allowed_the_film_goes_on(tmp_path, plan):
    r = record(tmp_path, lines=[[10, 12, True]], **plan)
    assert r["out"] == [{"error": "not-allowed"}]
    assert "open" not in r["log"] and r["log"][-1] in ("sign ", "badge ")
    assert not r["film"]["paused"] and r["film"]["t"] >= 50


@needs_node
def test_an_ignored_notice_waits_less_the_next_time(tmp_path):
    """The film is paused meanwhile."""
    r = record(tmp_path, lines=[[10, 12, True], [20, 22, True]])
    assert 24 < r["took"][0] < 29 and 7 < r["took"][1] < 11


@needs_node
def test_whoever_has_never_allowed_it_always_gets_the_whole_wait(tmp_path):
    """Finding the icon, answering Chrome and clicking again didn't fit in the
    shorter one: from the second card on, it could no longer be allowed."""
    r = record(tmp_path, api=False, lateGrant=True, lines=[[10, 12, True], [20, 22, True], [30, 32]],
               clicks=[[], [20000, 40000], []])
    assert [o.get("error") for o in r["out"]] == ["not-allowed", None, None]


@needs_node
def test_the_wait_starts_again_with_every_click(tmp_path):
    """Also while Chrome's question is on screen, waiting for its answer."""
    r = record(tmp_path, api=False, lateGrant=True, thinks=20000, lines=[[10, 12, True]],
               clicks=[20000, 60000])
    assert "error" not in r["out"][0], r


@needs_node
def test_a_late_click_allows_it_and_the_subtitles_stay(tmp_path):
    """The notice had just gone: the click switched the subtitles off."""
    r = record(tmp_path, lines=[[10, 12, True], [20, 22]], clicks=[[28000], []], after=5000)
    assert "toggle" not in r["log"]
    r = record(tmp_path, lines=[[10, 12, True]], clicks=[28000, 32000], after=9000)
    assert r["log"].count("toggle") == 1, "the next one is for the subtitles, as always"


@needs_node
@pytest.mark.parametrize("plan", [{"clicks": [3000, 9000]}, {"clicks": [28000 + 40000]}])
def test_with_nothing_pending_the_icon_is_for_the_subtitles(tmp_path, plan):
    assert record(tmp_path, lines=[[10, 12, True]], after=45000, **plan)["log"].count("toggle") == 1


@needs_node
def test_a_video_that_does_not_arrive_is_not_recorded(tmp_path):
    r = record(tmp_path, granted=True, stuck=True, lines=[[10, 12]])
    assert r["out"] == [{"error": "slow"}]
    assert "open" not in r["log"]


@needs_node
def test_animated_webp(tmp_path):
    """Two pictures, one after the other, in the container the format describes."""
    js = f"""
      const {{ animatedWebp }} = require({json.dumps(str(EXT / 'webp.js'))});
      const vp8 = (n) => {{ const b = Buffer.alloc(8 + n + (n % 2)); b.write('VP8 '); b.writeUInt32LE(n, 4); b.fill(n, 8, 8 + n); return b; }};
      const file = (n) => {{ const c = vp8(n), h = Buffer.alloc(12); h.write('RIFF'); h.writeUInt32LE(4 + c.length, 4); h.write('WEBP', 8); return new Uint8Array(Buffer.concat([h, c])); }};
      process.stdout.write(Buffer.from(animatedWebp([{{bytes: file(5), ms: 40}}, {{bytes: file(6), ms: 1200}}], 420, 176)).toString('hex'));
    """
    data = bytes.fromhex(subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    assert int.from_bytes(data[4:8], "little") == len(data) - 8
    chunks, at = [], 12
    while at < len(data):
        n = int.from_bytes(data[at + 4:at + 8], "little")
        chunks.append((data[at:at + 4], data[at + 8:at + 8 + n]))
        at += 8 + n + n % 2
    assert [c[0] for c in chunks] == [b"VP8X", b"ANIM", b"ANMF", b"ANMF"]
    assert chunks[0][1][0] == 2, "marked as an animation"
    for (_, frame), ms, n in zip(chunks[2:], (40, 1200), (5, 6), strict=True):
        assert int.from_bytes(frame[6:9], "little") + 1 == 420
        assert int.from_bytes(frame[9:12], "little") + 1 == 176
        assert int.from_bytes(frame[12:15], "little") == ms
        assert frame[16:20] == b"VP8 " and frame[24:24 + n] == bytes([n]) * n


def test_messages_do_not_reuse_the_name_of_their_address():
    """`to` was both who a message was for and where the line ended, and the second
    erased the first: no recording was ever closed."""
    for name in ("record.js", "background.js", "recorder.js"):
        code = (EXT / name).read_text(encoding="utf-8")
        assert not re.search(r"\bto: \"", code), name


@needs_node
@pytest.mark.parametrize("frame, box", [
    ((1280, 720), (0, 92, 1280, 536)),        # the tab with bars around it, to fill 16:9
    ((1280, 657), (0, 60.5, 1280, 536)),      # the tab as it is
    ((720, 720), (0, 209.25, 720, 301.5)),    # and with the bars above and below
])
def test_the_picture_has_no_bars(frame, box):
    """Chrome fits the tab into the size of the recording. In a window of 1280 × 657
    the image came out with a strip of the bars above and below."""
    js = f"""
      const vm = require("vm"), fs = require("fs");
      const c = vm.createContext({{ chrome: {{ runtime: {{ onMessage: {{ addListener() {{}} }}, onConnect: {{ addListener() {{}} }} }} }} }});
      vm.runInContext(fs.readFileSync({json.dumps(str(EXT / 'recorder.js'))}, "utf8"), c);
      const crop = {{ x: 0, y: 60.5 / 657, w: 1, h: 536 / 657, ratio: 1280 / 657 }};
      console.log(JSON.stringify(c.cut({frame[0]}, {frame[1]}, crop)));
    """
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert [round(got[k], 1) for k in "xywh"] == pytest.approx(box, abs=0.6)


@pytest.mark.parametrize("plan", [{}, {"stuck": True}])
def test_only_the_video_shows_while_it_is_recorded(tmp_path, plan):
    """The player shows its controls on every seek, and the card's picture had the
    progress bar and the title on it."""
    log = record(tmp_path, granted=True, lines=[[10, 12]], **plan)["log"]
    first = next(i for i, x in enumerate(log) if x.startswith("seek"))
    assert log.index("alone") < first and log.count("alone") == 1
    assert log[-1] == "with the rest"


def test_without_permission_nothing_is_hidden(tmp_path):
    assert "alone" not in record(tmp_path, lines=[[10, 12]])["log"]


@needs_node
def test_a_speed_changed_while_it_hears_is_kept(tmp_path):
    r = record(tmp_path, granted=True, hears=[[40]], does=[[20000, "speed", .75]])
    assert r["film"]["rate"] == .75


@needs_node
def test_the_recorder_knows_the_page_is_still_there(tmp_path):
    assert record(tmp_path, granted=True, lines=[[10, 12], [20, 22]])["links"] == [2, 2]
    assert record(tmp_path, lines=[[10, 12]])["links"] == [0, 0]


@needs_node
def test_if_the_page_goes_away_the_recording_ends(tmp_path):
    """The tab closed or loaded again in the middle of a line: it went on being
    recorded, and Chrome doesn't record the same tab twice. The next card asked for
    the click over and over."""
    js = f"""
      const vm = require("vm"), heard = {{}}, log = [];
      const on = (name) => ({{ addListener: (f) => {{ heard[name] = f; }} }});
      const track = {{ stop: () => log.push("stopped") }}, tracks = () => [track];
      class Sound {{ createMediaStreamSource() {{ return {{ connect() {{}} }}; }} async close() {{}} }}
      class Recorder {{ start() {{ this.state = "recording"; this.onstart(); }} stop() {{ this.state = "inactive"; }} }}
      const box = vm.createContext({{ setTimeout, clearTimeout, Promise, Date, MediaStream: class {{}},
        AudioContext: Sound, MediaRecorder: Recorder,
        navigator: {{ mediaDevices: {{ getUserMedia: async () => ({{ getTracks: tracks, getAudioTracks: tracks, getVideoTracks: tracks }}) }} }},
        chrome: {{ runtime: {{ onMessage: on("message"), onConnect: on("connect"),
          sendMessage: async (m) => {{ log.push(m); }} }} }} }});
      vm.runInContext(require("fs").readFileSync({json.dumps(str(EXT / 'recorder.js'))}, "utf8"), box);
      heard.message({{ dest: "recorder", type: "open", streamId: "s", crop: {{}} }}, {{}}, (r) => {{
        heard.connect({{ onDisconnect: on("gone") }});
        const before = log.length;
        heard.gone();
        console.log(JSON.stringify([!!r.at, before, log]));
        process.exit(0);
      }});
    """
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    at, before, log = json.loads(r.stdout)
    assert at and before == 0 and log[0] == "stopped"
    # it can't close itself: only background.js can
    assert record(tmp_path, granted=True, lines=[], last=log[1])["log"] == ["closed"]


# ---------- what is playing, to put the subtitles on time ----------

@needs_node
def test_it_hears_what_is_playing_without_moving_it(tmp_path):
    """The sound only, from where the film is: nothing is hidden and nothing jumps."""
    r = record(tmp_path, granted=True, rate=1.5, hears=[[30]])
    got = r["heard"][0]
    assert "error" not in got, got
    assert 29.5 < got["until"] - got["from"] < 32
    assert abs(got["at"] - 50 - got["from"]) < 1.5, "the second of the film where it begins"
    assert r["log"] == ["open", "open", "close", "closed"]
    assert r["film"]["rate"] == 1.5 and not r["film"]["paused"]
    assert r["left"][0] in (29, 30) and r["left"][-1] in (0, 1) and r["left"] == sorted(r["left"], reverse=True)


@needs_node
def test_it_plays_a_film_that_was_paused_and_pauses_it_again(tmp_path):
    r = record(tmp_path, granted=True, paused=True, hears=[[20]])
    assert "error" not in r["heard"][0] and r["film"]["paused"] and r["film"]["t"] > 69


@needs_node
def test_a_film_that_takes_a_moment_to_start(tmp_path):
    """Said to be playing, and still loading: the seconds are counted from when it moves."""
    r = record(tmp_path, granted=True, paused=True, slow=450, hears=[[20]])
    got = r["heard"][0]
    assert 49.3 < got["at"] - got["from"] < 49.75


@needs_node
def test_a_jump_starts_it_over_if_there_was_little(tmp_path):
    r = record(tmp_path, granted=True, hears=[[30]], does=[[5000, "jump", 200]])
    got = r["heard"][0]
    # not 200 to the last decimal: heard right at the jump, the sums give 199.9999999999997,
    # and a millisecond between two looks at the clock is 0.02 s here (FAST)
    assert got["at"] > 199.9 and got["from"] > 4, "what came before the jump doesn't count"
    assert got["until"] - got["from"] > 29


@needs_node
def test_a_pause_is_enough_if_it_had_heard_a_good_bit(tmp_path):
    r = record(tmp_path, granted=True, hears=[[40]], does=[[25000, "pause"]])
    got = r["heard"][0]
    assert "error" not in got and 20 < got["until"] - got["from"] < 26 and got["at"] < 52
    assert r["film"]["paused"], "the person paused it"


@needs_node
def test_a_pause_too_soon_says_so(tmp_path):
    r = record(tmp_path, granted=True, hears=[[40]], does=[[4000, "pause"]])
    assert r["heard"] == [{"error": "moved"}] and r["film"]["paused"]
    assert r["log"][-2:] == ["close cancel", "closed"]


@needs_node
def test_a_video_without_sound_is_not_listened_to(tmp_path):
    r = record(tmp_path, granted=True, quiet=True, hears=[[40]])
    assert r["heard"] == [{"error": "muted"}] and r["log"] == []


@needs_node
def test_to_hear_it_needs_the_same_click(tmp_path):
    r = record(tmp_path, hears=[[20, True]], hearClicks=[3000])
    assert "error" not in r["heard"][0] and "sign click paused" in r["log"] and not r["film"]["paused"]
    r = record(tmp_path, hears=[[20, True]])
    assert r["heard"] == [{"error": "not-allowed"}] and not r["film"]["paused"]


# ---------- another extension records the tab already (the ones that raise the volume) ----------

@needs_node
def test_a_tab_another_extension_records_says_so(tmp_path):
    """Chrome lets only one: it asked for a click, and another, that changed nothing."""
    r = record(tmp_path, granted=True, taken=True, rate=1.25, lines=[[10, 12, True], [10, 12]], hears=[[20, True]])
    assert r["out"] == [{"error": "taken"}] * 2 and r["heard"] == [{"error": "taken"}]
    assert not [x for x in r["log"] if x.startswith(("sign", "seek", "badge", "alone"))]
    assert not r["film"]["paused"] and r["film"]["rate"] == 1.25


@needs_node
def test_it_is_only_known_after_the_click(tmp_path):
    """Without it, Chrome says first that it isn't allowed."""
    r = record(tmp_path, taken=True, lines=[[10, 12, True]], clicks=[3000])
    assert r["out"] == [{"error": "taken"}] and not r["film"]["paused"]
    assert [x for x in r["log"] if x.startswith("sign")] == ["sign click paused", "sign "], "and not once more"
    assert r["took"][0] < 6, "nor does it wait for another click"


@needs_node
def test_our_own_recording_just_over_is_not_another_s(tmp_path):
    r = record(tmp_path, granted=True, taken=500, lines=[[10, 12, True]])
    assert "error" not in r["out"][0], r


@needs_node
def test_a_card_does_not_wait_for_it(tmp_path):
    """It is half a minute: whoever wants a word meanwhile gets it, and what was heard
    until then is used if it is enough."""
    r = record(tmp_path, granted=True, hears=[[40]], lineAt=22000, lines=[[10, 12]])
    assert "error" not in r["out"][0] and "error" not in r["heard"][0]
    assert 18 < r["heard"][0]["until"] - r["heard"][0]["from"] < 23
    r = record(tmp_path, granted=True, hears=[[40]], lineAt=4000, lines=[[10, 12]])
    assert "error" not in r["out"][0] and r["heard"] == [{"error": "moved"}]
    assert r["log"].count("closed") == 2


@needs_node
@pytest.mark.parametrize("gone", [0, 2500])
def test_the_extension_reloaded_with_the_film_open(tmp_path, gone):
    """Chrome listed it as an error of the extension (26 Dec 2026)."""
    got = record(tmp_path, granted=True, gone=gone, lines=[[60, 62, True]])
    assert "error" in got["out"][0] and not got["film"]["paused"] and got["took"][0] < 15
    assert not [x for x in got["log"] if x.startswith("sign click")], "nobody would hear the click"

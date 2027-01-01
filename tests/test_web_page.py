"""The extension over the video of any other page: what the click on the icon does
(background.js), which video it goes over (web-video.js) and what is one film and what
another (web-site.js). In a real Chrome it was tried with pages of our own."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import build_extension as be

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def run_js(tmp_path, code, *args):
    script = tmp_path / "t.js"
    script.write_text(code, encoding="utf-8")
    r = subprocess.run(["node", str(script), str(EXT), *map(json.dumps, args)], capture_output=True, text=True,
                       encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ---------- the click ----------

BACKGROUND = r"""
const fs = require("fs"), vm = require("vm");
const [ext, plan] = [process.argv[2], JSON.parse(process.argv[3])];
const log = [], clicks = [], heard = [], starts = [], updated = new Set();
let gesture = false, turn = 0;
const looks = plan.looks;                       // what each look at the tab finds
const sites = [...(plan.sites || [])];          // what the person has allowed
// the first answer to something asked in the click still counts as the click
const answer = (ms, then) => { const mine = gesture; setTimeout(() => { gesture = mine; then(); gesture = false; }, ms); };
const chrome = {
  runtime: { lastError: null, onInstalled: { addListener: (f) => starts.push(f) }, onStartup: { addListener: (f) => starts.push(f) },
             onMessage: { addListener: (f) => heard.push(f) }, sendMessage: async () => {} },
  storage: { local: { get: async (d) => ({ ...d, ...plan.saved }) } },
  action: { setBadgeText: async ({ text }) => { log.push("badge " + text); }, onClicked: { addListener: (f) => clicks.push(f) } },
  tabs: { create() {}, onRemoved: { addListener() {} }, get: async () => plan.tab || { title: "The tab" },
          onUpdated: { addListener: (f) => updated.add(f), removeListener: (f) => updated.delete(f) },
          sendMessage: async (id, m, o) => { log.push([m.type, [m.what, m.host].filter(Boolean).join(" "), o && o.frameId, ...(m.quiet ? ["quiet"] : [])]); return { enabled: false }; } },
  permissions: {
    getAll: (cb) => answer(plan.late ? 3 : 0, () => cb({ permissions: [], origins: [...sites] })),
    request(q, cb) {
      log.push(["ask", q.origins, gesture]);
      if (plan.answer !== undefined) setTimeout(() => { if (plan.answer) sites.push(...q.origins); cb(plan.answer); }, 5); } },
};
if (!plan.store) chrome.scripting = { executeScript(o, cb) {
  const what = o.files.join(" ");
  if (what === "web-video.js") {
    const seen = looks[Math.min(turn++, looks.length - 1)];
    answer(1, () => {
      chrome.runtime.lastError = seen ? null : { message: "Cannot access" };
      cb(seen && seen.map(({ id, ...result }) => ({ frameId: id, result })));
      chrome.runtime.lastError = null; });
    return;
  }
  log.push(["put", what, o.target.frameIds[0], o.world || ""]);
  return what === "page-web-subs.js" ? Promise.reject(new Error("no file")) : Promise.resolve([]);
} };
const box = vm.createContext({ chrome, console, setTimeout: (f, ms) => setTimeout(f, ms / 100), clearTimeout, Promise, Object, JSON, Date, URL,
  fetch: async (url, how) => { log.push(["fetch", url, how]); if (plan.closed-- > 0) throw new TypeError("Failed to fetch"); },
  crypto: { randomUUID: () => "pass-" + Math.random() } });
vm.runInContext(fs.readFileSync(ext + "/background.js", "utf8"), box);
const say = (m, tab = 7) => new Promise((ok) => { for (const f of heard) f({ dest: "background", ...m }, { tab: { id: tab } }, ok); });
const rest = (ms) => new Promise((ok) => setTimeout(ok, ms));
const click = (url = "https://films.example/x") => {
  gesture = true; clicks.forEach((f) => f({ id: 7, url })); gesture = false; };
(async () => {
  const out = await new Function("w", `with (w) { return (async () => { ${plan.steps || "click();"} })(); }`)({ click, say, rest, updated, starts });
  await rest(60);
  console.log(JSON.stringify({ log, out: out ?? null }));
  process.exit(0);
})();
"""

FILM = {"secs": 5400, "playing": True, "area": 300000}
PLAYER = {"origin": "https://player.example", "player": True, "area": 360000}
ALL = ["http://*/*", "https://*/*"]


def frame(id=0, origin="https://films.example", film=None, frames=(), on="", here=False):
    return {"id": id, "origin": origin, "film": film, "frames": list(frames), "on": on, "here": here}


def click(tmp_path, *looks, **plan):
    return run_js(tmp_path, BACKGROUND, {"looks": list(looks), **plan})


def types(log):
    return [x[0] if isinstance(x, list) else x for x in log]


@node
@pytest.mark.parametrize("tab, said", [
    ({"title": "The Film", "url": "https://films.example/x#server-b"}, {"title": "The Film", "url": "https://films.example/x#server-b"}),
    ({"title": "The Film"}, {"title": "The Film", "url": ""}),       # Chrome keeps the address of a page it can't see
    ({}, {"title": "", "url": ""}),
])
def test_a_player_in_a_frame_asks_what_the_tab_has(tmp_path, tab, said):
    assert click(tmp_path, [frame()], tab=tab, steps='return await say({ type: "tab" });')["out"] == said


@node
@pytest.mark.parametrize("saved, port", [({}, 8977), ({"port": 9001}, 9001)])
def test_it_tells_the_app_it_is_installed(tmp_path, saved, port):
    """On installing or reloading it, and when Chrome starts."""
    log = click(tmp_path, saved=saved, steps="""
      starts[0]({ reason: "update" }); await rest(5); starts[1](); await rest(5);""")["log"]
    assert log == [["fetch", f"http://127.0.0.1:{port}/api/extension/hello", {"method": "POST"}]] * 2


@node
@pytest.mark.parametrize("closed, times", [(2, 3), (1000, 20)])
def test_it_tells_the_app_again_while_it_opens(tmp_path, closed, times):
    """Reloaded two seconds before the app answered, it told nobody and the app kept saying
    that it was missing. With the app closed, it gives up: Chrome's next start tells it."""
    log = click(tmp_path, closed=closed, steps="""
      starts[0]({ reason: "update" }); await rest(2000);""")["log"]
    assert types(log) == ["fetch"] * times


@node
def test_a_click_tells_the_app_nothing(tmp_path):
    assert "fetch" not in types(click(tmp_path, [frame(film=FILM)])["log"])


@node
def test_the_click_goes_to_the_video_of_the_page(tmp_path):
    log = click(tmp_path, [frame(film=FILM)])["log"]
    assert ["put", "record.js web-site.js content.js", 0, ""] in log
    assert ["put", "page-web-subs.js", 0, "MAIN"] in log
    assert log[-2:] == [["start", "", 0], "badge "]
    assert "ask" not in types(log)


@node
@pytest.mark.parametrize("url", ["https://www.netflix.com/watch/1", "https://www.disneyplus.com/play/x"])
def test_netflix_and_disney_go_on_as_they_were(tmp_path, url):
    log = click(tmp_path, [frame(film=FILM)], steps=f"click('{url}');")["log"]
    assert log == [["toggle", "", None], "badge off"]


@node
def test_the_store_copy_does_nothing_on_other_pages(tmp_path):
    log = click(tmp_path, [frame(film=FILM)], store=True)["log"]
    assert types(log) == ["toggle", "badge off"], "the message nobody there listens to, as always"


@node
def test_a_second_click_hides_it(tmp_path):
    log = click(tmp_path, [frame(here=True), frame(4, "https://player.example", FILM, on="on", here=True)])["log"]
    assert log == [["toggle", "", 4], "badge off"]


@node
def test_a_player_of_another_site_is_asked_for_in_the_click_itself(tmp_path):
    got = click(tmp_path, [frame(frames=[PLAYER])], [frame(frames=[PLAYER], here=True), frame(4, "https://player.example", FILM)],
                answer=True)["log"]
    assert ["ask", ["https://player.example/*"], True] in got, "later, Chrome doesn't take the question"
    assert ["say", "asking player.example", 0] in got
    assert ["rest", "", 0] in got and ["start", "", 4] in got


@node
def test_no_is_no(tmp_path):
    log = click(tmp_path, [frame(frames=[PLAYER])], answer=False)["log"]
    assert ["say", "denied player.example", 0] in log
    assert "start" not in types(log) and "wait" not in types(log)


@node
def test_a_player_inside_a_player_needs_another_click(tmp_path):
    """The first permission shows there is one more, and there is no click left to ask."""
    inner = {**PLAYER, "origin": "https://inner.example"}
    log = click(tmp_path, [frame(frames=[PLAYER])],
                [frame(frames=[PLAYER]), frame(4, "https://player.example", frames=[inner])], answer=True)["log"]
    assert [x[1] for x in log if x[0] == "ask"] == [["https://player.example/*"]]
    assert ["wait", "more inner.example", 0] in log


# A player often loads in another site than the one its address says, and Chrome doesn't
# tell which: with the yes to the first one, it was asked for again and again.

@node
@pytest.mark.parametrize("late", [False, True])
def test_a_player_that_goes_on_to_another_site(tmp_path, late):
    """Its own is allowed already, and that isn't enough: the question is about all of them,
    in the same click, whichever of the two answers from Chrome comes first."""
    log = click(tmp_path, [frame(frames=[PLAYER])], [frame(frames=[PLAYER]), frame(4, "https://real.example", FILM)],
                sites=["https://player.example/*"], answer=True, late=late)["log"]
    assert [x for x in log if x[0] == "ask"] == [["ask", ALL, True]]
    assert ["say", "askingAll player.example", 0] in log and ["start", "", 4] in log


@node
def test_all_of_them_only_when_its_own_was_not_enough(tmp_path):
    log = click(tmp_path, [frame(frames=[PLAYER])], answer=True, steps="click(); await rest(20); click(); await rest(20);")["log"]
    assert [x[1] for x in log if x[0] == "ask"] == [["https://player.example/*"], ALL]
    assert ["wait", "jumps player.example", 0] in log, "the click that is missing has to be asked for"


@node
def test_no_to_all_of_them(tmp_path):
    log = click(tmp_path, [frame(frames=[PLAYER])], sites=["https://player.example/*"], answer=False)["log"]
    assert ["say", "deniedAll player.example", 0] in log
    assert "start" not in types(log) and "wait" not in types(log)


@node
def test_a_player_of_nobody_knows_where(tmp_path):
    """The page says it is its own, or a script took it there: there is no name to ask for."""
    log = click(tmp_path, [frame(frames=[{**PLAYER, "origin": ""}])])["log"]
    assert [x for x in log if x[0] == "ask"] == [["ask", ALL, True]]


@node
def test_a_player_still_loading_has_not_gone_anywhere(tmp_path):
    slow = {**PLAYER, "loading": True}
    log = click(tmp_path, [frame(frames=[slow])], sites=["https://player.example/*"], answer=True)["log"]
    assert "ask" not in types(log) and ["wait", "", 0] in log
    assert [x[1] for x in click(tmp_path, [frame(frames=[slow])])["log"] if x[0] == "ask"] == [["https://player.example/*"]]


@node
def test_where_it_went_is_allowed_too(tmp_path):
    """There is only no video yet: asking for all of them would be too much."""
    sites, there = ["https://player.example/*", "https://real.example/*"], frame(4, "https://real.example")
    log = click(tmp_path, [frame(frames=[PLAYER]), there], sites=sites)["log"]
    assert "ask" not in types(log) and ["wait", "", 0] in log
    # a frame of the page itself says nothing about the player
    assert "ask" in types(click(tmp_path, [frame(frames=[PLAYER]), frame(4)], sites=sites)["log"])


@node
def test_with_all_of_them_allowed_there_is_nothing_left_to_ask(tmp_path):
    log = click(tmp_path, [frame(frames=[PLAYER])], sites=ALL, answer=True)["log"]
    assert "ask" not in types(log) and ["wait", "", 0] in log
    # an advertisement that can't be reached doesn't hide a film that is stopped
    clip = {"secs": 5400, "playing": False, "area": 40000}
    assert ["start", "", 0] in click(tmp_path, [frame(film=clip, frames=[PLAYER])], sites=ALL)["log"]


@node
def test_an_ad_in_a_frame_of_its_own(tmp_path):
    """With all of them allowed it can be reached, and it plays before the film does."""
    film = frame(4, "https://player.example", {**FILM, "playing": False})
    for clip, goes in (({"secs": 30, "area": 75000}, 4), ({"secs": 0, "area": 75000}, 5), ({"secs": 30, "area": 500000}, 5)):
        log = click(tmp_path, [frame(), frame(5, "https://ads.example", {**clip, "playing": True}), film], sites=ALL)["log"]
        assert ["start", "", goes] in log, clip      # the others: a live one, and a trailer larger than the film


@node
@pytest.mark.parametrize("site, covers", [
    ("https://player.example/*", True), ("*://player.example/*", True), ("*://*.player.example/*", True), ("*://*.example/*", True),
    ("http://player.example/*", False), ("https://other.example/*", False), ("https://*.layer.example/*", False), ("<all_urls>", False)])
def test_how_chrome_writes_what_is_allowed(tmp_path, site, covers):
    asked = [x[1] for x in click(tmp_path, [frame(frames=[PLAYER])], sites=[site])["log"] if x[0] == "ask"]
    assert asked == [ALL if covers else ["https://player.example/*"]]


@node
def test_only_the_player_is_asked_for_not_the_ads(tmp_path):
    ad = {"origin": "https://ads.example", "player": False, "area": 900000}
    log = click(tmp_path, [frame(frames=[ad, PLAYER])])["log"]
    assert [x[1] for x in log if x[0] == "ask"] == [["https://player.example/*"]]


@node
def test_a_player_nobody_can_enter(tmp_path):
    """A sandboxed frame has no site of its own, and the overlay doesn't work inside: asking
    for permission or saying «press play» would lead nowhere."""
    sealed = {**PLAYER, "sealed": True}
    log = click(tmp_path, [frame(frames=[sealed])], answer=True)["log"]
    assert "ask" not in types(log) and ["wait", "blocked", 0] in log
    assert "start" in types(click(tmp_path, [frame(film=FILM, frames=[sealed])])["log"])
    # with permission its video is seen, also if it is the site's answer that closes it
    for around in (sealed, PLAYER):
        log = click(tmp_path, [frame(frames=[around]), frame(4, "null", FILM)], sites=ALL)["log"]
        assert ["wait", "blocked", 0] in log and "start" not in types(log)


@node
def test_a_small_video_of_the_page_does_not_hide_the_player(tmp_path):
    clip = {"secs": 30, "playing": False, "area": 40000}
    assert "ask" in types(click(tmp_path, [frame(film=clip, frames=[PLAYER])])["log"])
    assert "ask" not in types(click(tmp_path, [frame(film={**clip, "playing": True}, frames=[PLAYER])])["log"])


@node
def test_before_there_is_a_video_it_waits(tmp_path):
    got = click(tmp_path, [frame()], [frame(here=True)], [frame(here=True), frame(4, "https://films.example", FILM)],
                steps="click(); await rest(20); const a = await say({ type: 'look' }); const b = await say({ type: 'look' }); return [a, b];")
    assert ["wait", "", 0] in got["log"]
    assert got["out"] == [{"found": False}, {"found": True}]
    assert ["start", "", 4] in got["log"]


@node
def test_while_it_waits_it_says_whose_the_player_is(tmp_path):
    look = "return await say({ type: 'look' });"
    for sites, what in (([], "more"), (["https://player.example/*"], "jumps")):
        got = click(tmp_path, [frame(frames=[PLAYER])], sites=sites, steps=look)["out"]
        assert got == {"found": False, "what": what, "host": "player.example"}
    # an advertisement nobody can enter, before the film: it isn't the page that doesn't let it
    assert click(tmp_path, [frame(frames=[{**PLAYER, "sealed": True}])], steps=look)["out"] == {"found": False}


@node
def test_pages_of_chrome_itself(tmp_path):
    assert click(tmp_path, None)["log"] == []


@node
def test_a_pass_is_good_once_and_in_its_tab(tmp_path):
    got = click(tmp_path, [frame()], steps="""
      const { pass } = await say({ type: "pass" }), other = (await say({ type: "pass" })).pass;
      const use = async (p, tab) => (await say({ type: "use-pass", pass: p }, tab)).good;
      return [await use(pass), await use(pass), await use(other, 8), await use("made-up"), await use(undefined)];""")
    assert got["out"] == [True, False, False, False, False]


@node
def test_it_goes_on_in_the_next_page_of_the_site(tmp_path):
    got = click(tmp_path, [frame(film=FILM)], steps="""
      await say({ type: "gone", site: "https://films.example" }); const n = updated.size;
      for (const f of [...updated]) { f(8, { status: "complete" }); f(7, { status: "loading" }); f(7, { status: "complete" }); }
      return [n, updated.size];""")
    assert got["out"] == [1, 0]
    assert ["start", "", 0] in got["log"]
    # another site: Chrome doesn't let it in without a click, and nothing is said
    gone = "await say({ type: 'gone', site: 'https://films.example' });"
    assert click(tmp_path, None, steps=gone)["log"] == []
    # nor if it is one the person allowed another day, as the player of some page
    assert click(tmp_path, [frame(origin="https://player.example", film=FILM)], steps=gone)["log"] == []
    assert click(tmp_path, [frame(4, "https://player.example", FILM)], steps=gone)["log"] == []


# ---------- which video, and which film ----------

PAGE = r"""
const fs = require("fs"), vm = require("vm");
const [ext, steps] = [process.argv[2], JSON.parse(process.argv[3])];
let now = 100000;
class El {
  constructor(tag, over = {}) {
    Object.assign(this, { localName: tag, parentElement: null, isConnected: true, kids: [], textTracks: [],
      rect: [0, 0, 640, 360], shown: true, shadow: null }, over);
  }
  add(...kids) { for (const k of kids) { k.parentElement = this; this.kids.push(k); } return this; }
  getBoundingClientRect() { const [left, top, width, height] = this.rect; return { left, top, width, height, right: left + width, bottom: top + height }; }
  checkVisibility() { return this.shown; }
  getRootNode() { let n = this; while (n.parentElement) n = n.parentElement; return n.root || doc; }
  all() { return this.kids.flatMap((k) => [k, ...k.all()]); }
  matches() { return false; }
  querySelectorAll(sel) { return find(this.all(), sel); }
}
const find = (list, sel) => (sel === "*" ? list : list.filter((e) => sel.split(", ").includes(e.localName)));
const body = new El("body"), doc = { title: "Film", referrer: "", body, documentElement: new El("html", { rect: [0, 0, 1000, 700] }),
  fullscreenElement: null, querySelectorAll: (sel) => find(body.all(), sel) };
const video = (o = {}) => new El("video", { duration: 5400, paused: true, ended: false, muted: false, loop: false, videoWidth: 640,
  currentSrc: "https://cdn.example/a.mp4", currentTime: 0, played: [], controls: true, ...o });
const shadow = (host, ...kids) => { const r = { root: null, host, querySelectorAll: (sel) => find(kids.flatMap((k) => [k, ...k.all()]), sel) };
  for (const k of kids) k.root = r; host.shadow = r; return host; };
const on = {};
const box = { console, URL, Date: { now: () => now }, Math, Number, Set, WeakMap, Object, Promise, String, setTimeout, JSON,
  innerWidth: 1000, innerHeight: 700, scrollY: 0, document: doc, location: new URL("https://films.example/watch?id=7"), self: { origin: "https://films.example" },
  chrome: { dom: { openOrClosedShadowRoot: (e) => e.shadow } },
  performance: { now: () => now - 100000 }, PerformanceObserver: class { constructor(f) { box.heard = f; } observe() {} },
  addEventListener: (t, f) => (on[t] ||= []).push(f), removeEventListener() {} };
box.window = box.top = box.parent = box;
const asks = (...names) => box.heard({ getEntries: () => names.map((x) => ({ startTime: now - 100000, ...(x.name ? x : { name: x }) })) });
const w = { El, asks, body, doc, video, shadow, box, on, go(url) { box.location = new URL(url); },
  ticks(n = 3) { let r; for (let i = 0; i < n; i++) { now += 500; r = box.LMSite.episode(); } return r; }, wait(ms) { now += ms; } };
vm.createContext(box);
(async () => {
  for (const f of ["web-video.js", "web-site.js"]) vm.runInContext(fs.readFileSync(`${ext}/${f}`, "utf8"), box, { filename: f });
  w.V = box.LMVideo; w.S = box.LMSite;
  const out = await new Function("w", `with (w) { return (async () => { ${steps} })(); }`)(w);
  console.log(JSON.stringify(out ?? null)); process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.fixture
def page(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    return lambda steps: run_js(tmp_path, PAGE, steps)


def test_the_film_and_not_what_goes_around_it(page):
    """What was seen on real pages: a preview that repeats, a thumbnail, a copy for the
    background, an ad without size and links with a video inside."""
    got = page("""
      const film = video(), loop = video({ loop: true, muted: true, paused: false, duration: 9000 }),
        thumb = video({ rect: [0, 0, 156, 88], paused: false }), copy = video({ rect: [0, 0, 77, 43], paused: false }),
        none = video({ rect: [0, 0, 0, 0], paused: false }), hidden = video({ shown: false, paused: false }),
        link = new El("a", { href: "/other" }).add(video({ paused: false }));
      body.add(loop, thumb, copy, none, hidden, link, film); return V.best(null) === film;""")
    assert got is True


def test_the_one_that_plays_or_the_longest(page):
    got = page("""
      const a = video({ duration: 600 }), b = video({ duration: 5400 }), c = video({ duration: 700 }); body.add(a, b, c);
      const first = V.best(null) === b;
      c.paused = false; const playing = V.best(null) === c;
      c.paused = true; const last = V.best(null) === c;
      return [first, playing, last];""")
    assert got == [True, True, True]


def test_the_one_in_use_stays_until_another_plays_with_sound(page):
    got = page("""
      const a = video({ duration: 600 }), b = video({ duration: 5400 }); body.add(a, b);
      const stays = V.best(a) === a; b.paused = false; b.muted = true; const quiet = V.best(a) === a;
      b.muted = false; return [stays, quiet, V.best(a) === b];""")
    assert got == [True, True, True]


def test_an_ad_next_to_the_film(page):
    got = page("""
      const film = video(), ad = video({ duration: 20, paused: false }); body.add(film, ad);
      return [V.best(null) === film, V.covered(film), (ad.paused = true, V.covered(film))];""")
    assert got == [True, True, False]


def test_a_short_video_somewhere_else_on_the_page_is_not_an_ad(page):
    assert page("""
      const film = video(), short = video({ duration: 100, paused: false, rect: [0, 400, 640, 360] }); body.add(film, short);
      return V.best(null) === short;""") is True
    got = page("""
      const film = video({ paused: false }), short = video({ duration: 100, currentSrc: "b", rect: [0, 400, 640, 360] }); body.add(film, short);
      const a = ticks(); film.paused = true; short.paused = false; const b = ticks(); const out = [a !== b, S.ad()];
      // the same, in the place of the film: the player takes it away meanwhile
      short.paused = true; film.paused = false; ticks(); film.paused = true; film.shown = false; short.paused = false;
      return [...out, ticks() === a, S.ad()];""")
    assert got == [True, False, True, True]


def test_inside_components_also_nested_and_closed(page):
    assert page("""
      const film = video(), inner = shadow(new El("x-inner"), film), outer = shadow(new El("x-player"), new El("div").add(inner));
      body.add(new El("div").add(outer)); wait(3000);      // it doesn't go through the whole page every time
      return V.best(null) === film;""") is True


PLAY = """const plays = (v, fps, secs, from = 100, round = (t) => t) => { const wants = [];
  v.requestVideoFrameCallback = (f) => wants.push(f);
  ticks(4); for (let n = 0; n < secs * fps && wants.length; n++) wants.shift()(0, { mediaTime: round(from + n / fps) });
  ticks(1); return S.more().fps; };"""


@pytest.mark.parametrize("fps", [24000 / 1001, 24, 25, 30000 / 1001, 30, 50, 60])
def test_how_many_frames_per_second_it_has(page, fps):
    """What tells the subtitles that were made for the film at another speed."""
    got = page(PLAY + f"""const a = video({{ paused: false }}); body.add(a); const exact = plays(a, {fps}, 14);
      const b = video({{ paused: false, duration: 5000 }}); go("https://films.example/watch?id=8"); body.kids = [b]; b.parentElement = body;
      return [exact, plays(b, {fps}, 14, 0, (t) => Math.round(t * 1000) / 1000)];""")
    assert got[0] == pytest.approx(fps, abs=1e-6)


def test_frames_that_say_nothing(page):
    assert page(PLAY + "const v = video({ paused: false }); body.add(v); return plays(v, 25, 5);") == 0, "too little"
    assert page(PLAY + "const v = video({ paused: false }); body.add(v); let n = 0; return plays(v, 25, 14, 0, (t) => t + (n++ * 7 % 11) / 90);") == 0, "each at its own pace"
    assert page("body.add(video()); ticks(); return S.more().fps;") == 0, "a browser without them"


def test_only_sound(page):
    got = page("""
      const beep = new El("audio", { duration: 2, played: [1], paused: false }), pod = new El("audio", { duration: 1800, played: [], paused: true, controls: true, rect: [0, 0, 300, 40] });
      body.add(beep, pod); const alone = V.best(null) === pod;
      const film = video(); body.add(film); w.wait(5000); return [alone, V.sound(pod), V.best(null) === film];""")
    assert got == [True, True, True], "an <audio> next to a video is part of its player"


def test_the_same_film_by_another_way_in(page):
    # each visit is a page of its own
    ids = {page(f"go({json.dumps(url)}); body.add(video()); return ticks();") for url in (
        "https://films.example/watch?id=7", "https://films.example/watch?utm_source=x&id=7&fbclid=1#comments",
        "https://films.example/watch/?id=7&t=1h2m3s", "https://films.example/watch?autoplay=1&id=7")}
    assert len(ids) == 1 and re.fullmatch(r"[\w-]{5,80}", ids.pop())
    # and another film, another
    a, b = (page(f"go('https://films.example/watch?{q}'); body.add(video()); return ticks();") for q in ("id=8", "topic=1&t=90"))
    assert a != b and not {a, b} & ids


def test_the_second_it_opens_at_is_not_another_film(page):
    """A player in a frame says where it was left, and each time it was a new film, with its
    subtitles off their time again. Where nothing else says which film it is, that number may."""
    def same(a, b):
        one, two = (page(f"go({json.dumps('https://films.example/' + x)}); body.add(video()); return ticks();") for x in (a, b))
        return one == two
    assert same("embed/movie/604?back=close&t=94", "embed/movie/604?back=close&t=115.5")
    assert same("embed/movie/604?back=close&t=94", "embed/movie/604?back=close")
    assert same("watch?v=abc&start=94", "watch?v=abc") and same("the-long-film?t=94", "the-long-film?t=8")
    assert not same("embed/movie/604?t=94", "embed/movie/605?t=94")
    assert not same("watch?t=94", "watch?t=115") and not same("viewtopic.php?f=5&t=94", "viewtopic.php?f=5&t=115")


def test_what_an_address_adds_to_its_path_is_not_another_film(page):
    """PeerTube adds the comment that is open; others, the number of the visit."""
    plain, comment, visit, other = (page(f"go('https://films.example/w/{x}'); body.add(video()); return ticks();")
                                    for x in ("7", "7;threadId=44531", "7;jsessionid=0A1B?t=30s", "8;threadId=44531"))
    assert plain == comment == visit != other


def test_the_address_of_an_app_page_after_the_hash_counts(page):
    got = page("""body.add(video()); go("https://films.example/#/film/1"); const a = ticks();
      body.kids[0].currentSrc = "b"; go("https://films.example/#/film/2"); return a !== ticks();""")
    assert got is True


def test_the_next_episode_without_loading_the_page(page):
    got = page("""
      const v = video(); body.add(v); const a = ticks();
      go("https://films.example/watch?id=8"); w.wait(9000); const corner = ticks();      // the same goes on in a corner
      v.currentSrc = "blob:2"; v.duration = NaN; const loading = [ticks(), S.ad()];
      v.duration = 5100; const b = ticks();
      return [corner === a, loading[0] === a, loading[1], b !== a, S.ad()];""")
    assert got == [True, True, True, True, False]


@pytest.mark.parametrize("secs,first,later", [(20, True, True), (74, True, False), (400, False, False)], ids=["an ad", "a short report", "a film"])
def test_how_long_the_answer_waits_in_case_it_is_an_ad(page, secs, first, later):
    """The app gives up at 20 seconds and says that it doesn't know: the answer that is
    known has to come before. And reports of a minute are what many study with."""
    got = page(f"""const v = video({{ duration: {secs}, paused: false }}); body.add(v); ticks(); const now = !!S.hold();
      w.wait(9000); ticks(); const later = !!S.hold(); w.wait(9500); ticks(); return [now, later, !!S.hold()];""")
    assert got == [first, later, False]


def test_the_ad_before_the_film_is_not_the_film(page):
    got = page("""
      const v = video({ duration: 20, currentSrc: "ad", paused: false }); body.add(v); const ad = ticks(), hold = !!S.hold();
      v.currentSrc = "film"; v.duration = 5400; const film = ticks();
      v.currentSrc = "ad2"; v.duration = 30; const middle = [ticks(), S.ad()];
      v.currentSrc = "film-again"; v.duration = 5401; const back = [ticks(), S.ad()];
      return [ad !== film, hold, middle, back, film];""")
    film = got[4]
    assert got[:4] == [True, True, [film, True], [film, False]]


def test_two_films_on_a_page_are_two(page):
    got = page("""
      const a = video({ duration: 600, paused: false }), b = video({ duration: 700, currentSrc: "b" }); body.add(a, b);
      const x = ticks(); a.paused = true; b.paused = false; const y = ticks(); b.paused = true; a.paused = false; return [x !== y, ticks() === x];""")
    assert got == [True, True]


def test_between_one_video_and_the_next(page):
    got = page("""
      const v = video(); body.add(v); const a = ticks(); body.kids = [];
      return [ticks(2) === a, ticks(8)];""")
    assert got == [True, ""]


def test_live_is_not_a_film(page):
    assert page("const v = video({ duration: Infinity, paused: false }); body.add(v); return [ticks(10), S.live()];") == ["", True]
    # some players start like that and know their length a moment later
    assert page("""const v = video({ duration: Infinity }); body.add(v); ticks(3); v.duration = 900;
      return [!!ticks(3), S.live()];""") == [True, False]


@pytest.mark.parametrize("raw, title", [("(3) The Film", "The Film"), ("▶ The Film", "The Film"), ("The Film | Films", "The Film"),
                                        ("Nine - Lives", "Nine - Lives"), ("", "films.example")])
def test_its_title(page, raw, title):
    assert page(f"doc.title = {json.dumps(raw)}; return S.title();") == title


def test_a_player_in_a_frame_has_the_title_of_the_tab(page):
    got = page("""box.top = { get location() { throw new Error("other site"); } };
      const none = S.more().tab, say = (own, title) => { doc.title = own; S.outer = { title, url: "https://pages.example/the-film#b" }; return S.title(); };
      return [say("", "(1) The Film"), say("Video Player", "The Film"), say("Own name", "The Film"), none, S.more().page, S.more().tab];""")
    assert got[:3] == ["The Film", "The Film", "Own name"]
    assert got[3:] == ["", "https://films.example/watch?id=7", "https://pages.example/the-film#b"], "the player's, and the page around"


def test_the_page_it_is_watched_on(page):
    assert page("return [S.more().page, S.more().tab];") == ["https://films.example/watch?id=7"] * 2


def test_what_the_page_asked_for(page):
    got = page("""
      const v = video({ currentSrc: "blob:1" }); body.add(v); ticks();
      asks("https://a.example/app.js", "https://a.example/intro.mp4", "https://a.example/seg-1.ts", "https://a.example/seg-1.m4s",
        "https://a.example/part-1.mp4?x", "https://a.example/part-2.mp4?x", "https://a.example/part-3.mp4?x",
        "https://a.example/film/master.m3u8?key=1", "https://a.example/film/master.m3u8?key=1", "https://a.example/manifest.mpd");
      const list = S.media(); v.currentSrc = "https://cdn.example/a.mp4";
      asks(...Array.from({ length: 20 }, (_, i) => `https://a.example/${"abcdefghijklmnopqrst"[i]}.m3u8`));
      const many = S.media(); return [list, many, "media" in S.more()];""")
    assert got[0] == ["https://a.example/manifest.mpd", "https://a.example/film/master.m3u8?key=1", "https://a.example/intro.mp4"]
    # what the video itself plays, the newest, and the first of all: the one with the versions
    assert got[1] == ["https://cdn.example/a.mp4", *(f"https://a.example/{x}.m3u8" for x in "tsrqpo"), "https://a.example/film/master.m3u8?key=1"]
    assert got[2] is False, "only when it is asked for"


def test_lists_with_a_name_of_their_own(page):
    """By what the browser says they are, or by the usual names without an ending."""
    got = page("""
      const v = video({ currentSrc: "blob:1" }); body.add(v); ticks();
      asks({ name: "https://a.example/x7/stream", contentType: "application/vnd.apple.mpegurl" }, { name: "https://a.example/x8", contentType: "application/dash+xml" },
        "https://a.example/film.mp4", "https://a.example/hls/playlist/77?t=1", "https://a.example/proxy?u=https://b.example/film.m3u8&k=1", "https://a.example/playlists.css",
        "https://a.example/proxy?u=https://b.example/seg-1.ts", { name: "https://a.example/api/user", contentType: "application/json" });
      return S.media();""")
    assert got == ["https://a.example/proxy?u=https://b.example/film.m3u8&k=1", "https://a.example/hls/playlist/77?t=1", "https://a.example/x8",
                   "https://a.example/x7/stream", "https://a.example/film.mp4"]


def test_the_next_episode_does_not_bring_the_list_of_the_one_before(page):
    got = page("""
      const v = video({ currentSrc: "blob:1", duration: 1500 }), seen = []; body.add(v);
      const go = (n, secs, ...lists) => { box.location = new URL(`https://films.example/e${n}`); asks(...lists); wait(1000);
        Object.assign(v, { currentSrc: `blob:${n}`, duration: secs }); ticks(); seen.push(S.media()); };
      go(1, 1500, "https://a.example/1.m3u8"); wait(60000);
      go(2, 1510, "https://a.example/2.m3u8"); wait(60000);
      go(3, 1490);                                                      // its list can't be seen
      go(1, 1500); return seen;""")
    assert got == [["https://a.example/1.m3u8"], ["https://a.example/2.m3u8"], [], ["https://a.example/1.m3u8"]]


def test_an_ad_or_another_video_of_the_page_does_not_take_its_list(page):
    got = page("""
      const v = video({ currentSrc: "blob:ad", duration: 30 }), other = video({ currentSrc: "blob:2", duration: 900, rect: [0, 400, 300, 200] });
      body.add(v); asks("https://a.example/film.m3u8", "https://a.example/ad.m3u8", "https://a.example/other.m3u8"); ticks(); wait(30000);
      Object.assign(v, { currentSrc: "blob:1", duration: 5400 }); ticks(); const film = S.media();
      v.rect = [0, 0, 0, 0]; v.shown = false; body.add(other); wait(4000); ticks(); return [film.length, S.media().length];""")
    assert got == [3, 3]


def test_only_a_real_key_request_says_it_is_encrypted(page):
    """Vimeo puts mediaKeys on every film, protected or not."""
    got = page("""const v = video({ mediaKeys: {} }); body.add(v); ticks(); const before = S.more().locked;
      for (const f of on.encrypted) f({ target: v }); return [before, S.more().locked];""")
    assert got == [False, True]


def test_the_keys_are_the_pages_until_the_video_is_used(page):
    got = page("""
      const v = video({ rect: [100, 100, 400, 200] }); body.add(v); ticks(); const out = [S.using()];
      const send = (t, x, y, target) => { for (const f of on[t]) f({ clientX: x, clientY: y, target }); out.push(S.using()); };
      send("pointerdown", 800, 600); send("pointermove", 200, 200); send("pointermove", 800, 600); send("play", 0, 0, v);
      v.rect = [100, -900, 400, 200]; out.push(S.using());       // scrolled away
      send("pointerdown", 5, 5); v.rect = [0, 0, 1000, 700]; out.push(S.using());        // the whole window
      return out;""")
    assert got == [True, False, True, False, True, False, False, True]


def test_over_a_small_video_there_is_room_for_a_word(page):
    """The popup and the editor don't fit in 400 x 225: the overlay goes on above and to
    the sides, without leaving the window, and the line stays where it was in the video."""
    got = page("""
      const v = video({ rect: [60, 400, 400, 225] }); body.add(v); ticks(); const small = S.room();
      v.rect = [0, 20, 400, 225]; box.scrollY = 0; const atTop = S.room();
      v.rect = [50, 50, 900, 506]; const large = S.room(); v.rect = [0, 0, 1000, 700]; return [small, atTop, large, S.room()];""")
    small, at_top, large, whole = got
    assert small == {"x": 0, "y": 165, "w": 560, "h": 460, "line": 29}
    assert at_top == {"x": 0, "y": 0, "w": 560, "h": 460, "line": 244}, "there is nothing above the page"
    assert large == {"x": 50, "y": 50, "w": 900, "h": 506, "line": 0}
    assert whole == {"x": 0, "y": 0, "w": 1000, "h": 700, "line": 0}


def test_in_fullscreen_the_overlay_goes_inside(page):
    """Outside what is in fullscreen it is seen, but the clicks go to what is under it."""
    got = page("""
      const did = [], v = video(), wrap = new El("div").add(v); body.add(wrap); ticks();
      doc.createElement = (tag) => new El(tag, { open: false, style: { getPropertyValue: () => "", setProperty() {} }, setAttribute() {}, addEventListener() {}, appendChild() {},
        hidePopover() { did.push("hide"); }, showPopover() { did.push("show"); }, showModal() { this.open = true; did.push("modal"); }, close() { this.open = false; did.push("close"); },
        remove() { this.isConnected = false; did.push("remove"); } });
      doc.documentElement.appendChild = (e) => did.push(e.localName);
      const full = (el) => { for (const e of [v, wrap]) e.matches = (s) => e === el && s === ":fullscreen"; return S.home(v); };
      S.above(true);
      const out = [full(null) === doc.documentElement, full(wrap) === wrap, [...did]];
      // a <video> by itself holds nothing: a dialog above it, modal only in LinguaMiner's turn
      const sheet = full(v); out.push(sheet.localName, S.home(v) === sheet, did.splice(0));
      S.above(true); S.above(true); S.above(false); S.above(false); S.putAway(); S.above(true); return [...out, did];""")
    assert got == [True, True, [], "dialog", True, ["dialog"], ["hide", "modal", "close", "show", "remove"]]


def test_which_frames_are_players(page):
    got = page("""
      const f = (o) => new El("iframe", { src: "https://p.example/1", allow: "", getAttribute: (k) => o.sandbox ?? null, hasAttribute: () => "sandbox" in o, ...o });
      body.add(f({ allowFullscreen: true }), f({ rect: [0, 0, 300, 50] }), f({ src: "about:blank", allowFullscreen: true, contentDocument: {} }),
        f({ rect: [0, 0, 300, 250] }), f({ allow: "autoplay", sandbox: "allow-scripts" }), f({ allow: "autoplay", sandbox: "allow-scripts allow-same-origin" }));
      return V.look().frames.map((x) => [x.player, x.sealed]);""")
    assert got == [[True, False], [True, True], [True, False]]


def test_a_frame_that_is_not_where_its_address_says(page):
    """From outside, all Chrome tells is whether what it shows is the page's own. Until it
    loads it is, whatever the address."""
    got = page("""
      const f = (src, contentDocument, allowFullscreen = true) => body.add(new El("iframe", { src, contentDocument, allowFullscreen, getAttribute: () => null, hasAttribute: () => false })), own = {};
      for (const src of ["https://p.example/1", "https://films.example/go", "", "about:blank"]) { f(src, null); f(src, own); }
      f("about:blank", null, false);          // not a player: the frame of an ad
      return V.look().frames.map((x) => [x.origin, x.loading]);""")
    assert got == [["https://p.example", False], ["https://p.example", True], ["", False], ["", False], ["", False]]


# ---------- content.js over that video ----------

def over(tmp_path, *steps, before=""):
    """The real content.js on the fake page, with the click already given and the film found."""
    setup = """
      const v = w.v = w.video({ currentTime: 12.5, paused: false, box: { left: 100, top: 50, width: 640, height: 360, right: 740, bottom: 410 } });
      w.doc.body.appendChild(v); w.asked = []; w.turns = []; w.using = true;
      w.id = "film1"; w.more = { page: "https://films.example/x", duration: 5400, locked: false };
      const later = [], g = w.win;
      g.setTimeout = (fn, ms) => later.push({ fn, at: g.Date.now() + (ms || 0) });
      g.setInterval(() => { for (const t of later.splice(0)) if (t.at <= g.Date.now()) t.fn(); else later.push(t); }, 50);
      g.top = g; g.self = { origin: "https://films.example" }; g.KeyboardEvent = class extends Event { constructor(t, o) { super(t, o); Object.assign(this, { key: o.key, code: o.code }); } };
      g.chrome.runtime.sendMessage = async (m) => { w.asked.push(m.type); return m.type === "pass" ? { pass: "P1" } : null; };
      g.LMVideo = {};
      g.LMSite = { id: "web", name: "films.example", asked: true, subsCss: "", fullscreen: "", episode: () => w.id, video: () => v,
        title: () => "Film", ad: () => false, live: () => false, hold: () => false, using: () => w.using, more: () => w.more, media: () => ["https://cdn.example/a.m3u8"],
        clock: () => ({ t: v.currentTime, dur: 5400 }), play: () => v.play(), pause: () => v.pause(), seek: (x, t) => { v.currentTime = t; },
        home: () => w.doc.documentElement, above: (on) => w.turns.push(on), putAway: () => w.turns.push("away"), place: (f) => { f.box = v.box; }, hideTracks() {},
        area: () => ({ x: 100, y: 50, w: 640, h: 360 }), room: () => ({ line: w.line || 0 }), full: () => w.asked.push("full") };
      w.focused = 0;
      w.press = (k, taken) => { const e = new Event("keydown", { cancelable: true }); Object.assign(e, { key: k, code: k, composedPath: () => [v, g] });
        if (taken) e.preventDefault(); g.dispatchEvent(e); };
      w.lift = (k) => { const e = new Event("keyup", { cancelable: true }); Object.assign(e, { key: k, composedPath: () => [v, g] }); g.dispatchEvent(e); };
      w.on = async () => {
        w.store.onMessage({ type: "start" }, {}, () => {}); w.tick(600); for (let i = 0; i < 20; i++) await null;
        w.frame().focus = () => { w.focused++; w.doc.activeElement = w.frame(); };
        w.load(); w.app({ type: "session" }); w.app({ type: "keys", list: ["d", "ArrowRight"], fsKey: "f" }); w.tick(600); };
    """
    sc = tmp_path / "scene.json"
    sc.write_text(json.dumps({"host": "films.example", "path": "/x", "title": "Film", "files": ["content.js"],
                              "steps": [setup + before, *steps]}), encoding="utf-8")
    r = subprocess.run(["node", str(ROOT / "tests" / "fakestream.js"), str(EXT), str(sc)], capture_output=True, text=True,
                       encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)[1:]


@node
def test_a_player_in_a_frame_is_told_what_the_tab_has(tmp_path):
    tab = {"title": "The Film", "url": "https://pages.example/x#b"}
    got = over(tmp_path, "for (let i = 0; i < 9; i++) await null; return w.win.LMSite.outer;",
               before=f'g.top = {{}}; g.chrome.runtime.sendMessage = async (m) => (m.type === "tab" ? {json.dumps(tab)} : null);')
    assert got == [tab]


@node
def test_nothing_until_the_click(tmp_path):
    before, after = over(tmp_path, "w.tick(3000); return [!!w.frame(), [...w.asked]];",
                         "await w.on(); return [w.frame().src.split('#')[1], w.sent('episode').at(-1)];")
    assert before == [False, []]
    assert after[0] == "port=8977&site=web"
    assert after[1]["id"] == "film1" and after[1]["duration"] == 5400


@node
def test_what_the_page_asked_for_is_only_told_when_asked(tmp_path):
    got = over(tmp_path, """await w.on(); const before = JSON.stringify([w.sent("episode"), w.sent("more")]).includes("a.m3u8");
      w.app({ type: "want-media" }); return [before, w.sent("media")];""")
    assert got == [[False, [{"type": "media", "id": "film1", "media": ["https://cdn.example/a.m3u8"]}]]]


@node
def test_what_the_app_hears_by_itself_asks_for_nothing(tmp_path):
    """And it leaves a film that is stopped, or at another speed, as it is."""
    got = over(tmp_path, """await w.on(); const asks = []; w.win.LMRecord = { hear: async (io, secs, wait) => { asks.push([secs, wait]); return { error: "x" }; } };
      const hear = async (quiet) => { w.app({ type: "cmd", op: "hear", id: "1", secs: 40, quiet }); for (let i = 0; i < 9; i++) await null; return w.sent("heard").at(-1).error; };
      const out = []; w.v.playbackRate = 1; w.v.paused = false; out.push(await hear(true), await hear(false)); w.v.playbackRate = 0.75; out.push(await hear(true));
      w.v.playbackRate = 1; w.v.paused = true; out.push(await hear(true), await hear(false)); return [out, asks];""")
    assert got == [[["x", "x", "later", "later", "x"], [[40, False], [40, True], [40, True]]]]


@node
def test_the_pass_goes_where_the_page_can_not_read_it(tmp_path):
    """Not in the frame's address: in the message, that only the extension's page gets.
    And a new one every time the frame loads."""
    got = over(tmp_path, """let n = 0; const old = w.win.chrome.runtime.sendMessage;
      w.win.chrome.runtime.sendMessage = async (m) => (m.type === "pass" ? { pass: `P${++n}` } : old(m));
      await w.on(); for (let i = 0; i < 9; i++) await null; w.load(); for (let i = 0; i < 9; i++) await null; return w.hellos;""")
    # ("null" is what node says of an address of Chrome's; what matters is that it isn't "*")
    assert got == [[[{"type": "lm-hello", "pass": p}, "null"] for p in ("P1", "P2")]]


@node
def test_whose_turn_it_is_over_a_video_in_fullscreen(tmp_path):
    """The mouse is LinguaMiner's on its line, and while the editor is open: the keyboard is there."""
    got = over(tmp_path, """await w.on(); w.turns.length = 0; const zones = (modal) => w.app({ type: "zones", rects: [{ x: 0, y: 300, w: 640, h: 60 }], modal });
      const to = (y) => w.win.dispatchEvent(Object.assign(new Event("pointermove"), { clientX: 300, clientY: y, composedPath: () => [w.v, w.win] })), at = () => w.turns.at(-1);
      zones(false); const out = [at()]; to(380); out.push(at()); w.app({ type: "release" }); out.push(at());
      zones(true); out.push(at()); w.app({ type: "release" }); out.push(at()); zones(false); w.app({ type: "release" }); to(100); out.push(at());
      w.win.chrome.runtime.sendMessage = async () => null; w.store.onMessage({ type: "toggle" }, {}, () => {}); w.tick(600); return [...out, at()];""")
    assert got == [[False, True, False, True, True, False, "away"]]


def test_a_notice_shows_where_the_overlay_does():
    """Inside a <video> in fullscreen nothing is seen, and the overlay is never in one."""
    note = (EXT / "content.js").read_text(encoding="utf-8").split("function note(text", 1)[1].split("return el;", 1)[0]
    assert "(WEB && frame && frame.parentNode) || document.fullscreenElement" in note


NOTES = """const texts = (n) => [n.textContent, ...n.children.flatMap(texts)].filter((t) => /LinguaMiner/.test(t));
      const shown = () => texts(w.doc.documentElement), tell = (m) => w.store.onMessage(m, {}, () => {});
      const calm = async (ms) => { for (let t = 0; t < ms; t += 500) { w.tick(500); for (let i = 0; i < 5; i++) await null; } };"""


@node
@pytest.mark.parametrize("what", ["more", "jumps"])
def test_the_notice_that_asks_for_a_click_stays(tmp_path, what):
    """Seven seconds weren't enough to read it and find the icon."""
    got = over(tmp_path, NOTES + f"""w.win.chrome.runtime.sendMessage = async () => ({{ found: false, what: "{what}", host: "p.example" }});
      tell({{ type: "wait", what: "{what}", host: "p.example" }}); await calm(40000); const long = shown().length;
      tell({{ type: "say", what: "asking", host: "p.example" }}); const click = shown().length; await calm(8000); return [long, click, shown().length];""")
    assert got == [[1, 1, 1]], "one at a time, and the question stays until it is answered"


@node
def test_a_long_notice_gives_time_to_read_it(tmp_path):
    got = over(tmp_path, NOTES + """const out = []; for (const what of ["slow", "blocked"]) { tell({ type: "say", what }); await calm(6500); out.push(shown().length); await calm(1500);
        out.push(shown().length); await calm(6000); out.push(shown().length); } return out;""")
    assert got == [[1, 0, 0, 1, 1, 0]]


@node
def test_while_it_waits_the_notice_follows_the_player(tmp_path):
    """Another server of the page is chosen, or the player is gone: what it said isn't so."""
    got = over(tmp_path, NOTES + """let now = {}; w.win.chrome.runtime.sendMessage = async () => ({ found: false, ...now });
      const out = [], see = async (r) => { now = r; await calm(2500); out.push(shown().join("")); };
      tell({ type: "wait" }); out.push(shown().length); await see({ what: "more", host: "a.example" }); await see({ what: "more", host: "b.example" }); await see({});
      tell({ type: "wait", what: "blocked" }); await see({}); return out;""")[0]
    assert got[0] == 1 and "a.example" in got[1] and "b.example" in got[2] and "a.example" not in got[2]
    assert got[3] == "" and got[4] != "", "what nobody can enter isn't a click away: it stays as long as the others"


@node
def test_what_the_page_makes_up_is_not_the_person(tmp_path):
    """dispatchEvent: neither a key nor a click nor a file."""
    got = over(tmp_path, """await w.on(); w.app({ type: "zones", rects: [{ x: 0, y: 0, w: 640, h: 360 }], modal: false }); w.app({ type: "release" });
      const kept = [], send = async (type, more) => { const e = Object.assign(new Event(type, { cancelable: true }), { clientX: 300, clientY: 200, composedPath: () => [w.v, w.win] }, more);
        w.win.dispatchEvent(e); for (let i = 0; i < 5; i++) await null; kept.push(e.defaultPrevented); };
      const data = { types: ["Files"], files: [{ name: "a.srt", arrayBuffer: async () => "BYTES" }] };
      for (const madeUp of [true, false]) { await send("keydown", { key: "d", code: "KeyD", madeUp }); await send("pointerdown", { madeUp });
        await send("dragover", { dataTransfer: data, madeUp }); await send("drop", { dataTransfer: data, madeUp });
        kept.push(["key", "click-at", "file"].map((t) => w.sent(t).length)); }
      return kept;""")
    assert got == [[False, False, False, False, [0, 0, 0], True, True, True, True, [1, 1, 1]]]


OVERLAY = r"""
const fs = require("fs"), vm = require("vm");
const [ext, plan] = [process.argv[2], JSON.parse(process.argv[3])];
const asked = [], heard = {}, posted = [];
const parent = {}, app = { postMessage: (m) => posted.push(m) };
class Port { constructor(name) { this.name = name; this.got = []; } postMessage(m) { this.got.push(m); } }
const box = vm.createContext({ parent, console, URL, setTimeout: () => 0, clearTimeout() {},
  location: { hash: plan.hash, ancestorOrigins: ["https://films.example"] },
  document: { createElement: () => ({ style: {}, contentWindow: app }), body: { appendChild: (f) => { box.frame = f; } } },
  addEventListener: (t, f) => { heard[t] = f; },
  fetch: async (url, o) => { asked.push(["fetch", url, JSON.parse(o.body)]); return { ok: true, json: async () => ({ ticket: "T1" }) }; },
  chrome: { runtime: { getManifest: () => ({ version: "1.0" }), sendMessage: async (m) => { asked.push([m.type, m.pass]); return { good: m.pass === "mine" }; } },
            management: { getSelf: async () => ({ installType: "development" }) } } });
box.window = box;
vm.runInContext(fs.readFileSync(ext + "/overlay.js", "utf8"), box);
const hello = async (port, more) => { heard.message({ source: parent, data: { type: "lm-hello", ...more }, ports: [port] }); for (let i = 0; i < 20; i++) await null; };
const alive = async () => { heard.message({ source: app, origin: "http://127.0.0.1:8977", data: { type: "alive" }, ports: [] }); for (let i = 0; i < 20; i++) await null; };
(async () => {
  const out = await new Function("w", `with (w) { return (async () => { ${plan.steps} })(); }`)({ hello, alive, Port, asked, posted, box });
  console.log(JSON.stringify(out)); process.exit(0);
})();
"""


@node
def test_the_overlay_only_listens_to_who_has_the_pass(tmp_path):
    """The page's scripts are its parent too, and can speak before the extension does."""
    got = run_js(tmp_path, OVERLAY, {"hash": "#port=8977&site=web", "steps": """
      const [page, mine, late] = [new Port("page"), new Port("mine"), new Port("late")];
      await hello(page); await hello(page, { pass: "guess" }); const before = [!!box.frame, !!page.onmessage];
      await hello(mine, { pass: "mine" }); await hello(late, { pass: "mine" }); await alive();
      mine.onmessage({ data: { type: "episode", id: "e1" } });
      return [before, box.frame.src, !!page.onmessage, !!late.onmessage, posted.map((m) => m.type), asked.filter((a) => a[0] === "fetch").length];"""})
    assert got == [[False, False], "http://127.0.0.1:8977/?embed=web&ticket=T1", False, False, ["hello", "episode"], 1]


@node
def test_the_overlay_of_netflix_opens_by_itself(tmp_path):
    got = run_js(tmp_path, OVERLAY, {"hash": "#port=8977&site=netflix", "steps": """
      const src = box.frame.src, mine = new Port("mine"); await hello(mine); return [src, !!mine.onmessage, asked];"""})
    assert got == ["http://127.0.0.1:8977/?embed=netflix", True, []]


@node
def test_it_says_which_site_it_leaves(tmp_path):
    got = over(tmp_path, """await w.on(); w.win.chrome.runtime.sendMessage = async (m) => { w.asked.push(m); return null; };
      w.win.dispatchEvent(new Event("pagehide")); w.location.ancestorOrigins = ["https://player.example", "https://outer.example"];
      w.win.dispatchEvent(new Event("pagehide")); return w.asked.filter((m) => m.type === "gone").map((m) => m.site);""")
    assert got == [["https://films.example", "https://outer.example"]], "the page's, not the player's"


@node
def test_our_keys_only_with_the_video_in_use(tmp_path):
    got = over(tmp_path, """await w.on(); w.press("d"); w.using = false; w.press("d"); w.using = true; w.press("x");
      return [w.sent("key").map((m) => m.key), w.focused];""")
    assert got == [[["d"], 0]]


@node
def test_a_page_that_takes_the_keys_first(tmp_path):
    """It did its thing with this one; the next ones go straight to the overlay."""
    taken, never, theirs = over(
        tmp_path, "await w.on(); w.press('ArrowRight', true); return [w.sent('key').length, w.focused];",
        "w.focused = 0; w.lift('d'); return w.focused;",                   # it only heard it go up
        "w.focused = 0; w.press('x', true); w.lift('x'); w.press('d'); w.lift('d'); return w.focused;")
    assert taken == [0, 1], "not twice: neither LinguaMiner's action on top of theirs"
    assert (never, theirs) == (1, 0)


@node
def test_a_key_of_the_page_pressed_over_the_overlay_goes_back(tmp_path):
    got = over(tmp_path, """await w.on(); const heard = []; for (const t of ["keydown", "keyup"]) w.v.addEventListener(t, (e) => heard.push([t, e.key]));
      w.app({ type: "key-back", key: "m", code: "KeyM", keyCode: 77 }); return heard;""")
    assert got == [[["keydown", "m"], ["keyup", "m"]]]


@node
def test_a_page_that_stops_when_the_keyboard_goes_to_the_overlay(tmp_path):
    lose = "w.v.paused = false; w.v.calls = []; w.doc.activeElement = {}; w.win.dispatchEvent(new Event('blur'));".replace("{}", "%s")
    stop = "w.v.paused = true; const e = new Event('pause'); Object.defineProperty(e, 'target', { value: w.v }); w.win.dispatchEvent(e);"
    ours, app, away = over(
        tmp_path, "await w.on(); " + lose % "w.frame()" + stop + " w.tick(300); return w.v.calls;",
        lose % "w.frame()" + stop + " w.app({ type: 'cmd', op: 'pause' }); w.tick(300); return w.v.calls;",   # a word was clicked
        "w.tick(2000); " + lose % "w.doc.body" + stop + " w.tick(300); return w.v.calls;")                    # another window
    assert ours == ["play"]
    assert app == ["pause"]
    assert away == []


@node
def test_a_subtitle_file_dropped_on_the_video(tmp_path):
    got = over(tmp_path, """await w.on(); const kept = [];
      const drag = async (type, x, y, types) => { const e = new Event(type, { cancelable: true });
        Object.assign(e, { clientX: x, clientY: y, dataTransfer: { types, files: [{ name: "a.srt", arrayBuffer: async () => "BYTES" }] } });
        w.win.dispatchEvent(e); for (let i = 0; i < 5; i++) await null; kept.push(e.defaultPrevented); };
      await drag("dragover", 300, 200, ["Files"]); await drag("drop", 300, 200, ["Files"]);
      await drag("drop", 900, 500, ["Files"]); await drag("drop", 300, 200, ["text/plain"]);
      return [kept, w.sent("file")];""")
    assert got == [[[True, True, False, False], [{"type": "file", "name": "a.srt", "bytes": "BYTES"}]]]


def subs(**answer):
    """What page-web-subs.js answers, and what gets to the app."""
    return ("w.doc.dispatchEvent(new w.win.CustomEvent('linguaminer:subs', { detail: JSON.stringify("
            + json.dumps({"key": "k1", "film": "w1", "lang": "ca", **answer}) + ") }));")


@node
def test_it_asks_from_the_video_itself(tmp_path):
    """There may be several on the page, and both have to speak of the same one."""
    got = over(tmp_path, """await w.on(); const asks = [];
      w.v.addEventListener("linguaminer:want-subs", (e) => asks.push([e.bubbles, e.composed, JSON.parse(e.detail)]));
      w.app({ type: "want", lang: "ca" }); return asks;""")
    assert got == [[[True, True, {"lang": "ca", "have": ""}]]]


@node
def test_a_part_and_what_was_lost_get_to_the_app(tmp_path):
    got = over(tmp_path, "await w.on(); w.app({ type: 'want', lang: 'ca' });"
               + subs(state="ok", format="vtt", text="x", partial=True) + subs(state="none", missed=True, langs=["en"])
               + "return w.sent('subs').map((m) => [m.state, !!m.partial, !!m.missed, m.langs || []]);")
    assert got == [[["ok", True, False, []], ["none", False, True, ["en"]]]]


@node
def test_an_ad_has_no_subtitles_of_the_film(tmp_path):
    got = over(tmp_path, """await w.on(); let asks = 0; w.v.addEventListener("linguaminer:want-subs", () => asks++);
      w.app({ type: "want", lang: "ca" }); w.win.LMSite.ad = () => true; w.tick(600); asks = 0; w.tick(3000); """
               + subs(state="ok", format="vtt", text="Buy it") + "return [asks, w.sent('subs').length];")
    assert got == [[0, 0]]


@node
def test_with_a_part_the_pages_line_shows_when_there_is_none_here(tmp_path):
    """Read as the page draws them, a line is only here once it has passed: without the
    page's own, the first time nothing could be read."""
    got = over(tmp_path, """w.hides = []; w.win.LMSite.hideTracks = (v, on) => w.hides.push(on); await w.on();
      const hidden = () => w.hides.at(-1); w.app({ type: "want", lang: "ca" }); const out = [hidden()];"""
               + subs(state="ok", format="vtt", text="x", partial=True)
               + """w.tick(600); out.push(hidden()); w.app({ type: "showing", on: true }); out.push(hidden());
      w.app({ type: "showing", on: false }); w.tick(600); out.push(hidden());"""
               + subs(key="k2", state="ok", format="vtt", text="xy") + "w.tick(600); out.push(hidden()); return out;")
    assert got == [[True, False, True, False, True]]


@node
def test_the_pages_line_goes_away_without_leaving_the_page(tmp_path):
    """page-web-subs.js may be reading it from there."""
    css = (EXT / "web-site.js").read_text(encoding="utf-8").split("const CSS = `")[1].split("`")[0]
    assert "opacity: 0 !important" in css and "display" not in css.split("{")[1]
    assert "[data-linguaminer-line]" in css.split("{")[0], "what page-web-subs.js finds out by itself"
    # TED's, in the language of the page: by what it says, only after several lines
    assert "media-controller #subtitles-container" in css.split("{")[0]
    # what Chrome draws: a player that turned its track on again had it there all the time
    assert "video::-webkit-media-text-track-container" in css.split("{")[0]
    # a transition of the page's own goes over an !important: each line faded under ours
    assert "transition: none !important" in css.split("{")[1]


@node
def test_the_browsers_own_controls_are_not_in_the_picture(tmp_path):
    got = over(tmp_path, """await w.on(); let css = ""; w.win.LMRecord = { line: async (io) => { io.alone(true); css = w.css("linguaminer-only-video"); io.alone(false); return {}; } };
      w.app({ type: "cmd", op: "record", id: 1, start: 1, end: 2 }); for (let i = 0; i < 9; i++) await null;
      return [css.includes("video::-webkit-media-controls"), w.css("linguaminer-only-video"), w.sent("recorded").length];""")
    assert got == [[True, "", 1]]


@node
def test_it_hears_what_is_playing_for_the_app(tmp_path):
    got = over(tmp_path, """await w.on(); let io, was; w.win.LMRecord = { hear: async (x, secs, wait) => { io = x; was = [secs, wait]; io.left(12); return { audio: "QQ==", from: 1, until: 31, at: 13 }; } };
      w.app({ type: "cmd", op: "hear", id: "7", secs: 40 }); for (let i = 0; i < 9; i++) await null;
      w.v.volume = 1; const quiet = [io.quiet()]; w.v.muted = true; quiet.push(io.quiet()); w.v.muted = false; w.v.volume = 0; quiet.push(io.quiet());
      const texts = (n) => [n.textContent, ...n.children.flatMap(texts)].filter(Boolean); io.ask("click"); const says = texts(w.doc.documentElement).filter((t) => /LinguaMiner/.test(t)); io.ask("");
      const about = says.map((t) => /subtítulos|subtítols|subtitles/.test(t) && !/imagen|imatge|picture/.test(t));
      return [was, w.sent("hearing"), w.sent("heard"), quiet, about];""")[0]
    assert got[0] == [40, True]
    assert got[1] == [{"type": "hearing", "id": "7", "left": 12}]
    assert got[2] == [{"type": "heard", "id": "7", "audio": "QQ==", "from": 1, "until": 31, "at": 13}]
    assert got[3] == [False, True, True]
    assert got[4] == [True], "it says what the click is for, and it isn't a card"


@node
def test_the_line_stays_on_a_small_video(tmp_path):
    got = over(tmp_path, """await w.on(); w.line = 29; w.tick(1500); w.line = 0; w.tick(1500); return w.sent("line");""")
    assert got == [[{"type": "line", "bottom": 29}, {"type": "line", "bottom": 0}]]


@node
def test_a_page_where_the_overlay_never_answers(tmp_path):
    got = over(tmp_path, """w.store.onMessage({ type: "start" }, {}, () => {}); w.tick(600); for (let i = 0; i < 20; i++) await null;
      w.load(); const before = !!w.frame(); w.tick(13000);
      const texts = (n) => [n.textContent, ...n.children.flatMap(texts)].filter(Boolean);
      return [before, texts(w.doc.documentElement).filter((t) => /LinguaMiner/.test(t))];""")
    assert got[0][0] is True
    assert len(got[0][1]) == 1, got


# ---------- the store package ----------

def test_the_store_package_stays_as_it_was():
    files = be.read_files()
    m = json.loads(files["manifest.json"])
    assert m["permissions"] == ["storage", "offscreen"] and m["optional_permissions"] == ["tabCapture"]
    assert not {"optional_host_permissions", "host_permissions", "cross_origin_embedder_policy"} & set(m)
    assert m["web_accessible_resources"] == [{"resources": ["overlay.html"], "matches": ["https://www.netflix.com/*"]}]
    assert {u for c in m["content_scripts"] for u in c["matches"]} == {"https://www.netflix.com/*"}
    assert not [n for n in files if "web-" in n]
    assert be.problems() == []


def test_the_folder_has_the_files_the_click_puts_in():
    code = (EXT / "background.js").read_text(encoding="utf-8")
    for name in ("page-web-subs.js", "web-video.js", "web-site.js", "record.js", "content.js"):
        assert name in code and (EXT / name).is_file(), name

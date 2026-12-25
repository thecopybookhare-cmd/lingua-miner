"""extension/page-web-subs.js: finds the subtitles of whatever is playing on any page
with a player. With a fake page, a bit of a DOM and nothing from the network; the shapes
are the ones seen on public pages in December 2026 (which page, next to each test).
Everything comes out as WebVTT, and it is read here with what the app reads it with."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app import subs

EXT = Path(__file__).resolve().parent.parent / "extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

# The page of each test is made in JavaScript (`setup`), with what is defined here:
# video(), track(), texts(), box(), seen()… `then` is more of the same, by ask number.
PAGE = r"""
const fs = require("fs"), vm = require("vm");
const plan = JSON.parse(fs.readFileSync(0, "utf8"));
const FAST = 60, t0 = Date.now(), now = () => (Date.now() - t0) * FAST + 60000;
const files = plan.files, fetched = [], answers = [], modes = [], errors = [];
let open = 0, most = 0, early = 0;
process.on("unhandledRejection", (e) => errors.push(String(e)));

const one = (el, s) => { const m = /^([\w#*-]*)(?:\[([\w-]+)(?:="?([^\]"]*)"?)?\])?$/.exec(s.trim());
  return (!m[1] || m[1] === "*" || m[1] === el.tag) && (!m[2] || (m[2] in el.attrs && (m[3] === undefined || el.attrs[m[2]] === m[3]))); };
class El {
  constructor(tag, attrs = {}, rect = [0, 0, 0, 0]) {
    Object.assign(this, { tag, attrs, rect, kids: [], own: "", up: null, host: undefined, shadowRoot: null }); }
  get id() { return this.attrs.id || ""; }
  get className() { return this.attrs.class || ""; }
  get parentNode() { return this.up; }
  get isConnected() { for (let n = this; n; n = n.up || n.host) if (n === body) return true; return false; }
  get innerText() { return [this.own, ...this.kids.map((k) => k.innerText)].filter(Boolean).join("\n"); }
  add(...kids) { for (const k of kids) { k.up = this; this.kids.push(k); } return this; }
  drop() { this.up.kids = this.up.kids.filter((k) => k !== this); this.up = null; }
  shadow() { this.shadowRoot = new El("#root"); this.shadowRoot.host = this; return this.shadowRoot; }
  all() { return this.kids.flatMap((k) => [k, ...k.all()]); }
  matches(sel) { return sel.split(",").some((s) => one(this, s)); }
  querySelectorAll(sel) { return this.all().filter((k) => k.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest(sel) { for (let n = this; n && n.tag !== "#root"; n = n.up) if (n.matches(sel)) return n; return null; }
  contains(o) { for (let n = o; n; n = n.up) if (n === this) return true; return false; }
  hasAttribute(a) { return a in this.attrs; }
  getAttribute(a) { return this.attrs[a] ?? null; }
  setAttribute(a, v) { this.attrs[a] = v; }
  getBoundingClientRect() { const [x, y, w, h] = this.rect; return rect(x, y, x + w, y + h); }
}
const rect = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
const body = new El("body"), listeners = {};
const doc = { documentElement: new El("html"), body, querySelectorAll: (s) => body.querySelectorAll(s),
  querySelector: (s) => body.querySelector(s), addEventListener: (n, f) => { (listeners[n] = listeners[n] || []).push(f); },
  dispatchEvent: (e) => { (listeners[e.type] || []).forEach((f) => f(e)); },
  // the text as it is drawn: the boxes of the elements that have some of their own
  createRange: () => { let el; return { selectNodeContents: (x) => { el = x; }, getBoundingClientRect: () => {
    const r = [el, ...el.all()].filter((k) => k.own).map((k) => k.getBoundingClientRect());
    return r.length ? rect(Math.min(...r.map((b) => b.left)), Math.min(...r.map((b) => b.top)),
      Math.max(...r.map((b) => b.right)), Math.max(...r.map((b) => b.bottom))) : rect(0, 0, 0, 0); } }; } };

// ---------- what a page is made of ----------
const HOST = "https://x.example/";
class Text {                                             // a TextTrack: without a mode it doesn't show its lines
  constructor(o = {}) { Object.assign(this, { kind: "subtitles", label: "", language: "", held: [], m: "disabled" }, o); }
  get mode() { return this.m; }
  set mode(m) { modes.push(m); this.m = m; if (this.onmode) this.onmode(m); }
  get cues() { return this.m === "disabled" ? null : this.held; }
}
const cue = (startTime, endTime, text) => ({ startTime, endTime, text });
const talk = (dur, every = 10) => Array.from({ length: Math.ceil(dur / every) }, (_, i) => cue(i * every + 1, i * every + 3, `line ${i}`));
function video(o = {}, where = body) {
  const v = Object.assign(new El("video", {}, [0, 0, 1280, 720]), { currentSrc: "blob:https://x.example/1", duration: 600,
    currentTime: 5, paused: false, muted: false, readyState: 4, textTracks: [] }, o);
  if (o.w) v.rect = [0, 0, o.w, o.h];
  where.add(v); return v; }
function track(v, src, o = {}) {                         // <track>
  const el = new El("track"); el.src = src && new URL(src, HOST).href; el.readyState = 0;
  Object.assign(el, { srclang: "", label: "", kind: "subtitles" }, o);
  el.track = new Text({ kind: el.kind, label: el.label, language: el.srclang });
  el.track.onmode = (m) => { if (m !== "disabled") setTimeout(() => { el.readyState = o.browser ? 2 : 3; el.track.held = o.browser || []; }, 5); };
  v.add(el); v.textTracks.push(el.track); return el; }
const texts = (v, o) => { const t = new Text(o); v.textTracks.push(t); return t; };
const entries = [], watchers = [], sights = [];
function seen(url, o = {}) {                             // the page asked for this
  const e = { name: new URL(url, HOST).href, startTime: now(), initiatorType: "fetch", contentType: "", responseStatus: 200, ...o };
  entries.push(e); watchers.forEach((f) => f({ getEntries: () => [e] })); }
function say(el, text) { el.own = text; sights.forEach((s) => { if (s.on.some((r) => r === el || r.contains(el))) s.f([{ target: el }]); }); }

const page = { currentSrc: "" };
const location = new URL(plan.at || HOST + "watch");
const box = vm.createContext({ console, Promise, URL, TextDecoder, Blob, AbortSignal, location, document: doc,
  setTimeout: (f, ms) => setTimeout(f, ms / FAST), performance: { now },
  CustomEvent: class { constructor(type, o) { this.type = type; this.detail = o && o.detail; } },
  PerformanceObserver: class { constructor(f) { this.f = f; } observe(o) { watchers.push(this.f);
    if (o.buffered) setTimeout(() => this.f({ getEntries: () => [...entries] }), 0); } },
  MutationObserver: class { constructor(f) { this.s = { f, on: [] }; sights.push(this.s); } observe(r) { this.s.on.push(r); } disconnect() { this.s.on = []; } },
  fetch: async (url, o = {}) => {
    const u = new URL(url, location.href).href;
    fetched.push(u); most = Math.max(most, ++open); seen(u);
    await new Promise((r) => setTimeout(r, 2)); open--;
    let f = files[u];
    if (typeof f === "string") f = { body: f };
    if (!f) return new Response("", { status: 404 });
    if (f.fails > 0) { f.fails--; throw new TypeError("Failed to fetch"); }
    if (f.session && o.credentials !== "include") throw new TypeError("Failed to fetch");
    const r = new Response(f.bytes ? new Uint8Array(f.bytes) : f.body, { status: f.status || 200, headers: { "content-type": f.type || "" } });
    Object.defineProperty(r, "url", { value: f.final || u }); return r; } });
box.window = box; box.top = {};
const run = (code) => new Function("page", "body", "El", "Text", "video", "track", "texts", "talk", "cue", "seen", "say", "box", "files", "window", "location", "HOST", code)
  (page, body, El, Text, video, track, texts, talk, cue, seen, say, box, files, box, location, HOST);
run(plan.setup || "page.v = video()");
for (let i = 0; i < (plan.copies || 1); i++) vm.runInContext(fs.readFileSync(plan.file, "utf8"), box);
let have = "";
doc.addEventListener("linguaminer:subs", (e) => { const d = JSON.parse(e.detail); have = d.key; answers.push(d); });
(async () => {
  await new Promise((r) => setTimeout(r, 10)); early = fetched.length;
  for (let i = 0; i < (plan.asks || 30); i++) {
    if ((plan.then || {})[i]) run(plan.then[i]);
    if (plan.each) run(`const i = ${i};` + plan.each);
    try { doc.dispatchEvent({ type: "linguaminer:want-subs", detail: plan.detail || JSON.stringify({ lang: plan.lang = (plan.langs || {})[i] || plan.lang || "en", have }) });
    } catch (e) { errors.push(String(e && e.stack)); }
    await new Promise((r) => setTimeout(r, 500 / FAST)); }
  console.log(JSON.stringify({ answers, fetched, most, early, modes, errors, took: now() - 60000 }));
  process.exit(0);
})();
"""

HOST = "https://x.example/"
CDN = "https://cdn.example/"


def ts(s):
    return f"{int(s) // 3600:02d}:{int(s) % 3600 // 60:02d}:{s % 60:06.3f}"


def vtt(*cues, head="WEBVTT"):
    return head + "\n\n" + "".join(f"{ts(a)} --> {ts(b)}\n{text}\n\n" for a, b, text in cues)


def lines_of(dur=600, every=10, text="line {}"):
    return [(i * every + 1, i * every + 3, text.format(i)) for i in range(dur // every)]


WHOLE = vtt(*lines_of())
FIRST = [(1.0, "line 0"), (11.0, "line 1")]


def ask(files=None, setup="page.v = video()", **plan):
    plan = {"file": str(EXT / "page-web-subs.js"), "files": files or {}, "setup": setup} | plan
    r = subprocess.run(["node", "-e", PAGE], input=json.dumps(plan), capture_output=True, text=True, timeout=40)
    assert r.returncode == 0, r.stderr
    r = json.loads(r.stdout)
    assert r["errors"] == []                             # nothing is ever thrown into the page
    return r


def lines(answer):
    assert answer["format"] == "vtt"
    return [(round(x["start"], 3), x["text"]) for x in subs.parse_subtitles(answer["text"])]


def states(r):
    return [(a["state"], a.get("langs")) if a["state"] == "none" else a["state"] for a in r["answers"]]


# ---------- 1. the files the player declares ----------
def test_a_track_of_the_page():
    r = ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en', label: 'English'})")
    (a,) = r["answers"]
    assert (a["state"], a["lang"], a["label"]) == ("ok", "en", "English")
    assert lines(a)[:2] == FIRST and len(lines(a)) == 60
    assert r["fetched"] == [HOST + "en.vtt"]


def test_nothing_is_asked_for_until_linguaminer_wants_it():
    assert ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en'}); seen('en.vtt')")["early"] == 0


@pytest.mark.parametrize("srclang,label", [
    ("en", ""), ("en-US", ""), ("en_GB", ""), ("eng", ""), ("", "English"), ("", "Inglés (CC)"), ("", "EN"),
    ("", "English \u202a(en)\u202c"), ("und", "anglais")])     # the one with marks, Wikimedia
def test_the_ways_of_writing_a_language(srclang, label):
    files = {HOST + "1": WHOLE, HOST + "2": vtt(*lines_of(text="otra {}"))}
    r = ask(files, f"const v = video(); track(v, '2', {{srclang: 'es'}}); track(v, '1', {{srclang: {srclang!r}, label: {json.dumps(label)}}})")
    assert states(r) == ["ok"] and lines(r["answers"][0])[:2] == FIRST
    assert r["fetched"] == [HOST + "1"]


@pytest.mark.parametrize("first,second", [
    ("label: 'English (forced)'", "label: 'English [CC]', kind: 'captions'"),
    ("label: 'Signs & Songs'", "label: 'English (auto-generated)'"),
    ("label: 'English (auto-generated)'", "label: 'English SDH'"),
    ("label: 'English SDH'", "label: 'English'"),
    ("label: 'English for the hard of hearing'", "label: 'English'"),
    ("label: 'English', kind: 'metadata'", "label: 'English', kind: 'captions'")])
def test_which_of_two_in_the_same_language(first, second):
    files = {HOST + "1.vtt": vtt(*lines_of(text="worse {}")), HOST + "2.vtt": WHOLE}
    for a, b in [(1, 2), (2, 1)]:
        one, two = (first, second) if a == 1 else (second, first)
        r = ask(files, f"const v = video(); track(v, '{a}.vtt', {{srclang: 'en', {one}}}); track(v, '{b}.vtt', {{srclang: 'en', {two}}})")
        assert lines(r["answers"][0])[0] == FIRST[0]


def test_the_signs_alone_are_not_subtitles():
    r = ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en', label: 'English (forced)'})")
    assert states(r) == [("none", [])]


def test_real_subtitles_with_the_kind_of_something_else():
    """Fluid Player's own page: kind="metadata", and served as a file to download."""
    files = {HOST + "en.vtt": {"body": WHOLE, "type": "application/octet-stream"}}
    r = ask(files, "track(video(), 'en.vtt', {srclang: 'en', label: 'English', kind: 'metadata'})")
    assert states(r) == ["ok"]


SPRITES = vtt(*[(i * 10, i * 10 + 10, f"sprite.jpg#xywh={i * 160},0,160,90") for i in range(60)])
IMAGES = vtt(*[(i * 10, i * 10 + 10, f"https://x.example/thumb-{i}.webp") for i in range(60)])
CHAPTERS = vtt((0, 150, "The house"), (150, 390, "The road and the river"), (390, 600, "What is left of it"))
DATA = vtt(*[(i * 10, i * 10 + 10, '{"id": %d, "text": "you and the"}' % i) for i in range(60)])


@pytest.mark.parametrize("text", [SPRITES, IMAGES, CHAPTERS, DATA], ids=["sprites", "images", "chapters", "data"])
@pytest.mark.parametrize("where", ["track(v, 'a.vtt', {kind: 'metadata', label: 'thumbnails'})",
                                   "track(v, 'a.vtt', {kind: 'chapters', srclang: 'en', label: 'English'})", "seen('en.vtt')"])
def test_what_is_not_subtitles_never_passes_for_them(text, where):
    r = ask({HOST + "a.vtt": text, HOST + "en.vtt": text}, f"const v = video(); {where}", asks=40)
    assert [a["state"] for a in r["answers"]] in (["none"], ["failed"]) and not r["answers"][0].get("langs")


def test_only_in_other_languages():
    r = ask({}, "const v = video(); for (const l of ['fr', 'es-419', 'eng', 'es']) track(v, l, {srclang: l})", lang="ca")
    assert states(r) == [("none", ["en", "es", "fr"])] and r["fetched"] == []


def test_nothing_at_all_after_a_wait():
    r = ask(asks=8)
    assert r["answers"] == []
    assert states(ask()) == [("none", [])]


def test_a_track_that_comes_later():
    files = {HOST + "en.vtt": WHOLE}
    r = ask(files, then={"20": "track(body.querySelector('video'), 'en.vtt', {srclang: 'en'})"}, asks=40)
    assert states(r) == [("none", []), "ok"] and len({a["key"] for a in r["answers"]}) == 2


def test_a_file_that_fails_is_asked_again():
    files = {HOST + "en.vtt": {"body": WHOLE, "fails": 2}}
    r = ask(files, "track(video(), 'en.vtt', {srclang: 'en'})")
    assert states(r) == ["ok"] and len(r["fetched"]) == 3


def test_a_file_that_is_not_there():
    r = ask({}, "track(video(), 'en.vtt', {srclang: 'en'})", asks=40)
    assert states(r) == ["failed"] and len(r["fetched"]) == 3


def test_the_next_best_when_one_fails():
    r = ask({HOST + "cc.vtt": WHOLE}, "const v = video(); track(v, 'en.vtt', {srclang: 'en'}); track(v, 'cc.vtt', {srclang: 'en', kind: 'captions'})", asks=40)
    assert states(r) == ["ok"]


def test_a_file_that_wants_the_session():
    """On another host, with the page's cookies: as a player with withCredentials asks."""
    files = {CDN + "en.vtt": {"body": WHOLE, "session": True}}
    assert states(ask(files, f"track(video(), '{CDN}en.vtt', {{srclang: 'en'}})")) == ["ok"]


def test_what_the_page_may_not_fetch_the_browser_may_load():
    r = ask({}, "track(video(), 'https://no.example/en.vtt', {srclang: 'en', browser: talk(600)})", asks=40)
    assert states(r) == ["ok"] and lines(r["answers"][0])[:2] == FIRST
    assert r["modes"] == ["hidden", "disabled"]          # as it was


def test_a_track_without_a_language_is_guessed_by_what_it_says():
    en = "What are you doing with that?|I don't know, it is not for me.|You have to be there and he will not wait.|This is the end of it."
    es = "¿Qué estás haciendo con eso?|No lo sé, no es para mí.|Tienes que estar allí y él no va a esperar.|Esto es el final, pero no lo digas."
    files = {HOST + f"{i}": vtt(*[(k * 5, k * 5 + 3, t) for k, t in enumerate(x.split("|") * 30)]) for i, x in enumerate([es, en])}
    r = ask(files, "const v = video(); track(v, '0'); track(v, '1', {label: 'CC'})")
    (a,) = r["answers"]
    assert lines(a)[0][1] == "What are you doing with that?" and "(en?)" in a["label"]


# ---------- which video ----------
def test_the_one_that_is_being_watched():
    """Wikimedia repeats the film in a small one; others play an advert without sound."""
    files = {HOST + f"{i}.vtt": vtt(*lines_of(text=f"video {i} {{}}")) for i in range(3)}
    r = ask(files, """track(video({w: 300, h: 170, muted: true, currentSrc: 'a'}), '0.vtt', {srclang: 'en'});
                      track(video({currentSrc: 'b'}), '1.vtt', {srclang: 'en'});
                      track(video({currentSrc: '', w: 2000, h: 1000}), '2.vtt', {srclang: 'en'})""")
    assert [lines(a)[0][1] for a in r["answers"]] == ["video 1 0"]


def test_inside_shadow_roots():
    """archive.org has it at one level; here, at two."""
    r = ask({HOST + "en.vtt": WHOLE}, """const a = new El("my-page"), b = new El("my-player"); body.add(a); a.shadow().add(b);
                                         track(video({}, b.shadow()), 'en.vtt', {srclang: 'en'})""")
    assert states(r) == ["ok"]


def test_without_an_address_it_waits():
    """3Cat: the <video> has none until someone presses play."""
    r = ask({HOST + "en.vtt": WHOLE}, "page.v = video({currentSrc: '', duration: NaN}); track(page.v, 'en.vtt', {srclang: 'en'})",
            then={"30": "page.v.currentSrc = 'https://x.example/v.mp4'"}, asks=40)
    assert states(r) == ["ok"]


def test_another_video_is_another_film():
    files = {HOST + "a.vtt": WHOLE, HOST + "b.vtt": vtt(*lines_of(text="next {}"))}
    r = ask(files, "page.v = video(); track(page.v, 'a.vtt', {srclang: 'en'})", asks=40, then={
        "12": "page.v.currentSrc = 'blob:2'; page.v.duration = 640",               # the tracks of before are still there
        "15": "page.v.kids[0].drop(); track(page.v, 'b.vtt', {srclang: 'en'})"})
    assert [lines(a)[0][1] for a in r["answers"]] == ["line 0", "next 0"]
    assert len({a["film"] for a in r["answers"]}) == 2


def test_the_same_film_in_another_quality():
    r = ask({HOST + "a.vtt": WHOLE}, "page.v = video(); track(page.v, 'a.vtt', {srclang: 'en'})",
            then={"12": "page.v.currentSrc = 'blob:2'"})
    assert states(r) == ["ok", "ok"]


def test_another_language_of_the_same_film():
    files = {HOST + "a.vtt": WHOLE, HOST + "b.vtt": vtt(*lines_of(text="línea {}"))}
    r = ask(files, "const v = video(); track(v, 'a.vtt', {srclang: 'en'}); track(v, 'b.vtt', {srclang: 'es'})",
            langs={"0": "en", "10": "es"})
    assert [(a["lang"], lines(a)[0][1]) for a in r["answers"]] == [("en", "line 0"), ("es", "línea 0")]


def test_two_copies_read_once():
    r = ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en'})", copies=2)
    assert len(r["answers"]) == len(r["fetched"]) == 1


# ---------- 2. the lines the browser already holds ----------
def test_lines_put_by_the_page_itself():
    r = ask({}, "texts(video(), {language: 'en', label: 'English', held: talk(600)})")
    assert states(r) == ["ok"] and lines(r["answers"][0])[:2] == FIRST and len(lines(r["answers"][0])) == 60
    assert set(r["modes"][::2]) == {"hidden"} and set(r["modes"][1::2]) == {"disabled"} and len(r["modes"]) % 2 == 0


@pytest.mark.parametrize("held", ["talk(40)", "[...talk(40), ...talk(600).slice(-4)]", "talk(600).slice(-6)", "[]"],
                         ids=["the start", "with a hole", "the end", "none yet"])
def test_a_part_does_not_pass_for_the_whole(held):
    """dash.js has 3 lines of a film of ten minutes; hls.js, none at the start."""
    r = ask({}, f"texts(video(), {{language: 'en', held: {held}, m: 'showing'}})", asks=50)
    assert states(r) == ["failed"] and set(r["modes"]) <= {"showing"}


def test_a_part_that_grows_is_not_the_whole_until_it_is():
    r = ask({}, "page.t = texts(video(), {language: 'en', held: talk(40), m: 'hidden'})", asks=60, then={"30": "page.t.held = talk(600)"})
    assert states(r) == ["failed", "ok"] and len(lines(r["answers"][1])) == 60


def test_lines_that_only_come_when_the_track_is_on():
    """The player loads them when the track is on: it is put on for a moment, and off again."""
    setup = "const t = texts(video(), {language: 'en'}); t.onmode = (m) => { if (m === 'hidden') setTimeout(() => { if (t.m === 'hidden') t.held = talk(600); }, 20); }"
    r = ask({}, setup, asks=60)
    assert states(r) == ["ok"] and r["modes"][-1] == "disabled"


def test_a_track_someone_turns_on_meanwhile_stays_on():
    r = ask({}, "page.t = texts(video(), {language: 'en'})", asks=60, each="if (page.t.m === 'hidden') page.t.m = 'showing'")
    assert states(r) == ["failed"] and "disabled" not in r["modes"][-1:]


@pytest.mark.parametrize("detail", ["null", "{", "[]", '{"lang":5}', '{"lang":"en","have":{}}'])
def test_odd_messages(detail):
    ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en'})", detail=detail, asks=5)

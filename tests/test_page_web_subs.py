"""extension/page-web-subs.js: finds the subtitles of whatever is playing on any page
with a player. With a fake page, a bit of a DOM and nothing from the network; the shapes
are the ones seen on public pages in December 2026 (which page, next to each test).
Everything comes out as WebVTT, and it is read here with what the app reads it with."""
import json
import shutil
import struct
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
// The time is pretend: it jumps from one thing to the next, so that a slow computer
// gives the same result.
const t0 = Date.now(), waiting = [];
let time = 60000;
const now = () => time, later = (f, ms) => { waiting.push({ at: time + (ms || 0), f }); };
async function until(end) {
  for (;;) {
    await new Promise((r) => setImmediate(r));
    const next = waiting.reduce((a, b) => (a && a.at <= b.at ? a : b), null);
    if (!next || next.at > end) break;
    waiting.splice(waiting.indexOf(next), 1); time = Math.max(time, next.at); next.f(); }
  time = end; }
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
  get localName() { return this.tag; }
  get tagName() { return this.tag.toUpperCase(); }
  get children() { return this.kids; }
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
const doc = { documentElement: new El("html"),
  addEventListener: (n, f) => { (listeners[n] = listeners[n] || []).push(f); },
  dispatchEvent: (e) => { (listeners[e.type] || []).forEach((f) => f(e)); },
  // the text as it is drawn: the boxes of the elements that have some of their own
  querySelectorAll: (s) => body.querySelectorAll(s), createRange: () => { let el; return { selectNodeContents: (x) => { el = x; }, getBoundingClientRect: () => {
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
  el.track.onmode = (m) => { if (m !== "disabled") later(() => { el.readyState = o.browser ? 2 : 3; el.track.held = o.browser || []; }, 300); };
  v.add(el); v.textTracks.push(el.track); return el; }
const texts = (v, o) => { const t = new Text(o); v.textTracks.push(t); return t; };
const entries = [], watchers = [], sights = [];
function seen(url, o = {}) {                             // the page asked for this
  const e = { name: new URL(url, HOST).href, startTime: now(), initiatorType: "fetch", contentType: "", responseStatus: 200, ...o };
  entries.push(e); watchers.forEach((f) => f({ getEntries: () => [e] })); }
function say(el, text) { el.own = text; sights.forEach((s) => { if (s.on.some((r) => r === el || r.contains(el))) s.f([{ target: el }]); }); }
// something new on the page: the browser says it of the place where it is
function put(at, el) { at.add(el); sights.forEach((s) => { if (s.on.some((r) => r === at || r.contains(at))) s.f([{ target: at, addedNodes: [el] }]); }); }

const page = { currentSrc: "" };
const pass = (ms) => { time += ms; };                    // nothing happens for a while
const location = new URL(plan.at || HOST + "watch");
const box = vm.createContext({ console, Promise, URL, TextDecoder, AbortSignal, location, document: doc,
  setTimeout: later, performance: { now },
  CustomEvent: class { constructor(type, o) { this.type = type; this.detail = o && o.detail; } },
  PerformanceObserver: class { constructor(f) { this.f = f; } observe(o) { watchers.push(this.f);
    if (o.buffered) later(() => this.f({ getEntries: () => [...entries] }, this, { droppedEntriesCount: plan.dropped || 0 }), 0); } },
  MutationObserver: class { constructor(f) { this.s = { f, on: [] }; sights.push(this.s); } observe(r) { this.s.on.push(r); } disconnect() { this.s.on = []; } },
  fetch: async (url, o = {}) => {
    const u = new URL(url, location.href).href;
    fetched.push(u); most = Math.max(most, ++open); seen(u);
    await new Promise((r) => later(r, plan.slow || 120)); open--;
    let f = files[u];
    if (typeof f === "string") f = { body: f };
    if (!f) f = { body: "", status: 404 };
    if (f.fails > 0) { f.fails--; throw new TypeError("Failed to fetch"); }
    if (f.session && o.credentials !== "include") throw new TypeError("Failed to fetch");
    const bytes = f.bytes ? new Uint8Array(f.bytes) : new TextEncoder().encode(f.body), size = 65536;
    let at = 0;
    return { ok: !(f.status >= 400), status: f.status || 200, url: f.final || u, headers: { get: () => f.type || null }, body: { getReader: () => ({
      cancel: async () => {}, read: async () => (at < bytes.length ? { done: false, value: bytes.slice(at, at += size) } : { done: true }) }) } }; } });
box.window = box; box.top = {};
const run = (code) => new Function("page", "body", "El", "Text", "video", "track", "texts", "talk", "cue", "seen", "say", "put", "later", "pass", "files", "window", "location", "HOST", code)
  (page, body, El, Text, video, track, texts, talk, cue, seen, say, put, later, pass, files, box, location, HOST);
run(plan.setup || "page.v = video()");
for (let i = 0; i < (plan.copies || 1); i++) vm.runInContext(fs.readFileSync(plan.file, "utf8"), box);
let have = "";
doc.addEventListener("linguaminer:subs", (e) => { const d = JSON.parse(e.detail); have = d.key; answers.push(d); });
(async () => {
  await until(time + 1000); early = fetched.length;
  for (let i = 0; i < (plan.asks || 30); i++) {
    if ((plan.then || {})[i]) run(plan.then[i]);
    if (plan.each) run(`const i = ${i};` + plan.each);
    try { doc.dispatchEvent({ type: "linguaminer:want-subs", composedPath: () => [page.asker || doc], detail: plan.detail || JSON.stringify({ lang: plan.lang = (plan.langs || {})[i] || plan.lang || "en", have }) });
    } catch (e) { errors.push(String(e && e.stack)); }
    await until(time + 500); }
  console.log(JSON.stringify({ answers, fetched, most, early, modes, errors, calls: page.calls,
    hidden: body.all().filter((k) => "data-linguaminer-line" in k.attrs).map((k) => k.getAttribute("class") || k.tag), notes: page.notes, watching: sights.some((s) => s.on.length), took: Date.now() - t0 }));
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
    r = subprocess.run(["node", "-e", PAGE], input=json.dumps(plan), capture_output=True, text=True, encoding="utf-8", timeout=40)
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
    ("label: 'English', kind: 'metadata'", "label: 'English', kind: 'captions'"),
    ("srclang: ''", "kind: 'captions'")])
def test_which_of_two_in_the_same_language(first, second):
    files = {HOST + "en/1.vtt": vtt(*lines_of(text="worse {}")), HOST + "en/2.vtt": WHOLE}
    for a, b in [(1, 2), (2, 1)]:
        one, two = (first, second) if a == 1 else (second, first)
        r = ask(files, f"const v = video(); track(v, 'en/{a}.vtt', {{srclang: 'en', {one}}}); track(v, 'en/{b}.vtt', {{srclang: 'en', {two}}})")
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
DATA = vtt(*[(i * 10, i * 10 + 10, json.dumps({"id": i, "text": "you and the"})) for i in range(60)])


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


def test_the_one_that_plays():
    files = {HOST + f"{i}.vtt": vtt(*lines_of(text=f"video {i} {{}}")) for i in range(2)}
    r = ask(files, """track(video({paused: true, currentSrc: 'a'}), '0.vtt', {srclang: 'en'});
                      track(video({currentSrc: 'b', w: 800, h: 450}), '1.vtt', {srclang: 'en'})""")
    assert [lines(a)[0][1] for a in r["answers"]] == ["video 1 0"]


def test_inside_shadow_roots():
    """archive.org has it at one level; here, at two."""
    r = ask({HOST + "en.vtt": WHOLE}, """const a = new El("my-page"), b = new El("my-player"); body.add(a); a.shadow().add(b);
                                         track(video({}, b.shadow()), 'en.vtt', {srclang: 'en'})""")
    assert states(r) == ["ok"]


def test_a_page_with_only_sound():
    """A podcast: an <audio>, that may have nothing to see."""
    r = ask({HOST + "en.vtt": WHOLE}, "const a = new El('audio'); Object.assign(a, {currentSrc: 'a.mp3', duration: 600, currentTime: 0, textTracks: []}); body.add(a); track(a, 'en.vtt', {srclang: 'en'})")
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


def test_what_was_read_here_is_not_the_next_ones():
    """The files read for a film are among what the page asked for: they aren't of the next."""
    r = ask({HOST + "en.vtt": WHOLE}, "page.v = video(); track(page.v, 'en.vtt', {srclang: 'en'})", asks=40, then={
        "12": "page.v.kids[0].drop(); page.v.textTracks = []; page.v.currentSrc = 'blob:2'"})
    assert states(r) == ["ok", ("none", [])]


def test_the_same_film_in_another_quality():
    r = ask({HOST + "a.vtt": WHOLE}, "page.v = video(); track(page.v, 'a.vtt', {srclang: 'en'})",
            then={"12": "page.v.currentSrc = 'blob:2'"})
    assert states(r) == ["ok", "ok"]


def test_another_language_of_the_same_film():
    files = {HOST + "a.vtt": WHOLE, HOST + "b.vtt": vtt(*lines_of(text="línea {}"))}
    r = ask(files, "const v = video(); track(v, 'a.vtt', {srclang: 'en'}); track(v, 'b.vtt', {srclang: 'es'})",
            langs={"0": "en", "10": "es"})
    assert [(a["lang"], lines(a)[0][1]) for a in r["answers"]] == [("en", "line 0"), ("es", "línea 0")]


def test_the_ad_before_the_film_does_not_take_its_subtitles():
    """In the same <video>, with the film's tracks already there (Fluid Player)."""
    files = {HOST + "en.vtt": vtt(*lines_of(50))}
    r = ask(files, "page.v = video({ duration: 8 }); page.v.currentSrc = 'ad.mp4'; track(page.v, 'en.vtt', {srclang: 'en', kind: 'metadata'})",
            asks=40, then={"16": "page.v.currentSrc = 'film.mp4'; page.v.duration = 53"})
    assert states(r)[-1] == "ok" and states(r).count("ok") == 1
    ok = r["answers"][-1]
    assert ok["film"] == "w2" and len(lines(ok)) == 5
    # the last line a little after the end is normal
    assert states(ask(files, "track(video({ duration: 42 }), 'en.vtt', {srclang: 'en'})")) == ["ok"]


def test_two_copies_read_once():
    r = ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en'})", copies=2)
    assert len(r["answers"]) == len(r["fetched"]) == 1


# ---------- 2. the lines the browser already holds ----------
def test_lines_put_by_the_page_itself():
    r = ask({}, "texts(video(), {language: 'en', label: 'English', held: talk(600)})")
    assert states(r) == ["ok"] and lines(r["answers"][0])[:2] == FIRST and len(lines(r["answers"][0])) == 60
    assert set(r["modes"][::2]) == {"hidden"} and set(r["modes"][1::2]) == {"disabled"} and len(r["modes"]) % 2 == 0


@pytest.mark.parametrize("held,n", [("talk(40)", 4), ("[...talk(40), ...talk(600).slice(-4)]", 8), ("talk(600).slice(-6)", 6)],
                         ids=["the start", "with a hole", "the end"])
def test_a_part_does_not_pass_for_the_whole(held, n):
    """dash.js has 3 lines of a film of ten minutes, and that is all there is of a film
    with its text inside mp4 files: better than nothing, but it says it."""
    r = ask({}, f"texts(video(), {{language: 'en', label: 'English', held: {held}, m: 'showing'}})", asks=50)
    (a,) = r["answers"]
    assert a["state"] == "ok" and a["partial"] is True and a["label"] == "English (partial)" and len(lines(a)) == n
    assert set(r["modes"]) <= {"showing"}


@pytest.mark.parametrize("held,n", [(600, 60), (40, 4)], ids=["whole", "a part"])
def test_a_track_with_an_empty_file_that_the_player_fills(held, n):
    """hls.js 1.7: <track src="data:,WEBVTT">, and the captions inside the picture go there."""
    r = ask({}, "const t = track(video(), 'data:,WEBVTT', {srclang: 'en', label: 'English', kind: 'captions'}).track;"
                f"t.m = 'hidden'; t.held = talk({held})", asks=50)
    assert states(r) == ["ok"] and len(lines(r["answers"][0])) == n and r["fetched"] == []


ISD = """({contents: [{kind: 'region', contents: [{kind: 'body', contents: [{kind: 'div', contents: [
           {kind: 'p', contents: [{kind: 'span', text: `The door\n   of `}, {kind: 'span', contents: [{kind: 'span', text: `number ${i}`}]}]},
           {kind: 'p', contents: [{kind: 'span', text: 'is'}, {kind: 'br'}, {kind: 'span', text: 'open'}]}]}]}]}]})"""
DRAWING = """(() => { const n = (tag, ...kids) => ({nodeType: 1, localName: tag, childNodes: kids}), t = (data) => ({nodeType: 3, data});
              return n('div', n('div', n('span', t('The door of ')), n('span', t(`number ${i}`))), n('div', n('span', t('is')), n('br'), t('open'))); })()"""


@pytest.mark.parametrize("o", ["isd: " + ISD, "cueHTMLElement: " + DRAWING, "cueHTMLElement: null, isd: " + ISD], ids=["ttml", "captions", "both"])
def test_the_lines_dash_js_leaves_in_a_drawing(o):
    """A TTML inside mp4 files, or the captions inside the picture: the text of the cue is
    empty, and what it says is in the drawing dash.js makes of it."""
    r = ask({}, "const t = texts(video(), {language: 'en', label: 'CC1', kind: 'captions', m: 'hidden'});"
                f"t.held = talk(600).map((c, i) => ({{...c, text: '', {o}}}))")
    assert states(r) == ["ok"] and lines(r["answers"][0])[0] == (1.0, "The door of number 0 is open") and len(lines(r["answers"][0])) == 60


@pytest.mark.parametrize("o", ["isd: {contents: [{kind: 'region', contents: [{kind: 'div', styleAttrs: {}}]}]}", "isd: 5", "isd: page.ring", "cueHTMLElement: page.ring",
                               "cueHTMLElement: {childNodes: 7}", "isd: {get contents() { throw 1; }}"], ids=["pictures", "odd", "a ring", "another", "no list", "fails"])
def test_a_drawing_with_nothing_to_read(o):
    r = ask({}, "page.ring = {kind: 'p', nodeType: 1}; page.ring.contents = page.ring.childNodes = [page.ring, page.ring];"
                f"const t = texts(video(), {{language: 'en', m: 'hidden'}}); t.held = talk(600).map((c) => ({{...c, text: '', {o}}}))", asks=50)
    assert states(r) == ["failed"] and r["took"] < 8000


@pytest.mark.parametrize("o", ["held: []", "held: [cue(1, 500, '{\"a\": 1}')]", "held: talk(40), label: 'English (forced)'"], ids=["none yet", "data", "signs"])
def test_a_part_with_nothing_in_it(o):
    r = ask({}, f"texts(video(), {{language: 'en', {o}, m: 'showing'}})", asks=50)
    assert states(r) in (["failed"], [("none", [])])


def test_a_part_that_grows_is_not_the_whole_until_it_is():
    r = ask({}, "page.t = texts(video(), {language: 'en', held: talk(40), m: 'hidden'})", asks=60, then={"30": "page.t.held = talk(600)"})
    assert [(a.get("partial"), len(lines(a))) for a in r["answers"]] == [(True, 4), (None, 60)]


def test_the_parts_a_player_forgets_are_kept():
    """A player that only holds the last minute: what was there is still good."""
    r = ask({}, "page.t = texts(video(), {language: 'en', m: 'hidden'})", asks=140, each="page.t.held = talk(600).slice(Math.max(0, i / 2 - 6), i / 2)")
    counts = [len(lines(a)) for a in r["answers"] if a["state"] == "ok"]
    assert counts == sorted(set(counts)) and counts[-1] == 60 and r["answers"][-1].get("partial") is None
    assert len(counts) <= 14                             # not at every line


def test_the_part_of_the_video_before_is_not_mixed():
    r = ask({}, "page.v = video(); page.t = texts(page.v, {language: 'en', held: talk(40), m: 'hidden'})", asks=60, then={
        "20": "page.v.currentSrc = 'blob:2'; page.v.duration = 900", "22": "page.t.held = []",
        "26": "page.t.held = [cue(2, 4, 'another'), cue(5, 7, 'and another')]"})
    assert [t for _, t in lines(r["answers"][-1])] == ["another", "and another"]


def test_looking_at_a_part_leaves_the_page_in_peace():
    """Each look at a track that is off tells the page twice that something changed."""
    r = ask({}, "texts(video(), {language: 'en', held: talk(40)})", asks=240)
    assert len(r["modes"]) < 60


def test_lines_that_only_come_when_the_track_is_on():
    """The player loads them when the track is on: it is put on for a moment, and off again."""
    setup = "const t = texts(video(), {language: 'en'}); t.onmode = (m) => { if (m === 'hidden') later(() => { if (t.m === 'hidden') t.held = talk(600); }, 1200); }"
    r = ask({}, setup, asks=60)
    assert states(r) == ["ok"] and r["modes"][-1] == "disabled"


def test_a_track_someone_turns_on_meanwhile_stays_on():
    r = ask({}, "page.t = texts(video(), {language: 'en'})", asks=60, each="if (page.t.m === 'hidden') page.t.m = 'showing'")
    assert states(r) == ["failed"] and "disabled" not in r["modes"][-1:]


@pytest.mark.parametrize("detail", ["null", "{", "[]", '{"lang":5}', '{"lang":"en","have":{}}'])
def test_odd_messages(detail):
    ask({HOST + "en.vtt": WHOLE}, "track(video(), 'en.vtt', {srclang: 'en'})", detail=detail, asks=5)


# ---------- 3. loose files the page asked for ----------
def srt(cues):
    return "".join(f"{i}\n{ts(a).replace('.', ',')} --> {ts(b).replace('.', ',')}\n{t}\n\n" for i, (a, b, t) in enumerate(cues, 1))


def ass(cues, more=""):
    at = [(f"{int(x) // 3600}:{int(x) % 3600 // 60:02d}:{x % 60:05.2f}", f"{int(y) // 3600}:{int(y) % 3600 // 60:02d}:{y % 60:05.2f}", t) for x, y, t in cues]
    return ("[Script Info]\nTitle: x\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize\nStyle: Default,Arial,20\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            + "".join(f"Dialogue: 0,{a},{b},Default,,0,0,0,,{t}\n" for a, b, t in at) + more)


def sbv(cues):
    return "".join(f"{int(a) // 3600}:{ts(a)[3:]},{int(b) // 3600}:{ts(b)[3:]}\n{t}\n\n" for a, b, t in cues)


def ttml(cues, attrs="", time=ts):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttp="http://www.w3.org/ns/ttml#parameter" '
            f'{attrs} xml:lang="en"><!-- > --><head><styling><style xml:id="s" /></styling></head><body><div>'
            + "".join(f'<p begin="{time(a)}" end="{time(b)}" style="s"><span>{t}</span></p>' for a, b, t in cues) + "</div></body></tt>")


L = lines_of(text="line, {}")
SHAPES = {
    "vtt": vtt(*L), "srt": srt(L), "srt-crlf": srt(L).replace("\n", "\r\n"), "ass": ass(L), "sbv": sbv(L), "ttml": ttml(L),
    "ttml-ticks": ttml(L, 'ttp:tickRate="10000000"', lambda s: f"{int(s * 1e7)}t"),
    "ttml-frames": ttml(L, 'ttp:frameRate="25"', lambda s: ts(s)[:8] + ":00"),
    "ttml-prefix": ttml(L).replace("<", "<tt:").replace("<tt:/", "</tt:").replace("<tt:?", "<?").replace("<tt:!", "<!").replace("xmlns=", "xmlns:tt="),
    "json": json.dumps([{"start": a, "end": b, "text": t} for a, b, t in L]),
    "json-ms": json.dumps({"captions": [{"startTime": int(a * 1000), "duration": int((b - a) * 1000), "content": t} for a, b, t in L]}),
    "json-clock": json.dumps({"data": {"lines": [{"from": ts(a), "to": ts(b), "line": t} for a, b, t in L]}}),
    "json-youtube": json.dumps({"events": [{"tStartMs": int(a * 1000), "dDurationMs": 2000, "segs": [{"utf8": t[:3]}, {"utf8": t[3:]}]} for a, b, t in L]}),
    "json-words": json.dumps({"segments": [{"start": a, "end": b, "text": t, "words": [{"start": a, "end": b, "text": "no"}]} for a, b, t in L]}),
}


@pytest.mark.parametrize("shape", SHAPES)
def test_every_shape_by_what_it_says_and_not_by_its_name(shape):
    r = ask({HOST + "api/subtitles?id=7&lang=en": SHAPES[shape]}, "video(); seen('api/subtitles?id=7&lang=en')")
    (a,) = r["answers"]
    assert a["state"] == "ok"
    assert lines(a) == [(round(x, 3), t) for x, _, t in L]


def test_the_ends_a_list_leaves_out():
    """TED's transcript only says when each line starts, in paragraphs."""
    body = {"paragraphs": [{"cues": [{"time": (i * 10 + j) * 1000, "text": f"{i} {j}"} for j in range(1, 9, 2)]} for i in range(60)]}
    r = ask({HOST + "talks/1/transcript.json?language=en": json.dumps(body)}, "video(); seen('talks/1/transcript.json?language=en')")
    assert lines(r["answers"][0])[:3] == [(1, "0 1"), (3, "0 3"), (5, "0 5")]
    assert "00:00:01.000 --> 00:00:03.000" in r["answers"][0]["text"]


def test_comments_with_a_time_are_not_lines():
    """The ones that fly over the picture come as a list too, without an end."""
    body = [{"time": i, "text": "you and the"} for i in range(600)]
    r = ask({HOST + "api/captions-on/comments?lang=en": json.dumps(body)}, "video(); seen('api/captions-on/comments?lang=en')", asks=40)
    assert states(r) == [("none", [])]


def both(wrap):
    return json.dumps(wrap({lang: [{"start": a, "end": b, "text": [lang, t]} for a, b, t in L] for lang in ("en", "es")}))


@pytest.mark.parametrize("body", [
    both(lambda x: x), both(lambda x: {"data": {"es-ES": x["es"], "en-US": x["en"]}}),
    both(lambda x: {"captions": [{"language": {"en": "eng", "es": "spa"}[k], "name": k, "hash": {"lines": v}} for k, v in x.items()]})],
    ids=["by key", "by key with country", "wistia"])
def test_all_the_languages_in_one_file(body):
    """Each one on its own, wherever its name is."""
    files, seen = {HOST + "embed/captions/x1.json": body}, "video(); seen('embed/captions/x1.json')"
    for lang in ("en", "es"):
        r = ask(files, seen, lang=lang)
        assert states(r) == ["ok"] and len(r["fetched"]) == 1
        assert lines(r["answers"][0])[0][1].split() == [lang, *L[0][2].split()]
    assert states(ask(files, seen, lang="ca", asks=40)) == [("none", ["en", "es"])]


def test_languages_together_without_their_names_are_not_mixed():
    body = {"a": [{"start": a, "end": b, "text": f"one {t}"} for a, b, t in L], "b": [{"start": a, "end": b, "text": f"two {t}"} for a, b, t in L]}
    r = ask({HOST + "api/captions?id=1&lang=en": json.dumps(body)}, "video(); seen('api/captions?id=1&lang=en')", asks=40)
    assert "ok" not in states(r)


def test_the_languages_of_another_video_of_the_page():
    """A page with three videos asks for the captions of the three."""
    short = json.dumps({"captions": [{"language": "eng", "lines": [{"start": i, "end": i + 1, "text": "you and the"} for i in range(30)]}]})
    r = ask({HOST + "embed/captions/x1.json": short}, "video(); seen('embed/captions/x1.json')", asks=40)
    assert "ok" not in states(r)


def test_the_text_of_an_xml():
    """With an address of its kind at the top, and with the text left as it is."""
    text = ttml(lines_of(text="<![CDATA[you & me <3]]> {}")).replace("<tt", '<!DOCTYPE tt PUBLIC "-//W3C//DTD" "http://www.w3.org/a.dtd"><!-- <p> --><tt', 1)
    (a,) = ask({HOST + "en.ttml": text}, "video(); seen('en.ttml')")["answers"]
    assert lines(a)[:2] == [(1.0, "you & me <3 0"), (11.0, "you & me <3 1")]


@pytest.mark.parametrize("url", ["https://sub.example/c/ab12/id/123?format=srt&encoding=UTF-8", "https://cdn.example/f/9?id=2&type=vtt",
                                 "https://subs.films.example/12/9", "https://dl.opensubtitles.example/download/12"])
def test_the_format_or_the_server_may_say_what_it_is(url):
    """Sites that ask a service for them: nothing in the name of the file."""
    r = ask({url: srt(lines_of(text="I don't know what it is for {}"))}, f"video(); seen('{url}', {{contentType: 'text/plain'}})", asks=40)
    assert states(r) == ["ok"] and r["fetched"] == [url]


def test_not_everything_from_a_page_with_that_name_is_looked_at():
    r = ask({}, "video(); for (const u of ['me', 'api/list', 'x?format=json', 'x?type=srtp']) seen(u)", at="https://subs.example/watch", asks=40)
    seen = ask({}, "video(); for (const u of ['https://subs.example/me', 'https://a.example/x?format=json', 'https://substance.example/9']) seen(u)",
               at="https://subs.example/watch", asks=40)
    assert r["fetched"] == seen["fetched"] == []


SERVICE = [{"id": str(n), "url": f"https://sub.example/c/a/id/{n}?format=srt&encoding=UTF-8", "flagUrl": "https://flags.example/x.png", "format": "srt",
            "display": name, "language": lang} for n, lang, name in ((1, "es", "Spanish"), (2, "en", "English"), (3, "en", "English"), (4, "fr", "French"))]


def test_a_service_with_the_subtitles_of_every_language():
    """Before any is turned on in the player, the first in the language; then, the one it has
    put on: those of a service are of different copies of the film, each with its times."""
    files = {"https://sub.example/search?id=7": json.dumps(SERVICE), **{x["url"]: srt([(a, b, f"{t} {x['id']}") for a, b, t in L]) for x in SERVICE}}
    listed = "video(); seen('https://sub.example/search?id=7', {contentType: 'application/json'});"
    r = ask(files, listed, asks=40)
    assert states(r) == ["ok"] and lines(r["answers"][0])[0][1].endswith(" 2") and len(r["fetched"]) == 2
    r = ask(files, listed + f"seen('{SERVICE[2]['url']}', {{contentType: 'text/plain'}})", asks=40)
    assert states(r) == ["ok"] and lines(r["answers"][0])[0][1].endswith(" 3")


# as vidy.st has it (28 Dec 2026): the address says nothing, and next to it goes the name of
# the file, which isn't one
NAMED = [{"id": f"k{n}", "url": f"https://subtitles.film.example/download?id=k{n}", "flagUrl": "https://flags.example/US/24.png", "format": "srt",
          "encoding": "UTF-8", "display": name, "language": lang, "media": "The film", "release": f"DVDRip.x264-{n}", "releases": [f"x264-{n}", f"x264-{n}.srt"],
          "origin": "DVD", "fileName": f"DVDRip.x264-{n}.srt"} for n, lang, name in ((1, "sv", "Swedish"), (2, "en", "English"), (3, "en", "English"))]
SEARCH = "https://subtitles.film.example/search?id=tt1"
NAMED_FILES = {SEARCH: json.dumps(NAMED), **{x["url"]: srt([(a, b, f"{t} {x['id']}") for a, b, t in L]) for x in NAMED}}


@pytest.mark.parametrize("rows", [NAMED, [{"fileName": x["fileName"], **x} for x in NAMED],
                                  [{"language": x["language"], "file_name": x["fileName"], "download_url": x["url"]} for x in NAMED]],
                         ids=["vidy", "the name first", "other keys"])
def test_the_name_of_a_file_is_not_its_address(rows):
    r = ask(NAMED_FILES | {SEARCH: json.dumps(rows)}, f"video(); seen('{SEARCH}', {{contentType: 'application/json'}})", asks=40)
    assert states(r) == ["ok"] and r["fetched"] == [SEARCH, NAMED[1]["url"]]


def test_a_name_is_better_than_nothing():
    rows = [{"language": "en", "name": "film.en.srt"}]
    r = ask({HOST + "subs/list": json.dumps(rows), HOST + "subs/film.en.srt": srt(L)}, "video(); seen('subs/list')", asks=40)
    assert states(r) == ["ok"]


def test_the_one_put_on_later_takes_the_place_of_the_first():
    """The list is there before anyone has chosen: the first one in the language is only
    good until the player puts on another, of another copy of the film."""
    say = f"video(); seen('{SEARCH}', {{contentType: 'application/json'}})"
    put = lambda n: f"seen('{NAMED[n]['url']}', {{contentType: 'text/plain'}})"      # noqa: E731
    said = lambda r: [lines(a)[0][1].split()[-1] for a in r["answers"]]              # noqa: E731
    r = ask(NAMED_FILES, say, asks=60, then={"30": put(2)})
    assert said(r) == ["k2", "k3"] and len({a["key"] for a in r["answers"]}) == 2
    # the same one, or one in another language: nothing changes
    assert said(ask(NAMED_FILES, say, asks=60, then={"30": put(1)})) == ["k2"]
    assert said(ask(NAMED_FILES, say, asks=60, then={"30": put(0)})) == ["k2"]
    # if it can't be read, the one there was
    assert said(ask({k: v for k, v in NAMED_FILES.items() if k != NAMED[2]["url"]}, say, asks=60, then={"30": put(2)})) == ["k2"]


def test_a_film_with_the_address_of_its_subtitles_is_not_read():
    r = ask({HOST + "play?subs=1&lang=en": {"body": WHOLE, "type": "video/mp4"}}, "video(); seen('play?subs=1&lang=en')", asks=40)
    assert "ok" not in states(r) and len(r["fetched"]) == 1


def test_several_files_that_do_not_say_their_language():
    files = {HOST + f"api/captions/{name}": vtt(*lines_of(text=text + " {}")) for name, text in
             zip("fedcba", ["No lo sé, pero esto es para ti", "Je ne sais pas, c'est pour vous", "Ich weiß nicht, es ist für dich und mich",
                            "Não é para você, mas eu também", "Non lo so, ma questo è per te", "I don't know what it is for"], strict=True)}
    r = ask(files, "video(); " + "".join(f"seen('{u}');" for u in sorted(files)), asks=40)
    assert states(r) == ["ok"] and lines(r["answers"][0])[0][1] == "I don't know what it is for 0" and r["most"] == 4


def test_the_ass_keeps_what_is_said():
    more = ("Dialogue: 1,0:00:01.00,0:00:03.00,Default,,0,0,0,,{\\blur3}line, 0\n"                       # a second layer
            "Dialogue: 0,0:00:05.00,0:00:06.00,Default,,0,0,0,,{\\an8\\i1}What{\\i0}\\Nnow?\n"
            "Dialogue: 0,0:00:07.00,0:00:08.00,Default,,0,0,0,,{\\p1}m 0 0 l 100 0 100 100{\\p0}\n"       # a drawing
            "Dialogue: 0,0:00:07.00,0:00:08.00,Default,,0,0,0,fx,{\\k20}ka\n"
            "Comment: 0,0:00:07.00,0:00:08.00,Default,,0,0,0,,not this\n")
    r = ask({HOST + "a.en.ass": ass(L, more)}, "video(); seen('a.en.ass')")
    assert lines(r["answers"][0])[:3] == [(1.0, "line, 0"), (5.0, "What now?"), (11.0, "line, 1")]


@pytest.mark.parametrize("encoding,type", [("utf-8", ""), ("utf-8-sig", ""), ("windows-1252", ""), ("utf-16", ""),
                                           ("iso-8859-2", "text/plain; charset=ISO-8859-2"), ("utf-8", "text/plain; charset=iso-8859-1")])
def test_the_accents(encoding, type):
    word = "żółty" if encoding == "iso-8859-2" else "¿Qué? Això"
    body = list(srt(lines_of(text=word + " {}")).encode(encoding))
    r = ask({HOST + "a.es.srt": {"bytes": body, "type": type}}, "video(); seen('a.es.srt')", lang="es")
    assert lines(r["answers"][0])[0] == (1.0, word + " 0")


@pytest.mark.parametrize("url,lang", [
    ("film.en.srt", "en"), ("film_en-US.vtt", "en"), ("film-pt-br.vtt", "pt"), ("en.vtt", "en"), ("subs/es/1.vtt", "es"),
    ("film.eng.forced-no.srt", ""), ("film.en.hi.srt", "en"), ("film.en.sdh.vtt", "en"), ("captions_ENGLISH.vtt", "en"),
    ("c.vtt?lang=fr", "fr"), ("c.vtt?v=1&hl=de-DE", "de"), ("lesson-is-it.vtt", "it"), ("film.hd.vtt", ""), ("my-ca-es.vtt", "ca"),
    ("de-fr.vtt", "fr"), ("subtitles/1234.vtt", "")])
def test_the_language_an_address_says(url, lang):
    """It is a guess: the label says so."""
    r = ask({}, f"video(); seen('{url}')", lang="xx")
    assert states(r) in ([("none", [lang] if lang else [])],)


def test_what_it_says_weighs_more_than_its_address():
    es = ["¿Qué estás haciendo con eso?", "No lo sé, no es para mí.", "Tienes que estar allí y él no va a esperar."]
    r = ask({HOST + "en/1.vtt": vtt(*[(k * 5, k * 5 + 3, es[k % 3]) for k in range(120)])}, "video(); seen('en/1.vtt')", asks=40)
    assert states(r) == [("none", ["es"])]
    r = ask({HOST + "en/1.vtt": vtt(*[(k * 5, k * 5 + 3, es[k % 3]) for k in range(120)])}, "video(); seen('en/1.vtt')", asks=40, lang="es")
    assert [a["label"] for a in r["answers"]] == ["1.vtt (es?)"]


def test_only_what_may_be_subtitles_is_asked_for_again():
    others = ["v.mp4", "seg1.m4s", "app.js", "style.css", "subtitles.js", "captions.css", "caption-icon.svg", "api/user", "recaptcha/api2",
              "subscribe?lang=en", "data.json", "subtitles.png?x=.vtt"]
    r = ask({}, "video(); " + "".join(f"seen('{u}');" for u in others) + "seen('x/subtitles', {initiatorType: 'img'}); seen('bad.vtt', {responseStatus: 403})")
    assert r["fetched"] == [] and states(r) == [("none", [])]


@pytest.mark.parametrize("type", ["text/vtt", "text/srt", "text/x-ssa", "application/xml"])
def test_what_the_server_says_it_is(type):
    """As Chrome tells it: a TTML and a DASH list are both «application/xml»."""
    r = ask({HOST + "get?id=1": WHOLE}, f"video(); seen('get?id=1', {{contentType: '{type}'}})", lang="xx")
    assert r["fetched"] == [HOST + "get?id=1"]


def test_an_xml_of_adverts_is_not_asked_for_again():
    assert ask({}, "video(); for (const u of ['vast?id=1', 'ads/4', 'vmap/9', 'feed.svg']) seen(u, {contentType: 'application/xml'})")["fetched"] == []


def test_a_list_nobody_would_recognize_by_its_address():
    files = {CDN + "f/9": mpd(dash_text("<BaseURL>en.vtt</BaseURL>")), CDN + "f/en.vtt": WHOLE}
    assert states(ask(files, "video(); seen('https://cdn.example/f/9', {contentType: 'application/xml'})", asks=40)) == ["ok"]


def test_the_pieces_of_a_film_do_not_pass_for_it():
    """The first ones a player asks for, when its list isn't known."""
    files = {HOST + f"en/seg{i}.vtt": vtt(*[(i * 10 + 1, i * 10 + 3, f"line {i}")]) for i in range(4)}
    r = ask(files, "video(); " + "".join(f"seen('en/seg{i}.vtt');" for i in range(4)), asks=40)
    assert states(r) == ["failed"] and len(r["fetched"]) <= 4


def test_a_film_that_goes_quiet_at_the_end():
    r = ask({HOST + "film.en.srt": srt(lines_of(400))}, "video(); seen('film.en.srt')")
    assert states(r) == ["ok"]


def test_the_file_of_a_longer_film_is_not_this_ones():
    r = ask({HOST + "film.en.srt": srt(lines_of(900))}, "video(); seen('film.en.srt')", asks=40)
    assert states(r) == [("none", [])]


def test_after_going_to_another_page_without_loading_it():
    """Both files are there: the last one asked for is the one of what plays."""
    files = {HOST + "1.en.vtt": vtt(*lines_of(text="old {}")), HOST + "2.en.vtt": WHOLE}
    assert lines(ask(files, "video(); seen('1.en.vtt'); seen('2.en.vtt')")["answers"][0])[:2] == FIRST
    r = ask(files, "page.v = video(); seen('1.en.vtt')", asks=40, then={
        "15": "page.v.currentSrc = 'blob:2'; page.v.duration = 620", "19": "seen('2.en.vtt')"})
    assert [lines(a)[0][1] for a in r["answers"]] == ["old 0", "line 0"]


def test_what_the_first_film_left_unused_is_not_the_second_ones():
    files = {HOST + "1.es.vtt": WHOLE}
    r = ask(files, "page.v = video(); seen('1.es.vtt')", langs={"0": "en", "300": "es"}, asks=330, then={"280": "page.v.currentSrc = 'blob:2'; page.v.duration = 610"})
    assert states(r) == [("none", ["es"]), ("none", []), ("none", [])]


BAD = {
    "not xml": "<tt" * 200000, "deep": "<tt>" + "<div>" * 200000, "quotes": '<tt a="' + "x" * 500000, "bangs": "<!" * 500000,
    "one long line": "1" * 1500000, "spaces": " " * 1500000, "arrows": "-->" * 400000, "braces": ass([(1, 2, "{" * 1000000)]),
    "json": "[" * 200000, "json null": "null", "json odd": '[{"start":{},"end":[],"text":1},null,3]', "times": vtt((1, 2, "a")).replace("00:00:01", "999:99:99") * 30,
    "html": "<!doctype html><html><body><p>you and the</p><br></body></html>", "nothing": "", "attrs": "<tt " + "a" * 1000000 + "></tt>",
}


@pytest.mark.parametrize("what", BAD)
def test_hostile_files_do_not_hang_the_page(what):
    r = ask({HOST + "en.vtt": BAD[what]}, "video(); seen('en.vtt')", asks=40)
    assert states(r) in ([("none", [])], ["failed"])
    assert r["took"] < 5000


def test_too_much_is_not_read():
    r = ask({HOST + "en.vtt": "WEBVTT\n\n" + "x" * 6_000_000}, "video(); seen('en.vtt')", asks=40)
    assert states(r) == ["failed"] and len(r["fetched"]) == 1


TALK = [
    ("ca", "Què fas aquí a aquesta hora?|No ho sé, em pensava que vindries.|La meva mare diu que tornis aviat.|Doncs digue-li que no vull anar-hi.|Hem de sortir abans que arribin els altres.|Has vist les claus del cotxe?"),
    ("es", "¿Qué haces aquí a estas horas?|No sé, pensaba que vendrías.|Mi madre dice que vuelvas pronto.|Pues dile que no quiero ir.|Tenemos que salir antes de que lleguen los demás.|¿Has visto las llaves del coche?"),
    ("fr", "Qu'est-ce que tu fais ici à cette heure ?|Je ne sais pas, je pensais que tu viendrais.|Ma mère dit que tu dois rentrer bientôt.|Alors dis-lui que je ne veux pas y aller.|On doit partir avant que les autres arrivent.|Tu as vu les clés de la voiture ?"),
    ("en", "What are you doing here at this hour?|I don't know, I thought you would come.|My mother says you should be back soon.|Then tell her I don't want to go.|We have to leave before the others arrive.|Have you seen the car keys?"),
    ("de", "Was machst du hier um diese Zeit?|Ich weiß nicht, ich dachte, du kommst.|Meine Mutter sagt, du sollst bald zurück sein.|Dann sag ihr, dass ich nicht gehen will.|Wir müssen los, bevor die anderen kommen.|Hast du die Autoschlüssel gesehen?"),
    ("pt", "O que você está fazendo aqui a esta hora?|Não sei, pensei que você viria.|Minha mãe diz para você voltar logo.|Então diga a ela que eu não quero ir.|Temos que sair antes que os outros cheguem.|Você viu as chaves do carro?"),
    ("pt", "Que fazes aqui a esta hora?|Não sei, pensava que vinhas.|A minha mãe diz que voltes cedo.|Então diz-lhe que não quero ir.|Temos de sair antes que os outros cheguem.|Viste as chaves do carro?"),
    ("it", "Che cosa fai qui a quest'ora?|Non lo so, pensavo che saresti venuto.|Mia madre dice che devi tornare presto.|Allora dille che non voglio andarci.|Dobbiamo uscire prima che arrivino gli altri.|Hai visto le chiavi della macchina?"),
    ("nl", "Wat doe je hier op dit uur?|Ik weet het niet, ik dacht dat je zou komen.|Mijn moeder zegt dat je snel terug moet zijn.|Zeg haar dan dat ik niet wil gaan.|We moeten weg voordat de anderen komen.|Heb je de autosleutels gezien?"),
    ("da", "Hvad laver du her på dette tidspunkt?|Det ved jeg ikke, jeg troede du ville komme.|Min mor siger, at du skal være tilbage snart.|Så sig til hende, at jeg ikke vil gå.|Vi skal af sted, før de andre kommer.|Har du set bilnøglerne?"),
    ("sv", "Vad gör du här vid den här tiden?|Jag vet inte, jag trodde att du skulle komma.|Min mamma säger att du ska vara tillbaka snart.|Säg då till henne att jag inte vill gå.|Vi måste gå innan de andra kommer.|Har du sett bilnycklarna?"),
    ("ro", "Ce faci aici la ora asta?|Nu știu, credeam că o să vii.|Mama spune că trebuie să te întorci repede.|Atunci spune-i că nu vreau să merg.|Trebuie să plecăm înainte să vină ceilalți.|Ai văzut cheile de la mașină?"),
    ("pl", "Co ty tu robisz o tej porze?|Nie wiem, myślałem, że przyjdziesz.|Moja mama mówi, że masz szybko wrócić.|To powiedz jej, że nie chcę iść.|Musimy wyjść, zanim przyjdą inni.|Widziałeś kluczyki do samochodu?"),
]


@pytest.mark.parametrize("lang,said", TALK, ids=[f"{i}-{x[0]}" for i, x in enumerate(TALK)])
def test_the_language_by_what_is_said(lang, said):
    """The ones it doesn't know are left without a language, not taken for a neighbour."""
    said = said.split("|")
    r = ask({HOST + "1.vtt": vtt(*[(k * 5, k * 5 + 3, said[k % 6]) for k in range(120)])}, "video(); seen('1.vtt')", lang="xx")
    assert states(r) == [("none", [lang] if lang in "ca es fr en de pt it nl".split() else [])]


# ---------- 2. the lists of the film: HLS ----------
def media(name, lang, uri, more="", **attrs):
    attrs = {"GROUP-ID": '"subs"', "NAME": f'"{name}"', "LANGUAGE": f'"{lang}"', "FORCED": "NO"} | attrs
    return "#EXT-X-MEDIA:TYPE=SUBTITLES," + ",".join(f"{k}={v}" for k, v in attrs.items()) + f',URI="{uri}"{more}'


def master(*tracks):
    return "\n".join(["#EXTM3U", '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="English",LANGUAGE="en",URI="audio.m3u8"', *tracks,
                      '#EXT-X-STREAM-INF:BANDWIDTH=1,SUBTITLES="subs"', "v1.m3u8", '#EXT-X-STREAM-INF:BANDWIDTH=2', "v2.m3u8"])


def hls(name="f", *, chunks=6, length=100, tracks=None, before="", after="", head="", end="#EXT-X-ENDLIST",
        text=lambda i, at: vtt((at + 58.85, at + 61, f"line {i}"))):
    """The files of a film: {address: text}. Its tracks share the text's shape."""
    tracks = tracks or [("English", "en", {})]
    out = {f"{CDN}{name}/master.m3u8": master(*[media(label, lang, f"{i}/list.m3u8", **more) for i, (label, lang, more) in enumerate(tracks)])}
    for i, (label, *_) in enumerate(tracks):
        body = "".join(f"#EXTINF:{length:.3f},\nseg{n}.vtt?t=1\n" for n in range(chunks))
        out[f"{CDN}{name}/{i}/list.m3u8"] = f"#EXTM3U\n#EXT-X-TARGETDURATION:{length}\n{head}{before}{body}{after}{end}\n"
        for n in range(chunks):
            out[f"{CDN}{name}/{i}/seg{n}.vtt?t=1"] = text(n, n * length).replace("line", f"{label}:")
    return out


MASTER = f"seen('{CDN}f/master.m3u8', {{initiatorType: 'xmlhttprequest'}});"
PIECES = [(58.85 + 100 * i, f"English: {i}") for i in range(6)]


def test_the_list_of_another_video_does_not_hide_the_file_of_this_one():
    """Wistia's front page: three videos, each with its list, and the captions of the large one apart."""
    other = hls(chunks=1, length=17, text=lambda i, at: vtt((1, 3, "a line"), (9, 12, "line b")))
    mine = json.dumps({"captions": [{"language": "eng", "hash": {"lines": [{"start": a, "end": b, "text": [t]} for a, b, t in L]}}]})
    r = ask({**other, HOST + "embed/captions/x1.json": mine}, "video(); " + MASTER + "seen('embed/captions/x1.json')")
    assert states(r) == ["ok"] and lines(r["answers"][0])[0][1] == L[0][2]


def test_the_pieces_of_a_list_come_out_as_one_text():
    r = ask(hls(), "video(); " + MASTER)
    (a,) = r["answers"]
    assert (a["state"], a["label"]) == ("ok", "English") and lines(a) == PIECES
    assert not [u for u in r["fetched"] if "audio" in u or "/v" in u]


def test_only_the_text_of_one_language_is_read():
    files = hls(chunks=40, length=15, tracks=[("Français", "fr-FR", {}), ("English", "eng", {})])
    r = ask(files, "video(); " + MASTER)
    assert not [u for u in r["fetched"] if "/0/" in u]
    assert len(r["fetched"]) == len(set(r["fetched"])) == 42 and r["most"] <= 4


def test_the_lists_of_the_picture_are_left_alone():
    """After the main one the player asks for the ones it chose, and for the pieces."""
    setup = "video(); " + MASTER + f"for (const u of ['v1.m3u8', '0/list.m3u8', '0/seg0.vtt?t=1', '0/seg1.vtt?t=1', '0/seg2.vtt?t=1']) seen('{CDN}f/' + u)"
    r = ask(hls(), setup)
    assert states(r) == ["ok"] and not [u for u in r["fetched"] if "v1" in u]
    r = ask(hls(), setup, lang="fr")
    assert states(r) == [("none", ["en"])] and not [u for u in r["fetched"] if "seg" in u]


def test_arte():
    """A normal version, one for the deaf and one with the signs alone, on another host."""
    cc = {"CHARACTERISTICS": '"public.accessibility.describes-music-and-sound"'}
    for tracks in ([("Deutsch (Forced)", "de", {"FORCED": "YES"}), ("Deutsch (Gehörlose)", "de", cc), ("Deutsch", "de", {})],
                   [("Deutsch", "de", {}), ("Deutsch SDH", "de", {}), ("Deutsch--forced--", "de", {})]):
        r = ask(hls(tracks=tracks), "video(); " + MASTER, lang="de", at="https://www.arte.tv/de/videos/1-000-A/x/")
        assert [a["label"] for a in r["answers"]] == ["Deutsch"]
    for alone in ("Deutsch--forced--", {}), ("Deutsch", {"FORCED": "YES"}):
        assert states(ask(hls(tracks=[(alone[0], "de", alone[1])]), "video(); " + MASTER, lang="de")) == [("none", [])]


def test_arte_by_the_names_of_its_files():
    """What isn't «VO» there is only the signs, whatever its name says."""
    names = {"VF-FRA": "signs", "VO-FRA": "whole", "VF-MAL": "deaf"}
    for there, best in (list(names), "whole 0"), (["VF-FRA", "VF-MAL"], "deaf 0"):
        files = {CDN + "f/master.m3u8": master(*[media("Français", "fr", f"1_st_{n}.m3u8") for n in there])}
        for n in there:
            files[CDN + f"f/1_st_{n}.m3u8"] = f"#EXTM3U\n#EXTINF:600,\n1_st_{n}.vtt\n#EXT-X-ENDLIST"
            files[CDN + f"f/1_st_{n}.vtt"] = vtt(*lines_of(text=names[n] + " {}"))
        r = ask(files, "video(); " + MASTER, lang="fr", at="https://www.arte.tv/fr/videos/1-000-A/x/")
        assert [lines(a)[0][1] for a in r["answers"]] == [best]


@pytest.mark.parametrize("text", [
    lambda i, at: vtt((58.85, 61, f"line {i}")),                                        # from the start of each piece
    lambda i, at: vtt((58.85, 61, f"line {i}"), head=f"WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:{900000 + at * 90000}"),
    lambda i, at: vtt((at + 58.85, at + 61, f"line {i}"), head="WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000"),
    lambda i, at: vtt((at + 3658.85, at + 3661, f"line {i}"), head="WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:01:00:00.000"),
    lambda i, at: vtt((at + 58.85, at + 61, f"line {i}")).replace("\n", "\r\n")],
    ids=["per-piece", "mapped", "same-map", "local-map", "crlf"])
def test_the_times_are_the_films(text):
    assert lines(ask(hls(text=text), "video(); " + MASTER)["answers"][0]) == PIECES


def test_times_that_match_nothing_are_not_given():
    r = ask(hls(text=lambda i, at: vtt((at + 9058, at + 9061, "line"))), "video(); " + MASTER, asks=40)
    assert states(r) == ["failed"]


def test_adverts_in_the_middle_count_if_the_player_counts_them():
    ad = {CDN + "f/0/ad.vtt": "WEBVTT\n\n"}
    cut = "#EXT-X-DISCONTINUITY\n#EXTINF:30,\nad.vtt\n#EXT-X-DISCONTINUITY\n"

    def first(dur, by):
        files = hls(chunks=60, length=10, before=cut, text=lambda i, at: vtt((at + by + 1, at + by + 3, f"line {i}")))
        a = ask(files | ad, f"video({{duration: {dur}}}); " + MASTER)["answers"][0]
        assert len(lines(a)) == 60
        return lines(a)[0][0]
    assert first(600, 0) == 1                # it isn't counted
    assert first(630, 30) == 31              # it is
    assert first(630, 0) == 31               # it is, and the times start after it


def test_a_line_on_both_sides_of_a_cut_comes_once():
    def text(i, at):
        return vtt(*([(at, at + 2, f"cut {i}")] if i else []), (at + 9, at + 10, "x"), (at + 98, at + 100, f"cut {i + 1}"))
    a = ask(hls(text=text), "video(); " + MASTER)["answers"][0]
    got = [t for _, t in lines(a)]
    assert [got.count(f"cut {i}") for i in range(1, 6)] == [1] * 5 and got.count("x") == 6
    assert "00:01:38.000 --> 00:01:42.000\ncut 1" in a["text"]


@pytest.mark.parametrize("instead", [{"body": "<!DOCTYPE html><html><body>Too many requests</body></html>", "type": "text/html"},
                                     {"body": "Not found"}, {"body": "x", "type": "video/mp4"}, {"body": "", "status": 404}])
def test_an_error_page_in_the_place_of_a_piece(instead):
    r = ask(hls() | {CDN + "f/0/seg3.vtt?t=1": instead}, "video(); " + MASTER, asks=40)
    assert states(r) == ["failed"]


def test_an_empty_piece_is_only_silence():
    r = ask(hls() | {CDN + "f/0/seg3.vtt?t=1": ""}, "video(); " + MASTER)
    assert lines(r["answers"][0]) == PIECES[:3] + PIECES[4:]


def test_a_long_film_in_many_pieces_shows_what_it_has_read():
    """Two hours are hundreds of pieces, and some servers take their time. It starts
    where the person is, and says the lines it has while it reads the rest."""
    files = hls(chunks=60, length=10, text=lambda i, at: vtt((at + 1, at + 3, f"line {i}")))
    r = ask(files, "video({currentTime: 300}); " + MASTER, asks=100, slow=2000)
    asked = [int(u.split("seg")[1].split(".")[0]) for u in r["fetched"] if "seg" in u]
    assert asked[0] in range(26, 31) and sorted(asked) == list(range(60)) and r["most"] == 4
    one, *_, last = r["answers"]
    assert one["partial"] == "reading" and 3 <= len(lines(one)) < 40 and 301.0 in [t for t, _ in lines(one)]
    assert not last.get("partial") and len(lines(last)) == 60 and lines(last)[0] == (1.0, "English: 0")
    counts = [len(lines(a)) for a in r["answers"]]
    assert counts == sorted(set(counts)) and len(counts) < 10


@pytest.mark.parametrize("said,found", [(["What are you doing here?", "I don't know, I thought you would come.", "Then tell her that I won't go."], True),
                                        (["¿Qué estás haciendo aquí?", "No lo sé, pero todo esto es muy raro.", "Dile que ahora mi madre no está con los niños."], False)], ids=["ours", "another"])
def test_a_long_film_that_does_not_say_its_language_well(said, found):
    """French television calls its subtitles «qsm», which isn't a language. What is
    read of them says it, long before the end."""
    files = hls(chunks=60, length=10, tracks=[("2", "qsm", {})], text=lambda i, at: vtt(*[(at + k * 3, at + k * 3 + 2, said[k]) for k in range(3)]))
    r = ask(files, "video({currentTime: 300}); " + MASTER, asks=100, slow=2000)
    one, last = r["answers"][0], r["answers"][-1]
    if found:
        assert one["partial"] == "reading" and len(lines(one)) < 60 and not last.get("partial") and len(lines(last)) == 180
    else:
        assert states(r) == [("none", ["es"])]


def test_a_long_film_whose_last_piece_never_comes_keeps_the_rest():
    files = hls(chunks=60, length=10, text=lambda i, at: vtt((at + 1, at + 3, f"line {i}"))) | {CDN + "f/0/seg50.vtt?t=1": {"body": "x", "status": 500}}
    r = ask(files, "video(); " + MASTER, asks=160, slow=2000)
    assert r["answers"][-1]["state"] == "ok" and r["answers"][-1]["partial"] and len(lines(r["answers"][-1])) > 40


def test_a_missing_piece_is_not_kept_quiet():
    files = hls()
    files[CDN + "f/0/seg3.vtt?t=1"] = {"body": files[CDN + "f/0/seg3.vtt?t=1"], "fails": 1}
    r = ask(files, "video(); " + MASTER)
    assert states(r) == ["ok"] and lines(r["answers"][0]) == PIECES and r["fetched"].count(CDN + "f/0/seg0.vtt?t=1") == 1
    files[CDN + "f/0/seg3.vtt?t=1"]["fails"] = 99
    r = ask(files, "video(); " + MASTER, asks=40)
    assert states(r) == ["failed"] and r["fetched"].count(CDN + "f/0/seg3.vtt?t=1") == 3


@pytest.mark.parametrize("files", [
    hls(end=""), hls(head='#EXT-X-KEY:METHOD=AES-128,URI="k"\n'), hls(head='#EXT-X-MAP:URI="init.mp4"\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="k"\n'),
    hls(chunks=3100, length=1)], ids=["live", "encrypted", "encrypted mp4", "endless"])
def test_the_lists_that_cannot_be_read(files):
    r = ask(files, f"video({{duration: {3100 if len(files) > 3000 else 600}}}); {MASTER}", asks=40)
    assert states(r) == ["failed"] and not [u for u in r["fetched"] if "seg" in u or "init" in u]


def test_the_list_of_another_film_is_not_this_ones():
    """The next episode is asked for early, and an advert has its own."""
    files = hls("ad", chunks=1, length=20) | hls("f") | hls("next", length=106)
    r = ask(files, "video(); " + "".join(f"seen('{CDN}{n}/master.m3u8');" for n in ("ad", "f", "next")))
    assert [lines(a) for a in r["answers"]] == [PIECES]
    assert states(ask(hls("next", length=300), f"video(); seen('{CDN}next/master.m3u8')")) == [("none", [])]


def test_a_list_that_cannot_be_read_does_not_stop_the_others():
    """ARD: one of its lists comes back as a page with an error."""
    files = hls() | {CDN + "a.m3u8": {"body": "<html><body>Error</body></html>", "type": "text/html"}, CDN + "c.m3u8": {"body": "x", "status": 500}}
    r = ask(files, f"video(); seen('{CDN}a.m3u8'); seen('{CDN}b.m3u8'); seen('{CDN}c.m3u8'); " + MASTER, asks=60)
    assert states(r)[-1] == "ok"


def test_the_list_goes_before_the_part_the_browser_holds():
    r = ask(hls(), "const v = video(); texts(v, {language: 'en', held: talk(40), m: 'hidden'}); " + MASTER)
    assert [lines(a) for a in r["answers"]] == [PIECES]


def test_a_list_without_its_main_one():
    """Only the one with the pieces of the text was seen."""
    r = ask(hls(), f"video(); seen('{CDN}f/0/list.m3u8')", asks=40, lang="xx")
    assert states(r) == [("none", [])]
    files = {u.replace("f/0/", "f/en/"): t for u, t in hls().items()}
    assert states(ask(files, f"video(); seen('{CDN}f/en/list.m3u8')", asks=40)) == ["ok"]


def test_one_file_in_a_list_that_lies_about_how_long_it_is():
    files = {CDN + "f/master.m3u8": master(media("English", "en", "en.m3u8")),
             CDN + "f/en.m3u8": "#EXTM3U\n#EXTINF:10,\nen.vtt\n#EXT-X-ENDLIST", CDN + "f/en.vtt": WHOLE}
    assert lines(ask(files, "video(); " + MASTER)["answers"][0])[:2] == FIRST


def test_one_file_cut_by_bytes_is_read_once():
    files = {CDN + "f/master.m3u8": master(media("English", "en", "en.m3u8")),
             CDN + "f/en.m3u8": "#EXTM3U\n" + "".join(f"#EXTINF:100,\n#EXT-X-BYTERANGE:100@{i * 100}\nen.vtt\n" for i in range(6)) + "#EXT-X-ENDLIST",
             CDN + "f/en.vtt": WHOLE}
    r = ask(files, "video(); " + MASTER)
    assert len(lines(r["answers"][0])) == 60 and r["fetched"].count(CDN + "f/en.vtt") == 1


def test_a_list_that_was_moved():
    files = hls()
    files = {HOST + "play?id=1": {"body": files[CDN + "f/master.m3u8"], "final": CDN + "f/master.m3u8"}} | files
    r = ask(files, "video(); seen('play?id=1', {contentType: 'application/vnd.apple.mpegurl'})")
    assert states(r) == ["ok"]


def test_the_video_that_is_a_list_itself():
    assert states(ask(hls(), f"video({{currentSrc: '{CDN}f/master.m3u8'}})")) == ["ok"]


def test_a_live_programme():
    r = ask(hls(end=""), "texts(video({duration: Infinity}), {language: 'en', held: talk(40), m: 'hidden'}); " + MASTER, asks=40)
    assert states(r) == ["failed"]


# ---------- 2. the lists of the film: DASH ----------
def mpd(*sets, dur="PT10M", more="", period=""):
    return (f'<?xml version="1.0"?>\n<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="{dur}" {more}>\n<Period {period}>'
            '<AdaptationSet mimeType="video/mp4" contentType="video"><SegmentTemplate media="v$Number$.m4s" duration="4"/><Representation id="v" bandwidth="1"/></AdaptationSet>'
            + "".join(sets) + "</Period></MPD>")


def dash_text(inside, lang="en", attrs='mimeType="text/vtt"', rep="", before=""):
    return f'<AdaptationSet contentType="text" lang="{lang}" {attrs}>{before}<Representation id="t-{lang}" bandwidth="256" {rep}>{inside}</Representation></AdaptationSet>'


MPD = f"video(); seen('{CDN}f/a.mpd');"
CUT = {CDN + f"f/t-en/{i + 1:03d}.vtt": vtt((i * 100 + 58.85, i * 100 + 61, f"English: {i}")) for i in range(6)}


def test_dash_with_a_whole_file():
    files = {CDN + "f/a.mpd": mpd(dash_text("<BaseURL>fr.vtt</BaseURL>", "fr"), dash_text("<BaseURL>subs/en.vtt?a=1&amp;b=2</BaseURL>")),
             CDN + "f/subs/en.vtt?a=1&b=2": WHOLE}
    r = ask(files, MPD)
    assert lines(r["answers"][0])[:2] == FIRST and len(r["fetched"]) == 2
    assert states(ask(files, MPD, lang="ca")) == [("none", ["en", "fr"])]


@pytest.mark.parametrize("cut", [
    '<SegmentTemplate media="$RepresentationID$/$Number%03d$.vtt" duration="9000000" timescale="90000" startNumber="1"/>',
    '<SegmentTemplate media="$RepresentationID$/$Number%03d$.vtt" timescale="1000"><SegmentTimeline><S t="0" d="100000" r="3"/><S d="100000" r="1"/></SegmentTimeline></SegmentTemplate>',
    '<SegmentTemplate media="$RepresentationID$/$Number%03d$.vtt" timescale="1000"><SegmentTimeline><S t="0" d="100000" r="-1"/></SegmentTimeline></SegmentTemplate>',
    '<SegmentList duration="100">' + "".join(f'<SegmentURL media="t-en/{i + 1:03d}.vtt"/>' for i in range(6)) + "</SegmentList>"],
    ids=["numbers", "timeline", "timeline to the end", "list"])
def test_dash_in_pieces(cut):
    for where in ({"inside": cut}, {"inside": "", "before": cut}):
        assert lines(ask({CDN + "f/a.mpd": mpd(dash_text(**where))} | CUT, MPD)["answers"][0]) == PIECES


def test_dash_in_pieces_of_ttml_by_their_time():
    """The dash.js sample: TTML, with nothing but the list to go by."""
    files = {CDN + f"f/{i * 100}.ttml": ttml([(i * 100 + 58.85, i * 100 + 61, f"English: {i}")]) for i in range(6)}
    cut = '<SegmentTemplate media="$Time$.ttml"><SegmentTimeline><S t="0" d="100" r="5"/></SegmentTimeline></SegmentTemplate>'
    r = ask({CDN + "f/a.mpd": mpd(dash_text(cut, attrs='mimeType="application/ttml+xml"'))} | files, MPD)
    assert lines(r["answers"][0]) == PIECES


def test_dash_in_two_periods():
    one = dash_text('<SegmentTemplate media="$RepresentationID$/$Number%03d$.vtt" duration="100" startNumber="1"/>')
    two = dash_text('<SegmentTemplate media="$RepresentationID$/$Number%03d$.vtt" duration="100" startNumber="4"/>')
    files = {CDN + "f/a.mpd": mpd(one, "</Period><Period>", two, period='duration="PT300S"')} | CUT
    assert lines(ask(files, MPD)["answers"][0]) == PIECES


@pytest.mark.parametrize("track,state", [
    (dash_text("<BaseURL>t.mp4</BaseURL>", attrs='mimeType="application/mp4" codecs="wvtt"', before='<ContentProtection schemeIdUri="x"/>'), "failed"),
    (dash_text("<BaseURL>t.mp4</BaseURL>", attrs='mimeType="application/mp4" codecs="stpp.ttml.im1i"'), "pictures"),
    (dash_text('<BaseURL>t.vtt</BaseURL></Representation><Representation>', before='<Role schemeIdUri="x" value="forced-subtitle"/>'), ("none", []))],
    ids=["encrypted", "pictures", "forced"])
def test_the_dash_tracks_that_cannot_be_read(track, state):
    r = ask({CDN + "f/a.mpd": mpd(track)}, MPD, asks=40)
    assert states(r) == [state] and r["fetched"] == [CDN + "f/a.mpd"]


# ---------- text inside mp4 files (ISO 14496-30) ----------
def atom(name, *inside):
    body = b"".join(x if isinstance(x, bytes) else x.encode() for x in inside)
    return struct.pack(">I4s", len(body) + 8, name.encode()) + body


def fragment(samples, start, *, wide=False, sizes=True):
    """A moof with its mdat: samples is [(how long, bytes)], in units of its scale."""
    data = b"".join(b for _, b in samples)
    flags = 0x000001 | 0x000100 | (0x000200 if sizes else 0)

    def moof(at):
        rows = b"".join(struct.pack(">I", d) + (struct.pack(">I", len(b)) if sizes else b"") for d, b in samples)
        tfhd = struct.pack(">II", 0x020000 | (0 if sizes else 0x10), 1) + (b"" if sizes else struct.pack(">I", len(samples[0][1])))
        tfdt = struct.pack(">IQ", 1 << 24, start) if wide else struct.pack(">II", 0, start)
        return atom("moof", atom("mfhd", bytes(8)), atom("traf", atom("tfhd", tfhd), atom("tfdt", tfdt),
                    atom("trun", struct.pack(">IIi", flags, len(samples), at), rows)))
    return moof(len(moof(0)) + 8) + atom("mdat", data)


def moov(scale, wide=False):
    mdhd = struct.pack(">IQQIQI", 1 << 24, 0, 0, scale, 0, 0) if wide else struct.pack(">IIIIII", 0, 0, 0, scale, 0, 0)
    return atom("ftyp", "iso6", bytes(4)) + atom("moov", atom("mvhd", bytes(100)), atom("trak", atom("tkhd", bytes(84)), atom("mdia", atom("mdhd", mdhd))))


def wvtt(cues, start, end, scale=1000, **o):
    """The lines of a stretch: one box each, and an empty one for the silences."""
    samples, at = [], start
    for a, b, text in cues:
        if a > at:
            samples.append((round((a - at) * scale), atom("vtte")))
        samples.append((round((b - a) * scale), atom("vttc", atom("iden", "7"), atom("sttg", "line:90%"), atom("payl", text))))
        at = b
    return fragment([*samples, *([(round((end - at) * scale), atom("vtte"))] if end > at else [])], round(start * scale), **o)


def raw(b):
    return {"bytes": list(b), "type": "video/mp4"}               # what most servers say of them


def in_mp4(kind, **o):
    def piece(i):
        at = i * 100
        cue = [(at + 58.85, at + 61, f"English: {i}")]
        return atom("styp", "msdh", bytes(4)) + (wvtt(cue, at, at + 100, **o) if kind == "wvtt" else fragment([(100000, ttml(cue).encode())], at * 1000, **o))
    return piece


NUMBERS = '<SegmentTemplate media="$Number%03d$.m4s" initialization="init.mp4" duration="100" startNumber="0"/>'


@pytest.mark.parametrize("kind,codecs", [("wvtt", "wvtt"), ("stpp", "stpp"), ("stpp", "stpp.ttml.im1t")])
@pytest.mark.parametrize("o", [{}, {"wide": True}], ids=["short", "long"])
def test_dash_with_the_text_inside_mp4_files(kind, codecs, o):
    files = {CDN + "f/a.mpd": mpd(dash_text(NUMBERS, attrs=f'mimeType="application/mp4" codecs="{codecs}"'))}
    files |= {CDN + f"f/{i:03d}.m4s": raw(in_mp4(kind, **o)(i)) for i in range(6)}
    r = ask(files, MPD)
    assert states(r) == ["ok"] and lines(r["answers"][0]) == PIECES and not r["answers"][0].get("partial")


def test_the_text_inside_an_mp4_with_its_sizes_in_one_place():
    """Every sample as long as the first: only the head of the piece says it."""
    files = {CDN + "f/a.mpd": mpd(dash_text(NUMBERS, attrs='mimeType="application/mp4" codecs="stpp"'))}
    files |= {CDN + f"f/{i:03d}.m4s": raw(in_mp4("stpp", sizes=False)(i)) for i in range(6)}
    assert lines(ask(files, MPD)["answers"][0]) == PIECES


@pytest.mark.parametrize("wide", [False, True])
@pytest.mark.parametrize("kind", ["wvtt", "stpp"])
def test_dash_with_one_mp4_for_the_whole_film(kind, wide):
    whole = moov(1000, wide) + atom("sidx", bytes(40)) + b"".join(in_mp4(kind)(i) for i in range(6))
    files = {CDN + "f/a.mpd": mpd(dash_text("<BaseURL>t.mp4</BaseURL><SegmentBase indexRange='1-2'/>", attrs=f'mimeType="application/mp4" codecs="{kind}"')),
             CDN + "f/t.mp4": raw(whole)}
    assert lines(ask(files, MPD)["answers"][0]) == PIECES


@pytest.mark.parametrize("kind", ["wvtt", "stpp"])
def test_hls_with_the_text_inside_mp4_files(kind):
    files = hls(head='#EXT-X-MAP:URI="init.mp4"\n')
    files |= {CDN + f"f/0/seg{i}.vtt?t=1": raw(in_mp4(kind)(i)) for i in range(6)}
    r = ask(files, "video(); " + MASTER)
    assert states(r) == ["ok"] and lines(r["answers"][0]) == PIECES


def test_the_clock_of_a_recorded_programme():
    """What was live keeps the hour it was on: the list says where it starts to count."""
    late = 40000
    cut = f'<SegmentTemplate media="$Number$.m4s" timescale="1000" presentationTimeOffset="{late * 1000}" duration="100000" startNumber="0"/>'
    files = {CDN + "f/a.mpd": mpd(dash_text(cut, attrs='mimeType="application/mp4" codecs="stpp"'))}
    files |= {CDN + f"f/{i}.m4s": raw(fragment([(100000, ttml([(late + i * 100 + 58.85, late + i * 100 + 61, f"English: {i}")]).encode())], (late + i * 100) * 1000)) for i in range(6)}
    assert lines(ask(files, MPD)["answers"][0]) == PIECES


GOOD = in_mp4("wvtt")(3)


@pytest.mark.parametrize("bad", [GOOD[:-9], GOOD[:60], GOOD.replace(b"trun", b"trux"), GOOD.replace(b"tfhd", b"tfhx"), b"\0\0\0\1styp" + b"\xff" * 90,
                                 atom("styp") + struct.pack(">I4s", 0xffffffff, b"moof"), atom("styp") + atom("moof", atom("traf", atom("tfhd", bytes(8)),
                                 atom("trun", struct.pack(">II", 0, 0xffffffff)))), atom("styp") + b"\0\0\0\0"],
                         ids=["cut", "cut in the head", "no table", "no head", "huge", "longer than it is", "endless table", "nothing"])
def test_hostile_mp4_files(bad):
    files = {CDN + "f/a.mpd": mpd(dash_text(NUMBERS, attrs='mimeType="application/mp4" codecs="wvtt"'))}
    files |= {CDN + f"f/{i:03d}.m4s": raw(in_mp4("wvtt")(i) if i != 3 else bad) for i in range(6)}
    r = ask(files, MPD, asks=40)
    assert states(r) == ["failed"] and r["took"] < 8000


def test_an_mp4_that_is_not_text_is_not_kept():
    """Its list says it is text, and it is the picture."""
    files = {CDN + "f/a.mpd": mpd(dash_text(NUMBERS, attrs='mimeType="application/mp4" codecs="wvtt"'))}
    files |= {CDN + f"f/{i:03d}.m4s": raw(fragment([(100000, bytes(range(256)) * 20)], i * 100000)) for i in range(6)}
    assert states(ask(files, MPD, asks=40)) == ["failed"]


def test_dash_live():
    r = ask({CDN + "f/a.mpd": mpd(dash_text("<BaseURL>en.vtt</BaseURL>")).replace('"static"', '"dynamic"')}, MPD, asks=40)
    assert states(r) == ["failed"]


@pytest.mark.parametrize("bad", [
    '<SegmentTemplate media="$Number$.vtt" duration="0"/>', '<SegmentTemplate media="$Number$.vtt" duration="0.00001"/>', "<SegmentTemplate/>",
    '<SegmentTemplate media="$Time$.vtt"><SegmentTimeline><S d="0" r="-1"/></SegmentTimeline></SegmentTemplate>',
    '<SegmentTemplate media="$Time$.vtt"><SegmentTimeline><S d="1" r="999999999"/></SegmentTimeline></SegmentTemplate>',
    '<SegmentTemplate media="$Number%099d$.vtt" duration="100"/>', "<BaseURL>http://[</BaseURL>"])
def test_hostile_lists_do_not_hang_the_page(bad):
    r = ask({CDN + "f/a.mpd": mpd(dash_text(bad))}, MPD, asks=40)
    assert states(r) in ([("none", [])], ["failed"]) and len(r["fetched"]) < 30


def test_pictures_in_a_file():
    body = '<tt xmlns="http://www.w3.org/ns/ttml"><body><div begin="1s" end="2s" smpte:backgroundImage="#a"><p begin="1s" end="2s"/></div></body></tt>'
    r = ask({HOST + "en.ttml": body}, "track(video(), 'en.ttml', {srclang: 'en'})", asks=40)
    assert states(r) == ["pictures"]


# ---------- 1. the players that keep their own list ----------
def test_video_js():
    setup = """const at = new El('div', {class: 'video-js'}); body.add(at); page.v = video({}, at);
               const other = new El('div'); body.add(other);
               const some = (...f) => () => Object.assign({length: f.length}, f);
               window.videojs = { getPlayers: () => ({ gone: null, b: { el: () => other, remoteTextTracks: some({src: '/no.vtt', language: 'en'}) },
                 a: { el: () => at, remoteTextTracks: some({src: '/t.vtt', kind: 'metadata', label: 'thumbnails'}, {src: '/en.vtt', language: 'en', label: 'English', kind: 'captions'}) } }) };"""
    r = ask({HOST + "en.vtt": WHOLE}, setup)
    assert states(r) == ["ok"] and r["fetched"] == [HOST + "en.vtt"]


# In Chrome, Video.js doesn't use the browser's tracks but its own, and that is where it
# leaves the captions that come inside the picture (NASA+ and many news sites). They show
# their lines when they are off, and touching their mode makes the player load things.
VJS = """const at = new El('div', {class: 'video-js'}); body.add(at); page.v = video({}, at);
         const some = (...f) => () => Object.assign({length: f.length}, f);
         const own = (o) => Object.defineProperty({kind: 'captions', language: 'CC1', label: 'CC1', src: '', cues: [], ...o}, 'mode',
           {get: () => 'disabled', set: () => { page.touched = true; throw new Error('hands off'); }});
         const data = own({kind: 'metadata', language: '', label: 'segment-metadata', cues: [cue(0, 600, '{\"uri\": 1}')]});
         page.t = own({cues: talk(%s).map((c) => ({...c, text: `And this is what they said about it, ${c.text}`}))});
         const player = { el: () => at, remoteTextTracks: some(), textTracks: some(data, page.t, own({language: 'CC3', label: 'CC3'})) };
         %s"""


@pytest.mark.parametrize("where", ["window.videojs = { getPlayers: () => ({ a: player }) };", "at.player = player;", "page.v.player = player; at.player = player;"],
                         ids=["library", "its box", "twice"])
def test_the_captions_video_js_keeps(where):
    r = ask({}, VJS % (600, where), asks=60)
    assert states(r) == ["ok"] and len(lines(r["answers"][0])) == 60 and not r["answers"][0].get("partial")
    r = ask({}, VJS % (40, where), asks=60)
    assert states(r) == ["ok"] and len(lines(r["answers"][0])) == 4 and r["answers"][0]["partial"] is True


def test_the_captions_video_js_keeps_grow_with_the_film():
    grow = "page.t.cues = talk(Math.min(600, 40 + i * 10)).map((c) => ({...c, text: `And this is what they said about it, ${c.text}`}))"
    r = ask({}, VJS % (40, "at.player = player;"), asks=90, each=grow)
    assert r["answers"][0]["partial"] is True and len(lines(r["answers"][-1])) == 60 and not r["answers"][-1].get("partial")


def test_the_files_of_a_video_js_that_is_not_at_hand():
    setup = VJS % (0, "player.remoteTextTracks = some({src: '/en.vtt', language: 'en', label: 'English', kind: 'captions'}); at.player = player;")
    r = ask({HOST + "en.vtt": WHOLE}, setup)
    assert states(r) == ["ok"] and r["fetched"] == [HOST + "en.vtt"]


JW = """const host = new El('play-av'); body.add(host); const at = new El('div', {class: 'jwplayer jw-state', id: 'jw1'}); host.shadow().add(at);
        page.v = video({}, at);
        window.jwplayer = (id) => (id === undefined || id === 'jw1' ? { getPlaylistItem: () => (%s) } : {});"""


def test_jw_player_inside_a_shadow_root():
    """archive.org"""
    item = {"file": "/v.mp4", "tracks": [{"file": "/s.vtt", "kind": "thumbnails"}, {"file": "//x.example/en.vtt", "label": "English", "kind": "captions"},
                                         {"file": "/fr.vtt", "label": "Français", "kind": "captions"}]}
    r = ask({HOST + "en.vtt": WHOLE}, JW % json.dumps(item))
    assert states(r) == ["ok"] and r["fetched"] == [HOST + "en.vtt"]
    assert states(ask({}, JW % json.dumps(item), lang="de")) == [("none", ["en", "fr"])]


def test_the_list_jw_player_says():
    item = {"sources": [{"file": "/v.mp4"}, {"file": CDN + "f/master.m3u8"}], "tracks": []}
    assert states(ask(hls(), JW % json.dumps(item))) == ["ok"]


@pytest.mark.parametrize("odd", ["window.jwplayer = () => { throw 1; }", "window.jwplayer = () => null", "window.jwplayer = 5; window.videojs = 5",
                                 "window.videojs = { getPlayers() { throw 1; } }", "window.videojs = { players: { a: {}, b: 5 } }", "at.player = 5",
                                 "at.player = { remoteTextTracks() { throw 1; }, textTracks() { throw 1; } }"])
def test_a_player_that_fails_is_not_the_end(odd):
    setup = "const at = new El('div', {class: 'jwplayer', id: 'x'}); body.add(at); track(video({}, at), 'en.vtt', {srclang: 'en'}); " + odd
    assert states(ask({HOST + "en.vtt": WHOLE}, setup)) == ["ok"]


# ---------- ok.ru ----------
def okru(meta, *, more=None, inside=True):
    options = json.dumps({"flashvars": {"metadata": meta, "metadataUrl": "https://ok.ru/dk?cmd=videoPlayerMetadata&mid=1"}} | (more or {}))
    return (f"const at = new El('div', {{'data-module': 'OKVideo', 'data-options': {json.dumps(options)}}}); body.add(at);"
            "body.add(new El('div', {'data-options': '{'}), new El('div', {'data-options': '{\"a\":1}'}));"
            f"page.v = video({{}}, {'at' if inside else 'body'});")


SUBS = [{"url": "//vd1.okcdn.example/?id=1&type=5", "language": "en"}, {"url": "https://vd1.okcdn.example/?id=2", "language": "ru"}]


@pytest.mark.parametrize("at", ["https://ok.ru/video/123", "https://ok.ru/videoembed/123", "https://www.ok.ru/video/123", "https://odnoklassniki.ru/video/123"])
@pytest.mark.parametrize("wrap", [json.dumps, lambda x: x], ids=["text", "object"])
def test_ok_ru(at, wrap):
    meta = {"movie": {"duration": 600, "subtitleTracks": SUBS}}
    r = ask({"https://vd1.okcdn.example/?id=1&type=5": WHOLE}, okru(wrap(meta)), at=at)
    assert states(r) == ["ok"] and len(r["fetched"]) == 1
    assert states(ask({}, okru(wrap(meta)), at=at, lang="es")) == [("none", ["en", "ru"])]


@pytest.mark.parametrize("setup", [
    okru({"movie": {"duration": 600}}), okru({"movie": {"subtitleTracks": None}}), okru("{"), okru(None), "video()",
    okru({"movie": {"duration": 600, "subtitleTracks": SUBS}}, more={"isExternalPlayer": True, "url": "https://y.example"}),
    okru({"movie": {"duration": 90, "subtitleTracks": SUBS}}, inside=False)],                  # another one of the page
    ids=["no tracks", "null", "broken", "no metadata", "no box", "external", "another film"])
def test_ok_ru_without_subtitles_says_so_soon(setup):
    """Most of its films have none: the overlay can then offer to transcribe. And its
    metadata is never asked for: the site stops answering if it is asked often."""
    r = ask({}, setup, at="https://ok.ru/video/123", asks=9)
    assert states(r) == [("none", [])] and r["fetched"] == []
    assert states(ask({}, setup, at="https://ok.ru/video/123", asks=5)) == []


def test_ok_ru_with_the_player_out_of_its_box():
    meta = {"movie": {"duration": "600", "subtitleTracks": SUBS}}
    r = ask({"https://vd1.okcdn.example/?id=1&type=5": WHOLE}, okru(meta, inside=False), at="https://ok.ru/video/123")
    assert states(r) == ["ok"]


def test_the_data_of_ok_ru_is_only_read_there():
    assert states(ask({}, okru({"movie": {"duration": 600, "subtitleTracks": SUBS}}), at="https://notok.ru/video/123")) == [("none", [])]


# ---------- TED ----------
def ted(url, route="/talks/[...slug]"):
    data = {"route": route, "components": {"/talks/[...slug]": {"props": {"pageProps": {"videoData": {"hlsUrl": url}}}}}}
    return f"video(); window.next = {{router: {json.dumps(data)}}};"


TED = "https://www.ted.com/talks/a_talk"


def test_ted_from_one_talk_to_the_next():
    """Chrome had already forgotten what the page asked for: only the lines drawn since the
    click were found, 12 of 312."""
    r = ask(hls(), ted(CDN + "f/master.m3u8"), at=TED)
    assert states(r) == ["ok"] and lines(r["answers"][0]) == PIECES
    assert states(ask(hls(), ted(CDN + "f/master.m3u8"), at=TED, lang="fr")) == [("none", ["en"])]


@pytest.mark.parametrize("setup", ["video();", "video(); window.next = {};", ted(None), ted(CDN + "f/master.m3u8", route="/"),
                                   ted(CDN + "other/master.m3u8")], ids=["nothing", "no router", "no list", "another page", "another talk"])
def test_ted_when_its_page_does_not_say_it(setup):
    """The rest still counts: here, what the page has asked for."""
    files = {**hls(), **hls("other", chunks=2)}
    assert states(ask(files, setup, at=TED)) == [("none", [])]
    assert lines(ask(files, setup + MASTER, at=TED)["answers"][0]) == PIECES


def test_the_data_of_ted_is_only_read_there():
    assert states(ask(hls(), ted(CDN + "f/master.m3u8"), at="https://notted.com/talks/a_talk")) == [("none", [])]


# ---------- YouTube ----------
def heard_by_youtube(lang, kind=""):
    return f"https://www.youtube.com/api/timedtext?v=x&hl=es&lang={lang}&kind={kind}&fmt=json3"


def youtube(on="", has=("fr/asr",), answers=True, asleep=False):
    """Its player as it was on 26 Dec 2026: it has loaded its subtitles before the click,
    and has emptied the list of what the page asked for. on: the ones it shows.
    asleep: with the subtitles off, its part that knows about them isn't loaded, and
    only what the page was made with says which ones there are. "deaf": nor that."""
    tracks = [{"languageCode": x.split("/")[0], "kind": x.split("/")[1]} for x in has]
    return f"""const at = new El('div', {{class: 'html5-video-player'}}), all = {json.dumps(tracks)}; body.add(at);
      page.v = video({{}}, at); page.calls = []; let on = all.find((t) => t.languageCode + '/' + t.kind === '{on}');
      const load = (t) => {{ if ({json.dumps(answers)}) later(() => seen('https://www.youtube.com/api/timedtext?v=x&hl=es&lang=' + t.languageCode
        + '&kind=' + t.kind + '&fmt=json3', {{initiatorType: 'xmlhttprequest'}}), 300); }};
      page.asleep = {json.dumps(bool(asleep))};
      at.getOption = (_, name, how) => (page.asleep ? undefined : name === 'track' ? on || {{}} : how && how.includeAsr ? all : all.filter((t) => t.kind !== 'asr'));
      if ({json.dumps(asleep != "deaf")}) at.getPlayerResponse = () => ({{ captions: {{ playerCaptionsTracklistRenderer: {{ captionTracks: all }} }} }});
      at.loadModule = (name) => {{ page.calls.push('load ' + name); if ({json.dumps(asleep != "deaf")}) later(() => {{ page.asleep = false; }}, 1200); }};
      at.setOption = (_, name, x) => {{ page.calls.push(name === 'reload' ? name : x.languageCode ? x.languageCode + '/' + x.kind : 'off');
        if (name === 'track') on = x.languageCode ? x : null; if (on) load(on); }};"""


ROLLING = json.dumps({"events": [{"tStartMs": 0, "dDurationMs": 600000, "id": 1}] + [
    {"tStartMs": i * 2000, "dDurationMs": 4000, "segs": [{"utf8": "je"}, {"utf8": f" suis là {i}", "tOffsetMs": 300}]} for i in range(300)]})
TUBE = {"at": "https://www.youtube.com/watch?v=x", "lang": "fr"}


def test_youtube_is_asked_to_load_them_again():
    """Without that, only the lines seen on the screen are left, and those come late."""
    r = ask({heard_by_youtube("fr", "asr"): ROLLING}, youtube(on="fr/asr"), **TUBE)
    assert states(r) == ["ok"] and "partial" not in r["answers"][0] and r["calls"] == ["reload"]
    got = subs.parse_subtitles(r["answers"][0]["text"])
    assert len(got) == 300 and all(s["end"] - s["start"] == pytest.approx(2) for s in got[:-1])      # one at a time


@pytest.mark.parametrize("on,back", [("", "off"), ("es/asr", "es/asr")], ids=["they were off", "others were on"])
def test_youtube_goes_back_to_how_it_was(on, back):
    r = ask({heard_by_youtube("fr"): ROLLING}, youtube(on=on, has=("es/asr", "fr/asr", "fr/")), **TUBE)
    assert states(r) == ["ok"]
    assert r["calls"] == ["fr/", back]                    # the ones a person wrote go first


def test_youtube_without_that_language_is_left_alone():
    r = ask({}, youtube(on="es/asr", has=("es/asr", "en/")), **TUBE)
    assert r["calls"] == [] and states(r) == [("none", ["en", "es"])]


def test_youtube_that_does_not_answer_is_asked_once():
    r = ask({}, youtube(has=("fr/asr",), answers=False), asks=60, **TUBE)
    assert r["calls"] == ["fr/asr", "off"]
    (a,) = r["answers"]                                  # it has them: it isn't said that there are none
    assert (a["state"], a["has"]) == ("failed", True)


def test_youtube_with_its_subtitles_off():
    """The click came before they were ever on: the player didn't know its own list yet,
    and «there are none in English» was said of a video that had them."""
    r = ask({heard_by_youtube("fr", "asr"): ROLLING}, youtube(asleep=True), **TUBE)
    assert states(r) == ["ok"] and "partial" not in r["answers"][0]
    assert r["calls"] == ["load captions", "fr/asr", "off"]


def test_youtube_with_its_subtitles_off_and_without_that_language():
    r = ask({}, youtube(asleep=True, has=("es/asr", "en/")), **TUBE)
    assert r["calls"] == [] and states(r) == [("none", ["en", "es"])]


def test_youtube_when_its_subtitles_are_turned_on_later():
    r = ask({heard_by_youtube("fr", "asr"): ROLLING}, youtube(asleep="deaf"), asks=50, then={"30": "page.asleep = false"}, **TUBE)
    assert states(r) == [("none", []), "ok"]


def test_the_language_of_the_page_is_not_the_one_of_its_subtitles():
    """`hl` is the language the page is in: this one says it before `lang`."""
    said = json.dumps({"events": [{"tStartMs": i * 2000, "dDurationMs": 1900, "segs": [{"utf8": f"hej {i}"}]} for i in range(300)]})
    r = ask({heard_by_youtube("sv"): said}, youtube(on="sv/", has=("sv/",)), at=TUBE["at"], lang="sv")
    assert states(r) == ["ok"]


@pytest.mark.parametrize("lang,said", [("ru", "Что ты здесь делаешь?|Я не знаю, мы думали, ты придёшь."), ("uk", "Що ти тут робиш?|Я не знаю, її немає."),
                                       ("ja", "ここで何をしているの？|わからない、来ると思った。"), ("zh", "你在这里做什么？|我不知道，我以为你会来。"),
                                       ("ko", "여기서 뭐 하고 있어?|모르겠어, 네가 올 줄 알았어."), ("", "Τι κάνεις εδώ;|Δεν ξέρω.")])
def test_the_language_by_its_letters(lang, said):
    said = said.split("|")
    r = ask({HOST + "1.vtt": vtt(*[(k * 5, k * 5 + 3, said[k % 2]) for k in range(120)])}, "video(); seen('1.vtt')", lang="xx")
    assert states(r) == [("none", [lang] if lang else [])]


# ---------- 5. the lines as they show on the page ----------
SAID = ["What are you doing here?", "I don't know, I thought\nyou would come.", "My mother says it is not true.", "Then tell her that I won't go.",
        "We have to leave before the others.", "Have you seen the keys?", "They are on the table.", "Thanks. See you in the morning.",
        "This can't go on like this.", "It is what it is."]
DICHO = ["¿Qué haces aquí?", "No lo sé, pensaba que vendrías.", "Mi madre dice que no es verdad.", "Pues dile que no quiero ir.",
         "Tenemos que salir antes que los demás.", "¿Has visto las llaves?", "Están en la mesa, como siempre.", "Gracias. Nos vemos por la mañana.",
         "Esto no puede seguir así.", "Es lo que hay."]
# a player that draws its own lines: a new one every 4 s, for 3 s
SCREEN = """const at = new El('div', {class: 'player'}, [0, 0, 1280, 760]); body.add(at); page.v = video({currentTime: 0}, at);
            const over = new El('div', {class: 'layer'}, [0, 0, 1280, 720]); at.add(over); page.at = at; page.over = over;
            page.el = new El('div', %s, %s); over.add(page.el); page.said = %s;"""
EACH = "page.v.currentTime = i / 2; if (i % 8 === 0) say(page.el, page.said[i / 8 % page.said.length]); if (i % 8 === 6) say(page.el, '');"


def screen(attrs="{class: 'x9-subtitles'}", said=SAID, rect=(440, 620, 400, 60)):
    return SCREEN % (attrs, json.dumps(rect), json.dumps(said))


@pytest.mark.parametrize("attrs,most", [("{class: 'x9-subtitles'}", 5), ("{}", 8)], ids=["called so", "without a name"])
def test_the_lines_a_player_draws(attrs, most):
    r = ask({}, screen(attrs), each=EACH, asks=80)
    assert states(r)[0] == ("none", [])                  # until there are enough to know
    parts = r["answers"][1:]
    assert parts and all(a["state"] == "ok" and a["partial"] is True and "partial" in a["label"] for a in parts)
    assert len({a["key"] for a in parts}) == len(parts) <= 5
    counts = [len(lines(a)) for a in parts]
    assert counts == sorted(set(counts)) and counts[0] <= most
    first = SAID.index(lines(parts[0])[0][1].replace("thought you", "thought\nyou"))
    assert first <= 1                                    # the first may show before anyone is looking
    assert lines(parts[-1]) == [(4.0 * k, SAID[k].replace("\n", " ")) for k in range(first, first + counts[-1])]


def test_a_file_is_better_than_the_lines_on_the_screen():
    r = ask({HOST + "en.vtt": WHOLE}, screen(), each=EACH, asks=80, then={"60": "track(page.v, 'en.vtt', {srclang: 'en'})"})
    assert r["answers"][-1].get("partial") is None and len(lines(r["answers"][-1])) == 60


# Its lines are read from a file, and the player goes on drawing them in a box of its own
FILE = "track(page.v, 'en.vtt', {srclang: 'en'});"
OWN = vtt(*[(4 * k, 4 * k + 3, SAID[k % 10]) for k in range(150)])


def test_the_line_a_player_draws_is_found_to_hide_it():
    """It has no name that says so: it is known by what it says (27 Dec 2026, a page where
    its line and ours were both there)."""
    r = ask({HOST + "en.vtt": OWN}, screen("{class: 'x9'}") + FILE, each=EACH, asks=24)
    assert [a.get("partial") for a in r["answers"]] == [None] and r["hidden"] == ["x9"]
    # with the bars its file has, and a row at a time
    odd = [s.replace("\n", "|") for s in SAID]
    r = ask({HOST + "en.vtt": OWN.replace("thought\nyou", "thought|you")}, screen("{class: 'x9'}", odd) + FILE, each=EACH, asks=24)
    assert r["hidden"] == ["x9"]


def test_the_line_that_was_already_there_is_hidden_too():
    r = ask({HOST + "en.vtt": OWN}, screen("{class: 'x9'}") + "page.el.own = page.said[3]; page.v.paused = true;" + FILE, asks=8)
    assert r["hidden"] == ["x9"]
    # also if the file comes when it was already looking at the screen
    r = ask({HOST + "en.vtt": OWN}, screen("{class: 'x9'}"), asks=60, then={"30": "say(page.el, page.said[3])", "40": FILE})
    assert r["answers"][-1]["state"] == "ok" and r["hidden"] == ["x9"]


@pytest.mark.parametrize("place", ["page.over", "page.at"], ids=["in a layer", "next to the video"])
def test_a_box_that_is_new_with_each_line_is_hidden_from_the_first(place):
    """As React does: the one before is gone. A long film has more than a thousand. Next to
    the video, what changes is what holds the video (28 Dec 2026, a player with a row for
    each speaker: both lines were there, its own and ours)."""
    each = """page.v.currentTime = i / 2; const n = Math.floor(i / 2);
      if (i % 2 === 0) { const el = new El('div', {class: 'z' }, [440, 620, 400, 60]); el.add(new El('span', {}, [440, 620, 400, 60])); el.kids[0].own = page.said[n % 10]; put(PLACE, el); page.el = el; }
      else page.el.drop();
      (page.notes = page.notes || []).push(i % 2 ? null : [page.el, ...page.el.kids].some((x) => 'data-linguaminer-line' in x.attrs));""".replace("PLACE", place)
    setup = screen("{class: 'x9'}") + "page.el.drop();" + FILE
    r = ask({HOST + "en.vtt": OWN}, setup, each=each, asks=240)
    marks = [x for x in r["notes"] if x is not None]
    assert len(marks) == 120 and marks[10:] == [True] * 110


def test_only_the_line_is_hidden_and_not_the_layer_it_is_in():
    """The controls may show later on in that same layer. Its background goes with it."""
    setup = screen("{class: 'line'}") + """page.el.drop(); const wide = new El('div', {class: 'wide'}, [0, 600, 1280, 100]), back = new El('div', {class: 'back'}, [420, 610, 440, 80]);
      page.over.add(wide.add(back.add(page.el)));""" + FILE
    assert ask({HOST + "en.vtt": OWN}, setup, each=EACH, asks=24)["hidden"] == ["back"]
    # in a component of its own, where a style of the page has no say: all of it
    setup = screen("{class: 'line'}") + "page.el.drop(); const own = new El('my-lines', {class: 'own'}, [0, 0, 1280, 720]); page.over.add(own); own.shadow().add(page.el);" + FILE
    assert ask({HOST + "en.vtt": OWN}, setup, each=EACH, asks=24)["hidden"] == ["own"]


def test_how_its_letters_look_is_not_what_it_is():
    """TED's line has the letter spacing of its titles, by name, and was taken for one: its
    line and ours were both there (28 Dec 2026)."""
    ted = "{class: 'body1 md:tracking-tui-compact-title'}"
    assert ask({HOST + "en.vtt": OWN}, screen(ted) + FILE, each=EACH, asks=24)["hidden"] == ["body1 md:tracking-tui-compact-title"]
    real = "{class: 'tracking-wide video-title'}"
    assert ask({HOST + "en.vtt": OWN}, screen(real) + FILE, each=EACH, asks=24)["hidden"] == []


@pytest.mark.parametrize("said,hidden", [(SAID, ["x9"]), (DICHO, []), (["Film: the second part"], [])], ids=["a line", "not read", "title"])
def test_a_line_of_the_film_in_a_layer_with_another_name(said, hidden):
    """Among the controls, say: by its name it was left there, under ours (28 Dec 2026)."""
    setup = screen("{class: 'x9'}", said).replace("{class: 'layer'}", "{class: 'controls-layer'}")
    assert ask({HOST + "en.vtt": OWN}, setup + FILE, each=EACH, asks=80)["hidden"] == hidden
    # what is called so itself is not one, whatever it says
    assert ask({HOST + "en.vtt": OWN}, screen("{class: 'video-title'}", said) + FILE, each=EACH, asks=24)["hidden"] == []


# The same film in another quality, or from another server: a new address in the same <video>,
# and the page doesn't ask again for the file, which it has (vidy.st, 28 Dec 2026)
STILL = "page.v.currentTime = i / 2;"


def after_a_change(dur, each=EACH, then=None, asks=120, files=None):
    """What there is for the film, when three minutes later it has another address."""
    change = f"page.v.currentSrc = 'blob:2'; page.v.duration = {dur};"
    r = ask({HOST + "en.vtt": OWN} | (files or {}), screen("{class: 'x9'}") + "seen('en.vtt');", each=each, asks=asks,
            then={"20": "pass(180000)", "21": change, **(then or {})})
    return [(a["film"], a["state"], len(lines(a)) if a["state"] == "ok" and not a.get("partial") else None) for a in r["answers"]], r


@pytest.mark.parametrize("each", [EACH, STILL], ids=["drawn", "not drawn"])
def test_another_quality_of_the_film_keeps_its_subtitles(each):
    assert after_a_change(600, each)[0] == [("w1", "ok", 150), ("w2", "ok", 150)]


def test_another_server_with_another_copy_of_the_film():
    """It doesn't last the same: what says it is the page, which goes on drawing its lines."""
    got, r = after_a_change(606)
    assert got[0] == ("w1", "ok", 150) and got[-1] == ("w2", "ok", 150) and r["hidden"] == ["x9"]


def test_the_next_episode_does_not_keep_those_of_the_one_before():
    # it doesn't last the same, and nothing is drawn
    assert after_a_change(640, STILL)[0] == [("w1", "ok", 150), ("w2", "none", None)]
    # what it draws are lines of the one before, from another moment («previously»)
    recap = "page.v.currentTime = i / 2 + (i > 20 ? 400 : 0); " + EACH.split(";", 1)[1]
    long = vtt(*[(4 * k, 4 * k + 3, SAID[k % 10] if k < 40 else f"I don't know {k}") for k in range(150)])
    assert ("w2", "ok", 150) not in after_a_change(640, recap, files={HOST + "en.vtt": long})[0]
    # it lasts the same, and has its own
    other = vtt(*[(5 * k, 5 * k + 3, f"I don't know what it is for {k}") for k in range(100)])
    got = after_a_change(600, STILL, then={"24": "seen('e2.vtt')"}, files={HOST + "e2.vtt": other})[0]
    assert got == [("w1", "ok", 150), ("w2", "ok", 100)]
    # it lasts the same, and is on another page
    then = {"21": "page.v.currentSrc = 'blob:2'; location.href = HOST + 'watch/2';"}
    assert after_a_change(600, STILL, then=then)[0] == [("w1", "ok", 150), ("w2", "none", None)]


def test_lines_of_the_page_in_another_language_are_hidden_too():
    r = ask({HOST + "en.vtt": OWN}, screen("{class: 'x9'}", DICHO) + FILE, each=EACH, asks=80)
    assert r["hidden"] == ["x9"], "after a few: nothing read says that"


@pytest.mark.parametrize("attrs,rect,said", [
    ("{class: 'x9'}", (440, 60, 400, 60), ["Film: the second part"]), ("{role: 'button'}", (440, 620, 400, 60), SAID),
    ("{class: 'x9'}", (440, 620, 400, 60), ["Skip the intro", ""]), ("{class: 'subtitles-menu'}", (440, 620, 400, 60), ["English", "Español"]),
    ("{class: 'x9'}", (440, 620, 400, 60), [f"0:{i:02d} / 10:00" for i in range(10)])], ids=["title", "button", "notice", "menu", "clock"])
def test_the_rest_of_the_player_stays(attrs, rect, said):
    assert ask({HOST + "en.vtt": OWN}, screen(attrs, said, rect) + FILE, each=EACH, asks=90)["hidden"] == []


def test_a_line_that_is_hidden_and_not_taken_away():
    """With a style on it or on what it is in, that the page doesn't tell."""
    each = EACH.replace("say(page.el, '')", "page.el.rect = [0, 0, 0, 0]").replace("say(page.el, page", "page.el.rect = [440, 620, 400, 60], say(page.el, page")
    r = ask({}, screen(), each=each, asks=80)
    got = subs.parse_subtitles(r["answers"][-1]["text"])
    assert len(got) >= 5 and {round(x["end"] - x["start"], 1) for x in got} == {3.0}


def test_the_lines_on_the_screen_in_another_language():
    r = ask({}, screen(said=DICHO), each=EACH, asks=80)
    assert states(r) == [("none", []), ("none", ["es"])]


@pytest.mark.parametrize("attrs,rect,said", [
    ("{class: 'time-display'}", (440, 620, 400, 60), SAID), ("{class: 'video-title'}", (440, 620, 400, 60), SAID),
    ("{class: 'live-chat'}", (440, 620, 400, 60), SAID), ("{role: 'log'}", (440, 620, 400, 60), SAID), ("{role: 'button'}", (440, 620, 400, 60), SAID),
    ("{class: 'ad-text'}", (440, 620, 400, 60), SAID), ("{id: 'linguaminer-note'}", (440, 620, 400, 60), SAID),
    ("{}", (20, 620, 300, 60), SAID), ("{}", (440, 730, 400, 20), SAID), ("{}", (440, 60, 400, 60), SAID), ("{}", (440, 100, 400, 500), SAID),
    ("{class: 'subtitles'}", (440, 620, 400, 60), [f"0:{i:02d} / 10:00" for i in range(10)]),
    ("{class: 'subtitles'}", (440, 620, 400, 60), [f"The film is back in {i} seconds and you have to wait for it" for i in range(10)]),
    ("{}", (440, 620, 400, 60), ["This is what you have to know"])],
    ids=["clock", "title", "chat", "log", "button", "advert", "ours", "aside", "below", "above", "panel", "times", "countdown", "one"])
def test_what_changes_on_the_page_and_is_not_a_line(attrs, rect, said):
    r = ask({}, screen(attrs, said, rect), each=EACH, asks=90)
    assert states(r) == [("none", [])]


def test_what_changes_while_it_is_paused_is_not_a_line():
    assert states(ask({}, screen() + "page.v.paused = true;", each=EACH, asks=80)) == [("none", [])]


def test_the_lines_of_two_boxes_and_new_ones_each_time():
    """One box per line of text, made again every time, inside a shadow root."""
    setup = screen() + "page.el.drop(); page.host = new El('my-lines', {class: 'captions'}, [0, 0, 1280, 720]); page.over.add(page.host); page.root = page.host.shadow();"
    each = """page.v.currentTime = i / 2; const r = page.root;
              const change = () => say(r, '');
              if (i % 8 === 0) { r.kids = []; page.said[i / 8 % 10].split("\\n").forEach((t, n) => { const el = new El('p', {}, [440, 600 + n * 40, 400, 40]); el.own = t; r.add(el); }); change(); }
              if (i % 8 === 6) { r.kids = []; change(); }"""
    r = ask({}, setup, each=each, asks=80)
    got = lines(r["answers"][-1])
    assert len(got) >= 5 and set(t for _, t in got) <= {s.replace("\n", " ") for s in SAID}


def test_lines_that_roll_and_grow():
    """Live captions: word by word, with the line before still there."""
    words = " ".join(SAID).split()
    each = f"const w = {json.dumps(words)};" + """page.v.currentTime = i / 2; const n = i % 80, row = Math.floor(n / 6);
              const rows = Array.from({length: row + 1}, (_, k) => w.slice(k * 6, Math.min(k * 6 + 6, n + 1)).join(' ')).filter(Boolean);
              if (n < w.length) say(page.el, rows.slice(-2).join("\\n"));"""
    r = ask({}, screen(), each=each, asks=60)
    got = [t for _, t in lines(r["answers"][-1])]
    rows = [" ".join(words[k:k + 6]) for k in range(0, len(words), 6)]
    assert len(got) >= 4 and all(t in rows for t in got[1:]) and len(got) == len(set(got))


@pytest.mark.parametrize("setup,answer", [("video()", ("none", [])), ("track(video(), 'en.vtt', {srclang: 'en'})", "failed")])
def test_a_page_that_asked_for_too_much_says_that_something_was_missed(setup, answer):
    """Chrome remembers the first 250 requests of a page: loading it again may help."""
    r = ask({}, setup, dropped=70, asks=40)
    assert states(r) == [answer] and r["answers"][0]["missed"] is True
    assert "missed" not in ask({}, setup, asks=40)["answers"][0]


@pytest.mark.parametrize("url,body", [
    ("api/v1/videos/x1/captions", {"total": 2, "data": [{"language": {"id": "fr", "label": "Français"}, "captionPath": "/static/fr.vtt", "updatedAt": "x"},
                                                        {"language": {"id": "en", "label": "English"}, "captionPath": "/static/en.vtt"}]}),
    ("ajax/subtitles?id=4", {"tracks": [{"file": HOST + "static/en.vtt", "label": "English", "kind": "captions"},
                                        {"file": HOST + "static/fr.vtt", "label": "French"}, {"file": "/t.vtt", "kind": "thumbnails"}]}),
    ("text_tracks.json", [{"src": "//x.example/static/en.vtt?a=1", "srclang": "en-US"}, {"src": "fr.srt", "srclang": "fr", "sources": []}])],
    ids=["peertube", "anime", "brightcove"])
def test_a_list_of_files_with_their_language(url, body):
    files = {HOST + url: json.dumps(body), HOST + "static/en.vtt": WHOLE, HOST + "static/en.vtt?a=1": WHOLE}
    r = ask(files, f"video(); seen('{url}')")
    assert states(r) == ["ok"] and len(r["fetched"]) == 2 and "?)" not in r["answers"][0]["label"]
    assert states(ask(files, f"video(); seen('{url}')", lang="ca", asks=40)) == [("none", ["en", "fr"])]


def test_the_video_content_js_asks_from():
    """If the question comes out of a <video>, that is the one, whatever this would choose."""
    files = {HOST + "a.vtt": WHOLE, HOST + "b.vtt": vtt(*lines_of(text="small {}"))}
    setup = """track(video({currentSrc: 'a'}), 'a.vtt', {srclang: 'en'});
               page.asker = video({currentSrc: 'b', w: 300, h: 170, paused: true, muted: true}); track(page.asker, 'b.vtt', {srclang: 'en'})"""
    assert [lines(a)[0][1] for a in ask(files, setup)["answers"]] == ["small 0"]


def test_a_loose_file_that_fails_is_not_insisted_on():
    r = ask({}, "video(); seen('api/captions?lang=en')", asks=60)
    assert states(r) == ["failed"] and len(r["fetched"]) == 2

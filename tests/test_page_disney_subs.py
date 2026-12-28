"""extension/page-disney-subs.js: finds, inside Disney+'s page, the subtitles of the
language being studied. With a fake page that gives the data in the shape seen on the
real one (25 Dec 2026): a list with the tracks, each track another list of WebVTT
files of about five minutes, and a few short pieces at the end."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app import subs

EXT = Path(__file__).resolve().parent.parent / "extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

PAGE = r"""
const fs = require("fs"), vm = require("vm");
const plan = JSON.parse(fs.readFileSync(0, "utf8"));
const FAST = 60, t0 = Date.now(), now = () => t0 + (Date.now() - t0) * FAST;
const listeners = {}, answers = [], fetched = [], attrs = new Set();
let dur = plan.dur, open = 0, most = 0, early = 0;
const location = { pathname: plan.path || "/play/a" };
const doc = {
  documentElement: { hasAttribute: (a) => attrs.has(a), setAttribute: (a) => attrs.add(a) },
  addEventListener: (n, f) => { (listeners[n] = listeners[n] || []).push(f); },
  dispatchEvent: (e) => { (listeners[e.type] || []).forEach((f) => f(e)); } };
const broken = { ...plan.broken };                       // address → how many times it fails
const box = vm.createContext({ console, Promise, URL, setTimeout: (f, ms) => setTimeout(f, ms / FAST), document: doc,
  location, AbortSignal, Date: class extends Date { static now() { return now(); } },
  CustomEvent: class { constructor(type, o) { this.type = type; this.detail = o && o.detail; } },
  fetch: async (url) => {
    fetched.push(url); most = Math.max(most, ++open);
    await new Promise((r) => setTimeout(r, 2)); open--;
    if (broken[url] > 0) { broken[url]--; throw new TypeError("Failed to fetch"); }
    return { ok: url in plan.files, status: url in plan.files ? 200 : 404, text: async () => plan.files[url] }; } });
box.window = box;
const pageJSON = vm.runInContext("JSON", box);           // the page's own, the one Disney+ uses
for (let i = 0; i < (plan.copies || 1); i++) vm.runInContext(fs.readFileSync(plan.file, "utf8"), box);
// what page-disney.js answers
doc.addEventListener("linguaminer:ask-clock", () => { if (dur) doc.dispatchEvent({ type: "linguaminer:clock",
  detail: JSON.stringify({ t: 5, dur, spoken: plan.spoken || "" }) }); });
let have = "";
doc.addEventListener("linguaminer:subs", (e) => { const d = JSON.parse(e.detail); have = d.key; answers.push(d); });
const want = (lang) => doc.dispatchEvent({ type: "linguaminer:want-subs", detail: JSON.stringify({ lang, have }) });
let untouched = true;
const parse = (v) => { const text = typeof v === "string" ? v : JSON.stringify(v);
  untouched = untouched && JSON.stringify(pageJSON.parse(text)) === text; };
(async () => {
  for (const v of plan.seen) parse(v);
  await new Promise((r) => setTimeout(r, 10)); early = fetched.length;
  for (let i = 0; i < (plan.asks || 30); i++) {
    const then = (plan.then || {})[i];
    if (then) { if (then.seen) parse(then.seen); if (then.dur) dur = then.dur; if (then.path) location.pathname = then.path; }
    want(plan.lang || "en"); await new Promise((r) => setTimeout(r, 500 / FAST)); }
  console.log(JSON.stringify({ answers, fetched, untouched, most, early }));
  process.exit(0);
})();
"""

HOST = "https://x.example/"


def playback(*urls):
    """What Disney+ gives its player."""
    return {"stream": {"sources": [{"priority": i, "complete": {"url": u}} for i, u in enumerate(urls)]}}


def media(name, lang, uri, *, forced=False, cc=False):
    sound = ',CHARACTERISTICS="public.accessibility.describes-music-and-sound"' if cc else ""
    return (f'#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="sub-main",NAME="{name}",LANGUAGE="{lang}",'
            f'FORCED={"YES" if forced else "NO"}{sound},URI="{uri}"')


def ts(s):
    return f"{int(s) // 3600:02d}:{int(s) % 3600 // 60:02d}:{s % 60:06.3f}"


def vtt(*cues, head="WEBVTT"):
    return head + "\n\nSTYLE\n::cue() {}\n\n" + "".join(
        f"{ts(a)} --> {ts(b)} line:85%,end\n<c.w>{text}</c.w>\n\n" for a, b, text in cues)


def film(name="a", *, chunks=4, length=300, tracks=None, before="", after="", end="#EXT-X-ENDLIST",
         text=lambda i, at: vtt((at + 58.85, at + 61, f"line {i}"))):
    """The files of a film: {address: text}. Its tracks share the text's shape."""
    tracks = tracks or [("English [CC]", "en", {"cc": True})]
    out = {f"{HOST}{name}.m3u8": "\n".join(
        ["#EXTM3U", '#EXT-X-MEDIA:TYPE=AUDIO,NAME="English",LANGUAGE="en",URI="r/audio.m3u8"']
        + [media(label, lang, f"{name}/{i}.m3u8", **more) for i, (label, lang, more) in enumerate(tracks)]
        + ["#EXT-X-STREAM-INF:BANDWIDTH=1", "v.m3u8"])}
    for i in range(len(tracks)):
        body = "".join(f"#EXTINF:{length:.3f},\n{i}/main{n}.vtt\n" for n in range(chunks))
        out[f"{HOST}{name}/{i}.m3u8"] = f"#EXTM3U\n#EXT-X-PLAYLIST-TYPE:VOD\n{before}{body}{after}{end}\n"
        for n in range(chunks):
            out[f"{HOST}{name}/{i}/main{n}.vtt"] = text(n, n * length)
    return out


def ask(files=None, **plan):
    plan = {"file": str(EXT / "page-disney-subs.js"), "files": files if files is not None else film(),
            "seen": [playback(HOST + "a.m3u8")], "dur": 1200} | plan
    r = subprocess.run(["node", "-e", PAGE], input=json.dumps(plan), capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def lines(answer):
    return [(round(x["start"], 3), x["text"]) for x in subs.parse_subtitles(answer["text"])]


def test_the_pieces_come_out_as_one_text():
    r = ask()
    (a,) = r["answers"]
    assert (a["state"], a["lang"], a["label"], a["format"]) == ("ok", "en", "English [CC]", "vtt")
    assert lines(a) == [(58.85, "line 0"), (358.85, "line 1"), (658.85, "line 2"), (958.85, "line 3")]
    assert r["untouched"]


def test_nothing_is_asked_for_until_linguaminer_wants_it():
    assert ask()["early"] == 0


def test_only_the_text_of_one_language_is_read():
    files = film(chunks=12, tracks=[("Français", "fr-FR", {}), ("English [CC]", "en", {"cc": True})])
    r = ask(files, dur=3600)
    assert not [u for u in r["fetched"] if "a/0" in u or "audio" in u or "v.m3u8" in u]
    assert len(r["fetched"]) == len(set(r["fetched"])) == 14 and r["most"] <= 4


def test_the_logo_and_the_dubbing_cards_are_not_the_film():
    """Their times start from zero: mixed in, they would land on the first lines."""
    files = film(before="#EXTINF:3,\nlogo.vtt\n#EXT-X-DISCONTINUITY\n",
                 after="#EXT-X-DISCONTINUITY\n#EXTINF:5,\ncard.vtt\n#EXT-X-DISCONTINUITY\n#EXTINF:5,\ncard.vtt\n")
    files[HOST + "a/logo.vtt"] = files[HOST + "a/card.vtt"] = vtt((1, 2, "not this"))
    r = ask(files, dur=1210)
    assert [t for _, t in lines(r["answers"][0])] == ["line 0", "line 1", "line 2", "line 3"]


@pytest.mark.parametrize("spoken,label", [("es-419", "Latino"), ("es-ES", "España"), ("en", "Latino")])
def test_the_variant_that_is_heard(spoken, label):
    files = film(tracks=[("es--forced--", "es-419", {"forced": True}), ("Latino", "es-419", {}), ("España", "es-ES", {})])
    assert [a["label"] for a in ask(files, lang="es", spoken=spoken)["answers"]] == [label]


def test_captions_before_translations():
    files = film(tracks=[("English", "en", {}), ("English [CC]", "en", {"cc": True})])
    assert ask(files)["answers"][0]["label"] == "English [CC]"


def test_the_signs_alone_are_not_subtitles():
    files = film(tracks=[("en--forced--", "en", {"forced": True}), ("Français", "fr-FR", {})])
    assert [a["state"] for a in ask(files)["answers"]] == ["none"]


def test_a_line_on_both_sides_of_a_cut_comes_once():
    def text(i, at):
        return vtt((at - 1, at + 2, f"cut {i}"), (at + 9, at + 10, "x"), (at + 299, at + 302, f"cut {i + 1}"))
    got = [t for _, t in lines(ask(film(text=text))["answers"][0])]
    assert [got.count(f"cut {i}") for i in range(1, 4)] == [1, 1, 1] and got.count("x") == 4


@pytest.mark.parametrize("text", [
    lambda i, at: vtt((58.85, 61, f"line {i}")),                                        # from the start of each piece
    lambda i, at: vtt((58.85, 61, f"line {i}"),
                      head=f"WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:{900000 + at * 90000}"),
    lambda i, at: vtt((at + 58.85, at + 61, f"line {i}"),
                      head="WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000"),
    lambda i, at: vtt((at + 58.85, at + 61, f"line {i}")).replace("\n", "\r\n")],
    ids=["per-piece", "mapped", "same-map", "crlf"])
def test_the_times_are_the_films(text):
    assert [a for a, _ in lines(ask(film(text=text))["answers"][0])] == [58.85, 358.85, 658.85, 958.85]


def test_a_piece_that_fails_is_asked_again():
    r = ask(broken={HOST + "a/0/main2.vtt": 1, HOST + "a.m3u8": 1})
    assert [a["state"] for a in r["answers"]] == ["ok"] and len(lines(r["answers"][0])) == 4
    assert r["fetched"].count(HOST + "a/0/main0.vtt") == 1


def test_a_missing_piece_is_not_kept_quiet():
    """Better asbplayer than five minutes without lines and no notice."""
    r = ask(broken={HOST + "a/0/main2.vtt": 99}, asks=40)
    assert [a["state"] for a in r["answers"]] == ["failed"]
    assert r["fetched"].count(HOST + "a/0/main2.vtt") == 3


@pytest.mark.parametrize("files", [film(end=""), film(text=lambda i, at: "WEBVTT\n\n")], ids=["live", "empty"])
def test_what_cannot_be_read_whole_is_left_to_asbplayer(files):
    assert [a["state"] for a in ask(files, asks=40)["answers"]] == ["failed"]


def test_the_second_address_if_the_first_is_down():
    files = film()
    r = ask(files, seen=[playback(HOST + "down.m3u8", HOST + "a.m3u8")])
    assert [a["state"] for a in r["answers"]] == ["ok"]


def test_the_next_episode_waits_for_its_turn():
    files = film("a") | film("b", length=290, text=lambda i, at: vtt((at + 5, at + 6, f"next {i}")))
    r = ask(files, asks=40, then={"10": {"seen": playback(HOST + "b.m3u8")}, "20": {"path": "/play/b"}, "24": {"dur": 1160}})
    assert [lines(a)[0][1] for a in r["answers"]] == ["line 0", "next 0"]
    assert len({a["film"] for a in r["answers"]}) == 2


def test_the_one_playing_stays_though_the_next_fits_better():
    files = film("a") | film("b", length=303.75)
    r = ask(files, dur=1215, then={"10": {"seen": playback(HOST + "b.m3u8")}})
    assert len(r["answers"]) == 1


def test_with_both_known_from_the_start_it_is_the_one_playing():
    """The app opened late, with the next episode already requested."""
    files = film("a") | film("b", length=290)
    r = ask(files, seen=[playback(HOST + "a.m3u8"), playback(HOST + "b.m3u8")])
    assert [lines(a)[1][0] for a in r["answers"]] == [358.85]


def test_a_new_film_waits_for_its_address():
    """Its lines would be saved as the previous episode's."""
    files = film("a") | film("b", length=290)
    then = {"8": {"seen": playback(HOST + "b.m3u8"), "dur": 1160}}
    assert len(ask(files, asks=14, then=then)["answers"]) == 1
    assert len(ask(files, asks=14, then=then | {"11": {"path": "/play/b"}})["answers"]) == 2


def test_a_trailer_is_not_the_film():
    files = film("t", chunks=1, length=120) | film("a")
    r = ask(files, seen=[playback(HOST + "t.m3u8")], then={"6": {"seen": playback(HOST + "a.m3u8")}})
    assert [len(lines(a)) for a in r["answers"]] == [4]


@pytest.mark.parametrize("odd", ["null", "3", '"https://x.example/a.m3u8"', '{"a":[null,{"b":".m3u8"}]}', "[]"])
def test_any_other_json_goes_by(odd):
    r = ask(seen=[odd, playback(HOST + "a.m3u8")])
    assert r["untouched"] and [a["state"] for a in r["answers"]] == ["ok"]


def test_two_copies_read_once():
    r = ask(copies=2)
    assert len(r["answers"]) == 1 and len(r["fetched"]) == len(set(r["fetched"]))

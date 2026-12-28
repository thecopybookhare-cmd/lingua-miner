"""extension/page-subs.js: finds, inside Netflix's page, the subtitles of the
language being studied. With a fake page that gives the same data as Netflix."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

PAGE = r"""
const fs = require("fs"), vm = require("vm");
const plan = JSON.parse(process.argv[1]);
const FAST = 20, t0 = Date.now(), now = () => t0 + (Date.now() - t0) * FAST;
const listeners = {}, answers = [], fetched = [], sets = [];
let current = plan.current ?? null, movie = plan.film ?? 1;
const attrs = new Set();
const doc = {
  documentElement: { hasAttribute: (a) => attrs.has(a), setAttribute: (a) => attrs.add(a) },
  querySelector: () => null,
  addEventListener: (n, f) => { (listeners[n] = listeners[n] || []).push(f); },
  dispatchEvent: (e) => { (listeners[e.type] || []).forEach((f) => f(e)); } };
const tracks = plan.tracks || [];
const list = tracks.filter((t) => !t.gone).map((t) => ({ trackId: t.id }));
const file = (t) => ({ "dfxp-ls-sdh": { urls: [{ cdnId: 1, url: "https://x.example/" + t.id }] } });
const manifest = (withFile, id = movie) => JSON.stringify({ result: { movieId: id, video_tracks: [{ x: 1 }],
  [plan.listName || "textTracks"]: tracks.map((t) => ({ id: t.id, language: t.lang ?? null, languageDescription: t.label,
    rawTrackType: t.cc ? "closedcaptions" : "subtitles", isNoneTrack: !!t.none, isForcedNarrative: !!t.forced,
    [plan.filesName || "downloadables"]: t.pictures ? { "nflx-cmisc": { urls: [{ url: "https://x.example/p" }] } }
      : withFile.includes(t.id) ? file(t) : {} })) } });
const player = plan.noPlayer ? {} : {
  getMovieId: () => movie, getTextTrackList: () => list, getTextTrack: () => list.find((t) => t.trackId === current) || null,
  getAudioTrack: () => ({ bcp47: plan.audio || "" }),
  setTextTrack: (t) => { sets.push(t.trackId); current = t.trackId;
    if (!plan.never) setTimeout(() => pageJSON.parse(manifest([current])), 300 / FAST); } };
const box = vm.createContext({ console, Promise, setTimeout: (f, ms) => setTimeout(f, ms / FAST), document: doc,
  Date: class extends Date { static now() { return now(); } }, location: { pathname: "/watch/1" },
  CustomEvent: class { constructor(type, o) { this.type = type; this.detail = o.detail; } },
  netflix: { appContext: { state: { playerApp: { getAPI: () => ({ videoPlayer: {
    getAllPlayerSessionIds: () => ["s"], getVideoPlayerBySessionId: () => player } }) } } } },
  fetch: async (url) => { fetched.push(url); return { ok: !plan.broken, status: 403, text: async () => "FILE " + url }; } });
box.window = box;
const pageJSON = vm.runInContext("JSON", box);         // the page's own, the one Netflix uses
for (let i = 0; i < (plan.copies || 1); i++) vm.runInContext(fs.readFileSync(plan.file, "utf8"), box);
let have = "";
doc.addEventListener("linguaminer:subs", (e) => { const d = JSON.parse(e.detail); have = d.key; answers.push(d); });
const want = (lang) => doc.dispatchEvent({ type: "linguaminer:want-subs", detail: JSON.stringify({ lang, have }) });
(async () => {
  let untouched = true;
  for (const files of plan.lists || [[]]) {
    const text = manifest(files);
    untouched = untouched && JSON.stringify(pageJSON.parse(text)) === text;
  }
  for (let i = 0; i < (plan.asks || 40); i++) {
    if (plan.odd && i === 0) { pageJSON.parse("null"); pageJSON.parse('{"result":{"movieId":1}}'); pageJSON.parse('{"result":[1]}'); }
    want(plan.lang || "ca"); await new Promise((r) => setTimeout(r, 500 / FAST)); }
  console.log(JSON.stringify({ answers, fetched, sets, current, untouched }));
  process.exit(0);
})();
"""

ES = {"id": "es", "lang": "es", "label": "Español"}
CA = {"id": "ca", "lang": "ca", "label": "Català"}
CC = {"id": "ca-cc", "lang": "ca", "label": "Català [CC]", "cc": True}
NONE = {"id": "none", "none": True, "label": "No"}


def ask(**plan):
    r = subprocess.run(["node", "-e", PAGE, json.dumps({"file": str(EXT / "page-subs.js")} | plan)],
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_reads_the_track_that_brings_its_file():
    r = ask(tracks=[NONE, ES, CA], lists=[["ca"]], current="es")
    assert [(a["state"], a["lang"], a["film"], a["format"], a["text"]) for a in r["answers"]] == [
        ("ok", "ca", "1", "ttml", "FILE https://x.example/ca")]
    assert r["sets"] == [], "the player isn't touched if there is no need"
    assert r["untouched"], "Netflix gets its JSON as it was"


def test_captions_before_translated_subtitles():
    """Captions copy what is said; the others translate it."""
    assert ask(tracks=[CA, CC], lists=[["ca", "ca-cc"]])["answers"][0]["label"] == "Català [CC]"


def test_the_one_chosen_in_netflix_wins():
    assert ask(tracks=[CA, CC], lists=[["ca", "ca-cc"]], current="ca")["answers"][0]["label"] == "Català"


def test_the_variant_that_goes_with_the_audio():
    es, la = ES | {"lang": "es-ES"}, {"id": "la", "lang": "es-419", "label": "Español (Latinoamérica)"}
    r = ask(tracks=[es, la], lists=[["es", "la"]], lang="es", audio="es-419")
    assert r["answers"][0]["label"] == la["label"]


def test_borrows_the_player_once_and_gives_the_track_back():
    r = ask(tracks=[ES, CA], lists=[["es"]], current="es")
    assert [a["state"] for a in r["answers"]] == ["ok"]
    assert r["sets"] == ["ca", "es"] and r["current"] == "es"


def test_if_the_file_never_comes_it_says_so_and_gives_the_track_back():
    r = ask(tracks=[ES, CA], lists=[["es"]], current="es", never=True, asks=60)
    assert [a["state"] for a in r["answers"]] == ["failed"]
    assert r["sets"] == ["ca", "es"], "once, and back"


def test_what_can_not_be_read_is_said():
    assert [a["state"] for a in ask(tracks=[ES], lists=[["es"]])["answers"]] == ["none"]
    pics = CA | {"pictures": True}
    assert [a["state"] for a in ask(tracks=[ES, pics], lists=[["es"]])["answers"]] == ["pictures"]


def test_a_broken_file_is_tried_three_times():
    r = ask(tracks=[CA], lists=[["ca"]], broken=True, asks=60)
    assert len(r["fetched"]) == 3
    assert [a["state"] for a in r["answers"]] == ["failed"]


def test_an_address_seen_before_is_not_forgotten():
    """Each list brings the files of some tracks only."""
    r = ask(tracks=[ES, CA], lists=[["ca"], ["es"]], current="es")
    assert r["answers"][0]["state"] == "ok" and r["sets"] == []


def test_other_names_for_the_same_thing():
    r = ask(tracks=[CA], lists=[["ca"]], listName="timedtexttracks", filesName="ttDownloadables")
    assert r["answers"][0]["state"] == "ok"


def test_forced_lines_are_not_subtitles():
    """They only translate signs: a handful of lines in the whole film."""
    assert ask(tracks=[CA | {"forced": True}], lists=[["ca"]])["answers"][0]["state"] == "none"


def test_other_json_and_no_player_do_not_break_it():
    r = ask(tracks=[CA], lists=[["ca"]], odd=True, noPlayer=True)
    assert r["answers"][0]["state"] == "ok"


def test_two_copies_do_not_read_twice():
    assert len(ask(tracks=[CA], lists=[["ca"]], copies=2)["fetched"]) == 1

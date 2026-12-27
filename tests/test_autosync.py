"""Putting the lines of a subtitle on their time (app/autosync.py).

The films are made up and Whisper is always faked: nothing is downloaded or listened to."""
import random
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import autosync as A
from app import transcribe as T
from tests.test_transcribe_live import _wait

TV = 24000 / 1001            # American television's frames per second, 23.976
WORDS = [a + b for a in ("ba", "co", "du", "fe", "gi", "la", "mo", "nu", "pe", "ri", "sa", "to") for b in
         ("bral", "cen", "dor", "fin", "gal", "len", "mar", "nes", "pol", "rit", "son", "tur", "ven", "xis", "zul")]


def script(lines=900, seed=1, every=4.0, words=WORDS, glue=" "):
    r = random.Random(seed)
    out, t = [], 20.0
    for _ in range(lines):
        n = r.randint(3, 8)
        out.append({"start": round(t, 3), "end": round(t + n * .35, 3), "text": glue.join(r.choices(words, k=n)) + "."})
        t += n * .35 + r.uniform(.3, every)
    return out


def said(segs, a, shift=0.0, rate=1.0, wrong=.15, seed=7, secs=A.LISTEN):
    """What Whisper would hear from `a` on, if the lines were `shift` late."""
    r, out = random.Random(seed), []
    for s in segs:
        ws = A.words(s["text"])
        for i, w in enumerate(ws):
            t = (s["start"] + (s["end"] - s["start"]) * i / len(ws)) * rate + shift + r.uniform(-.12, .12)
            if a <= t < a + secs:
                out.append((r.choice(WORDS) if r.random() < wrong else w, t))
    return out


@pytest.mark.parametrize("shift", [0.0, 3.2, -3.2, -12.5, 41.0, 300.0])
def test_it_finds_how_far_the_lines_are(shift):
    segs = script()
    for a in (400.0, 2500.0):
        found = A.find(said(segs, a, shift), segs)
        assert found and abs(found[1] - shift) < .25, (shift, a, found)
        assert a - 1 < found[0] + found[1] < a + A.LISTEN + 1, "and where in the film it was heard"


def test_subtitles_of_another_film_are_not_forced_to_fit():
    assert A.find(said(script(seed=2), 400.0), script(seed=1)) is None


def test_a_few_words_are_not_enough():
    segs = script()
    assert A.find(said(segs, 400.0, 3.0, secs=5), segs) is None
    assert A.find([], segs) is None
    assert A.find(said(segs, 400.0), []) is None


def test_what_is_said_all_the_time_does_not_count():
    segs = script()
    for i in range(0, len(segs), 3):
        segs[i]["text"] = "no ho sé, no ho sé."
    assert abs(A.find(said(segs, 400.0, 6.0), segs)[1] - 6.0) < .3


def test_languages_without_spaces():
    signs = [chr(0x4E00 + i) for i in range(300)]
    segs = script(words=signs, glue="")
    assert A.words("你好,世界。Hi there") == ["你", "好", "世", "界", "hi", "there"]
    assert abs(A.find(said(segs, 400.0, -4.0), segs)[1] + 4.0) < .3


def test_words_are_compared_without_marks():
    assert A.words("- L’Anna, «què» fas?\n[riu] Vint-i-dos!") == ["lanna", "què", "fas", "riu", "vintidos"]


@pytest.mark.parametrize(("rate", "shift"), [(1.0, 3.0), (25 / TV, 2.0), (TV / 25, -8.0), (24 / 25, 0.0), (24 / TV, 0.0)])
def test_two_places_say_whether_it_drifts(rate, shift):
    segs = script()
    got = []
    for a in (400.0, 2600.0):
        got.append(A.find(said(segs, a, shift, rate), segs))
    offset, found = A.fit(*got)
    assert found == pytest.approx(rate, abs=1e-6)
    last = segs[-1]["start"]
    assert abs((last * found + offset) - (last * rate + shift)) < .7, "good up to the end"


def test_another_cut_of_the_film_is_not_a_speed():
    """Half a minute more in the middle: it is neither the same delay nor another speed."""
    assert A.fit((400.0, 2.0), (2600.0, 32.0)) is None


def test_heard_again_further_on_says_whether_it_drifts():
    """What plays in the tab is heard one bit at a time, whenever the person asks."""
    span, rate = 7000.0, 25 / (24000 / 1001)
    late = lambda s, r=rate, o=-5.3: s * r + o - s                                       # noqa: E731
    offset, r, whole = A.again((600.0, late(600.0)), [], span)
    assert (offset, r, whole) == (pytest.approx(late(600.0)), 1.0, False), "one bit is only good for there"
    # two minutes later: how fast it goes is known, and not yet to the second
    offset, r, whole = A.again((720.0, late(720.0)), [(600.0, late(600.0))], span)
    assert r == pytest.approx(rate, abs=.0011) and 720 * r + offset == pytest.approx(720 * rate - 5.3) and not whole
    offset, r, whole = A.again((4000.0, late(4000.0)), [(3900.0, late(3900.0)), (600.0, late(600.0))], span)
    assert (offset, r, whole) == (pytest.approx(-5.3), rate, True), "with the furthest one"
    # the same bit twice says nothing new; and with other cuts, each part has its own
    assert A.again((610.0, 3.0), [(600.0, 3.0)], span) == (3.0, 1.0, False)
    assert A.again((4000.0, 40.0), [(600.0, 3.0)], span) == (40.0, 1.0, False)
    # what was known of its speed stays
    offset, r, whole = A.again((600.0, late(600.0)), [], span, rate)
    assert (offset, r, whole) == (pytest.approx(-5.3), rate, False)


@pytest.mark.parametrize("rate", [25 / TV, TV / 25])
def test_one_place_is_enough_to_see_that_they_drift(rate):
    """A film of 24 frames per second with the lines of the European one: in forty seconds
    they are already almost two apart (27 Dec 2026: 14 s right at minute 7, 5 min at the end)."""
    segs = script()
    for a in (400.0, 1500.0, 2600.0):
        heard = said(segs, a, -2.7, rate, secs=40)
        here = A.find(heard, segs)
        assert A.usual(A.pace(heard, segs, here)) == pytest.approx(rate)
        heard = said(segs, a, -2.7, 1.0, secs=40)
        assert A.usual(A.pace(heard, segs, A.find(heard, segs))) == 1.0, "and that they don't"


def test_a_short_bit_does_not_say_how_fast_they_go():
    segs = script()
    heard = said(segs, 400.0, 3.0, 25 / TV, secs=14)
    assert A.pace(heard, segs, (381.0, 19.3)) is None and A.pace([], segs, (381.0, 19.3)) is None and A.usual(None) is None


def test_what_one_bit_says_of_their_speed_counts():
    span, rate = 7000.0, 25 / TV
    late = lambda s: s * rate - 2.7 - s                                                  # noqa: E731
    offset, r, whole = A.again((400.0, late(400.0)), [], span, pace=1.041)
    assert (offset, r, whole) == (pytest.approx(-2.7), rate, False), "and further on it is checked"
    # a minute later: they are 2.6 s further apart, and it isn't a different cut
    assert A.again((460.0, late(460.0)), [(400.0, late(400.0))], span)[:2] == (pytest.approx(-2.7), rate)
    assert A.again((460.0, late(460.0)), [(400.0, late(400.0))], span, pace=1.001)[1] == 1.0, "unless what is heard says so"
    # one it had by mistake doesn't stay
    assert A.again((600.0, 5.0), [], span, rate, pace=.999) == (5.0, 1.0, False)
    assert A.again((600.0, late(600.0)), [], span, 25 / 24, pace=1.04)[1] == 25 / 24, "too close to tell"


def test_the_frames_and_one_bit_settle_it():
    """The lines are timed on the frames of a film at another speed than the one that plays:
    with what a single bit says, that is enough for the whole film."""
    eu, span = 25 / TV, 7200.0
    here = (400.0, 400.0 * eu - 2.7 - 400.0)
    for pace in (eu, eu - .009, eu + .009):
        offset, rate, whole = A.again(here, [], span, pace=pace, frames=eu)
        assert (rate, whole) == (pytest.approx(eu), True) and offset == pytest.approx(-2.7)
    assert A.again((400.0, 3.0), [], span, pace=1.002, frames=1.0) == (3.0, 1.0, True), "and that they don't drift"
    # too few words to tell how fast they go: the frames say it, and it has to be seen again
    assert A.again(here, [], span, frames=eu)[1:] == (pytest.approx(eu), False)
    # 24 and 23.976 are the ones a bit can't tell apart
    assert A.again((400.0, 3.0), [], span, pace=1.0, frames=24 / TV)[1:] == (pytest.approx(1.001), False)


def test_what_is_heard_goes_before_the_frames():
    """Lines written by ear in a program set at 25 frames: they don't drift."""
    eu, span = 25 / TV, 7200.0
    assert A.again((400.0, 3.0), [], span, pace=1.001, frames=eu) == (3.0, 1.0, False)
    assert A.again((3000.0, 3.0), [(400.0, 3.0)], span, frames=eu) == (3.0, 1.0, True)


def test_where_to_listen():
    segs = script()
    near = A.places(segs, 1000.0, 4000.0)
    assert abs(near[0] - 1000.0) < 60, "first, around what they are watching"
    assert all(0 <= a <= 4000.0 - A.LISTEN for a in near)
    assert len(near) == len(set(near)) >= 4
    far = A.far(segs, near[0], 4000.0)
    assert all(abs(a - near[0]) > 1000 for a in far[:2]), "and then, far from there"
    assert A.places(segs[:3], 30.0, 60.0), "a short one too"


def test_it_listens_where_people_talk():
    segs = [s for s in script() if not 900 < s["start"] < 1300]
    a = A.places(segs, 1100.0, 4000.0)[0]
    assert sum(a <= s["start"] < a + A.LISTEN for s in segs) >= 5


# ---------- the job ----------

@pytest.fixture
def env(tmp_path, monkeypatch):
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(main.config, "DL_DIR", tmp_path)
    monkeypatch.setattr(main, "_WEB_MEDIA", {})
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "en"})
    return c


def session(segs, media="/films/a.mp4", kind="local", source="srt", **kw):
    return main.db.create_session(main.CON, title="film", source_type=kind, media_path=media, srt_source=source,
                                  language="en", model_size="-", duration_secs=4000.0,
                                  transcript_json=main.json.dumps(segs), tok_version=main.nlp.TOK_VERSION, **kw)


class Ears:
    """ffmpeg and Whisper: the film says what `says(a)` gives."""

    def __init__(self, monkeypatch, says, fails=lambda src, a: False):
        self.cuts, self.says, self.fails, self.models = [], says, fails, []
        monkeypatch.setattr(main.media, "extract_audio", self.extract)
        monkeypatch.setattr(T, "transcribe_window", self.window)
        monkeypatch.setattr(T, "_model", lambda key, lang=None: self.models.append((key, lang)))

    def extract(self, src, out, *a, start=0.0, length=0.0, **kw):
        self.cuts.append((str(src), start, length))
        if self.fails(str(src), start):
            raise subprocess.CalledProcessError(1, "ffmpeg", stderr="no")
        open(out, "wb").close()

    def window(self, model, wav, offset, language=None, on_seg=None):
        heard = self.says(offset)
        return [{"start": 0, "end": 1, "text": "", "words": [{"w": w, "start": t, "end": t + .2} for w, t in heard]}]


def run(c, sid, t=1000.0, **more):
    r = c.post(f"/api/sessions/{sid}/autosync", json={"t": t, **more})
    assert r.status_code == 200, r.text
    return _wait(r.json()["job_id"])


def test_it_says_how_to_put_them_on_time(env, monkeypatch, tmp_path):
    segs = script()
    ears = Ears(monkeypatch, lambda a: said(segs, a, 3.2))
    j = run(env, session(segs))
    assert j["status"] == "done", j
    assert j["result"]["rate"] == 1 and abs(j["result"]["offset"] - 3.2) < .25 and j["result"]["whole"] is True
    assert len(ears.cuts) == 2, "two stretches, no more"
    assert all(n == A.LISTEN for _, _, n in ears.cuts)
    assert ears.models[0] == ("small", "en")
    assert not list(tmp_path.glob("*.wav")), "the sound is not kept"


def test_a_subtitle_that_drifts(env, monkeypatch):
    segs, rate = script(), 25 / TV
    Ears(monkeypatch, lambda a: said(segs, a, 1.0, rate))
    got = run(env, session(segs))["result"]
    assert got["rate"] == pytest.approx(rate) and abs(got["offset"] - 1.0) < .5


def test_music_in_one_place_makes_it_try_another(env, monkeypatch):
    segs, deaf = script(), []

    def says(a):
        if len(deaf) < 1:
            deaf.append(a)
            return []
        return said(segs, a, -5.0)
    ears = Ears(monkeypatch, says)
    got = run(env, session(segs))["result"]
    assert abs(got["offset"] + 5.0) < .25 and len(ears.cuts) == 3


def test_heard_in_one_place_only_it_is_good_for_there(env, monkeypatch):
    segs = script()
    Ears(monkeypatch, lambda a: said(segs, a, 2.0) if abs(a - 1000) < 200 else [])
    got = run(env, session(segs))["result"]
    assert abs(got["offset"] - 2.0) < .25 and got["whole"] is False


def test_another_cut_is_put_on_time_where_they_are(env, monkeypatch):
    segs = script()
    Ears(monkeypatch, lambda a: said(segs, a, 2.0 if a < 1500 else 32.0))
    got = run(env, session(segs), t=800.0)["result"]
    assert abs(got["offset"] - 2.0) < .25 and got["rate"] == 1 and got["whole"] is False


def test_the_second_place_does_not_come_and_the_first_counts(env, monkeypatch):
    """A site that stops answering half way: what had been heard was thrown away."""
    segs, rate = script(), 25 / TV
    ears = Ears(monkeypatch, lambda a: said(segs, a, -2.7, rate))
    ears.fails = lambda src, a: a > 2000
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    sid = session(segs)
    got = run(env, sid, t=400.0)
    assert got["status"] == "done", got
    assert (got["result"]["rate"], got["result"]["whole"]) == (pytest.approx(rate), False)
    assert run(env, sid, t=400.0, frames=rate)["result"]["whole"] is True, "with what the frames say, it is enough"


def test_what_was_heard_before_counts_for_the_site_too(env, monkeypatch):
    segs, rate = script(), 25 / TV
    ears = Ears(monkeypatch, lambda a: said(segs, a, -2.7, rate))
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    sid = web(segs)
    monkeypatch.setattr(main, "_page_sources", lambda s: ["https://cdn.example/a.m3u8"])
    monkeypatch.setattr(main, "_whisper_sources", lambda s: ["https://cdn.example/a.m3u8"])
    first = []
    ears.fails = lambda src, a: src.startswith("http") and (bool(first) or first.append(a))      # one stretch, and no more
    assert run(env, sid, t=300.0)["result"]["whole"] is False
    got = tab(env, sid, at=3000.0)["result"]
    assert got["rate"] == pytest.approx(rate) and got["whole"] is True


def test_when_it_does_not_fit_it_says_so(env, monkeypatch):
    ears = Ears(monkeypatch, lambda a: said(script(seed=5), a))
    j = run(env, session(script()))
    assert (j["status"], j["key"]) == ("error", "err.sync_lost")
    assert len(ears.cuts) <= A.TRIES, "and it doesn't go on through the whole film"


@pytest.mark.parametrize(("kind", "media", "source", "key"), [
    ("asbplayer", "netflix:81", "netflix", "err.web_protected"),
    ("asbplayer", "disney:a-b", "disney", "err.web_protected"),
    ("asbplayer", "Some.Film.srt", "asbplayer", "err.web_protected"),
    ("local", "/films/a.mp4", "whisper", "err.sync_heard"),
    ("text", "/books/a.txt", "text", "err.no_subs")])
def test_what_it_has_nothing_to_do_with(env, monkeypatch, kind, media, source, key):
    ears = Ears(monkeypatch, lambda a: [])
    r = env.post(f"/api/sessions/{session(script(), media, kind, source)}/autosync", json={"t": 0})
    assert r.status_code == 409 and r.json()["error_key"] == key and not ears.cuts


def test_without_lines_or_session(env):
    assert env.post(f"/api/sessions/{session([])}/autosync", json={"t": 0}).json()["error_key"] == "err.no_subs"
    assert env.post("/api/sessions/nope/autosync", json={"t": 0}).status_code == 404
    sid = session(script())
    assert env.post(f"/api/sessions/{sid}/autosync", content='{"t": NaN}').status_code == 422


def test_pressed_twice_it_is_the_same_job(env, monkeypatch):
    segs, go = script(), main.threading.Event()
    Ears(monkeypatch, lambda a: go.wait(5) and said(segs, a, 1.0))
    sid = session(segs)
    a, b = (env.post(f"/api/sessions/{sid}/autosync", json={"t": 1000}).json()["job_id"] for _ in "ab")
    go.set()
    assert a == b and _wait(a)["status"] == "done"


def web(segs):
    return session(segs, "web:k3v9x", "asbplayer", "web", page_url="https://films.example/watch/1")


def test_the_film_of_a_page(env, monkeypatch):
    """What its player had asked for; if that isn't heard, yt-dlp, a single time."""
    segs, sid, asked = script(), None, []
    sid = web(segs)
    main._WEB_MEDIA[sid] = (["https://cdn.example/a.m3u8"], "UA")
    monkeypatch.setattr(main, "_page_sources", lambda s: ["https://cdn.example/a.m3u8"])
    monkeypatch.setattr(main, "_whisper_sources", lambda s: asked.append(1) or ["https://cdn.example/b.mp4"])
    ears = Ears(monkeypatch, lambda a: said(segs, a, 4.0))
    assert run(env, sid)["status"] == "done" and not asked
    ears.fails = lambda src, a: "a.m3u8" in src
    ears.cuts.clear()
    assert run(env, sid)["status"] == "done"
    assert asked == [1] and [c[0][-6:] for c in ears.cuts] == ["a.m3u8"[-6:], "/b.mp4", "/b.mp4"]


def test_a_page_that_does_not_let_it_hear(env, monkeypatch):
    monkeypatch.setattr(main, "_page_sources", lambda s: [])
    monkeypatch.setattr(main, "_whisper_sources", lambda s: (_ for _ in ()).throw(main._unheard(s)))
    Ears(monkeypatch, lambda a: [])
    j = run(env, web(script()))
    assert j["status"] == "error" and j["key"] == "err.web_audio"


# ---------- what plays in the tab ----------

@pytest.fixture(autouse=True)
def sounds(monkeypatch):
    real = main.media.silent
    # the wav of these tests is empty: only the one with something in it is looked at
    monkeypatch.setattr(main.media, "silent", lambda wav: Path(wav).stat().st_size > 0 and real(wav))


def tab(c, sid, at=1000.0, start=.4, end=40.4, frames=None, **kw):
    said = {"at": at, "start": start, "end": end, **({"frames": frames} if frames else {})}
    r = c.post(f"/api/sessions/{sid}/autosync/heard", data=said,
               files={"audio": ("a.webm", b"webm", "audio/webm")}, **kw)
    return _wait(r.json()["job_id"]) if "job_id" in r.json() else r.json()


def test_the_page_does_not_say_where_it_is_and_the_tab_is_heard(env, monkeypatch, tmp_path):
    segs, asked = script(), []
    sid = web(segs)
    monkeypatch.setattr(main, "_page_sources", lambda s: asked.append(1) or [])
    monkeypatch.setattr(main, "_whisper_sources", lambda s: asked.append(1) or [])
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    # what goes before the good part is of another place of the film: it had just jumped
    ears = Ears(monkeypatch, lambda a: [(w, a + .1 * i) for i, w in enumerate(WORDS[:40])] + said(segs, 1000.0, 3.2, secs=40))
    j = tab(env, sid, start=6.0, end=46.0)
    assert j["status"] == "done", j
    assert j["result"]["offset"] == pytest.approx(3.2, abs=.4) and (j["result"]["rate"], j["result"]["whole"]) == (1.0, False)
    (src, start, length), = ears.cuts
    assert src.endswith(".webm") and (start, length) == (0.0, 46.0), "a recording can't be jumped into"
    assert not asked, "nothing is asked of the site"
    assert not list(tmp_path.glob("sync-*")), "and nothing stays behind"


def test_the_tab_heard_twice_says_how_fast_they_go(env, monkeypatch):
    segs, rate = script(), 25 / 24
    sid = web(segs)
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    Ears(monkeypatch, lambda a: said(segs, a, -5, rate=rate, secs=40))
    assert tab(env, sid, at=300.0)["result"]["whole"] is False
    got = tab(env, sid, at=3000.0)["result"]
    assert got["rate"] == pytest.approx(rate) and got["whole"] is True and got["offset"] == pytest.approx(-5, abs=.6)
    # with other lines, what was heard before is of the ones that were there
    main.db.update_transcript(main.CON, sid, main.json.dumps(segs[3:]), "-", "web", main.nlp.TOK_VERSION)
    assert tab(env, sid, at=300.0)["result"]["whole"] is False


def test_the_tab_heard_once_sees_that_they_drift(env, monkeypatch):
    segs, rate = script(), 25 / TV
    sid = web(segs)
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    Ears(monkeypatch, lambda a: said(segs, a, -2.7, rate=rate, secs=40))
    got = tab(env, sid, at=400.0)["result"]
    assert (got["rate"], got["whole"]) == (pytest.approx(rate), False) and got["offset"] == pytest.approx(-2.7, abs=.5)


def test_the_tab_heard_once_and_the_frames_are_enough(env, monkeypatch):
    segs, rate = script(), 25 / TV
    sid = web(segs)
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    Ears(monkeypatch, lambda a: said(segs, a, -2.7, rate=rate, secs=40))
    got = tab(env, sid, at=400.0, frames=rate)["result"]
    assert (got["rate"], got["whole"]) == (pytest.approx(rate), True) and got["offset"] == pytest.approx(-2.7, abs=.5)


@pytest.mark.parametrize("frames", [0, .5, 2, "x"])
def test_a_speed_that_makes_no_sense(env, frames):
    sid = web(script())
    assert env.post(f"/api/sessions/{sid}/autosync", json={"t": 1, "frames": frames}).status_code == 422


def test_a_transcription_of_ours_against_the_tab(env, monkeypatch):
    """It goes by the sound the site gave, and the page can be playing it elsewhere. It isn't
    asked for again: it would say that all is well. And it has no other speed."""
    segs = script()
    sid = session(segs, "web:1", "asbplayer", "whisper", page_url="https://films.example/1")
    assert env.post(f"/api/sessions/{sid}/autosync", json={"t": 0}).json()["error_key"] == "err.sync_heard"
    monkeypatch.setattr(main, "_SYNC_HEARD", {})
    Ears(monkeypatch, lambda a: said(segs, a, -9.9 if a > 2000 else 0, secs=40))
    got = [tab(env, sid, at=at)["result"] for at in (300.0, 3000.0, 3300.0)]
    assert [g["offset"] for g in got] == pytest.approx([0, -9.9, -9.9], abs=.4)
    assert [(g["rate"], g["whole"]) for g in got] == [(1.0, False)] * 3, "it was right somewhere else: only this part is known"


def test_a_bit_of_the_tab_where_nobody_speaks(env, monkeypatch, tmp_path):
    sid = web(script())
    Ears(monkeypatch, lambda a: [])
    assert tab(env, sid)["key"] == "err.sync_lost"
    Ears(monkeypatch, lambda a: [], fails=lambda src, a: True)
    assert tab(env, sid)["key"] == "err.hear_failed"
    assert not list(tmp_path.glob("sync-*"))


@pytest.mark.parametrize(("peak", "key"), [(0, "err.hear_muted"), (9000, "err.sync_lost")])
def test_a_silenced_tab_is_not_other_subtitles(env, monkeypatch, peak, key):
    """Chrome can silence a tab by itself: the player doesn't know, and what arrives is silence."""
    import wave
    def sound(src, dst, **kw):
        with wave.open(str(dst), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes((0).to_bytes(2, "little") * 16000 + peak.to_bytes(2, "little") * 16000)
    sid = web(script())
    Ears(monkeypatch, lambda a: [])
    monkeypatch.setattr(main.media, "extract_audio", sound)
    assert tab(env, sid)["key"] == key


def test_what_is_not_listened_to_from_the_tab(env, monkeypatch):
    segs = script(20)
    protected = session(segs, "netflix:1", "asbplayer", "netflix", page_url="https://www.netflix.com/watch/1")
    assert tab(env, protected)["error_key"] == "err.web_protected"
    assert env.post(f"/api/sessions/{web(segs)}/autosync/heard", data={"at": 1, "start": 0, "end": 4000},
                    files={"audio": ("a.webm", b"x")}).status_code == 422
    assert tab(env, web(segs), start=5, end=5)["error_key"] == "err.hear_failed"


# ---------- remembering it ----------

def saved(c, sid):
    s = c.get(f"/api/sessions/{sid}").json()
    return s["sub_offset"], s["sub_rate"]


def test_each_film_remembers_its_own(env, tmp_path):
    a, b = session(script(5)), session(script(5))
    assert saved(env, a) == (0, 1)
    assert env.post(f"/api/sessions/{a}/sync", json={"offset": -3.2, "rate": 1.0427}).json() == {"ok": True}
    assert (saved(env, a), saved(env, b)) == ((-3.2, 1.0427), (0, 1))
    main.CON = main.db.connect(tmp_path / "t.db")          # the app, closed and opened
    assert saved(env, a) == (-3.2, 1.0427)


@pytest.mark.parametrize("body", ['{"offset": NaN}', '{"offset": 1e9}', '{"offset": 1, "rate": 0}', '{"offset": 1, "rate": 9}', "{}"])
def test_what_makes_no_sense_is_not_kept(env, body):
    sid = session(script(5))
    assert env.post(f"/api/sessions/{sid}/sync", content=body).status_code == 422
    assert saved(env, sid) == (0, 1)


def test_other_lines_start_from_zero(env):
    segs = script(40)
    sid = session(segs)
    env.post(f"/api/sessions/{sid}/sync", json={"offset": 5})
    main.db.update_transcript(main.CON, sid, main.json.dumps(segs), "-", "srt")
    assert saved(env, sid) == (5, 1), "the same ones, translated"
    main.db.save_whisper(main.CON, sid, main.json.dumps(segs), "small", "[]")
    assert saved(env, sid) == (0, 1), "Whisper writes them on their time"
    env.post(f"/api/sessions/{sid}/sync", json={"offset": .2})
    main.db.save_whisper(main.CON, sid, main.json.dumps(segs), "small", "[]")
    assert saved(env, sid) == (.2, 1), "more of the same transcription"


def vtt(segs):
    def ts(t):
        return f"{int(t // 3600):02}:{int(t // 60 % 60):02}:{t % 60:06.3f}"
    return "WEBVTT\n\n" + "\n\n".join(f"{ts(s['start'])} --> {ts(s['end'])}\n{s['text']}" for s in segs)


def test_opening_the_page_again_keeps_it_and_another_file_does_not(env):
    def bring(segs, **kw):
        return env.post("/api/streaming/open", json={"site": "web", "episode": "k3v9x", "title": "Film", "lang": "en",
            "page": "https://films.example/1", "format": "vtt", "text": vtt(segs), "duration": 4000.0} | kw).json()["session_id"]
    one, two = script(60), script(60, seed=9)
    sid = bring(one)
    env.post(f"/api/sessions/{sid}/sync", json={"offset": -4})
    assert bring(one) == sid and saved(env, sid) == (-4, 1), "another day, the same subtitles"
    bring(two)
    assert saved(env, sid) == (0, 1), "the page brings other ones"
    env.post(f"/api/sessions/{sid}/sync", json={"offset": -4})
    bring(script(60, seed=3), own=True)
    assert saved(env, sid) == (0, 1), "a file of the person's"


def test_a_file_put_by_hand_starts_from_zero(env):
    sid = session(script(60))
    env.post(f"/api/sessions/{sid}/sync", json={"offset": 5})
    env.post(f"/api/sessions/{sid}/subtitles", files={"file": ("a.srt", vtt(script(60, seed=3)))})
    assert saved(env, sid) == (0, 1)


def test_what_was_recorded_at_the_wrong_time_is_recorded_again(env):
    """The voice of a line, recorded while the lines were late, is the one of another."""
    segs = script(3)
    segs[1] |= {"audio_file": "asb-1.mp3", "image_file": "asb-1.webp", "text_es": "x"}
    sid = web(segs)

    def lines():
        return main.json.loads(main.db.get_session(main.CON, sid)["transcript_json"])
    assert env.post(f"/api/sessions/{sid}/sync", json={"offset": .2}).json() == {"ok": True}
    assert lines()[1]["audio_file"], "a touch doesn't matter"
    got = env.post(f"/api/sessions/{sid}/sync", json={"offset": 3.2}).json()
    assert got == {"ok": True, "again": [segs[1]["start"]]}, "the page has them too, and lets them go"
    assert "audio_file" not in lines()[1] and "image_file" not in lines()[1] and lines()[1]["text_es"] == "x"


def test_a_guest_does_not_move_the_hosts(env, monkeypatch):
    sid = session(script(5))
    monkeypatch.setattr(main, "_is_local_client", lambda r: False)
    for what in ("sync", "autosync", "autosync/heard"):
        assert env.post(f"/api/sessions/{sid}/{what}", json={"offset": 1, "t": 1}).json()["error_key"] == "err.host_only"


def test_the_card_is_cut_where_it_is_said(env, monkeypatch, tmp_path):
    cuts = []
    monkeypatch.setattr(main.config, "MEDIA_DIR", tmp_path)
    monkeypatch.setattr(main.media, "cut_audio", lambda src, a, b, out, *r, **k: cuts.append((a, b)))
    for what in ("snapshot", "animated_clip"):
        monkeypatch.setattr(main.media, what, lambda *a, **k: None)
    segs = [{"start": 100.0, "end": 102.0, "text": "x"}]
    main._cut_media({"media_path": "/films/a.mp4", "source_type": "local"}, segs, 0, 0, 0, 2.0, 1.05)
    assert cuts == [(pytest.approx(107.0), pytest.approx(109.1))]

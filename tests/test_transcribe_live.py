"""Whisper in windows: the lines arrive while the user watches.

Whisper and ffmpeg are always faked: nothing is downloaded or listened to."""
import json
import os
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import stream
from app import transcribe as T

_PAGE = "https://ok.ru/video/1"
_HLS = "https://cdn.example/240.m3u8"
_FILE = "https://cdn.example/low.mp4"
_HDRS = {"User-Agent": "UA"}


def _client(tmp_path, monkeypatch):
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(main.config, "DL_DIR", tmp_path)
    main._TR_FOCUS.clear()
    return TestClient(main.app)


def _wait(jid):
    t0 = time.time()
    while time.time() - t0 < 10:
        j = main.jobs.get(jid)
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.02)
    raise TimeoutError


def _stream_session(c, monkeypatch, dur=700.0, listen=True):
    """Stream session with faked `resolve`. After `stream.forget` it gives new URLs
    (generation 1), like a real extraction."""
    gen = {"n": 0}
    calls = []

    def resolve(u):
        calls.append(u)
        g = gen["n"]
        f = f"{_FILE}?g={g}"
        return {"formats": [{"height": 240, "label": "240p", "url": f}],
                "best_url": f, "proxy": True, "headers": _HDRS,
                "listen": ({"url": f"{_HLS}?g={g}", "headers": _HDRS}
                           if listen else None)}

    def forget(u):
        gen["n"] += 1
    monkeypatch.setattr(stream, "resolve", resolve)
    monkeypatch.setattr(stream, "forget", forget)
    sid = main.db.create_session(
        main.CON, language="fr", title="film", source_type="stream",
        media_path=_FILE, srt_source="", model_size="-", duration_secs=dur,
        transcript_json="[]", page_url=_PAGE)
    return sid, calls


def _file_session(dur=700.0, transcript="[]", srt_source=""):
    return main.db.create_session(
        main.CON, language="fr", title="local", source_type="file",
        media_path="/videos/a.mp4", srt_source=srt_source, model_size="-",
        duration_secs=dur, transcript_json=transcript)


class _Fake:
    """Faked extract_audio and transcribe_window; they record what they receive."""

    def __init__(self, monkeypatch, fail=lambda src, start: False,
                 on_window=lambda offset: None):
        self.cuts, self.windows, self.langs, self.timeouts = [], [], [], []
        self.fail, self.on_window = fail, on_window
        monkeypatch.setattr(main.media, "extract_audio", self.extract)
        monkeypatch.setattr(T, "transcribe_window", self.window)
        monkeypatch.setattr(T, "_model", lambda *a, **k: None)

    def extract(self, src, out, duration=0, progress=None, timeout=3600,
                start=0.0, length=0.0, stop=None):
        self.cuts.append((str(src), start, length))
        self.timeouts.append(timeout)
        if self.fail(src, start):
            Path(out).write_bytes(b"medio")
            raise subprocess.CalledProcessError(1, "ffmpeg")
        Path(out).write_bytes(b"RIFF")

    def window(self, model_key, wav_path, offset, language=None, on_seg=None):
        assert Path(wav_path).is_file()
        self.windows.append((model_key, offset))
        self.langs.append(language)
        self.on_window(offset)
        return [{"start": offset + 1.0, "end": offset + 3.0,
                 "text": f"l{offset:.0f}", "words": [], "tokens": []}]


def _run(c, sid, **body):
    body.setdefault("model", "small")
    j = _wait(c.post(f"/api/sessions/{sid}/transcribe", json=body).json()["job_id"])
    return j


def _sess(sid):
    s = main.db.get_session(main.CON, sid)
    s["transcript"] = json.loads(s["transcript_json"])
    s["done"] = json.loads(s["whisper_done"])
    return s


def _running_rev():
    return [j["rev"] for j in main.jobs.JOBS.values() if j["status"] == "running"]


def test_lines_arrive_window_by_window(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch)
    revs, counts = [], []

    def seen(offset):
        revs.append(_running_rev())
        counts.append(len(_sess(sid)["transcript"]))
    _Fake(monkeypatch, on_window=seen)
    j = _run(c, sid)
    assert j["status"] == "done", j["message"]
    assert revs == [[0], [1], [2]]
    assert counts == [0, 1, 2], "cada ventana queda guardada antes de la siguiente"
    starts = [s["start"] for s in _sess(sid)["transcript"]]
    assert starts == sorted(starts) and len(starts) == 3
    assert j["rev"] == 3


def test_progress_messages(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch)
    msgs = []
    _Fake(monkeypatch, on_window=lambda o: msgs.append(
        [(j["key"], j["args"], j["progress"]) for j in main.jobs.JOBS.values()
         if j["status"] == "running"][0]))
    assert _run(c, sid)["status"] == "done"
    assert msgs[0][0] == "job.first_listen"
    assert msgs[1][0] == "job.live" and msgs[1][1] == [round(100 * msgs[1][2])]
    assert 300 / 700 - 0.01 <= msgs[1][2] <= 1


def test_starts_where_the_video_is(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=5383.0)
    fake = _Fake(monkeypatch)
    assert _run(c, sid, start=1800)["status"] == "done"
    assert fake.windows[0][1] == 1798
    assert fake.cuts[0][1:] == (1798.0, 315.0)


def test_whole_film_marks_done_and_cleans_up(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch)
    _Fake(monkeypatch)
    assert _run(c, sid)["status"] == "done"
    s = _sess(sid)
    assert s["srt_source"] == "whisper" and s["model_size"] == "small"
    assert len(s["done"]) == 1
    assert s["done"][0][0] == 0 and s["done"][0][1] == pytest.approx(700.0)
    assert not list(tmp_path.glob("whisper-*.wav"))


def test_old_subtitles_stay_if_the_first_window_fails(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    old = json.dumps([{"start": 0, "end": 1, "text": "vieja", "tokens": []}])
    sid = _file_session(transcript=old, srt_source="srt")
    _Fake(monkeypatch, fail=lambda src, start: True)
    j = _run(c, sid)
    assert j["status"] == "error" and j["key"] == "err.audio_fetch"
    s = _sess(sid)
    assert s["srt_source"] == "srt" and s["transcript"][0]["text"] == "vieja"
    assert not list(tmp_path.glob("whisper-*.wav"))


def test_partial_work_stays_if_a_later_window_fails(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    _Fake(monkeypatch, fail=lambda src, start: start >= 300)
    assert _run(c, sid)["status"] == "error"
    s = _sess(sid)
    assert s["srt_source"] == "whisper"
    assert [t["text"] for t in s["transcript"]] == ["l0"]
    assert s["done"] == [[0.0, 300.0]]


def test_same_model_continues_where_it_stopped(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    _Fake(monkeypatch, fail=lambda src, start: start >= 300)
    assert _run(c, sid)["status"] == "error"
    # a translation that arrived in between isn't lost
    s = _sess(sid)
    s["transcript"][0]["text_es"] = "traducida"
    main.db.update_transcript(main.CON, sid, json.dumps(s["transcript"]), "small",
                              "whisper", 1)
    fake = _Fake(monkeypatch)
    assert _run(c, sid)["status"] == "done"
    assert [o for _, o in fake.windows] == [300, 600]
    s = _sess(sid)
    assert [t["text"] for t in s["transcript"]] == ["l0", "l300", "l600"]
    assert s["transcript"][0]["text_es"] == "traducida"


def test_other_model_starts_over(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    _Fake(monkeypatch, fail=lambda src, start: start >= 300)
    assert _run(c, sid)["status"] == "error"
    fake = _Fake(monkeypatch)
    assert _run(c, sid, model="large-v3")["status"] == "done"
    assert [o for _, o in fake.windows] == [0, 300, 600]
    s = _sess(sid)
    assert s["model_size"] == "large-v3"
    assert [t["text"] for t in s["transcript"]] == ["l0", "l300", "l600"]


def test_hls_first_then_file_and_it_sticks(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch)
    fake = _Fake(monkeypatch, fail=lambda src, start: str(src).startswith(_HLS))
    assert _run(c, sid)["status"] == "done"
    assert [s for s, _, _ in fake.cuts] == [
        f"{_HLS}?g=0", f"{_FILE}?g=0", f"{_FILE}?g=0", f"{_FILE}?g=0"]


def test_expired_urls_are_resolved_once_more(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, calls = _stream_session(c, monkeypatch)
    # the URLs from the first extraction expire from the second window on
    fake = _Fake(monkeypatch, fail=lambda src, start: "g=0" in str(src) and start >= 300)
    assert _run(c, sid)["status"] == "done"
    assert len(calls) == 2, "la extracción inicial y una más, no tres cada vez"
    after = [s for s, st, _ in fake.cuts if st >= 300 and "g=0" not in s]
    assert after and all(s.endswith("g=1") for s in after), "reintenta con la URL nueva"
    assert len(_sess(sid)["transcript"]) == 3


def test_a_failing_resolve_is_called_once_per_build(tmp_path, monkeypatch):
    """ok.ru stops answering if extracted often: no bursts."""
    c = _client(tmp_path, monkeypatch)
    sid, calls = _stream_session(c, monkeypatch)
    monkeypatch.setattr(stream, "resolve", lambda u: calls.append(u) or {})
    _Fake(monkeypatch)
    j = _run(c, sid)
    assert j["status"] == "error" and j["key"] == "err.audio_fetch"
    assert len(calls) == 1, "la construcción inicial"


def test_a_failing_forced_resolve_is_called_once(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, calls = _stream_session(c, monkeypatch)
    real = stream.resolve

    def resolve(u):
        r = real(u)
        return {} if len(calls) > 1 else r      # the forced one fails
    monkeypatch.setattr(stream, "resolve", resolve)
    _Fake(monkeypatch, fail=lambda src, start: start >= 300)
    j = _run(c, sid)
    assert j["status"] == "error" and j["key"] == "err.audio_fetch"
    assert len(calls) == 2, "una inicial y una forzada"


def test_url_still_dead_after_the_retry_is_an_error(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch)
    forgotten = []
    monkeypatch.setattr(stream, "forget", forgotten.append)
    _Fake(monkeypatch, fail=lambda src, start: start >= 300)
    j = _run(c, sid)
    assert j["status"] == "error" and j["key"] == "err.audio_fetch"
    assert forgotten == [_PAGE], "una sola vez por trabajo"


def test_focus_moves_the_next_window(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=5383.0)

    def on(offset):
        if offset == 0:
            r = c.post(f"/api/sessions/{sid}/transcribe/focus", json={"t": 3000})
            assert r.json() == {"running": True}
    fake = _Fake(monkeypatch, on_window=on)
    assert _run(c, sid)["status"] == "done"
    assert [o for _, o in fake.windows][:2] == [0, 2998]
    assert sid not in main._TR_FOCUS


def test_what_is_coming_goes_first_and_then_what_went_before(tmp_path, monkeypatch):
    """At an hour and a half of two hours: the last half hour, and then the beginning."""
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=7200.0)
    said = []
    fake = _Fake(monkeypatch, on_window=lambda o: said.append(
        [(j["key"], j["args"]) for j in main.jobs.JOBS.values() if j["status"] == "running"][0]))
    assert _run(c, sid, start=5400)["status"] == "done"
    begins = [o for _, o in fake.windows]
    back = begins.index(0)
    assert begins[0] == 5398 and begins[:back] == sorted(begins[:back]) and begins[back - 1] > 6800
    assert max(begins[back:]) < 5400
    keys = list(dict.fromkeys(k for k, _ in said))
    assert keys == ["job.first_listen", "job.live_end", "job.live_before"]


def test_it_follows_the_film_as_it_plays(tmp_path, monkeypatch):
    """The page says every few seconds where the film is, to resume it: with that it knows
    that it has got ahead of the lines, without a jump."""
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=7200.0)

    def on(offset):
        if offset == 1998:
            assert c.post(f"/api/sessions/{sid}/position", json={"pos": 4000, "film": True}).json() == {"ok": True}
    fake = _Fake(monkeypatch, on_window=on)
    assert _run(c, sid, start=2000)["status"] == "done"
    assert [o for _, o in fake.windows][:2] == [1998, 3998]
    assert sid not in main._TR_PLAY
    c.post(f"/api/sessions/{sid}/position", json={"pos": 4000, "film": True})
    assert sid not in main._TR_PLAY, "nothing is kept with no transcription running"


def test_focus_without_a_job_says_not_running(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    r = c.post(f"/api/sessions/{sid}/transcribe/focus", json={"t": 10})
    assert r.json() == {"running": False}


def test_pressing_again_moves_the_running_one(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=5383.0)
    again = []

    def on(offset):
        if offset == 0:
            again.append(c.post(f"/api/sessions/{sid}/transcribe",
                                json={"model": "small", "start": 3000}).json())
    fake = _Fake(monkeypatch, on_window=on)
    j = _run(c, sid)
    assert j["status"] == "done"
    assert again[0]["already_running"] is True
    assert [o for _, o in fake.windows][:2] == [0, 2998]


def test_session_says_which_job_is_running(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    seen = []
    _Fake(monkeypatch, on_window=lambda o: seen.append(
        c.get(f"/api/sessions/{sid}").json()["live_job"]))
    jid = c.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"}).json()["job_id"]
    assert _wait(jid)["status"] == "done"
    assert set(seen) == {jid}
    assert c.get(f"/api/sessions/{sid}").json()["live_job"] is None


def test_without_duration_it_transcribes_in_one_go(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=0)
    monkeypatch.setattr(main.media, "extract_audio",
                        lambda *a, **k: pytest.fail("sin duración no se corta"))
    monkeypatch.setattr(T, "transcribe_window",
                        lambda *a: pytest.fail("sin duración no hay ventanas"))
    heard = []
    monkeypatch.setattr(T, "_model", lambda *a, **k: None)
    monkeypatch.setattr(T, "transcribe", lambda jid, p, m, d: heard.append(p) or
                        [{"start": 0, "end": 1, "text": "x", "words": [], "tokens": []}])
    assert _run(c, sid)["status"] == "done"
    assert heard == ["/videos/a.mp4"]
    s = _sess(sid)
    assert s["srt_source"] == "whisper" and len(s["transcript"]) == 1


def test_local_file_is_cut_too(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    fake = _Fake(monkeypatch)
    assert _run(c, sid)["status"] == "done"
    assert fake.cuts[0] == ("/videos/a.mp4", 0.0, 300.0 + 15.0)


def test_start_is_clamped_to_the_film(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    fake = _Fake(monkeypatch)
    assert _run(c, sid, start=99999)["status"] == "done"
    assert fake.windows[0][1] == 698, "pasado el final se queda en la última ventana"


def test_transcribe_window_adds_the_offset(monkeypatch):
    from types import SimpleNamespace as NS
    seg = NS(start=1.0, end=2.0, text=" hola ", avg_logprob=-0.1,
             words=[NS(word=" hola", start=1.0, end=2.0)])
    model = NS(transcribe=None)
    seen = {}
    monkeypatch.setattr(T, "_model", lambda key, language=None: model)
    monkeypatch.setattr(T.nlp, "tokenize", lambda t: [t])
    monkeypatch.setattr(model, "transcribe", lambda path, **k: seen.update(k) or ([seg], None))
    monkeypatch.setattr(main.languages, "active_code", lambda: "ca")
    out = T.transcribe_window("small", "x.wav", 100.0, language="fr")
    assert seen["language"] == "fr", "el de la sesión, no el activo"
    heard = []
    T.transcribe_window("small", "x.wav", 100.0, on_seg=heard.append)
    assert heard == [102.0], "how far it has listened"
    assert out == [{"start": 101.0, "end": 102.0, "text": "hola", "logprob": -0.1,
                    "words": [{"w": "hola", "start": 101.0, "end": 102.0}],
                    "tokens": ["hola"]}]


def test_every_window_uses_the_language_of_the_session(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    monkeypatch.setattr(main.languages, "active_code", lambda: "ca")
    fake = _Fake(monkeypatch, on_window=lambda o: monkeypatch.setattr(
        main.languages, "active_code", lambda: "de"))
    assert _run(c, sid)["status"] == "done"
    assert fake.langs == ["fr", "fr", "fr"]


def test_starting_mid_film_keeps_the_lines_sorted(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    fake = _Fake(monkeypatch)
    assert _run(c, sid, start=350)["status"] == "done"
    offsets = [o for _, o in fake.windows]
    assert offsets[:3] == [348, 648, 0], offsets
    starts = [s["start"] for s in _sess(sid)["transcript"]]
    assert starts == sorted(starts) and len(starts) == len(offsets)


def test_a_translation_saved_between_windows_is_not_lost(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()

    def translate(offset):
        if offset == 300:       # a concurrent translation of the first line
            segs = _sess(sid)["transcript"]
            segs[0]["text_es"] = "traducida"
            main.db.update_transcript(main.CON, sid, json.dumps(segs), "small",
                                      "whisper", 1)
    _Fake(monkeypatch, on_window=translate)
    assert _run(c, sid)["status"] == "done"
    assert _sess(sid)["transcript"][0]["text_es"] == "traducida"


def test_a_missing_start_does_not_move_a_running_job_back(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=5383.0)

    def on(offset):
        if offset == 0:
            c.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"})
            assert sid not in main._TR_FOCUS
    _Fake(monkeypatch, on_window=on)
    assert _run(c, sid)["status"] == "done"


def test_session_deleted_mid_job_stops_the_run(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    fake = _Fake(monkeypatch, on_window=lambda o: main.db.delete_session(main.CON, sid))
    j = _run(c, sid)
    assert j["status"] == "error" and j["key"] == "err.session_gone"
    assert len(fake.windows) == 1, "no sigue con el resto de la película"


def test_slivers_do_not_make_a_session_look_unfinished(tmp_path, monkeypatch):
    """Four leftovers of 0.6 s add up to more than 1 s, but none is a gap: the film
    is done, and pressing again transcribes it again instead of doing nothing."""
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    segs = [{"start": 5.0, "end": 6.0, "text": "vieja", "tokens": []}]
    cov = [[0.6, 100.0], [100.6, 400.0], [400.6, 699.4]]
    main.db.save_whisper(main.CON, sid, json.dumps(segs), "small", json.dumps(cov), 1)
    fake = _Fake(monkeypatch)
    assert _run(c, sid)["status"] == "done"
    assert [o for _, o in fake.windows] == [0, 300, 600]
    assert [t["text"] for t in _sess(sid)["transcript"]] == ["l0", "l300", "l600"]


def test_guests_cannot_move_the_hosts_transcription(tmp_path, monkeypatch):
    _client(tmp_path, monkeypatch)
    sid = _file_session()
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert guest.post(f"/api/sessions/{sid}/transcribe/focus",
                      json={"t": 5}).status_code == 403
    # where they are is theirs to keep, but it doesn't change what is transcribed first
    monkeypatch.setattr(main.jobs, "running_with_label", lambda label: "j")
    assert guest.post(f"/api/sessions/{sid}/position", json={"pos": 5}).json() == {"ok": True}
    assert sid not in main._TR_PLAY


def test_the_model_is_loaded_before_the_first_window(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session()
    order = []
    fake = _Fake(monkeypatch, on_window=lambda o: order.append(
        ("window", [j["key"] for j in main.jobs.JOBS.values()
                    if j["status"] == "running"][0])))
    monkeypatch.setattr(T, "_model", lambda *a, **k: order.append(
        ("model", [j["key"] for j in main.jobs.JOBS.values()
                   if j["status"] == "running"][0])))
    assert _run(c, sid)["status"] == "done"
    assert order[0] == ("model", "job.model")
    assert order[1] == ("window", "job.first_listen")
    assert set(fake.timeouts) == {600}, "una ventana colgada no congela el trabajo"


def test_stream_without_duration_fetches_all_the_audio_with_fallback(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, calls = _stream_session(c, monkeypatch, dur=0)
    fake = _Fake(monkeypatch, fail=lambda src, start: str(src).startswith(_HLS))
    monkeypatch.setattr(T, "transcribe", lambda jid, p, m, d: [
        {"start": 0, "end": 1, "text": "x", "words": [], "tokens": []}])
    assert _run(c, sid)["status"] == "done"
    assert [s for s, _, _ in fake.cuts] == [f"{_HLS}?g=0", f"{_FILE}?g=0"]
    assert all(st == 0.0 and ln == 0.0 for _, st, ln in fake.cuts), "el audio entero"
    assert len(calls) == 1
    assert _sess(sid)["srt_source"] == "whisper"
    assert not list(tmp_path.glob("whisper-*.wav"))


# ---- the server looks up the line by its start ----

def _seg(start, text):
    return {"start": start, "end": start + 2.0, "text": text, "words": [],
            "tokens": [], "logprob": 0.0}


def _shifted_session(monkeypatch):
    """The browser saw [Uno, Dos, Tres]; then a line arrived earlier, so on the
    server index 1 is now «Uno» and «Dos» is 2."""
    monkeypatch.setattr(main, "_sentence_es", lambda t: "ES:" + t)
    monkeypatch.setattr(main.media, "cut_audio", lambda *a, **k: None)
    monkeypatch.setattr(main.media, "snapshot", lambda *a, **k: None)
    segs = [_seg(5.0, "Cero."), _seg(10.0, "Uno."), _seg(20.0, "Dos."),
            _seg(30.0, "Tres.")]
    return main.db.create_session(
        main.CON, language="fr", title="film", source_type="local",
        media_path="/x.mp4", srt_source="whisper", model_size="-",
        duration_secs=40, transcript_json=json.dumps(segs))


def test_seg_index_resolves_by_start():
    segs = [_seg(5.0, "a"), _seg(10.0, "b"), _seg(20.0, "c")]
    assert main._seg_index(segs, 1, None) == 1
    assert main._seg_index(segs, 1, 10.0005) == 1
    assert main._seg_index(segs, 1, 20.0) == 2
    assert main._seg_index(segs, 7, 5.0) == 0
    assert main._seg_index(segs, 1, 99.0) == -1


def test_preview_uses_the_line_the_browser_saw(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    r = c.post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 1, "seg_start": 20.0,
        "selection": "Dos"})
    assert r.json()["frase"] == "Dos."


def test_card_keeps_the_right_line_index(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    body = {"session_id": sid, "segment_index": 1, "seg_start": 20.0,
            "paraula": "Dos", "lema": "dos", "frase": "Dos."}
    cid = c.post("/api/cards", json=body).json()["card_id"]
    row = main.CON.execute("SELECT segment_index FROM cards WHERE id=?",
                           (cid,)).fetchone()
    assert row[0] == 2
    r = c.post("/api/cards/mine", json={
        "session_id": sid, "segment_index": 1, "seg_start": 20.0,
        "selection": "Dos"})
    row = main.CON.execute("SELECT segment_index, frase FROM cards WHERE id=?",
                           (r.json()["card_id"],)).fetchone()
    assert (row[0], row[1]) == (2, "Dos.")


def test_translate_caches_on_the_right_line(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    r = c.post(f"/api/sessions/{sid}/segments/1/translate?start=20.0")
    assert r.json() == {"index": 2, "text_es": "ES:Dos."}
    segs = _sess(sid)["transcript"]
    assert segs[2]["text_es"] == "ES:Dos."
    assert "text_es" not in segs[1]


def test_lookup_translates_the_right_sentence(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    r = c.post("/api/lookup", json={
        "selection": "Dos", "session_id": sid, "segment_index": 1,
        "seg_start": 20.0})
    assert r.json()["sentence_es"] == "ES:Dos."
    assert _sess(sid)["transcript"][2]["text_es"] == "ES:Dos."


def test_without_seg_start_nothing_changes(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    r = c.post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 1, "selection": "Uno"})
    assert r.json()["frase"] == "Uno."
    r = c.post(f"/api/sessions/{sid}/segments/1/translate")
    assert r.json()["index"] == 1
    cid = c.post("/api/cards", json={
        "session_id": sid, "segment_index": 1, "paraula": "Uno",
        "lema": "uno", "frase": "Uno."}).json()["card_id"]
    assert main.CON.execute("SELECT segment_index FROM cards WHERE id=?",
                            (cid,)).fetchone()[0] == 1


def _insert_on_second_read(monkeypatch, sid):
    """Between the endpoint's read and _segment_es's, a line gets in before the
    others: the second read is already shifted."""
    real = main.db.get_session
    n = {"c": 0}

    def get_session(con, s):
        if s == sid:
            n["c"] += 1
            if n["c"] == 2:
                row = real(con, s)
                segs = json.loads(row["transcript_json"])
                segs.insert(0, _seg(1.0, "Antes."))
                main.db.update_transcript(con, s, json.dumps(segs),
                                          row["model_size"], row["srt_source"],
                                          row.get("tok_version") or 0)
        return real(con, s)
    monkeypatch.setattr(main.db, "get_session", get_session)


def test_translate_survives_a_shift_between_reads(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    _insert_on_second_read(monkeypatch, sid)
    r = c.post(f"/api/sessions/{sid}/segments/1/translate?start=20.0").json()
    assert r == {"index": 3, "text_es": "ES:Dos."}
    segs = _sess(sid)["transcript"]
    assert segs[3]["text"] == "Dos." and segs[3]["text_es"] == "ES:Dos."
    assert sum("text_es" in g for g in segs) == 1


def test_lookup_survives_a_shift_between_reads(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _shifted_session(monkeypatch)
    _insert_on_second_read(monkeypatch, sid)
    r = c.post("/api/lookup", json={
        "selection": "Dos", "session_id": sid, "segment_index": 1,
        "seg_start": 20.0}).json()
    assert r["sentence_es"] == "ES:Dos."
    segs = _sess(sid)["transcript"]
    assert segs[3]["text_es"] == "ES:Dos." and sum("text_es" in g for g in segs) == 1


# ---- C1: a new transcription replaces the old one ----

def _replaced_session(monkeypatch):
    """The browser had [..., line 3 at 30 s]; a new pass replaced the whole
    transcript (lines from 118 s): none starts at 30 s."""
    sid = _shifted_session(monkeypatch)
    new = [_seg(118.0 + 10 * i, f"Whisper line {i}.") for i in range(6)]
    main.db.save_whisper(main.CON, sid, json.dumps(new), "small", "[]", 1)
    return sid


def _ncards():
    return main.CON.execute("SELECT COUNT(*) FROM cards").fetchone()[0]


def test_seg_index_is_minus_one_when_no_line_starts_there():
    segs = [_seg(5.0, "a"), _seg(10.0, "b")]
    assert main._seg_index(segs, 1, 99.0) == -1
    assert main._seg_index(segs, 7, 99.0) == -1
    assert main._seg_index(segs, 1, None) == 1


def test_mine_with_a_replaced_transcript_makes_no_card(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _replaced_session(monkeypatch)
    r = c.post("/api/cards/mine", json={
        "session_id": sid, "segment_index": 3, "seg_start": 30.0,
        "selection": "line"})
    assert r.status_code == 400 and r.json()["error_key"] == "err.line_gone"
    assert _ncards() == 0


def test_preview_with_a_replaced_transcript_is_line_gone(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _replaced_session(monkeypatch)
    r = c.post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 3, "seg_start": 30.0,
        "selection": "line"})
    assert r.status_code == 400 and r.json()["error_key"] == "err.line_gone"


def test_lookup_with_a_replaced_transcript_translates_no_other_line(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _replaced_session(monkeypatch)
    r = c.post("/api/lookup", json={
        "selection": "line", "sentence": "la frase", "session_id": sid,
        "segment_index": 3, "seg_start": 30.0}).json()
    assert r["sentence_es"] == "ES:la frase", "traduce lo que mandó el cliente"
    assert not any("text_es" in g for g in _sess(sid)["transcript"])


def test_translate_with_a_replaced_transcript_is_400(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _replaced_session(monkeypatch)
    assert c.post(f"/api/sessions/{sid}/segments/3/translate?start=30.0"
                  ).status_code == 400
    assert c.post(f"/api/sessions/{sid}/segments/-1/translate?start=30.0"
                  ).status_code == 400
    assert not any("text_es" in g for g in _sess(sid)["transcript"])


def test_create_card_keeps_the_clients_index_when_the_line_is_gone(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _replaced_session(monkeypatch)
    cid = c.post("/api/cards", json={
        "session_id": sid, "segment_index": 3, "seg_start": 30.0,
        "paraula": "Tres", "lema": "tres", "frase": "Tres."}).json()["card_id"]
    row = main.CON.execute("SELECT segment_index, frase FROM cards WHERE id=?",
                           (cid,)).fetchone()
    assert tuple(row) == (3, "Tres."), "el contenido es el del cliente"


# ---- I1: an .srt uploaded during the transcription wins ----

_SRT = b"1\n00:00:01,000 --> 00:00:02,500\nHola amigo.\n\n"


def _upload(c, sid):
    r = c.post(f"/api/sessions/{sid}/subtitles",
               files={"file": ("a.srt", _SRT, "text/plain")})
    assert r.status_code == 200, r.text


def _upload_at(c, sid, when):
    done = []

    def on_window(offset):
        if offset == when and not done:
            done.append(1)
            _upload(c, sid)
    return on_window


def test_srt_uploaded_before_the_first_window_is_not_wiped(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    _Fake(monkeypatch, on_window=_upload_at(c, sid, 0))
    j = _run(c, sid)
    s = _sess(sid)
    assert [g["text"] for g in s["transcript"]] == ["Hola amigo."]
    assert s["srt_source"] == "srt"
    assert j["status"] == "error" and j["key"] == "err.transcribe_replaced"
    assert j["message"]


def test_srt_uploaded_after_a_window_is_not_mixed_with_whisper(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    fake = _Fake(monkeypatch, on_window=_upload_at(c, sid, 300))
    j = _run(c, sid)
    s = _sess(sid)
    assert [g["text"] for g in s["transcript"]] == ["Hola amigo."]
    assert s["srt_source"] == "srt"
    assert j["key"] == "err.transcribe_replaced"
    assert [o for _, o in fake.windows] == [0, 300], "no sigue con más ventanas"


def test_a_new_transcription_after_an_upload_is_not_blocked(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    _Fake(monkeypatch, on_window=_upload_at(c, sid, 0))
    _run(c, sid)
    _Fake(monkeypatch)
    j = _run(c, sid)
    assert j["status"] == "done", j["message"]
    assert _sess(sid)["srt_source"] == "whisper"


def test_upload_without_a_running_job_leaves_no_stop_mark(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    _upload(c, sid)
    assert sid not in main._TR_STOP


# ---- minor ----

def test_resumed_run_starts_its_progress_where_it_was(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    cov = [[0.0, 400.0]]
    main.db.save_whisper(main.CON, sid, "[]", "small", json.dumps(cov), 1)
    seen = []
    _Fake(monkeypatch, on_window=lambda o: seen.append(
        [j["progress"] for j in main.jobs.JOBS.values()
         if j["status"] == "running"][0]))
    _run(c, sid)
    assert seen and seen[0] >= 0.5, seen


def test_startup_sweeps_only_whisper_wavs(tmp_path, monkeypatch):
    monkeypatch.setattr(main.config, "DL_DIR", tmp_path)
    for n in ("whisper-ab-0.wav", "whisper-ab.wav", "whisper-ab-0.part", "other.part", "other.wav", "whisper-x.mp3"):
        (tmp_path / n).write_bytes(b"x")
        os.utime(tmp_path / n, (time.time() - 7200,) * 2)
    main._sweep_whisper_wavs()
    left = {p.name for p in tmp_path.iterdir()}
    assert left >= {"other.wav", "whisper-x.mp3", "other.part"}
    assert not {"whisper-ab-0.wav", "whisper-ab.wav", "whisper-ab-0.part"} & left


# ---- round 2 ----

def test_asb_card_of_a_gone_line_records_nothing(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    old = [_seg(10.0 * i, f"Old {i}.") for i in range(5)]
    sid = main.db.create_session(
        main.CON, language="fr", title="nf", source_type="asbplayer",
        media_path="asbplayer:x", srt_source="srt", model_size="-",
        duration_secs=100, transcript_json=json.dumps(old))
    new = [_seg(118.0 + 10 * i, f"New {i}.") for i in range(6)]
    main.db.update_transcript(main.CON, sid, json.dumps(new), "-", "srt", 1)
    recorded = []
    monkeypatch.setattr(main, "_asb_record", lambda *a, **k: recorded.append(a))
    monkeypatch.setattr(main.db, "card_note_id", lambda con, cid: 7)
    monkeypatch.setattr(main, "_flush", lambda: 0)

    class Hub:
        connected = True
    monkeypatch.setattr(main.asbws, "HUB", Hub())
    r = c.post("/api/cards", json={
        "session_id": sid, "segment_index": 3, "seg_start": 30.0,
        "paraula": "Old", "lema": "old", "frase": "Old 3."}).json()
    assert recorded == [], "no graba la línea que ahora tiene ese número"
    assert r["netflix"] == "gone"
    row = main.CON.execute("SELECT segment_index, frase FROM cards WHERE id=?",
                           (r["card_id"],)).fetchone()
    assert tuple(row) == (3, "Old 3.")


def _dying_job(c, monkeypatch):
    """A live Whisper job in its window, with an .srt already uploaded."""
    import threading
    sid = _file_session(dur=700.0)
    gate = threading.Event()
    started = threading.Event()

    def on_window(offset):
        started.set()
        gate.wait(5)
    _Fake(monkeypatch, on_window=on_window)
    jid = c.post(f"/api/sessions/{sid}/transcribe",
                 json={"model": "small"}).json()["job_id"]
    assert started.wait(5)
    _upload(c, sid)
    return sid, jid, gate


def test_session_hides_the_dying_job(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, jid, gate = _dying_job(c, monkeypatch)
    try:
        assert c.get(f"/api/sessions/{sid}").json()["live_job"] is None
    finally:
        gate.set()
        _wait(jid)


def test_transcribe_during_the_dying_job_is_refused_with_a_key(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, jid, gate = _dying_job(c, monkeypatch)
    try:
        r = c.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"})
        assert r.status_code == 409 and r.json()["error_key"] == "err.transcribe_stopping"
        assert "already_running" not in r.json()
    finally:
        gate.set()
        _wait(jid)
    assert _run(c, sid)["status"] in ("done", "error")


def test_starting_the_server_again_does_not_break_a_running_transcription(tmp_path, monkeypatch):
    """On a disk without locks the app can still be open twice, and the second one
    runs the startup sweep while Whisper works."""
    monkeypatch.setattr(main, "_STARTED", False)
    c = _client(tmp_path, monkeypatch)
    sid = _file_session(dur=700.0)
    fake = _Fake(monkeypatch)
    extract = fake.extract

    def cut(src, out, *a, **k):
        extract(src, out, *a, **k)
        with TestClient(main.app):       # runs the app's startup, as uvicorn does
            pass
    monkeypatch.setattr(main.media, "extract_audio", cut)
    j = _run(c, sid)
    assert j["status"] == "done", j["message"]

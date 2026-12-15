"""Whisper por ventanas: las líneas llegan mientras el usuario mira.

Whisper y ffmpeg van siempre falseados: no se descarga ni se oye nada."""
import json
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
    res = {"formats": [{"height": 240, "label": "240p", "url": _FILE}],
           "best_url": _FILE, "proxy": True, "headers": _HDRS,
           "listen": {"url": _HLS, "headers": _HDRS} if listen else None}
    calls = []

    def resolve(u):
        calls.append(u)
        return res
    monkeypatch.setattr(stream, "resolve", resolve)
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
    """extract_audio y transcribe_window falseados; apuntan lo que reciben."""

    def __init__(self, monkeypatch, fail=lambda src, start: False,
                 on_window=lambda offset: None):
        self.cuts, self.windows = [], []
        self.fail, self.on_window = fail, on_window
        monkeypatch.setattr(main.media, "extract_audio", self.extract)
        monkeypatch.setattr(T, "transcribe_window", self.window)

    def extract(self, src, out, duration=0, progress=None, timeout=3600,
                start=0.0, length=0.0):
        self.cuts.append((str(src), start, length))
        if self.fail(src, start):
            Path(out).write_bytes(b"medio")
            raise subprocess.CalledProcessError(1, "ffmpeg")
        Path(out).write_bytes(b"RIFF")

    def window(self, model_key, wav_path, offset):
        assert Path(wav_path).is_file()
        self.windows.append((model_key, offset))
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
    assert msgs[0][0] == "job.live_first"
    assert msgs[1][0] == "job.live" and msgs[1][1] == [43]
    assert msgs[1][2] == pytest.approx(300 / 700, abs=0.01)


def test_starts_where_the_video_is(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch, dur=5383.0)
    fake = _Fake(monkeypatch)
    main.jobs.JOBS.clear()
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
    # una traducción llegada entre medias no se pierde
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
    fake = _Fake(monkeypatch, fail=lambda src, start: str(src) == _HLS)
    assert _run(c, sid)["status"] == "done"
    assert [s for s, _, _ in fake.cuts] == [_HLS, _FILE, _FILE, _FILE]


def test_expired_urls_are_resolved_once_more(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, calls = _stream_session(c, monkeypatch)
    forgotten = []
    monkeypatch.setattr(stream, "forget", forgotten.append)
    state = {"expired": True}

    def fail(src, start):
        return start >= 300 and state["expired"]

    def window(offset):
        if offset == 0:
            state["expired"] = True
    fake = _Fake(monkeypatch, fail=fail, on_window=window)
    orig = fake.extract

    def extract(src, out, *a, **k):
        # tras olvidar la URL, la siguiente extracción ya sirve
        if forgotten:
            state["expired"] = False
        return orig(src, out, *a, **k)
    monkeypatch.setattr(main.media, "extract_audio", extract)
    assert _run(c, sid)["status"] == "done"
    assert forgotten == [_PAGE], "una extracción más, no dos"
    assert len(_sess(sid)["transcript"]) == 3


def test_url_still_dead_after_the_retry_is_an_error(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    sid, _ = _stream_session(c, monkeypatch)
    forgotten = []
    monkeypatch.setattr(stream, "forget", forgotten.append)
    _Fake(monkeypatch, fail=lambda src, start: start >= 300)
    j = _run(c, sid)
    assert j["status"] == "error" and j["key"] == "err.audio_fetch"
    assert forgotten == [_PAGE]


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
    model = NS(transcribe=lambda path, **k: ([seg], None))
    monkeypatch.setattr(T, "_model", lambda key: model)
    monkeypatch.setattr(T.nlp, "tokenize", lambda t: [t])
    out = T.transcribe_window("small", "x.wav", 100.0)
    assert out == [{"start": 101.0, "end": 102.0, "text": "hola", "logprob": -0.1,
                    "words": [{"w": "hola", "start": 101.0, "end": 102.0}],
                    "tokens": ["hola"]}]

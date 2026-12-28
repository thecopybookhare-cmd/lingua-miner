"""Which lines a film is watched with: the page's, those Whisper writes, or a file's.
It is asked the first time, and can be changed at any moment."""
import json
import shutil
from pathlib import Path

import pytest

from app import main
from tests.test_any_page import env, film, opened  # noqa: F401
from tests.test_embed_web import BAD, GOOD, HEARD, JOB, SESSION, page

LINES = [{"start": 1.0, "end": 2.0, "text": "Heard.", "tokens": [], "para": 0, "audio_file": "asb-1.mp3", "text_es": "x"}]
ASK = "/api/streaming/session?site=web&episode=k3v9x"


def row(sid):
    return main.db.get_session(main.CON, sid)


def transcribed(env, done="[[0, 5400.5]]", model="small"):  # noqa: F811
    sid = film(env).json()["session_id"]
    main.db.save_whisper(main.CON, sid, json.dumps(LINES), model, done, main.nlp.TOK_VERSION)
    return sid


# ---------- the server ----------

def test_the_page_only_comes_back_when_it_is_asked_for(env):  # noqa: F811
    sid = transcribed(env)
    opened(env)
    assert row(sid)["srt_source"] == "whisper"
    opened(env, chosen=True)
    assert row(sid)["srt_source"] == "web" and "Heard." not in row(sid)["transcript_json"]
    assert env.get(ASK).json()["own"] is False


def test_only_some_of_its_lines_do_not_mix_with_what_was_heard(env):  # noqa: F811
    sid = transcribed(env)
    opened(env, chosen=True, partial=True)
    assert "Heard." not in row(sid)["transcript_json"]


@pytest.mark.parametrize("how", [{"chosen": True}, {"own": True}])
def test_what_was_transcribed_is_kept(env, monkeypatch, how):  # noqa: F811
    """It may have taken an hour. And without starting Whisper."""
    monkeypatch.setattr(main.jobs, "start", lambda *a, **k: pytest.fail("it was already heard"))
    sid = transcribed(env, model="medium")
    opened(env, **how)
    r = env.post(f"/api/sessions/{sid}/transcribe", json={"model": "small", "kept": True}).json()
    assert r == {"job_id": None, "ready": True}
    s = row(sid)
    assert (s["srt_source"], s["model_size"], s["whisper_done"]) == ("whisper", "medium", "[[0, 5400.5]]")
    line = json.loads(s["transcript_json"])[0]
    assert line["text"] == "Heard." and line["text_es"] == "x" and "audio_file" not in line, "recorded again when needed"


def test_half_a_transcription_goes_on_from_there(env, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(main, "_transcribe_work", lambda jid, s, req, sid: asked.append((s["srt_source"], s["whisper_done"], req.model)))
    sid = transcribed(env, done="[[0, 300]]", model="medium")
    opened(env, chosen=True)
    jid = env.post(f"/api/sessions/{sid}/transcribe", json={"model": "small", "kept": True}).json()["job_id"]
    while main.jobs.get(jid)["status"] == "running":
        pass
    assert asked == [("whisper", "[[0, 300]]", "medium")]


def test_asked_for_with_another_model_it_starts_again(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(main.jobs, "start", lambda *a, **k: "j1")
    sid = transcribed(env)
    opened(env, chosen=True)
    assert env.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"}).json() == {"job_id": "j1"}
    assert row(sid)["srt_source"] == "web", "until there is a new line"


def test_what_is_kept_does_not_travel_with_the_film(env):  # noqa: F811
    sid = transcribed(env)
    opened(env, chosen=True)
    assert "Heard." not in env.get(f"/api/sessions/{sid}").text + env.get("/api/sessions").text


# ---------- over the page ----------

node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
SUBS = "await start(); await subs('ok', { format: 'vtt', text: 'x' }); "


@node
def test_a_new_film_with_subtitles_asks_which(tmp_path):
    got = page(tmp_path, SUBS + """const first = [SEGS.length, asked(), offers()]; await run('page');
      return [...first, asked(), at('/api/streaming/open').length];""")
    lines, says, offers, after, opened_ = got
    assert lines == 1, "they are on screen already"
    assert "Catalan" in says and "ok.example" in says
    assert offers == ["page", "transcribe", "file"]
    assert (after, opened_) == ("", 1), "they were on: nothing else to do"


@node
def test_a_film_seen_before_does_not_ask_again(tmp_path):
    got = page(tmp_path, SUBS + "const a = asked(); webChoose(); return [a, asked() !== '', offers()];",
               **{"/api/streaming/session": {"session_id": "A", "own": False}})
    assert got == ["", True, ["page", "transcribe", "file"]], "but it can be asked for"


@node
def test_a_protected_film_does_not_ask(tmp_path):
    """There is nothing to choose: only the page's can be had."""
    assert page(tmp_path, "await start({ locked: true }); await subs('ok', { format: 'vtt', text: 'x' }); return [SEGS.length, asked()];") == [1, ""]


@node
def test_more_lines_do_not_take_the_question_away(tmp_path):
    got = page(tmp_path, SUBS + "await subs('ok', { format: 'vtt', text: 'x y' }); return [asked() !== '', at('/api/streaming/open').length];")
    assert got == [True, 2]


@node
def test_not_answering_keeps_the_ones_there(tmp_path):
    got = page(tmp_path, "initWeb(); " + SUBS + """$('ea-close').onclick(); const a = [asked(), SEGS.length];
      $('nf-subs').onclick(); return [...a, $('nf-subs').hidden, asked() !== ''];""")
    assert got == ["", 1, False, True], "and the button brings it back"


def heard(tmp_path, code, rounds, source="whisper", **more):
    job = JOB.replace("ROUNDS", json.dumps(rounds)).replace("srt_source: 'whisper'", f"srt_source: '{source}'").replace("SES", json.dumps(SESSION))
    return page(tmp_path, job + code, **{**HEARD, "/api/sessions/A": SESSION, **more})


@node
def test_transcribe_instead_of_the_pages(tmp_path):
    got = heard(tmp_path, SUBS + """await run('transcribe'); const n = at('/api/streaming/open').length, a = [at('/api/sessions/A/transcribe'), asked(), SESSION.srt_source];
      await subs('ok', { format: 'vtt', text: 'more' }); a.push(at('/api/streaming/open').length - n); webChoose(); return [...a, asked(), offers()];""", GOOD)
    body, says, source, opened_, now, offers = got
    assert body[0]["kept"] is True and says == "" and source == "whisper"
    assert opened_ == 0, "the page no longer writes there"
    assert "transcribed" in now and offers == ["page", "again", "file"]


@node
def test_a_transcription_that_goes_off_is_done_again(tmp_path):
    got = heard(tmp_path, SUBS + """await run('transcribe'); webChoose(); await run('again');
      return at('/api/sessions/A/transcribe').map((b) => [!!b.kept, !!b.again]);""", GOOD)
    assert got == [[True, False], [False, True]]


@node
def test_back_to_the_pages(tmp_path):
    got = page(tmp_path, SUBS + """await run('page'); SESSION.srt_source = 'whisper'; WEB_OWN = true; webChoose(); await run('page');
      return [at('/api/streaming/open').map((b) => [b.own, b.chosen]), WEB_OWN, asked()];""")
    assert got == [[[False, False], [False, True]], False, ""]


@node
def test_the_pages_while_it_is_being_transcribed_stops_it(tmp_path):
    """Its first line isn't there yet, so the page's are still on screen."""
    got = page(tmp_path, SUBS + """WEB_OWN = true; LIVE = { sid: 'A', jid: 'j1' }; webChoose(); const o = offers(); await run('page');
      return [o, at('/api/streaming/open').at(-1).chosen, LIVE];""")
    assert got == [["page", "file"], True, None]


@node
def test_what_was_already_transcribed_comes_at_once(tmp_path):
    got = page(tmp_path, SUBS + """await run('transcribe'); await wait(); return [WEB_OWN, asked(), LIVE];""",
               **{"POST /api/sessions/A/transcribe": {"job_id": None, "ready": True}})
    assert got == [True, "", None]


@node
def test_if_it_cannot_be_heard_the_pages_stay(tmp_path):
    got = heard(tmp_path, SUBS + "await run('transcribe'); return [SEGS.length, WEB_OWN, asked(), offers()];", BAD, source="web")
    lines, own, says, offers = got
    assert (lines, own) == (1, False)
    assert "sound" in says and offers == ["page", "file"], "and says why"


@node
def test_choosing_other_lines_is_not_a_failure(tmp_path):
    stopped = [{"status": "error", "progress": 0, "rev": 0, "message": "x", "key": "err.transcribe_replaced", "args": []}]
    got = heard(tmp_path, SUBS + "await run('transcribe'); return [WEB_DEAF, asked()];", stopped, source="web")
    assert got == ["", ""]


@node
def test_from_the_box_of_the_timing(tmp_path):
    got = page(tmp_path, SUBS + """await run('page'); openSync(); const link = !$('sync-other').hidden; $('sync-other').onclick();
      const a = [link, $('sync-box').hidden, asked() !== '']; openSync(); return [...a, asked()];""")
    assert got == [True, True, True, ""], "one at a time"


@node
def test_in_pause_the_first_lines_heard_are_seen(tmp_path):
    """No time goes by in pause: the line of now has to be looked for."""
    got = heard(tmp_path, SUBS + """V.paused = true; V.currentTime = (SESSION.transcript[0].start + SESSION.transcript[0].end) / 2;
      CUR = -1; const lines = await refreshTranscript(); return [lines, CUR];""", GOOD)
    assert got == [True, 0]


def test_the_progress_does_not_cover_the_question():
    text = (Path(main.__file__).parents[1] / "static" / "style.css").read_text(encoding="utf-8")
    assert "body.embed:has(#progress-pill:not([hidden])) :is(#embed-ask, #sync-box)" in text


@node
def test_in_the_app_the_menu_says_what_it_replaces(tmp_path):
    got = page(tmp_path, SUBS + """const span = {}; $('retranscribe-btn').querySelector = () => span; const says = [];
      for (const of of ['youtube_subs', 'whisper']) { SESSION.srt_source = of; openMoreMenu(); says.push(span.textContent); }
      return says;""")
    assert got[0].startswith("Transcribe instead of these") and got[1].startswith("Transcribe again")

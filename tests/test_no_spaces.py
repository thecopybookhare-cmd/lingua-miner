"""Japanese and Chinese without their spaCy model: the whole sentence was one word.

Someone wrote it on Reddit: «the app doesn't break Japanese sentences down into individual
words, it just translates the whole sentence». On changing the language the translator
comes by itself the first time it is needed; what splits the sentences only came with the
«Download» button, and nothing said it was missing.
"""
import json
import sys
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import failures, languages, main, nlp, nospaces, readings, spacy_models
from tests.fakebrowser import needs_node, run_page

LINE = "昨日、友達と一緒に映画を見に行きました。"


@pytest.fixture
def no_model(monkeypatch):
    monkeypatch.setattr(nlp, "_spacy", lambda: None)


def _in(code):
    return patch.object(languages, "active_code", lambda: code)


def _words(text):
    return [t["t"] for t in nlp.tokenize(text) if t["is_word"]]


def _whole(text):
    return "".join(t["t"] + t["ws"] for t in nlp.tokenize(text))


@pytest.mark.parametrize("code, text, words", [
    ("ja", LINE, ["昨日", "友達", "と", "一緒", "に", "映画", "を", "見", "に", "行き", "まし", "た"]),
    ("ja", "日本語を勉強しています", ["日本語", "を", "勉強", "し", "て", "い", "ます"]),
    ("zh", "我昨天和朋友一起去看电影了。", ["我", "昨天", "和", "朋友", "一起", "去", "看", "电影", "了"]),
    ("zh", "我昨天去看電影了！", ["我", "昨天", "去", "看", "電影", "了"]),            # traditional
    ("yue", "我唔知道佢喺邊度。", ["我", "唔", "知道", "佢", "喺", "邊", "度"]),
])
def test_each_word_on_its_own(no_model, code, text, words):
    with _in(code):
        assert _words(text) == words


def test_the_base_to_learn_and_what_kind_of_word_it_is(no_model):
    with _in("ja"):
        said = {t["t"]: (t["lemma"], t["pos"]) for t in nlp.tokenize(LINE) if t["is_word"]}
    assert said["行き"] == ("行く", "VERB") and said["見"] == ("見る", "VERB")
    assert said["映画"] == ("映画", "NOUN") and said["を"] == ("を", "ADP") and said["た"] == ("た", "AUX")


def test_it_says_how_often_each_one_is_used(no_model):
    with _in("ja"):
        assert all(t["zipf"] > 3 for t in nlp.tokenize(LINE) if t["is_word"])


@pytest.mark.parametrize("code, text", [
    ("ja", LINE), ("ja", "Tシャツが 3枚 ほしい！"), ("ja", "え？　本当…"), ("ja", "「OK」と 言った"),
    ("zh", "他说 OK，我 3 点来。"), ("ja", "ググったら iPhone 17 が出た"), ("ja", "ｶﾞﾝﾊﾞﾚ！"),
])
def test_the_line_is_still_the_same(no_model, code, text):
    with _in(code):
        assert _whole(text) == text.replace("　", " ")


def test_what_is_not_a_word_is_still_not_one(no_model):
    with _in("ja"):
        assert _words("3、…！？") == [] and nlp.tokenize("") == []


def test_how_it_is_read_is_known_too(no_model):
    with _in("ja"):
        assert readings.headword("行き", "行く", "VERB", LINE) == "行く (いく)"
        assert readings.headword("友達", "友達", "NOUN", LINE) == "友達 (ともだち)"


@pytest.mark.parametrize("code", ["fr", "ko", "ca"])
def test_the_languages_with_spaces_stay_as_they_were(no_model, code):
    with _in(code):
        assert nospaces.pieces("Bon dia a tothom") == []
        assert _words("Bon dia a tothom") == ["Bon", "dia", "a", "tothom"]


def test_without_the_splitter_either_the_app_goes_on(no_model, monkeypatch):
    monkeypatch.setattr(nospaces, "_TAGGER", None)
    monkeypatch.setitem(sys.modules, "MeCab", None)
    with _in("ja"):
        assert _words("日本語") == ["日本語"]


def test_the_model_goes_first(monkeypatch):
    import spacy
    monkeypatch.setattr(nlp, "_spacy", lambda: spacy.blank("zh"))      # one piece per character
    with _in("zh"):
        assert _words("电影") == ["电", "影"]


# ---------- once the model arrives ----------

def _session(lang, text, **kw):
    return main.db.create_session(main.CON, title=text, source_type="srt", media_path="", srt_source="srt", model_size="-",
                                  duration_secs=3, language=lang, tok_version=nlp.TOK_VERSION, **kw,
                                  transcript_json=json.dumps([{"start": 0, "end": 3, "text": text, "tokens": [
                                      {"t": text, "lemma": text, "pos": "", "is_word": True, "zipf": 0, "ws": ""}]}]))


def _download(monkeypatch, install):
    monkeypatch.setattr(main.spacy_models, "available", lambda name: False)
    monkeypatch.setattr(main.spacy_models, "install", install)
    monkeypatch.setattr(main.translate, "is_downloaded", lambda: True)
    monkeypatch.setattr(main.wikdict, "prepare", lambda: None)
    monkeypatch.setattr(main.slang, "prepare", lambda: None)
    monkeypatch.setattr(main.piper_tts, "is_downloaded", lambda: True)
    job = {}
    monkeypatch.setattr(main.jobs, "start", lambda work, **k: job.update(out=work("j")) or "j")
    monkeypatch.setattr(main.jobs, "set_progress", lambda *a, **k: None)
    assert TestClient(main.app).post("/api/setup/download").json() == {"job_id": "j"}
    return job["out"]


@pytest.fixture
def library(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    failures.reset()
    yield
    failures.reset()


def test_what_was_opened_without_it_is_split_again(library, monkeypatch):
    """Its lines stayed as one word for good, also with the model already there."""
    with _in("ja"):
        mine, other = _session("ja", "日本語を勉強しています"), _session("zh", "电影")
        out = _download(monkeypatch, lambda name: None)
        monkeypatch.setattr(nlp, "_spacy", lambda: None)
        s = TestClient(main.app).get(f"/api/sessions/{mine}").json()
    assert out == {"ok": True, "spacy": True}
    assert [t["t"] for t in s["transcript"][0]["tokens"]][:3] == ["日本語", "を", "勉強"]
    assert main.db.get_session(main.CON, other)["tok_version"] == nlp.TOK_VERSION


def test_a_model_that_does_not_arrive_is_said(library, monkeypatch):
    """It ended with «Everything downloaded»."""
    def broken(name):
        raise RuntimeError("no network")
    with _in("ja"):
        mine = _session("ja", "日本語")
        assert _download(monkeypatch, broken) == {"ok": True, "spacy": False}
    assert main.db.get_session(main.CON, mine)["tok_version"] == nlp.TOK_VERSION


def test_the_notice_is_in_the_language_of_the_app(library, monkeypatch):
    monkeypatch.setattr(nlp, "_NLPS", {})
    monkeypatch.setattr(spacy_models, "candidates", lambda name: [])
    with _in("ja"):
        assert nlp._spacy() is None
    assert ["deg.no_model", "ja"] in failures.keys()


@needs_node
def test_the_end_of_the_download_says_what_is_missing(tmp_path):
    def said(result):
        out = run_page(tmp_path, [{"eval": f"""
            setUILang("en"); pollJob = async () => ({json.dumps(result)});
            await followSetup("j"); return $("toast").textContent;"""}])
        assert out["errors"] == []
        return out["results"][0]
    assert said({"ok": True, "spacy": True}) == "Everything downloaded"
    assert "splits sentences into words" in said({"ok": True, "spacy": False})


@needs_node
@pytest.mark.parametrize("ready, opened", [(False, ["lang"]), (True, [])])
def test_changing_to_a_language_that_is_not_downloaded_offers_it(tmp_path, ready, opened):
    """Changing it in Settings only said «Language changed». In the sidebar it is the same
    (test_lang_menu.py)."""
    settings = {"language": "ja", "language_chosen": True, "languages": [], "ui_lang": "es"}
    checks = dict.fromkeys(("ffmpeg", "espeak", "translator", "forms", "dictionary", "tts", "anki"), True) | {"spacy": ready}
    out = run_page(tmp_path, [{"eval": """
        window.steps = []; openGuide = async (s) => steps.push(s); loadSessions = () => {};
        $("set-language").value = "ja"; await $("set-language").onchange(); return steps;"""}],
        responses={"/api/setup-status": {"checks": checks, "ready": ready, "has_sessions": True, "has_cards": True, "job": None},
                   "/api/settings": {**settings, "language": "fr"}, "POST /api/settings": settings})
    assert out["results"][0] == opened

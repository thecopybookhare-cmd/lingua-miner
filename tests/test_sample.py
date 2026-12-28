"""The sample video: trying the loop without looking for content or waiting for Whisper.

The sentences are written by hand, so what has to be watched is not the code
but the TEXT: that the words really exist in the language's frequency lists.
A sentence with a made-up or misspelt word would break exactly what the sample
is meant to show: the highlighting by frequency.
"""
import json

import pytest

from app import config, languages, sample
from tests.fakebrowser import needs_node, run_page


def test_only_languages_whose_sentences_can_be_vouched_for():
    """Writing sample Japanese or Korean without being able to judge the result
    would be slipping doubtful text into the first impression of the product."""
    assert set(sample.SENTENCES) <= set(languages.PROFILES) | {"es"}
    for code in ("ja", "ko", "yue", "zh", "ru"):
        assert not sample.available(code), (
            f"{code} tiene ejemplo sin que nadie haya validado las frases")


@pytest.mark.parametrize("code", sorted(sample.SENTENCES))
def test_sentences_are_short_enough_to_read_on_screen(code):
    for frase in sample.SENTENCES[code]:
        assert 15 < len(frase) < 90, f"{code}: «{frase}» no cabe cómoda"
        assert frase[-1] in ".?!", f"{code}: «{frase}» sin puntuación final"


@pytest.mark.parametrize("code", sorted(sample.SENTENCES))
def test_every_word_exists_in_the_frequency_list(code):
    """If a word isn't in wordfreq it comes out with frequency 0 and the sample
    would mark it as very rare: the exact opposite of what it teaches."""
    import re

    import wordfreq
    wf = languages.PROFILES.get(code, {}).get("wordfreq", code)
    raras = []
    for frase in sample.SENTENCES[code]:
        for w in re.findall(r"[^\W\d_]+", frase, re.UNICODE):
            if len(w) < 2:
                continue
            z = wordfreq.zipf_frequency(w.lower(), wf)
            if z < 2.0:
                raras.append((w, round(z, 2)))
    assert not raras, f"{code}: palabras que no reconoce wordfreq → {raras}"


@pytest.mark.parametrize("code", sorted(sample.SENTENCES))
def test_there_is_something_worth_recommending(code):
    """A sample where nothing goes over the threshold wouldn't show the
    highlighting."""
    import re

    import wordfreq
    wf = languages.PROFILES.get(code, {}).get("wordfreq", code)
    frecuentes = sum(
        1 for frase in sample.SENTENCES[code]
        for w in re.findall(r"[^\W\d_]+", frase, re.UNICODE)
        if wordfreq.zipf_frequency(w.lower(), wf) >= 3.5)
    assert frecuentes >= 10, f"{code}: solo {frecuentes} palabras recomendables"


def test_languages_with_a_sample_can_actually_speak_it():
    """The sample is generated with Piper: with no voice there is no audio to sync."""
    for code in sample.SENTENCES:
        if code == "es":
            continue                      # Spanish is the base language, not one being studied
        assert languages.PROFILES[code].get("piper_voice"), (
            f"{code} tiene frases de ejemplo pero ninguna voz para leerlas")


def test_the_sample_session_is_tagged_with_its_language(tmp_path):
    """The library filters by language: without a tag, the session is created and
    never seen. Exactly that happened while writing the endpoint."""
    from app import db
    con = db.connect(tmp_path / "t.db")
    sid = db.create_session(
        con, language="de", title="Deutsch — sample", source_type="local",
        media_path="/x.mp4", srt_source="sample", model_size="-",
        duration_secs=13.0, transcript_json="[]")
    assert [s["id"] for s in db.list_sessions(con, "de")] == [sid]
    assert db.list_sessions(con, "ca") == [], "no debe aparecer en otro idioma"


def test_unknown_language_is_rejected_not_crashed():
    with pytest.raises(ValueError):
        sample.build("xx")


# ---------- the "Try it with a sample" button, on the page ----------

def _sample_button_hidden(tmp_path, *, language="ca", sessions=0, downloaded=True) -> bool:
    """Does the button stay hidden on start-up? `sessions` sessions in the
    `language` library."""
    import app.main as main
    config.SETTINGS_PATH.write_text(json.dumps({"language": language}),
                                    encoding="utf-8")
    main.CON = main.db.connect(tmp_path / "t.db")
    for i in range(sessions):
        main.db.create_session(
            main.CON, language=language, title=f"vídeo {i}", source_type="local",
            media_path=f"/v{i}.mp4", srt_source="srt", model_size="-",
            duration_secs=10.0, transcript_json="[]")
    checks = dict.fromkeys(("translator", "dictionary", "forms", "spacy", "ffmpeg"), downloaded)
    setup = {"checks": {**checks, "anki": False}, "ready": downloaded, "job": None,
             "has_sessions": sessions > 0, "has_cards": False}
    out = run_page(tmp_path, hold=["/api/settings", "/api/sessions"], steps=[
        {"reply": "/api/settings"}, {"reply": "/api/sessions"},
        {"eval": 'await refreshOnboarding(); return $("sample-cta").hidden'},
    ], responses={"/api/setup-status": setup})
    assert out["results"][0] is not None, out["errors"]
    return out["results"][0]


@needs_node
def test_sample_button_shows_on_first_run(tmp_path):
    """The button depends on the settings (is there a sample for this language?) and
    on the sessions (is it empty?). It stayed hidden precisely on the first
    start-up, when it is needed. Now the sessions are requested afterwards."""
    assert _sample_button_hidden(tmp_path) is False


@needs_node
def test_no_sample_until_the_language_is_downloaded(tmp_path):
    """With no dictionary, the sample's words come out without a meaning."""
    assert _sample_button_hidden(tmp_path, downloaded=False) is True


@needs_node
def test_sample_button_stays_hidden_with_something_in_the_library(tmp_path):
    assert _sample_button_hidden(tmp_path, sessions=1) is True


@needs_node
def test_sample_button_stays_hidden_without_a_sample_for_the_language(tmp_path):
    assert not sample.available("ja")
    assert _sample_button_hidden(tmp_path, language="ja") is True

"""English words explained in English, with Open English WordNet: for the cards with only
the definition. The rows are the real ones of the 2026 edition, cut short."""
import io
import json
import zipfile

import pytest

from app import failures, languages, wikdict

FILES = {
    "entries-m.json": {
        "March": {"n": {"sense": [{"id": "march%1:28:00::", "synset": "15235650-n"}]}},
        "march": {"n": {"sense": [{"id": "march%1:04:00::", "synset": "00290406-n"}]},
                  "v": {"sense": [{"id": "march%2:38:00::", "synset": "01924488-v"}]}}},
    "entries-r.json": {
        "rain": {"n": {"sense": [{"id": "rain%1:19:00::", "synset": "11521547-n"}]},
                 "v": {"sense": [{"id": "rain%2:43:00::", "synset": "02762516-v"}]}},
        "run out": {"v": {"sense": [{"id": "run_out%2:30:00::", "synset": "00561498-v"},
                                    {"id": "run_out%2:30:01::", "synset": "99999999-v"}]}}},
    "entries-b.json": {
        "bass": {"n-1": {"sense": [{"id": "bass%1:07:01::", "synset": "04995331-n"},
                                   {"id": "bass%1:10:00::", "synset": "07044760-n"}]},
                 "n-2": {"sense": [{"id": "bass%1:13:01::", "synset": "07792492-n"}]}},
        "bright": {"a": {"sense": [{"id": "bright%3:00:00::", "synset": "00278551-a"}]},
                   "r": {"sense": [{"id": "bright%4:02:00::", "synset": "00511301-r"}]}}},
    "noun.act.json": {"00290406-n": {"definition": ["the act of marching; walking with regular steps"]}},
    "noun.time.json": {"15235650-n": {"definition": ["the month following February and preceding April"]}},
    "noun.attribute.json": {"04995331-n": {"definition": ["the lowest part of the musical range"]},
                            "07792492-n": {"definition": ["the lean flesh of a saltwater fish"]}},
    "noun.communication.json": {"07044760-n": {"definition": ["the lowest part in polyphonic music"]}},
    "noun.phenomenon.json": {"11521547-n": {"definition": ["water falling in drops from vapor condensed in the atmosphere"]}},
    "verb.motion.json": {"01924488-v": {"definition": ["march in a procession"]}},
    "verb.weather.json": {"02762516-v": {"definition": ["precipitate as rain"], "example": ["It rains"]}},
    "verb.change.json": {"00561498-v": {"definition": ["become used up; be exhausted"]}},
    "adj.all.json": {"00278551-a": {"definition": ["emitting or reflecting light readily"]}},
    "adv.manner.json": {"00511301-r": {"definition": ["with brightness"]}},
    "frames.json": {"via": "Somebody ----s something"},
}


@pytest.fixture
def wordnet(tmp_path, monkeypatch):
    """The real file, in small, taken through the usual download."""
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as z:
        for name, data in FILES.items():
            z.writestr(name, json.dumps(data))
    asked = []

    class Reply:
        content = body.getvalue()
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
    monkeypatch.setattr(wikdict.requests, "get", lambda url, **k: asked.append(url) or Reply())
    monkeypatch.setattr(wikdict.config, "MODELS_DIR", tmp_path)
    for table in ("_CONS", "_FOUND", "_THREADS", "_FAILED_AT", "_WD", "_FOLDS"):
        monkeypatch.setattr(wikdict, table, {})
    monkeypatch.setattr(languages, "active_code", lambda: "en")
    return asked


def test_a_word_has_its_definitions_with_their_category(wordnet):
    assert wikdict.definitions("rain") == [
        ("water falling in drops from vapor condensed in the atmosphere", "noun"), ("precipitate as rain", "verb")]
    assert wikdict.definitions("Bright") == [
        ("emitting or reflecting light readily", "adj"), ("with brightness", "adv")]
    # an expression with a sense that has no text
    assert wikdict.definitions("run out") == [("become used up; be exhausted", "verb")]
    assert wikdict.definitions("whom") == []


def test_two_words_written_the_same_take_turns(wordnet):
    """A card has room for three: with the ones of the voice first, the fish never came out."""
    assert [g for g, _ in wikdict.definitions("bass")] == [
        "the lowest part of the musical range", "the lean flesh of a saltwater fish",
        "the lowest part in polyphonic music"]


def test_the_common_word_goes_before_the_name(wordnet):
    assert wikdict.definitions("march") == [
        ("the act of marching; walking with regular steps", "noun"), ("march in a procession", "verb"),
        ("the month following February and preceding April", "name")]


def test_it_is_downloaded_once_and_only_for_english(wordnet, monkeypatch):
    wikdict.definitions("rain")
    wikdict.definitions("bass")
    assert len(wordnet) == 1 and wordnet[0].endswith("english-wordnet-2026-json.zip")
    assert wikdict.has_definitions()
    monkeypatch.setattr(languages, "active_code", lambda: "fr")
    assert not wikdict.has_definitions() and wikdict.definitions("pluie") == []
    assert len(wordnet) == 1


def test_without_it_the_cards_say_that_they_carry_the_translation(wordnet, monkeypatch):
    """The other notice, «the words come up without a definition», would be about the popup,
    whose dictionary is fine."""
    failures.reset()
    monkeypatch.setattr(failures, "PAUSES", ())
    monkeypatch.setattr(wikdict, "_open", lambda *a: (_ for _ in ()).throw(OSError("cut")))
    assert wikdict.definitions("rain") == []
    for th in list(wikdict._THREADS.values()):
        th.join(5)
    assert failures.keys() == [["deg.no_definitions", "en"]]
    assert "traducción" in failures.active()[0]
    wikdict.forget_definitions()                     # they went back to translations
    assert failures.keys() == []

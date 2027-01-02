"""How a Japanese word is read, in the popup and behind the card (app/readings.py)."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app import languages, main, nlp, readings

# What Sudachi, the tokenizer of spaCy's Japanese model, says of each piece: how it is read there
SAID = {
    "昨日、友達と映画を見た。": "昨日=キノウ 、=、 友達=トモダチ と=ト 映画=エイガ を=ヲ 見=ミ た=タ 。=。",
    "学校へ行った。": "学校=ガッコウ へ=ヘ 行っ=イッ た=タ 。=。",
    "門が開いた。": "門=モン が=ガ 開い=ヒライ た=タ 。=。",
    "また来なかった。": "また=マタ 来=コ なかっ=ナカッ た=タ 。=。",
    "このカレーは辛かった。": "この=コノ カレー=カレー は=ハ 辛かっ=ツラカッ た=タ 。=。",
    "何を見た？": "何=ナン を=ヲ 見=ミ た=タ ？=?", "何ですか": "何=ナン です=デス か=カ",
    "私は九時に来た。": "私=ワタクシ は=ハ 九=キュウ 時=ジ に=ニ 来=キ た=タ 。=。",
    "東京タワーへ": "東京=トウキョウ タワー=タワー へ=ヘ",
    "謎鱻だ": "謎=ナゾ 鱻=鱻 だ=ダ",
    "開く": "開く=ヒラク", "食べる": "食べる=タベル", "一緒に": "一緒=イッショ に=ニ", "出来た": "出来=デキ た=タ",
}


def _tokens(text):
    out = []
    for piece in SAID[text].split():
        t, kana = piece.split("=")
        out.append(SimpleNamespace(text=t, whitespace_="", lemma_=t, morph=SimpleNamespace(get=lambda k, kana=kana: [kana] if kana and k == "Reading" else [])))
    return out


@pytest.fixture(autouse=True)
def japanese(monkeypatch):
    monkeypatch.setattr(nlp, "_spacy", lambda: SimpleNamespace(tokenizer=_tokens))
    with patch.object(languages, "active_code", lambda: "ja"):
        yield


@pytest.mark.parametrize("word, line, kana", [
    ("昨日", "昨日、友達と映画を見た。", "きのう"),
    ("行っ", "学校へ行った。", "いっ"),
    ("何", "何を見た？", "なに"), ("何", "何ですか", "なん"),   # the tokenizer always says «なん»
    ("私", "私は九時に来た。", "わたし"),                      # and «わたくし», which is for speeches
    ("九時", "私は九時に来た。", "くじ"),                      # and piece by piece, «きゅうじ»
    ("東京タワー", "東京タワーへ", "とうきょうたわー"),      # several pieces at once
    ("食べる", "", "たべる"),
    ("食べる", "学校へ行った。", "たべる"),                     # it isn't in that line
    ("へ", "学校へ行った。", ""),                              # it already says how it is read
    ("鱻", "謎鱻だ", ""), ("謎鱻", "謎鱻だ", ""),                # the dictionary doesn't know
])
def test_how_it_is_read_there(word, line, kana):
    SAID.setdefault("鱻", "鱻=鱻"), SAID.setdefault("謎鱻", "謎=ナゾ 鱻=鱻")
    assert readings.kana(word, line) == kana


@pytest.mark.parametrize("word, lemma, line, kana", [
    ("行っ", "行く", "学校へ行った。", "いく"),
    ("見", "見る", "昨日、友達と映画を見た。", "みる"),
    ("開い", "開く", "門が開いた。", "あく, ひらく"),  # two verbs: the tokenizer can't tell them apart
    ("辛かっ", "辛い", "このカレーは辛かった。", "からい, つらい"),
    ("何", "何", "何を見た？", "なに"),
    ("来", "来る", "また来なかった。", "くる"),       # こ, き, く: the only one that does this
    ("出来", "出来る", "出来た", "できる"),
    ("昨日", "昨日", "昨日、友達と映画を見た。", "きのう"),
])
def test_how_its_dictionary_form_is_read(word, lemma, line, kana):
    """It is the one to learn, and the one in the line says which it is."""
    assert readings.headword(word, lemma, "VERB", line) == f"{lemma} ({kana})"


def test_what_needs_no_reading():
    assert readings.headword("タワー", "タワー", "NOUN", "東京タワーへ") == ""
    assert readings.headword("一緒に", "一緒 に", "EXPR", "") == "一緒に (いっしょに)"


def _info(word, lemma, line, pos="VERB"):
    with patch.object(nlp, "selection_info", lambda *a: {"lemma": lemma, "pos": pos, "separable": ""}), \
         patch.object(main, "_phrase_info", lambda *a: None), patch.object(main, "_word_es", lambda *a: "to go"), \
         patch.object(main, "_respelled", lambda *a: ""), patch.object(main, "_known_word", lambda *a: True):
        return main._word_info(word, line)


def test_it_goes_behind_the_card_and_in_the_popup():
    info = _info("行っ", "行く", "学校へ行った。")
    assert info["headword"] == "行く (いく)" and info["gloss_key"] == "行く"
    assert main._card_word(info) == "行く (いく) — to go"


def test_the_other_languages_stay_as_they_were():
    with patch.object(languages, "active_code", lambda: "zh"):
        assert _info("行っ", "行く", "学校へ行った。")["headword"] == ""


def test_without_either_splitter_there_is_none(monkeypatch):
    """Without the model, the other one knows it too (test_no_spaces.py)."""
    monkeypatch.setattr(nlp, "_spacy", lambda: None)
    monkeypatch.setattr(readings.nospaces, "pieces", lambda text: [])
    assert readings.kana("昨日", "") == "" and _info("昨日", "昨日", "", "NOUN")["headword"] == ""


def test_its_sounds_are_those_of_the_reading():
    """espeak reads a kanji as «Chinese letter»."""
    with patch.object(main.ipa, "ipa", lambda t: f"/{t}/"):
        assert main._ipa("昨日", "昨日、友達と映画を見た。", "昨日") == "/きのう/"
        assert main._ipa("へ", "学校へ行った。", "へ") == "/へ/"
        assert main._ipa("開い", "門が開いた。", "開く") == "", "nobody knows which of the two"


@pytest.fixture
def real():
    """Only where Sudachi is installed: it comes with the Japanese model."""
    pytest.importorskip("sudachipy"), pytest.importorskip("sudachidict_core")
    import spacy
    return spacy.blank("ja")


def test_the_real_tokenizer_says_that(real):
    for line, said in SAID.items():
        pieces = [(t.text, next(iter(t.morph.get("Reading")), "")) for t in real.tokenizer(line)]
        assert pieces == [tuple(x.split("=")) for x in said.split()], line


@pytest.mark.parametrize("line, word, kana", [
    ("今日は一人で学校へ行った。", "一人", "ひとり"), ("まだ誰も来ない。", "来", "くる"),
    ("何も知らない。", "何", "なに"), ("何と言った？", "何", "なん"), ("何時に起きる？", "何時", "なんじ"),
    ("日本の冬は寒い。", "日本", "にほん"), ("明日、電車で来ます。", "明日", "あした"),
    ("二十歳になりました。", "二十歳", "はたち"), ("お母さんは上手に話す。", "上手", "じょうず"),
    ("早く帰ろう。", "帰ろう", "かえる"), ("二人で行こう。", "二人", "ふたり"),
])
def test_everyday_sentences_with_the_real_tokenizer(real, monkeypatch, line, word, kana):
    monkeypatch.setattr(nlp, "_spacy", lambda: real)
    lemma = next(t.lemma_ for t in real.tokenizer(line) if t.text == word)
    assert readings.headword(word, lemma, "", line) == f"{lemma} ({kana})"

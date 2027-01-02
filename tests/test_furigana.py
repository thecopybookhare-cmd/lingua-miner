"""The reading over the kanji on the Anki card: app/readings.py and app/anki.py."""
import re

import pytest

from app import anki, apkg, config, languages, nlp, notetypes, readings

FULL = [*config.NOTE_FIELDS, *config.NOTE_FIELDS_READING]
CARD = {"paraula": "行っ", "lema": "行く", "paraula_es": "行く (いく) — ir", "frase": "昨日、友達と学校へ行った。",
        "frase_es": "Ayer fui al colegio con un amigo.", "language": "ja"}


@pytest.fixture(autouse=True)
def without_the_model(monkeypatch):
    """With the splitter that always comes: the model of spaCy may not be there."""
    pytest.importorskip("MeCab"), pytest.importorskip("ipadic")
    monkeypatch.setattr(nlp, "_spacy", lambda: None)
    with languages.held("ja"):
        yield


def shown(field: str) -> str:
    """What Anki's own filter, {{furigana:…}}, makes of it (rslib/src/template_filters.rs)."""
    return re.sub(r" ?([^ >]+?)\[(.+?)\]", r"<ruby><rb>\1</rb><rt>\2</rt></ruby>", field)


def over(field: str) -> list[tuple[str, str]]:
    return re.findall(r"<rb>(.*?)</rb><rt>(.*?)</rt>", shown(field))


@pytest.mark.parametrize("word, kana, field", [
    ("行く", "いく", "行[い]く"), ("友達", "ともだち", "友達[ともだち]"),
    ("取り出す", "とりだす", "取[と]り 出[だ]す"), ("お母さん", "おかあさん", "お 母[かあ]さん"),
    ("言い合い", "いいあい", "言[い]い 合[あ]い"),
    ("サッカー部", "さっかーぶ", "サッカー 部[ぶ]"),
    ("1人", "ひとり", "1人[ひとり]"),                 # it doesn't fit piece by piece: over the whole word
    ("聞き聞き", "ききききき", "聞き聞き[ききききき]"),     # nor if it can be shared out in two ways
])
def test_only_the_kanji_have_it(word, kana, field):
    assert readings.written(readings.over(word, kana)) == field


def test_the_sentence_has_it_over_each_word():
    field = readings.card(CARD)["FraseLectura"]
    assert over(field) == [("昨日", "きのう"), ("友達", "ともだち"), ("学校", "がっこう"), ("行", "い")]
    assert re.sub(r"<rt>.*?</rt>|<[^>]+>", "", shown(field)) == CARD["frase"], "and nothing else changes"


def test_so_does_the_word_as_it_is_read_there():
    assert readings.card(CARD)["Lectura"] == "行[い]っ"
    assert readings.card({**CARD, "paraula": "来", "lema": "来る", "frase": "また来なかった。"})["Lectura"] == "来[こ]"


@pytest.mark.parametrize("line, kana", [
    ("九時に来て", ["くじ", "き"]), ("私は日本人だ", ["わたし", "にほんじん"]),
    ("何を見た？", ["なに", "み"]), ("何ですか", ["なん"]), ("何て言った？", ["なん", "い"]),
    ("何人いる？", ["なんにん"]), ("何も知らない、何で？", ["なに", "し", "なん"]),
])
def test_as_people_say_it(line, kana):
    assert [k for _, k in over(readings.card({**CARD, "frase": line, "paraula": "x"})["FraseLectura"])] == kana


def test_both_where_nobody_can_tell():
    got = readings.card({**CARD, "paraula": "開い", "lema": "開く", "frase": "門が開いた。"})
    assert got["Lectura"] == "開[あ, ひら]い"
    assert over(got["FraseLectura"]) == [("門", "もん"), ("開", "あ, ひら")]


def test_what_has_no_kanji_needs_none():
    assert readings.card({**CARD, "paraula": "タワー", "lema": "タワー", "frase": "タワーへ。"}) == {"Lectura": "", "FraseLectura": ""}


def test_brackets_and_signs_of_the_line_are_not_readings():
    field = readings.card({**CARD, "frase": "[音楽] 行く <i>"})["FraseLectura"]
    assert over(field) == [("音楽", "おんがく"), ("行", "い")]
    assert shown(field).startswith("&#91;<ruby>") and "&lt;i&gt;" in field


def test_the_line_keeps_its_spaces_and_its_breaks():
    line = "ねえ  行こう\n友達と"
    field = readings.card({**CARD, "frase": line})["FraseLectura"]
    assert re.sub(r"<rt>.*?</rt>|<[^>]+>", "", shown(field)) == line


@pytest.mark.parametrize("word, bold", [("行っ", "<b><ruby><rb>行</rb><rt>い</rt></ruby>っ</b>"), ("友", "<b><ruby><rb>友達</rb><rt>ともだち</rt></ruby></b>"),
                                        ("友達と", "<b><ruby><rb>友達</rb><rt>ともだち</rt></ruby>と</b>")])
def test_the_word_is_still_marked_in_the_cards_of_a_sentence(word, bold):
    fields = anki.build_note({**CARD, "paraula": word, "kind": "sentence"}, "D")["fields"]
    assert bold in shown(fields["FraseLectura"]) and fields["Frase"] == notetypes.mark(CARD["frase"], word)
    assert "<b>" not in anki.build_note(CARD, "D")["fields"]["FraseLectura"]


def test_while_studying_another_language_it_is_the_same(monkeypatch):
    """The ones that were waiting for Anki to open go then, whatever is being studied."""
    want = readings.card(CARD)
    monkeypatch.setattr(nlp, "_spacy", lambda: None if languages.active_code() == "ja" else pytest.fail("that is the French one"))
    with languages.held("fr"):
        assert readings.card(CARD) == want


def test_a_card_never_waits_for_it(monkeypatch):
    def broken(*a):
        raise RuntimeError("the splitter")
    monkeypatch.setattr(readings.nospaces, "pieces", broken)
    fields = anki.build_note(CARD, "D")["fields"]
    assert fields["Paraula"] == "行っ" and not fields.get("FraseLectura")


@pytest.mark.parametrize("code", ["fr", "zh", "", None])
def test_the_other_languages_have_no_such_fields(code):
    assert list(anki.build_note({**CARD, "language": code}, "D")["fields"]) == config.NOTE_FIELDS


@pytest.mark.parametrize("kind", anki.CARD_KINDS)
@pytest.mark.parametrize("layout", anki.CARD_LAYOUTS)
def test_the_design_shows_it_only_where_it_is(layout, kind):
    before, with_it = anki.templates(layout, config.NOTE_FIELDS, kind), anki.templates(layout, FULL, kind)
    assert before == anki.templates(layout, None, kind) and "Lectura" not in "".join(before), "nothing changes for the others"
    for field, reading in (("Paraula", "Lectura"), ("Frase", "FraseLectura")):
        assert "".join(with_it).count("{{furigana:" + reading + "}}") == "".join(before).count("{{" + field + "}}") == 1
        assert "{{^X}}{{Y}}{{/X}}".replace("X", reading).replace("Y", field) in "".join(with_it)
    only_one = "".join(anki.templates(layout, [*config.NOTE_FIELDS, "Lectura"], kind))
    assert "{{furigana:Lectura}}" in only_one and "FraseLectura" not in only_one


def test_it_is_hidden_until_the_mouse_is_over_it():
    for css in (anki.CARD_CSS, anki.SENTENCE_CSS):
        assert re.search(r"rt \{[^}]*visibility: hidden", css) and re.search(r"ruby:hover rt[^{]*\{ visibility: visible", css)
        assert "@media (hover: none)" in css, "a phone has no mouse: there, on the back"


class Anki:
    """An Anki with these note types: {name: fields}."""
    def __init__(self, **types):
        self.types, self.notes, self.templates = {k: list(v) for k, v in types.items()}, [], {}

    def __call__(self, action, **p):
        if action == "modelNames":
            return list(self.types)
        if action == "modelFieldNames":
            return list(self.types[p["modelName"]])
        if action == "modelFieldAdd":
            self.types[p["modelName"]].append(p["fieldName"])
        if action == "createModel":
            self.types[p["modelName"]] = list(p["inOrderFields"])
            self.templates[p["modelName"]] = {t["Name"]: {"Front": t["Front"], "Back": t["Back"]} for t in p["cardTemplates"]}
        if action == "updateModelTemplates":
            self.templates[p["model"]["name"]] = p["model"]["templates"]
        if action == "modelTemplates":
            return self.templates.get(p["modelName"], {"Card 1": {"Front": anki.FRONT, "Back": anki.BACK}})
        if action == "modelStyling":
            return {"css": anki.CARD_CSS}
        if action == "addNote":
            self.notes.append(p["note"])
            return len(self.notes)
        return []


@pytest.fixture
def an_anki(monkeypatch, tmp_path):
    def make(**types):
        a = Anki(**types)
        monkeypatch.setattr(anki, "invoke", a)
        return a
    monkeypatch.setattr(config, "ANKI_DESIGN_PATH", tmp_path / "design.json")
    return make


def test_the_fields_come_with_the_first_japanese_card(an_anki):
    a = an_anki(LinguaMiner=config.NOTE_FIELDS)
    anki.send_card({**CARD, "language": "fr"}, "D")
    assert a.types["LinguaMiner"] == config.NOTE_FIELDS and not a.templates, "Anki has to sync it all after a new field"
    anki.send_card(CARD, "D")
    assert a.types["LinguaMiner"] == FULL and a.notes[-1]["fields"]["Lectura"] == "行[い]っ"
    assert a.templates["LinguaMiner"]["Card 1"]["Front"] == anki.templates("reading", FULL)[0]
    anki.send_card({**CARD, "language": "fr"}, "D")
    assert a.templates["LinguaMiner"]["Card 1"]["Front"] == anki.templates("reading", FULL)[0], "and they stay"


def test_a_new_note_type_has_them_from_the_start(an_anki):
    a = an_anki()
    anki.send_card({**CARD, "kind": "sentence"}, "D")
    assert a.types == {"LinguaMiner Sentence": [*config.NOTE_FIELDS_SENTENCE, *config.NOTE_FIELDS_READING]}
    assert "{{furigana:FraseLectura}}" in a.templates["LinguaMiner Sentence"]["Card 1"]["Front"]


LAPIS = ["Expression", "ExpressionFurigana", "ExpressionReading", "MainDefinition", "Sentence", "SentenceFurigana", "Picture"]


def test_in_a_note_type_of_theirs_each_goes_to_its_field(an_anki):
    places = notetypes.guess(LAPIS)
    assert (places["word_reading"], places["sentence_reading"]) == ("ExpressionFurigana", "SentenceFurigana")
    a = an_anki(Lapis=LAPIS)
    theirs = {"use": {"word": "Lapis"}, "fields": {"word": {"Lapis": places}}}
    anki.send_card(CARD, "D", "reading", theirs)
    got = a.notes[0]["fields"]
    assert got["ExpressionFurigana"] == "行[い]っ" and got["SentenceFurigana"].startswith("昨日[きのう]")
    assert got["Expression"] == "行っ" and a.types["Lapis"] == LAPIS


@pytest.mark.parametrize("front, want", [("{{Word Reading}}", "いっ"), ("{{furigana:Word Reading}}", "行[い]っ"),
                                         ("{{kana:Word Reading}}", "行[い]っ")])
def test_as_their_design_expects_it(an_anki, front, want):
    """A field that is shown as it is can't have the brackets: then, only how it is read."""
    fields = ["Word", "Word Reading", "Sentence"]
    a = an_anki(Mine=fields)
    a.templates["Mine"] = {"Card 1": {"Front": front, "Back": ""}}
    places = notetypes.guess(fields)
    assert places["word_reading"] == "Word Reading" and places["sentence_reading"] == ""
    anki.send_card(CARD, "D", "reading", {"use": {"word": "Mine"}, "fields": {"word": {"Mine": places}}})
    assert a.notes[0]["fields"]["Word Reading"] == want


def test_it_is_not_put_where_it_was_not_asked():
    assert not any(notetypes.guess(["Front", "Back"])[what] for what in ("word_reading", "sentence_reading"))


def test_the_file_for_anki_has_them_too(tmp_path):
    import sqlite3
    import zipfile
    cards = [{**CARD, "id": "a"}, {**CARD, "id": "b", "language": "fr", "paraula": "vague"}, {**CARD, "id": "c", "kind": "sentence"}]
    assert apkg.build(cards, "D", tmp_path / "x.apkg") == 3
    with zipfile.ZipFile(tmp_path / "x.apkg") as z:
        z.extract("collection.anki2", tmp_path)
    con = sqlite3.connect(tmp_path / "collection.anki2")
    import json
    models = {m["id"]: [f["name"] for f in m["flds"]] for m in json.loads(con.execute("select models from col").fetchone()[0]).values()}
    rows = [(len(models[str(mid)] if str(mid) in models else models[mid]), flds.split("\x1f")) for mid, flds in con.execute("select mid, flds from notes order by id")]
    assert [n for n, _ in rows] == [13, 11, 13] and all(n == len(f) for n, f in rows)
    assert "行[い]っ" in rows[0][1] and con.execute("select count(*) from cards").fetchone()[0] == 3

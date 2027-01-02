"""The cards in the person's own note type (issue 65): what goes in each of its fields.

The app only adds notes there. The design and the fields are the person's."""
import pytest

from app import notetypes

# Field names of note types people really use for mining
LAPIS = ["Expression", "ExpressionFurigana", "ExpressionReading", "ExpressionAudio", "SelectionText",
         "MainDefinition", "DefinitionPicture", "Sentence", "SentenceFurigana", "SentenceAudio", "Picture",
         "Glossary", "Hint", "IsWordAndSentenceCard", "IsClickCard", "IsSentenceCard", "IsAudioCard",
         "PitchPosition", "PitchCategories", "Frequency", "FreqSort", "MiscInfo"]
MIGAKU = ["Sentence", "Translation", "Target Word", "Definitions", "Screenshot", "Sentence Audio",
          "Word Audio", "Images", "Example Sentences", "Is Vocabulary Card", "Is Audio Card"]
SPANISH = ["Palabra", "Frase", "Traducción", "Imagen", "Audio"]


def test_the_fields_of_known_note_types_are_guessed():
    lapis = notetypes.guess(LAPIS)
    assert lapis["word"] == "Expression" and lapis["sentence"] == "Sentence"
    assert lapis["audio"] == "SentenceAudio" and lapis["picture"] == "Picture"
    assert lapis["definition"] == "MainDefinition" and lapis["freq"] == "Frequency"
    assert lapis["source"] == "MiscInfo"
    migaku = notetypes.guess(MIGAKU)
    assert migaku["word"] == "Target Word" and migaku["sentence"] == "Sentence"
    assert migaku["sentence_tr"] == "Translation" and migaku["definition"] == "Definitions"
    assert migaku["audio"] == "Sentence Audio" and migaku["picture"] == "Screenshot"
    assert migaku["examples"] == "Example Sentences"


def test_accents_spaces_and_capitals_do_not_matter():
    spanish = notetypes.guess(SPANISH)
    assert spanish["word"] == "Palabra" and spanish["sentence"] == "Frase"
    assert spanish["picture"] == "Imagen" and spanish["audio"] == "Audio"
    assert spanish["sentence_tr"] == "Traducción"
    assert notetypes.guess(["target_word", "SENTENCE"])["word"] == "target_word"


def test_what_a_word_means_is_never_lost_if_there_is_where_to_put_it():
    # no field for the word's translation: with the definition, or with the sentence's
    assert notetypes.guess(MIGAKU)["word_tr"] == "Definitions"
    assert notetypes.guess(SPANISH)["word_tr"] == "Traducción"
    # nor for the definition: with the word's meaning
    assert notetypes.guess(["Word", "Sentence", "Meaning"])["definition"] == "Meaning"


@pytest.mark.parametrize("names", [["Front", "Back"], ["Anverso", "Reverso"], ["Uno", "Dos", "Tres"]])
def test_a_note_type_with_two_sides_gets_the_question_in_one_and_the_answer_in_the_other(names):
    m = notetypes.guess(names)
    assert {m[k] for k in ("word", "sentence", "picture", "audio")} == {names[0]}
    assert {m[k] for k in ("word_tr", "sentence_tr", "definition", "notes")} == {names[1]}


def test_the_question_of_a_sentence_card_is_the_sentence():
    # the only field for the question, called «Expression», takes it
    subs2srs = notetypes.guess(["SequenceMarker", "Expression", "Meaning", "Audio", "Snapshot"], "sentence")
    assert subs2srs["sentence"] == "Expression" and subs2srs["word"] == "" and subs2srs["word_tr"] == "Meaning"
    assert subs2srs["sentence_tr"] == "Meaning", "its translation is what the card is for"
    # and the word goes behind, where it says what it means
    sides = notetypes.guess(["Front", "Back"], "sentence")
    assert sides["sentence"] == sides["picture"] == "Front" and sides["word"] == "Back"
    assert notetypes.guess(MIGAKU, "sentence") == notetypes.guess(MIGAKU)


def test_with_a_single_field_everything_goes_in_it():
    places = notetypes.guess(["Todo"])
    assert {f for what, f in places.items() if what not in notetypes.READINGS} == {"Todo"}
    assert {places[what] for what in notetypes.READINGS} == {""}, "«行[い]く» is only for a field that is for it"


def test_every_guess_is_a_field_that_exists():
    for names in (LAPIS, MIGAKU, SPANISH, ["Front", "Back"]):
        m = notetypes.guess(names)
        assert set(m) == set(notetypes.CONTENT)
        assert all(f == "" or f in names for f in m.values())


OURS = {"Paraula": "Wellen", "ParaulaES": "wave", "Frase": "Vor den Wellen.", "FraseES": "Of the waves.",
        "Audio": "[sound:a.mp3]", "Imatge": '<img src="i.gif">', "Font": "Am Meer @ 0:13", "Freq": "medium",
        "Definicio": "wave (of water)", "Exemples": "", "Notes": ""}


def test_each_thing_goes_to_its_field():
    m = notetypes.guess(MIGAKU)
    f = notetypes.fill(OURS, m, MIGAKU)
    assert f["Target Word"] == "Wellen" and f["Sentence"] == "Vor den Wellen."
    assert f["Translation"] == "Of the waves." and f["Sentence Audio"] == "[sound:a.mp3]"
    # two things in the same field, one under the other
    assert f["Definitions"] == "wave<br>wave (of water)"
    # nothing is sent for the fields that are theirs only, and nothing with our names
    assert "Word Audio" not in f and "Paraula" not in f


def test_what_is_empty_leaves_no_blank_lines():
    m = notetypes.guess(["Front", "Back"])
    f = notetypes.fill({**OURS, "Audio": "", "Definicio": ""}, m, ["Front", "Back"])
    assert f["Front"] == 'Wellen<br>Vor den Wellen.<br><img src="i.gif">'
    assert "<br><br>" not in f["Back"] and f["Back"].startswith("wave<br>Of the waves.")


def test_the_first_field_is_never_empty():
    """Anki refuses a note whose first field is empty, and the card would never arrive."""
    names = ["Key", "Word", "Sentence"]
    m = {**dict.fromkeys(notetypes.CONTENT, ""), "word": "Word", "sentence": "Sentence"}
    assert notetypes.fill(OURS, m, names)["Key"] == "Wellen"
    # or it has something assigned that this card doesn't have
    m["definition"] = "Key"
    assert notetypes.fill({**OURS, "Definicio": ""}, m, names)["Key"] == "Wellen"
    # a sentence card is known by its sentence
    assert notetypes.fill({**OURS, "Definicio": ""}, m, names, kind="sentence")["Key"] == "Vor den Wellen."


def test_a_field_that_was_renamed_in_anki_is_left_out():
    m = {**dict.fromkeys(notetypes.CONTENT, ""), "word": "Word", "sentence": "Gone"}
    assert notetypes.fill(OURS, m, ["Word", "Sentence"]) == {"Word": "Wellen"}


def test_adding_later_does_not_wipe_what_the_field_has():
    """The voice of a card that came out without it, in a field shared with the picture."""
    m = notetypes.guess(["Front", "Back"])
    now = {"Front": 'Wellen<br><img src="i.gif">', "Back": "wave"}
    assert notetypes.add({"Audio": "[sound:a.mp3]", "Imatge": '<img src="i.gif">'}, m, now) == {
        "Front": 'Wellen<br><img src="i.gif"><br>[sound:a.mp3]'}
    # a field of its own: just that
    m = notetypes.guess(MIGAKU)
    assert notetypes.add({"Audio": "[sound:a.mp3]"}, m, {"Sentence Audio": ""}) == {
        "Sentence Audio": "[sound:a.mp3]"}
    # it was already there, or there is nowhere to put it
    assert notetypes.add({"Audio": "[sound:a.mp3]"}, m, {"Sentence Audio": "[sound:a.mp3]"}) == {}
    assert notetypes.add({"Audio": "[sound:a.mp3]"}, {**m, "audio": ""}, {"Sentence": ""}) == {}


@pytest.mark.parametrize("templates,cloze", [
    ({"Cloze": {"Front": "{{cloze:Text}}", "Back": "{{cloze:Text}}<br>{{Extra}}"}}, True),
    ({"Card 1": {"Front": "{{type:cloze:Text}}", "Back": ""}}, True),
    ({"Card 1": {"Front": "{{Front}}", "Back": "{{FrontSide}}{{hint:cloze}}"}}, False),
    ({}, False)])
def test_cloze_note_types_are_recognised(templates, cloze):
    assert notetypes.is_cloze(templates) is cloze


# ---------- the word marked in the sentence ----------

@pytest.mark.parametrize("sentence,word,marked", [
    ("Du hattest Angst vor den Wellen.", "Wellen", "Du hattest Angst vor den <b>Wellen</b>."),
    ("The art of it: start.", "art", "The <b>art</b> of it: start."),       # not inside «start»
    ("WAVES and waves", "waves", "<b>WAVES</b> and waves"),
    ("L'home & <i>el gos</i>", "gos", "L'home &amp; &lt;i&gt;el <b>gos</b>&lt;/i&gt;"),
    ("我喜欢电影", "电影", "我喜欢<b>电影</b>"),
    ("C++ is hard", "C++", "<b>C++</b> is hard"),
    ("The sentence was edited", "waves", "The sentence was edited"),
    ("Wellen", "Wellen", "Wellen"),                      # the whole line: nothing to point out
    ("Vor den Wellen.", "vor den wellen", "Vor den Wellen."),
    ("x", "", "x")])
def test_the_word_is_marked_in_its_sentence(sentence, word, marked):
    assert notetypes.mark(sentence, word) == marked


def test_a_new_picture_takes_the_place_of_the_old_one_and_no_other():
    m = notetypes.guess(["Front", "Back"])
    now = {"Front": '<img src="mine.png">Wellen<br><img src="old.gif">', "Back": ""}
    assert notetypes.add({"Imatge": '<img src="new.gif">'}, m, now, {"Imatge": '<img src="old.gif">'}) == {
        "Front": '<img src="mine.png">Wellen<br><img src="new.gif">'}


@pytest.mark.parametrize("sentence,word,marked", [
    ("Il fait semblant de dormir.", "faire semblant", "Il fait <b>semblant</b> de dormir."),
    ("He gave it up.", "give up", "He gave it <b>up</b>."),
    ("You're freaked out by it.", "freak out", "You're <b>freaked</b> out by it."),
    ("The outer rim is out.", "work out", "The outer rim is <b>out</b>."),
    ("On y va.", "faire semblant", "On y va."),
])
def test_an_expression_that_is_conjugated_marks_its_main_word(sentence, word, marked):
    assert notetypes.mark(sentence, word) == marked

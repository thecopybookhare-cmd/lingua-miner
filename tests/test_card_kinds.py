"""Cards of a word or of a sentence (issue 66), and in a note type of the person's (65)."""
import re

import pytest

from app import anki, config, failures, notetypes
from tests.test_note_types import MIGAKU


class Anki:
    """An Anki with several note types, which refuses what the real one refuses."""

    def __init__(self, **types):
        self.types = {name: {"fields": list(fields), "cards": {"Card 1": {"Front": "{{" + fields[0] + "}}", "Back": ""}},
                             "css": "theirs"} for name, fields in types.items()}
        self.notes, self.writes, self.media = {}, [], []

    def invoke(self, action, **p):
        t = self.types.get(p.get("modelName") or (p.get("model") or {}).get("name"))
        if action == "modelNames":
            return list(self.types)
        if action == "modelFieldNames":
            return list(t["fields"])
        if action == "modelTemplates":
            return t["cards"]
        if action == "modelStyling":
            return {"css": t["css"]}
        if action == "createModel":
            self.writes.append((action, p["modelName"]))
            self.types[p["modelName"]] = {
                "fields": p["inOrderFields"], "css": p["css"],
                "cards": {c["Name"]: {"Front": c["Front"], "Back": c["Back"]} for c in p["cardTemplates"]}}
        if action.startswith("updateModel") or action == "modelFieldAdd":
            self.writes.append((action, p.get("modelName") or p["model"]["name"]))
        if action == "deckNames":
            return ["D"]
        if action == "storeMediaFile":
            self.media.append(p["filename"])
        if action == "addNote":
            n = p["note"]
            fields = {f: n["fields"].get(f, "") for f in self.types[n["modelName"]]["fields"]}
            first = next(iter(fields))
            if not fields[first].strip():
                raise anki.AnkiError("cannot create note because it is empty")
            if not n["options"]["allowDuplicate"] and any(
                    x["model"] == n["modelName"] and x["fields"][first] == fields[first] for x in self.notes.values()):
                raise anki.AnkiError("cannot create note because it is a duplicate")
            self.notes[1000 + len(self.notes)] = {"model": n["modelName"], "fields": fields}
            return 999 + len(self.notes)
        if action == "findNotes":
            model, field, value = re.fullmatch(r'"note:(.+?)" "(.+?):(.*)"', p["query"]).groups()
            model, field, value = (re.sub(r"\\(.)", r"\1", x) for x in (model, field, value))
            return [i for i, n in self.notes.items()
                    if n["model"] == model and n["fields"][field].lower() == value.lower()]
        if action == "findCards":
            return [i * 10 for i in map(int, p["query"].removeprefix("nid:").split(",")) if i in self.notes]
        if action == "cardsInfo":
            return [{"note": c // 10, "interval": c // 10 - 990} for c in p["cards"]]
        if action == "notesInfo":
            return [{"noteId": i, "modelName": self.notes[i]["model"],
                     "fields": {k: {"value": v, "order": 0} for k, v in self.notes[i]["fields"].items()}}
                    if i in self.notes else {} for i in p["notes"]]
        if action == "updateNoteFields":
            self.notes[p["note"]["id"]]["fields"].update(p["note"]["fields"])
        return None

    @property
    def last(self):
        return list(self.notes.values())[-1]


@pytest.fixture
def their(monkeypatch):
    failures.reset()

    def make(**types):
        a = Anki(**types)
        monkeypatch.setattr(anki, "invoke", a.invoke)
        return a
    yield make
    failures.reset()


WAVES = {"paraula": "Wellen", "lema": "welle", "paraula_es": "waves", "frase": "Angst vor den Wellen.",
         "frase_es": "Afraid of the waves.", "kind": "sentence"}
SENTENCE = config.NOTE_TYPE_SENTENCE


# ---------- sentence cards, in our own design ----------

def test_a_sentence_card_has_its_own_note_type_and_the_other_one_is_left_alone(their):
    a = their()
    anki.send_card({**WAVES, "kind": "word"}, "D")
    word_type, a.writes = dict(a.types[config.NOTE_TYPE]), []
    anki.send_card(WAVES, "D")
    assert a.last["model"] == SENTENCE
    assert a.last["fields"]["Frase"] == "Angst vor den <b>Wellen</b>."
    assert a.last["fields"]["Paraula"] == "Wellen" and a.last["fields"]["FraseES"] == "Afraid of the waves."
    assert a.writes == [("createModel", SENTENCE)] and a.types[config.NOTE_TYPE] == word_type


def test_the_sentence_is_the_question_and_what_it_says_the_answer():
    front, back = anki.templates("reading", kind="sentence")
    assert "{{Frase}}" in front and "{{Imatge}}" in front and "{{Audio}}" in front
    assert "Paraula" not in front and "ES}}" not in front
    assert back.index("{{FraseES}}") < back.index("{{Paraula}}") < back.index("{{ParaulaES}}")
    for field in anki.OPTIONAL:
        assert "{{" + field + "}}" in back
        assert field not in "".join(anki.templates("reading", [], "sentence"))
    # training the ear: no text on the front
    front, back = anki.templates("listening", kind="sentence")
    assert "Frase" not in front and "{{Audio}}" in front and "{{Frase}}" in back


def test_a_card_from_before_is_a_word_card(their):
    a = their()
    anki.send_card({k: v for k, v in WAVES.items() if k != "kind"}, "D")
    assert a.last["model"] == config.NOTE_TYPE and a.last["fields"]["Frase"] == "Angst vor den Wellen."


def test_two_words_of_a_sentence_are_two_cards_and_the_same_one_twice_is_not(their):
    a = their()
    anki.send_card(WAVES, "D")
    anki.send_card({**WAVES, "paraula": "Angst"}, "D")
    anki.send_card({**WAVES, "frase": "Die Wellen kommen."}, "D")
    assert len(a.notes) == 3
    with pytest.raises(anki.AnkiError, match="duplicate"):
        anki.send_card(WAVES, "D")


def test_a_word_with_signs_that_anki_searches_with(their):
    a = their()
    for word in ("a:b", 'say "hi"', "back\\slash", "un*der_score"):
        anki.send_card({**WAVES, "paraula": word, "frase": f"x {word} y"}, "D")
        with pytest.raises(anki.AnkiError, match="duplicate"):
            anki.send_card({**WAVES, "paraula": word, "frase": f"x {word} y"}, "D")
    assert len(a.notes) == 4


# ---------- a note type of the person's ----------

def _in(name, fields, **more):
    return {"use": dict.fromkeys(anki.CARD_KINDS, name),
            "fields": {kind: {name: {**notetypes.guess(fields, kind), **more}} for kind in anki.CARD_KINDS}}


def test_a_card_goes_to_their_note_type_and_nothing_of_it_changes(their):
    a = their(Migaku=MIGAKU)
    before = {**a.types["Migaku"]}
    anki.send_card({**WAVES, "kind": "word"}, "D", "reading", _in("Migaku", MIGAKU))
    assert a.last["model"] == "Migaku"
    assert a.last["fields"]["Target Word"] == "Wellen"
    assert a.last["fields"]["Sentence"] == "Angst vor den Wellen."
    assert a.writes == [] and a.types == {"Migaku": before}, "not even ours is created"


def test_only_the_kind_that_chose_it_goes_there(their):
    a = their(Migaku=MIGAKU)
    theirs = _in("Migaku", MIGAKU)
    theirs["use"]["word"] = ""
    anki.send_card({**WAVES, "kind": "word"}, "D", "reading", theirs)
    assert a.last["model"] == config.NOTE_TYPE
    anki.send_card(WAVES, "D", "reading", theirs)
    assert a.last["model"] == "Migaku" and "<b>Wellen</b>" in a.last["fields"]["Sentence"]


def test_a_deleted_note_type_or_field_is_said_and_no_card_is_sent_by_halves(their):
    a = their(Other=["Front", "Back"])
    with pytest.raises(anki.NoteTypeGone, match="Migaku"):
        anki.send_card(WAVES, "D", "reading", _in("Migaku", MIGAKU))
    a = their(Migaku=[f for f in MIGAKU if f != "Translation"])
    with pytest.raises(anki.FieldGone, match="Translation"):
        anki.send_card(WAVES, "D", "reading", _in("Migaku", MIGAKU))
    assert not a.notes


def test_the_sentence_first_does_not_make_the_next_word_a_duplicate(their):
    a = their(Migaku=MIGAKU)                             # its first field is the sentence
    theirs = _in("Migaku", MIGAKU)
    word = {**WAVES, "kind": "word"}
    anki.send_card(word, "D", "reading", theirs)
    anki.send_card({**word, "paraula": "Angst"}, "D", "reading", theirs)
    assert len(a.notes) == 2
    with pytest.raises(anki.AnkiError, match="duplicate"):
        anki.send_card({**word, "frase": "Die Wellen kommen."}, "D", "reading", theirs)


def test_a_note_type_with_two_sides(their):
    a = their(Basic=["Front", "Back"])
    anki.send_card({**WAVES, "kind": "word"}, "D", "reading", _in("Basic", ["Front", "Back"]))
    assert a.last["fields"] == {"Front": "Wellen<br>Angst vor den Wellen.", "Back": "waves<br>Afraid of the waves."}


def test_the_voice_and_the_notes_that_come_later_go_to_their_fields(their):
    a = their(Migaku=MIGAKU, Basic=["Front", "Back"])
    card = {**WAVES, "kind": "word", "image_file": "old.gif"}
    for name, fields in (("Migaku", MIGAKU), ("Basic", ["Front", "Back"])):
        theirs = _in(name, fields)
        nid = anki.send_card(card, "D", "reading", theirs)
        assert anki.notes_without_audio([nid], theirs) == {nid}
        anki.update_media({**card, "anki_note_id": nid, "audio_file": "a.mp3", "image_file": "new.gif"},
                          theirs, "old.gif")
        assert anki.notes_without_audio([nid], theirs) == set()
        everything = "".join(a.last["fields"].values())
        assert everything.count("[sound:a.mp3]") == 1 and everything.count("<img") == 1 and "new.gif" in everything
        assert "Wellen" in everything
        # back to our note type: the card is still in theirs
        theirs["use"] = {"word": "", "sentence": ""}
        assert anki.notes_without_audio([nid], theirs) == set()
    assert anki.add_notes(nid, "an explanation", theirs)
    assert a.last["fields"]["Back"].endswith("<br>an explanation")


def test_an_own_field_for_the_notes_keeps_what_they_wrote(their):
    fields = ["Word", "Sentence", "Notes"]
    a = their(Own=fields)
    theirs = _in("Own", fields)
    nid = anki.send_card({**WAVES, "kind": "word"}, "D", "reading", theirs)
    assert anki.add_notes(nid, "one", theirs) and a.last["fields"]["Notes"] == "one"
    assert not anki.add_notes(nid, "two", theirs) and a.last["fields"]["Notes"] == "one"
    del theirs["fields"]["word"]["Own"]["notes"]         # it has no place for them
    assert not anki.add_notes(nid, "three", theirs)


def test_the_intervals_are_of_those_notes_whatever_their_note_type(their):
    a = their(Migaku=MIGAKU)
    one = anki.send_card({**WAVES, "kind": "word"}, "D")
    two = anki.send_card(WAVES, "D")
    three = anki.send_card({**WAVES, "kind": "word"}, "D", "reading", _in("Migaku", MIGAKU))
    assert len({n["model"] for n in a.notes.values()}) == 3
    assert anki.note_intervals([one, two, three, 5]) == {one: one - 990, two: two - 990, three: three - 990}


# ---------- which note types are kept up to date ----------

def test_ours_are_created_only_when_they_are_used(their):
    a = their(Migaku=MIGAKU)
    anki.sync_note_types("reading", _in("Migaku", MIGAKU))
    assert a.writes == []
    anki.sync_note_types("reading")
    assert a.writes == [("createModel", config.NOTE_TYPE)]
    anki.ensure_note_type("reading", "sentence")
    a.writes.clear()
    anki.sync_note_types("listening")
    assert ("updateModelTemplates", SENTENCE) in a.writes
    assert ("updateModelTemplates", config.NOTE_TYPE) in a.writes

"""The change of meaning of a card already made, in Anki and in the database
(app/old_cards.py), and taking it back."""
import pytest
import requests

from app import anki, config, db, old_cards
from tests.test_card_kinds import Anki
from tests.test_note_types import MIGAKU

OURS = list(anki.notetypes.OURS.values())


@pytest.fixture
def con(tmp_path):
    return db.connect(tmp_path / "t.db")


@pytest.fixture
def their(monkeypatch):
    a = Anki(**{config.NOTE_TYPE: OURS, config.NOTE_TYPE_SENTENCE: OURS, "Migaku": MIGAKU,
                "Two": ["Front", "Back"]})
    monkeypatch.setattr(anki, "invoke", a.invoke)
    return a


def _card(con, a, theirs=None, **more):
    """A card of the app's, sent as it sends them. Its row."""
    card = {"session_id": "s", "segment_index": 0, "paraula": "vas", "lema": "anar", "pos": "VERB", "paraula_es": "vaso",
            "frase": f"Te'n vas demà? {len(a.notes)}", "frase_es": "¿Te vas mañana?", "freq_rank": "", "audio_file": "",
            "image_file": "", "font": "Film @ 0:01", "language": "ca", "definicio": "Recipient.", "exemples": "",
            "notes": "", "kind": "word", **more}
    cid = db.create_card(con, **card)
    note = a.invoke("addNote", note={**anki.build_note(card, "D"), "options": {"allowDuplicate": True}}) if not theirs \
        else a.invoke("addNote", note={**anki._their_note(card, "D", theirs["use"][card["kind"]], theirs),
                                       "options": {"allowDuplicate": True}})
    db.mark_card_sent(con, cid, note)
    return db.get_card(con, cid)


def _change(con, card, new="ir", batch="b1", theirs=None, what="paraula_es"):
    return old_cards.change(con, card["id"], what, card[what], new, batch, theirs)


def _fields(a, card):
    return a.notes[card["anki_note_id"]]["fields"]


def _undo(con, theirs=None, lang="ca"):
    return [old_cards.undo(con, c, theirs) for c in db.last_card_changes(con, lang)]


@pytest.mark.parametrize("kind", ["word", "sentence"])
def test_only_the_meaning_changes_and_it_can_be_taken_back(con, their, kind, monkeypatch):
    card, other = _card(con, their, kind=kind), _card(con, their, kind=kind)
    before, writes = dict(_fields(their, card)), []
    monkeypatch.setattr(anki, "invoke", lambda action, **p: writes.append((action, p)) or their.invoke(action, **p))
    assert _change(con, card) == "changed"
    assert [p for name, p in writes if name != "notesInfo"] == [
        {"note": {"id": card["anki_note_id"], "fields": {"ParaulaES": "ir"}}}]
    assert _fields(their, card) == {**before, "ParaulaES": "ir"}
    assert db.get_card(con, card["id"]) == {**card, "paraula_es": "ir"}
    assert db.get_card(con, other["id"]) == other and _fields(their, other)["ParaulaES"] == "vaso"
    assert _undo(con) == ["changed"]
    assert _fields(their, card) == before and db.get_card(con, card["id"]) == card
    assert db.last_card_changes(con, "ca") == []


def test_what_was_edited_in_anki_stays(con, their):
    card = _card(con, their)
    _fields(their, card)["ParaulaES"] = "vas, de marxar"
    assert _change(con, card) == "edited"
    assert _fields(their, card)["ParaulaES"] == "vas, de marxar"
    assert db.get_card(con, card["id"])["paraula_es"] == "vaso" and not db.last_card_changes(con, "ca")


def test_a_note_that_is_gone(con, their):
    card = _card(con, their)
    their.notes.clear()
    assert _change(con, card) == "gone" and db.get_card(con, card["id"])["paraula_es"] == "vaso"
    db.delete_card(con, card["id"])
    assert _change(con, card) == "gone"


def test_twice_in_a_row_is_once(con, their):
    card = _card(con, their)
    assert [_change(con, card), _change(con, card, batch="b2")] == ["changed", "edited"]
    assert len(db.last_card_changes(con, "ca")) == 1


def test_anki_had_it_already(con, their):
    """It was cut short between Anki and the database."""
    card = _card(con, their)
    _fields(their, card)["ParaulaES"] = "ir"
    assert _change(con, card) == "changed"
    assert db.get_card(con, card["id"])["paraula_es"] == "ir" and not db.last_card_changes(con, "ca")


def test_anki_closes_just_then(con, their, monkeypatch):
    card, answer = _card(con, their), their.invoke

    def closes(action, **p):
        if action == "updateNoteFields":
            answer(action, **p)                       # it got there, but the answer didn't come back
            raise requests.ConnectionError("closed")
        return answer(action, **p)
    monkeypatch.setattr(anki, "invoke", closes)
    with pytest.raises(OSError):
        _change(con, card)
    monkeypatch.setattr(anki, "invoke", answer)
    assert [c["before"] for c in db.last_card_changes(con, "ca")] == ["vaso"]
    assert _undo(con) == ["changed"] and _fields(their, card)["ParaulaES"] == "vaso"
    assert db.get_card(con, card["id"])["paraula_es"] == "vaso"


def test_taking_back_what_never_got_there(con, their, monkeypatch):
    card, answer = _card(con, their), their.invoke
    monkeypatch.setattr(anki, "invoke", lambda action, **p: answer(action, **p) if action == "notesInfo" else
                        (_ for _ in ()).throw(requests.ConnectionError("closed")))
    with pytest.raises(OSError):
        _change(con, card)
    monkeypatch.setattr(anki, "invoke", answer)
    assert _undo(con) == ["changed"] and _fields(their, card)["ParaulaES"] == "vaso" and not db.last_card_changes(con, "ca")


def test_anki_refuses_it(con, their, monkeypatch):
    card, answer = _card(con, their), their.invoke

    def no(action, **p):
        if action == "updateNoteFields":
            raise anki.AnkiError("no")
        return answer(action, **p)
    monkeypatch.setattr(anki, "invoke", no)
    assert _change(con, card) == "failed"
    assert db.get_card(con, card["id"])["paraula_es"] == "vaso" and not db.last_card_changes(con, "ca")
    # it says yes and does nothing
    monkeypatch.setattr(anki, "invoke", lambda a, **p: None if a == "updateNoteFields" else answer(a, **p))
    assert _change(con, card) == "failed" and db.get_card(con, card["id"])["paraula_es"] == "vaso"


def test_what_was_edited_since_is_not_undone(con, their):
    first, second = _card(con, their), _card(con, their)
    _change(con, first), _change(con, second)
    _fields(their, first)["ParaulaES"] = "ir, marcharse"
    assert _undo(con) == ["changed", "edited"]                      # the last one goes first
    assert _fields(their, first)["ParaulaES"] == "ir, marcharse" and _fields(their, second)["ParaulaES"] == "vaso"
    assert db.last_card_changes(con, "ca") == []                    # it isn't offered again
    assert [r["old"] for r in con.execute("SELECT old FROM card_changes")] == ["vaso", "vaso"]     # nor forgotten


def test_undoing_without_the_note_or_without_the_card(con, their):
    first, second = _card(con, their), _card(con, their)
    _change(con, first), _change(con, second)
    del their.notes[first["anki_note_id"]]
    db.delete_session(con, "s")
    assert _undo(con) == ["changed", "gone"] and _fields(their, second)["ParaulaES"] == "vaso"


def test_the_last_time_first_and_then_the_one_before(con, their):
    card, other, french = _card(con, their), _card(con, their), _card(con, their, language="fr")
    _change(con, card, "ir", "b1"), _change(con, other, "ir", "b1"), _change(con, french, "ir", "b3")
    _change(con, db.get_card(con, card["id"]), "marcharse", "b2")
    assert len(_undo(con)) == 1 and _fields(their, card)["ParaulaES"] == "ir"
    assert len(_undo(con)) == 2 and _fields(their, card)["ParaulaES"] == "vaso"
    assert not _undo(con) and len(_undo(con, lang="fr")) == 1


def test_signs_that_are_html(con, their):
    card = _card(con, their, paraula_es="sal & pimienta")
    assert _fields(their, card)["ParaulaES"] == "sal &amp; pimienta"
    assert _change(con, card, "a < b") == "changed" and _fields(their, card)["ParaulaES"] == "a &lt; b"
    assert db.get_card(con, card["id"])["paraula_es"] == "a < b"
    assert _undo(con) == ["changed"] and _fields(their, card)["ParaulaES"] == "sal &amp; pimienta"


# ---------- a note type of theirs ----------

def _theirs(name, kind="word", **places):
    return {"use": {"word": "", "sentence": "", kind: name}, "fields": {kind: {name: places}}}


def test_a_field_of_theirs(con, their):
    theirs = _theirs("Two", word="Front", word_tr="Back")
    card = _card(con, their, theirs)
    assert _fields(their, card) == {"Front": "vas", "Back": "vaso"}
    assert _change(con, card, theirs=theirs) == "changed" and _fields(their, card) == {"Front": "vas", "Back": "ir"}


def test_a_field_with_everything_in_it(con, their):
    places = {what: "Front" if what == "word" else "Back" for what in anki.notetypes.CONTENT}
    theirs = _theirs("Two", **places)
    card = _card(con, their, theirs)
    before = _fields(their, card)["Back"]
    assert "<br>vaso<br>" in before
    their.notes[card["anki_note_id"]]["fields"]["Back"] = before = before + "<br>el meu vaso"
    assert _change(con, card, theirs=theirs) == "changed"
    assert _fields(their, card)["Back"] == before.replace("<br>vaso<br>", "<br>ir<br>", 1)
    # another thing of it is edited, and the meaning can still be taken back
    _fields(their, card)["Back"] += "<br>més"
    assert _undo(con, theirs) == ["changed"] and _fields(their, card)["Back"] == before + "<br>més"


def test_a_shared_field_where_it_cannot_be_told(con, their):
    theirs = _theirs("Two", word="Front", word_tr="Back", definition="Back")
    card = _card(con, their, theirs, definicio="vaso")
    assert _change(con, card, theirs=theirs) == "shared" and _fields(their, card)["Back"] == "vaso<br>vaso"


def test_a_note_type_with_no_place_for_it(con, their):
    theirs = _theirs("Two", word="Front", sentence="Back")
    card = _card(con, their, theirs)
    assert _change(con, card, theirs=theirs) == "shared"
    # one the app knows nothing of: the note was moved to it
    their.notes[card["anki_note_id"]] = {"model": "Migaku", "fields": dict.fromkeys(MIGAKU, "vaso")}
    assert _change(con, card, theirs=theirs) == "shared" and set(_fields(their, card).values()) == {"vaso"}


def test_a_definition(con, their):
    card = _card(con, their, paraula_es="", frase_es="", definicio="Recipient.<br>Conducte d&#x27;aigua.")
    before = dict(_fields(their, card))
    assert _change(con, card, "Anar d&#x27;un lloc a un altre.", what="definicio") == "changed"
    assert _fields(their, card) == {**before, "Definicio": "Anar d&#x27;un lloc a un altre."}
    assert db.get_card(con, card["id"])["definicio"] == "Anar d&#x27;un lloc a un altre."
    assert _undo(con) == ["changed"] and _fields(their, card) == before

"""What the AI explained of a word goes in the notes of its card (app/explain.py), whether
the card was made before or after asking."""
import json

import pytest

from app import anki, config, main
from tests.test_card_batch import WORDS, _body, _session, cuts, env, their  # noqa: F401

SAYS = "Aquí es «mucho».\nEs <coloquial>."
NOTE = "Aquí es «mucho».<br>Es &lt;coloquial&gt;."


@pytest.fixture
def ask(env, monkeypatch):  # noqa: F811
    """Asks why a word of a line is said, as its popup does."""
    config.EXPLAIN_PATH.write_text(json.dumps(
        {"provider": "server", "url": "http://127.0.0.1:1/v1", "model": "m", "key": ""}), encoding="utf-8")
    monkeypatch.setattr(main.explain, "explain", lambda *a: SAYS)
    yield lambda sid, i: env.post("/api/explain/word", json={
        "selection": WORDS[i], "session_id": sid, "segment_index": i, "seg_start": 10.0 * i}).json()["text"]
    config.EXPLAIN_PATH.unlink(missing_ok=True)


def _mine(env, sid, i):  # noqa: F811
    r = env.post("/api/cards/mine", json={"session_id": sid, "segment_index": i, "seg_start": 10.0 * i, "selection": WORDS[i]})
    return main.db.get_card(main.CON, r.json()["card_id"])


def test_a_card_takes_what_was_explained_of_its_word(env, their, ask):  # noqa: F811
    sid = _session()
    ask(sid, 0)
    assert _mine(env, sid, 0)["notes"] == NOTE
    assert _mine(env, sid, 1)["notes"] == "", "of another word nothing was asked"
    assert [n["Notes"] for n in their.notes.values()] == [NOTE, ""]


def test_so_do_the_ones_made_in_one_go(env, their, ask):  # noqa: F811
    sid = _session()
    ask(sid, 1)
    s = main.db.get_session(main.CON, sid)
    for i in (0, 1):
        main._mine(s, i, WORDS[i])
    assert [n["Notes"] for n in their.notes.values()] == ["", NOTE]


def test_asked_afterwards_it_goes_to_the_card_already_made(env, their, ask):  # noqa: F811
    sid = _session()
    made, other = _mine(env, sid, 0), _mine(env, sid, 1)
    ask(sid, 0)
    assert main.db.get_card(main.CON, made["id"])["notes"] == NOTE
    assert main.db.get_card(main.CON, other["id"])["notes"] == ""
    assert [n["Notes"] for n in their.notes.values()] == [NOTE, ""]


def test_with_anki_closed_it_goes_with_the_card_later(env, their, ask):  # noqa: F811
    sid = _session()
    their.up = False
    made = _mine(env, sid, 0)
    assert ask(sid, 0) == SAYS
    their.up = True
    main._flush()
    assert main.db.get_card(main.CON, made["id"])["status"] == "sent"
    assert [n["Notes"] for n in their.notes.values()] == [NOTE]


def test_ones_own_notes_are_left_alone(env, their, ask):  # noqa: F811
    sid = _session()
    made = _mine(env, sid, 0)
    their.notes[1]["Notes"] = "mío, escrito en Anki"
    ask(sid, 0)
    assert their.notes[1]["Notes"] == "mío, escrito en Anki"
    main.db.set_card_notes(main.CON, made["id"], "mío")
    ask(sid, 0)
    assert main.db.get_card(main.CON, made["id"])["notes"] == "mío"


@pytest.mark.parametrize("breaks", ["closed", "gone"])
def test_a_failure_in_anki_does_not_lose_the_answer(env, their, ask, breaks):  # noqa: F811
    sid = _session()
    _mine(env, sid, 0)
    if breaks == "closed":
        their.up = False
    else:
        their.notes.clear()
    assert ask(sid, 0) == SAYS
    r = env.post("/api/explain/word", json={"selection": WORDS[0], "session_id": sid, "segment_index": 0, "seg_start": 0.0})
    assert r.json() == {"text": SAYS, "kept": False}, "and it isn't said that it is in the card"


def test_the_editor_opens_with_it_in_the_notes_but_not_for_guests(env, ask, monkeypatch):  # noqa: F811
    sid = _session()
    ask(sid, 0)
    body = {"session_id": sid, "segment_index": 0, "seg_start": 0.0, "selection": WORDS[0]}
    assert env.post("/api/cards/preview", json=body).json()["notes"] == SAYS
    monkeypatch.setattr(main, "_is_local_client", lambda r: False)
    assert env.post("/api/cards/preview", json=body).json()["notes"] == ""


def test_turned_off_cards_are_as_always(env, ask):  # noqa: F811
    sid = _session()
    ask(sid, 0)
    config.EXPLAIN_PATH.unlink()
    assert _mine(env, sid, 0)["notes"] == ""


def _set(**changes):
    main._save_settings({**config.read_settings(), **changes})


@pytest.fixture
def every(ask):
    """With «An explanation in every card» on."""
    _set(explain_cards=True)
    yield ask
    _set(explain_cards=False)


def _made(env, sid, i=0):  # noqa: F811
    return env.post("/api/cards/mine", json={"session_id": sid, "segment_index": i, "seg_start": 10.0 * i,
                                             "selection": WORDS[i]}).json()


def _editor(env, sid, i=0):  # noqa: F811
    return env.post("/api/cards/preview", json={"session_id": sid, "segment_index": i, "seg_start": 10.0 * i,
                                                "selection": WORDS[i]}).json()


def test_with_the_setting_the_page_is_told_to_ask(env, their, every):  # noqa: F811
    sid = _session()
    assert _editor(env, sid)["explain"] is True
    made = _made(env, sid)
    assert (made["sent_now"], made["explain"]) == (True, True), "the card doesn't wait for it"
    every(sid, 0)
    assert [n["Notes"] for n in their.notes.values()] == [NOTE]


def test_without_the_setting_nothing_is_asked(env, their, ask):  # noqa: F811
    sid = _session()
    assert main._settings()["explain_cards"] is False, "as it comes"
    assert (_editor(env, sid)["explain"], _made(env, sid)["explain"]) == (False, False)


def test_what_was_already_explained_is_not_asked_again(env, their, every):  # noqa: F811
    sid = _session()
    every(sid, 0)
    assert (_editor(env, sid)["explain"], _made(env, sid)["explain"]) == (False, False)
    assert [n["Notes"] for n in their.notes.values()] == [NOTE]


def test_nor_for_a_word_that_already_had_a_card(env, their, every):  # noqa: F811
    sid = _session()
    _made(env, sid)
    again = _made(env, sid)
    assert again["explain"] is False and (again["duplicate"] or again["voiced"])


def test_nor_with_nobody_to_ask_nor_for_a_guest(env, their, every, monkeypatch):  # noqa: F811
    sid = _session()
    with monkeypatch.context() as m:
        m.setattr(main, "_is_local_client", lambda r: False)
        assert (_editor(env, sid)["explain"], _made(env, sid)["explain"]) == (False, False)
    config.EXPLAIN_PATH.unlink()
    assert (_editor(env, sid, 1)["explain"], _made(env, sid, 1)["explain"]) == (False, False)


@pytest.mark.parametrize("places,asks", [({"word": "Expr"}, False), ({"word": "Expr", "notes": "Sent"}, True)])
def test_nor_if_their_note_type_has_no_place_for_it(env, their, every, places, asks):  # noqa: F811
    _set(note_types={"use": {"word": "Migaku", "sentence": ""}, "fields": {"word": {"Migaku": places}, "sentence": {}}})
    try:
        assert _editor(env, _session())["explain"] is asks
    finally:
        _set(note_types=main.DEFAULT_SETTINGS["note_types"])


def test_a_note_type_without_that_field_is_not_touched(monkeypatch):
    calls = []
    monkeypatch.setattr(anki, "invoke", lambda a, **k: calls.append(a) or (
        [{"noteId": 7, "fields": {"Front": {"value": "x"}}}] if a == "notesInfo" else None))
    anki.add_notes(7, NOTE)
    assert calls == ["notesInfo"]

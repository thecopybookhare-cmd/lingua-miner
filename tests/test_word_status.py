from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main
from app import anki, db
from tests.test_card_design import FIRST, FIRST_CSS


def client(tmp_path):
    main.CON = db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def _card(con, sid, lema, note_id=None):
    cid = db.create_card(con, session_id=sid, segment_index=0,
                         paraula=lema, lema=lema, pos="NOUN",
                         paraula_es="x", frase="f", frase_es="fe",
                         freq_rank="common", audio_file="", image_file="",
                         font="")
    if note_id:
        db.mark_card_sent(con, cid, note_id)
    return cid


def test_status_roundtrip_and_unknown_deletes(tmp_path):
    con = db.connect(tmp_path / "t.db")
    db.set_word_status(con, "Gos", "known")
    assert db.word_statuses(con) == {"gos": "known"}
    db.set_word_status(con, "gos", "unknown")
    assert db.word_statuses(con) == {}


def test_mark_learning_respects_known_and_ignored(tmp_path):
    con = db.connect(tmp_path / "t.db")
    db.set_word_status(con, "casa", "known")
    db.mark_learning_if_new(con, "casa")
    assert db.word_statuses(con)["casa"] == "known"
    db.set_word_status(con, "taula", "ignored")
    db.mark_learning_if_new(con, "taula")
    assert db.word_statuses(con)["taula"] == "ignored"
    db.mark_learning_if_new(con, "gat")
    assert db.word_statuses(con)["gat"] == "learning"


def test_backfill_from_old_cards(tmp_path):
    con = db.connect(tmp_path / "t.db")
    sid = db.create_session(con, title="V", source_type="local",
                            media_path="/x", srt_source="srt",
                            model_size="-", duration_secs=1,
                            transcript_json="[]")
    _card(con, sid, "vell")
    con.execute("DELETE FROM word_status")  # simulate pre-v0.4 database
    con.commit()
    con2 = db.connect(tmp_path / "t.db")
    assert db.word_statuses(con2)["vell"] == "learning"


def test_api_set_status_and_session_payload(tmp_path):
    c = client(tmp_path)
    sid = db.create_session(main.CON, title="V", source_type="local",
                            media_path="/x", srt_source="srt",
                            model_size="-", duration_secs=1,
                            transcript_json="[]")
    r = c.post("/api/words/status",
               json={"lemma": "Gos", "status": "tracking"}).json()
    assert r == {"ok": True, "lemma": "gos", "status": "tracking"}
    assert c.post("/api/words/status",
                  json={"lemma": "x", "status": "nope"}).status_code == 400
    s = c.get("/api/sessions/" + sid).json()
    assert s["word_statuses"] == {"gos": "tracking"}


@patch("app.main.anki.note_intervals")
@patch("app.main.anki.is_up", return_value=True)
def test_sync_statuses_from_anki(_up, intervals, tmp_path):
    c = client(tmp_path)
    sid = db.create_session(main.CON, title="V", source_type="local",
                            media_path="/x", srt_source="srt",
                            model_size="-", duration_secs=1,
                            transcript_json="[]")
    _card(main.CON, sid, "madur", note_id=111)   # interval 30 -> known
    _card(main.CON, sid, "nou", note_id=222)     # interval 3  -> learning
    _card(main.CON, sid, "brut", note_id=333)    # ignored stays ignored
    db.set_word_status(main.CON, "brut", "ignored")
    intervals.return_value = {111: 30, 222: 3, 333: 40}
    r = c.post("/api/anki/sync-statuses").json()
    st = db.word_statuses(main.CON)
    assert st["madur"] == "known"
    assert st["nou"] == "learning"
    assert st["brut"] == "ignored"
    assert r["synced"] >= 1


@patch("app.main.anki.note_intervals", side_effect=main.anki.requests.ConnectionError("refused"))
@patch("app.main.anki.is_up", return_value=True)
def test_anki_closed_halfway_is_not_a_failure(_up, _intervals, tmp_path):
    r = client(tmp_path).post("/api/anki/sync-statuses")
    assert r.status_code == 200 and r.json() == {"synced": 0}


@patch("app.main.anki.note_intervals")
@patch("app.main.anki.is_up", return_value=True)
def test_a_word_with_two_cards_does_not_flip_on_every_sync(_up, intervals, tmp_path):
    # one learnt card and another recent one: it went from known to learning and
    # back on every sync. The one you know best decides.
    c = client(tmp_path)
    sid = db.create_session(main.CON, title="V", source_type="local",
                            media_path="/x", srt_source="srt",
                            model_size="-", duration_secs=1,
                            transcript_json="[]")
    _card(main.CON, sid, "dues", note_id=1)
    _card(main.CON, sid, "dues", note_id=2)
    _card(main.CON, sid, "Majúscula", note_id=3)
    intervals.return_value = {1: 40, 2: 3, 3: 30}
    c.post("/api/anki/sync-statuses")
    for _ in range(2):
        r = c.post("/api/anki/sync-statuses").json()
        assert db.word_statuses(main.CON)["dues"] == "known"
        assert r["synced"] == 0, "sin cambios en Anki no hay nada que cambiar"


def _session(con):
    return db.create_session(con, title="V", source_type="local",
                             media_path="/x", srt_source="srt",
                             model_size="-", duration_secs=1,
                             transcript_json="[]")


@patch("app.main.anki.note_intervals")
@patch("app.main.anki.is_up", return_value=True)
def test_the_sync_respects_what_you_mark_by_hand(_up, intervals, tmp_path):
    c = client(tmp_path)
    sid = _session(main.CON)
    for i, w in enumerate(("jove", "madura", "nova", "altra"), 1):
        _card(main.CON, sid, w, note_id=i)
    intervals.return_value = {1: 3, 2: 40, 3: 3, 4: 3}
    sync = lambda: c.post("/api/anki/sync-statuses").json()["synced"]   # noqa: E731
    mark = lambda w, st: c.post("/api/words/status", json={"lemma": w, "status": st})  # noqa: E731
    sync()
    mark("Jove", "known")
    mark("madura", "learning")
    mark("nova", "unknown")
    assert sync() == 0
    st = db.word_statuses(main.CON)
    assert st == {"jove": "known", "madura": "learning", "altra": "learning"}
    # nor does reopening the app put back to "learning" the one you set as new
    assert "nova" not in db.word_statuses(db.connect(tmp_path / "app.db"))


@patch("app.main.anki.note_intervals")
@patch("app.main.anki.is_up", return_value=True)
def test_anki_leads_again_when_it_agrees_or_you_make_another_card(_up, intervals, tmp_path):
    c = client(tmp_path)
    sid = _session(main.CON)
    _card(main.CON, sid, "casa", note_id=1)
    _card(main.CON, sid, "gat", note_id=2)
    intervals.return_value = {1: 3, 2: 40}
    for w in ("casa", "gat"):     # "learning" by hand
        c.post("/api/words/status", json={"lemma": w, "status": "learning"})
    c.post("/api/anki/sync-statuses")
    intervals.return_value = {1: 30, 2: 40}
    c.post("/api/anki/sync-statuses")
    st = db.word_statuses(main.CON)
    assert st == {"casa": "known", "gat": "learning"}, "casa ha madurado en Anki"
    db.mark_learning_if_new(main.CON, "gat")       # another card
    c.post("/api/anki/sync-statuses")
    assert db.word_statuses(main.CON)["gat"] == "known"


def test_opening_the_app_keeps_each_word_in_its_language(tmp_path):
    con = db.connect(tmp_path / "x.db")
    _card(con, _session(con), "Gatto", note_id=1)
    con.execute("UPDATE cards SET language='it'")
    con.commit()
    con = db.connect(tmp_path / "x.db")
    assert db.word_statuses(con, "ca") == {}
    assert db.word_statuses(con, "it") == {"gatto": "learning"}


@patch("app.anki.invoke")
def test_ensure_note_type_updates_existing_model(invoke):
    # what the first version left in Anki
    invoke.side_effect = lambda action, **kw: {
        "modelNames": ["LinguaMiner"], "modelStyling": {"css": FIRST_CSS},
        "modelTemplates": {"Card 1": {"Front": FIRST[0], "Back": FIRST[1]}}}.get(action)
    anki.ensure_note_type()
    actions = [c.args[0] for c in invoke.call_args_list]
    assert "updateModelTemplates" in actions
    assert "updateModelStyling" in actions
    assert "{{Frase}}" in anki.FRONT and "{{Audio}}" in anki.FRONT
    assert "{{Imatge}}" in anki.FRONT

"""The word list (Words page) and the Statistics data."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import app.main as main


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    monkeypatch.setattr(main.anki, "is_up", lambda *a, **k: False)
    return main.CON


@pytest.fixture
def client(con):
    return TestClient(main.app)


def _session(con, title="Vídeo", source_type="local", language="ca"):
    return main.db.create_session(
        con, title=title, source_type=source_type, media_path="x", srt_source="srt",
        model_size="-", duration_secs=10, transcript_json="[]", language=language)


def _card(con, sid, lema, *, es="", day=None, language="ca", frase="Una frase.", seg=0):
    cid = main.db.create_card(
        con, session_id=sid, segment_index=seg, paraula=lema, lema=lema, pos="",
        paraula_es=es, frase=frase, frase_es="", freq_rank="", audio_file="",
        image_file="", font="", language=language)
    if day:
        con.execute("UPDATE cards SET created_at=? WHERE id=?", (f"{day}T10:00:00", cid))
        con.commit()
    return cid


def _status(con, lemma, status, day="2026-01-01", lang="ca"):
    main.db.set_word_status(con, lemma, status, lang)
    con.execute("UPDATE word_status SET updated_at=? WHERE lemma=? AND language=?",
                (f"{day}T10:00:00", lemma, lang))
    con.commit()


# ---------- the word list ----------

def test_words_come_with_their_meaning_level_and_date(con, client):
    sid = _session(con)
    _card(con, sid, "clau", es="llave")
    _status(con, "clau", "learning", "2026-03-02")
    _status(con, "casa", "known", "2026-03-01")
    r = client.get("/api/words").json()
    assert r["total"] == 2
    assert r["counts"] == {"learning": 1, "known": 1, "tracking": 0, "ignored": 0}
    clau, casa = r["words"]                        # the latest, first
    assert clau["lemma"] == "clau" and clau["meaning"] == "llave"
    assert clau["status"] == "learning" and clau["date"] == "2026-03-02"
    assert clau["cards"] == 1 and casa["cards"] == 0
    assert casa["meaning"] == ""
    assert clau["level"] in ("common", "medium", "rare")


def test_words_filter_search_and_sort(con, client):
    sid = _session(con)
    _card(con, sid, "gos", es="perro")
    for i, w in enumerate(("àvia", "gos", "zona")):
        _status(con, w, "known", f"2026-01-0{i + 1}")
    _status(con, "barret", "learning", "2026-02-01")

    def get(**p):
        return [w["lemma"] for w in client.get("/api/words", params=p).json()["words"]]

    assert get(status="learning") == ["barret"]
    assert get(status="known", sort="az") == ["àvia", "gos", "zona"]   # à, along with a
    assert get(q="avi") == ["àvia"]                # found without the accent too
    assert get(q="perr") == ["gos"]                # and by the translation
    assert get(q="nada") == []
    # the filter totals don't depend on what was searched
    r = client.get("/api/words", params={"q": "perr"}).json()
    assert r["total"] == 1 and r["counts"]["known"] == 3


def test_words_come_in_pages_and_only_in_the_study_language(con, client):
    for i in range(5):
        _status(con, f"mot{i}", "known", f"2026-01-0{i + 1}")
    _status(con, "hund", "known", lang="de")
    r = client.get("/api/words", params={"limit": 2, "offset": 2}).json()
    assert r["total"] == 5
    assert [w["lemma"] for w in r["words"]] == ["mot2", "mot1"]


# ---------- statistics ----------

def test_stats_count_every_day_and_the_best_streak(con, client):
    sid = _session(con)
    hoy = date.today()
    for back in (0, 1, 10, 11, 12, 13):
        _card(con, sid, f"w{back}", day=(hoy - timedelta(days=back)).isoformat())
    _card(con, sid, "w0b", day=hoy.isoformat())
    _status(con, "casa", "known", "2026-01-01")
    _status(con, "gos", "known", "2026-01-01")
    r = client.get("/api/stats").json()
    assert r["total_cards"] == 7
    assert r["streak_days"] == 2 and r["best_streak"] == 4
    assert r["cards_by_day"][hoy.isoformat()] == 2
    assert len(r["cards_by_day"]) == 6
    assert r["known_by_day"] == {"2026-01-01": 2}
    assert r["today"] == hoy.isoformat()


def test_stats_say_where_the_cards_come_from(con, client):
    a = _session(con, "Merlí", "asbplayer")
    b = _session(con, "Conte", "text")
    for i in range(3):
        _card(con, a, f"a{i}")
    _card(con, b, "b0")
    r = client.get("/api/stats").json()
    assert [(s["title"], s["cards"], s["source_type"]) for s in r["sources"]] == [
        ("Merlí", 3, "asbplayer"), ("Conte", 1, "text")]
    assert r["sources"][0]["session_id"] == a


def test_stats_only_count_the_language_you_study(con, client):
    _card(con, _session(con), "gos")
    _card(con, _session(con, language="de"), "hund", language="de")
    r = client.get("/api/stats").json()
    assert r["total_cards"] == 1
    assert len(r["sources"]) == 1


def test_stats_forecast_adds_up(con, client, monkeypatch):
    """The seven bars add up to "Next 7 days": if not, one of the two is lying."""
    due = {"is:due": 9, "prop:due=1": 5, "prop:due=2": 0, "prop:due=3": 4,
           "prop:due=4": 1, "prop:due=5": 2, "prop:due=6": 3, "prop:due<30": 60}
    monkeypatch.setattr(main.anki, "is_up", lambda *a, **k: True)
    monkeypatch.setattr(main.anki, "cards_info", lambda ids: [])
    monkeypatch.setattr(main.anki, "find_cards", lambda q: list(range(
        next((n for k, n in due.items() if q.endswith(k)), 100))))
    a = client.get("/api/stats").json()["anki"]
    assert a["forecast"] == [9, 5, 0, 4, 1, 2, 3]
    assert a["due_today"] == 9 and a["due_7d"] == 24 and a["due_30d"] == 60


def test_the_cards_of_a_day(con, client):
    sid = _session(con, "Merlí", "asbplayer")
    cid = _card(con, sid, "clau", es="llave", day="2026-03-01", frase="No trobo les claus.", seg=4)
    _card(con, sid, "gos", day="2026-03-02")
    r = client.get("/api/cards/day", params={"date": "2026-03-01"}).json()
    assert r["cards"] == [{"id": cid, "no_voice": True, "at": None, "word": "clau", "meaning": "llave", "sentence": "No trobo les claus.",
                           "session_id": sid, "title": "Merlí", "source_type": "asbplayer",
                           "segment_index": 4}]
    assert client.get("/api/cards/day", params={"date": "ayer"}).status_code == 400

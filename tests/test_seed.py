"""Sembrar vocabulario desde un mazo de Anki que ya estudias."""
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main
from app import db, vocab


def _con(tmp_path):
    main.CON = db.connect(tmp_path / "t.db")
    return main.CON


def test_deck_words_cleans_html_and_drops_sentences():
    from app import anki
    notes = [
        {"fields": {"Front": {"value": "<b>gos</b>", "order": 0},
                    "Back": {"value": "perro", "order": 1}}},
        {"fields": {"Front": {"value": "casa [sound:c.mp3]", "order": 0}}},
        {"fields": {"Front": {"value": "una frase entera que no es vocabulario",
                              "order": 0}}},        # >3 palabras: se descarta
        {"fields": {}},                              # nota vacía: se ignora
    ]
    with patch.object(anki, "invoke", side_effect=lambda a, **k:
                      [1, 2, 3, 4] if a == "findNotes" else notes):
        assert anki.deck_words("Mazo") == ["gos", "casa"]


def _fake_invoke(cards, notes, calls=None):
    """AnkiConnect falso: findCards → ids, cardsInfo → tarjetas, notesInfo → notas."""
    def invoke(action, **kw):
        if calls is not None:
            calls.append((action, kw))
        if action == "findCards":
            return [c["cardId"] for c in cards]
        if action == "cardsInfo":
            want = set(kw["cards"])
            return [c for c in cards if c["cardId"] in want]
        if action == "notesInfo":
            want = set(kw["notes"])
            return [n for n in notes if n["noteId"] in want]
        raise AssertionError(f"acción inesperada: {action}")
    return invoke


def test_studied_notes_reads_only_studied_cards():
    """Las tarjetas nuevas no cuentan: un mazo real de 5.000 tiene 18.000
    notas y 64 estudiadas. De cada nota manda su tarjeta de intervalo mayor."""
    from app import anki
    cards = [{"cardId": 10, "note": 1, "interval": 30},
             {"cardId": 11, "note": 1, "interval": 5},
             {"cardId": 12, "note": 2, "interval": -600}]   # en aprendizaje: segundos
    notes = [{"noteId": 1, "modelName": "FR1Kv1",
              "fields": {"Index": {"value": "1", "order": 0},
                         "Target": {"value": "être", "order": 1}}},
             {"noteId": 2, "modelName": "FR1Kv1",
              "fields": {"Index": {"value": "2", "order": 0},
                         "Target": {"value": "une mère", "order": 1}}}]
    calls = []
    with patch.object(anki, "invoke", side_effect=_fake_invoke(cards, notes, calls)):
        got = {n["fields"]["Index"][1]: n for n in anki.studied_notes("Mazo")}
    query = calls[0][1]["query"]
    assert '"deck:Mazo"' in query and "-is:new" in query
    assert got["1"]["interval"] == 30 and got["1"]["model"] == "FR1Kv1"
    assert got["1"]["fields"]["Target"] == (1, "être")
    assert got["2"]["interval"] == 0


def test_studied_notes_batches_large_decks():
    from app import anki
    cards = [{"cardId": i, "note": i, "interval": 30} for i in range(1200)]
    notes = [{"noteId": i, "modelName": "Basic",
              "fields": {"Front": {"value": "mot", "order": 0}}} for i in range(1200)]
    calls = []
    with patch.object(anki, "invoke", side_effect=_fake_invoke(cards, notes, calls)):
        assert len(anki.studied_notes("Mazo")) == 1200
    assert [len(kw["cards"]) for a, kw in calls if a == "cardsInfo"] == [500, 500, 200]
    assert all(len(kw["notes"]) <= 200 for a, kw in calls if a == "notesInfo")


def test_seed_marks_known_without_touching_existing(tmp_path):
    con = _con(tmp_path)
    db.set_word_status(con, "gos", "learning", "ca")     # progreso previo
    from app import anki
    with patch.object(anki, "deck_words", return_value=["gos", "casa", "llibre"]), \
         patch.object(main.nlp, "analyze_selection", side_effect=lambda w, c="": (w, "NOUN")):
        r = vocab.seed_from_anki(con, "Mazo", "ca")
    st = db.word_statuses(con, "ca")
    assert st["gos"] == "learning"          # NO se pisa lo ya marcado
    assert st["casa"] == "known" and st["llibre"] == "known"
    assert r == {"marked": 2, "skipped": 1, "read": 3}


def test_seed_endpoint_rejects_unknown_deck(tmp_path):
    _con(tmp_path)
    c = TestClient(main.app)
    with patch.object(main.anki, "deck_names", return_value=["Mio"]):
        assert c.post("/api/words/seed-anki", json={"deck": "Otro"}).status_code == 400


def test_decks_endpoint_survives_anki_closed(tmp_path):
    _con(tmp_path)
    c = TestClient(main.app)
    with patch.object(main.anki, "deck_names", side_effect=Exception("down")):
        r = c.get("/api/anki/decks").json()
    assert r["decks"] == [] and "error" in r


def test_seed_job_reports_friendly_error_when_anki_drops(tmp_path):
    """Si Anki se cierra a mitad, el usuario ve un mensaje claro, no un stack."""
    import time
    _con(tmp_path)
    c = TestClient(main.app)
    with patch.object(main.anki, "deck_names", return_value=["Mio"]), \
         patch.object(main.vocab, "seed_from_anki",
                      side_effect=ConnectionError("HTTPConnectionPool(...)")):
        r = c.post("/api/words/seed-anki", json={"deck": "Mio"}).json()
        t0 = time.time()
        while time.time() - t0 < 10:
            j = main.jobs.get(r["job_id"])
            if j["status"] in ("done", "error"):
                break
            time.sleep(0.05)
    assert j["status"] == "error"
    assert "Anki dejó de responder" in j["message"]
    assert "HTTPConnectionPool" not in j["message"]

"""Share mode: what somebody else on the network can and cannot do."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import anki, main


@pytest.fixture
def guest(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    monkeypatch.setattr(anki, "is_up", lambda *a, **k: False)
    return TestClient(main.app, client=("192.168.1.77", 5000))


def _session():
    return main.db.create_session(
        main.CON, title="V", source_type="local", media_path="/x.mp4",
        srt_source="none", model_size="-", duration_secs=1, transcript_json="[]")


# ---------- a card only carries files from the app's own media folder ----------

def _files_in(apkg: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(apkg)) as z:
        return b"".join(z.read(n) for n in z.namelist())


@pytest.mark.parametrize("where", ["relative", "absolute"])
@pytest.mark.parametrize("field", ["audio_file", "image_file"])
def test_a_card_cannot_carry_another_file_of_the_computer(guest, tmp_path, monkeypatch, where, field):
    media = tmp_path / "media"
    media.mkdir()
    monkeypatch.setattr(main.config, "MEDIA_DIR", media)
    secret = tmp_path / "secret.json"
    secret.write_text("PRIVATE-KEY", encoding="utf-8")
    name = "../secret.json" if where == "relative" else str(secret)
    r = guest.post("/api/cards", json={
        "session_id": _session(), "segment_index": 0, "paraula": "gos",
        "lema": "gos", "frase": "El gos", field: name})
    assert r.status_code == 200
    r = guest.get("/api/cards/export.apkg?all=1")
    assert r.status_code == 200
    assert b"PRIVATE-KEY" not in _files_in(r.content)


def test_an_old_card_with_such_a_name_does_not_send_the_file_to_anki(tmp_path, monkeypatch):
    media = tmp_path / "media"
    media.mkdir()
    (tmp_path / "secret.json").write_text("PRIVATE-KEY", encoding="utf-8")
    (media / "cm-1.mp3").write_bytes(b"audio")
    monkeypatch.setattr(main.config, "MEDIA_DIR", media)
    calls = []
    monkeypatch.setattr(anki, "ensure_note_type", lambda layout="reading": "LinguaMiner")
    monkeypatch.setattr(anki, "ensure_deck", lambda deck: None)
    monkeypatch.setattr(anki, "invoke", lambda action, **p: calls.append((action, p)))
    anki.send_card({"paraula": "gos", "paraula_es": "", "frase": "", "frase_es": "",
                    "audio_file": "cm-1.mp3", "image_file": "../secret.json"}, "Deck")
    assert [p["filename"] for a, p in calls if a == "storeMediaFile"] == ["cm-1.mp3"]


# ---------- every route that changes something says whether guests may use it ----------

# Studying: look words up, make cards, mark words, remember the position. Share
# mode has a single set of words and cards, so what a guest does here is done in
# the host's. If you add a route, put it here or in main._ADMIN_POSTS.
GUESTS_MAY = {
    "/api/sessions/{sid}/position", "/api/sessions/{sid}/condensed",
    "/api/sessions/{sid}/segments/{idx}/translate",
    "/api/lookup", "/api/cards", "/api/cards/preview", "/api/cards/mine",
    "/api/cards/{card_id}/record-again",       # only fills in a voice that is missing
    # several cards in one go: one job at a time for each guest (test_card_batch.py)
    "/api/cards/batch", "/api/cards/batch/{jid}/stop", "/api/words/brief",
    "/api/words/status", "/api/words/bulk-known", "/api/words/page-known",
    "/api/anki/flush", "/api/anki/sync-statuses",
}


def _changing_routes():
    from fastapi.routing import APIRoute
    return sorted((m, r.path) for r in main.app.routes if isinstance(r, APIRoute)
                  for m in r.methods - {"GET", "HEAD", "OPTIONS"})


@pytest.mark.parametrize("method,path", _changing_routes())
def test_guests_only_reach_the_routes_listed_for_them(guest, method, path):
    if path in GUESTS_MAY:
        assert path not in main._ADMIN_POSTS
        return
    r = guest.request(method, path.replace("{sid}", "nope").replace("{idx}", "0"))
    assert r.status_code == 403, f"{method} {path}: decide whether guests may use it"
    assert r.json()["error_key"] == "err.host_only"


def test_the_guest_list_has_no_leftovers():
    assert GUESTS_MAY <= {p for _m, p in _changing_routes()}


def test_a_guest_cannot_break_the_library_with_an_endless_position(guest):
    """JSON has no infinity: once saved, the list of videos answered 500 for
    everybody, also after restarting."""
    sid = _session()
    r = guest.post(f"/api/sessions/{sid}/position", content='{"pos": 1e999}',
                   headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    assert guest.get("/api/sessions").status_code == 200

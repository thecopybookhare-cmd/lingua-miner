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

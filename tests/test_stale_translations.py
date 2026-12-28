"""Lines translated before going sentence by sentence may have only half:
they are translated again on looking at them, and if that isn't possible what
was there stays."""
import json

import pytest
from fastapi.testclient import TestClient

from app import main

LINE = "Elle sent bon. Y a tout ce qu'il faut."


@pytest.fixture
def api(tmp_path, monkeypatch):
    from app import config
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return TestClient(main.app)


def _session(**seg):
    segs = [{"start": 0.0, "end": 1.0, "text": LINE, "words": [], "tokens": [], **seg}]
    return main.db.create_session(
        main.CON, language="fr", title="t", source_type="text", media_path="",
        srt_source="text", model_size="-", duration_secs=1.0,
        transcript_json=json.dumps(segs))


def _es(monkeypatch, api, sid, answer):
    asked = []
    monkeypatch.setattr(main.translate, "sentence", lambda t: asked.append(t) or answer)
    r = api.post(f"/api/sessions/{sid}/segments/0/translate?start=0").json()
    return r["text_es"], asked


def test_an_old_line_is_translated_again_once(api, monkeypatch):
    sid = _session(text_es="Huele bien.", es_b="es")
    assert "text_es" not in api.get(f"/api/sessions/{sid}").json()["transcript"][0]
    assert _es(monkeypatch, api, sid, "Huele bien. Hay de todo.")[0] == "Huele bien. Hay de todo."
    assert api.get(f"/api/sessions/{sid}").json()["transcript"][0]["text_es"] == \
        "Huele bien. Hay de todo."
    assert _es(monkeypatch, api, sid, "otra") == ("Huele bien. Hay de todo.", [])


def test_an_old_line_stays_if_it_cannot_be_translated(api, monkeypatch):
    sid = _session(text_es="Huele bien.", es_b="es")
    assert _es(monkeypatch, api, sid, "")[0] == "Huele bien."


def test_a_deepl_line_is_not_old(api, monkeypatch):
    sid = _session(text_es="Huele bien. No falta nada.", es_b="es", es_by="deepl")
    assert _es(monkeypatch, api, sid, "otra") == ("Huele bien. No falta nada.", [])
    assert api.get(f"/api/sessions/{sid}").json()["transcript"][0]["text_es"]


def test_settings_say_whether_the_mac_translates(api, monkeypatch):
    for state in ("installed", "supported", ""):
        monkeypatch.setattr(main.apple_translate, "status", lambda s=state: s)
        assert api.get("/api/translator").json() == {"mac": state}

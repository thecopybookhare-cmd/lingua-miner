"""La guía de Netflix: el archivo de ajustes para asbplayer y lo que la guía
necesita saber para marcar sola cada paso.

asbplayer no deja que otro programa cambie sus ajustes, pero importa un
archivo parcial (Ajustes → Otros → «Importar Ajustes») y solo cambia las
claves que trae. LinguaMiner lo hace con todo puesto, para que nadie tenga
que tocar doce ajustes a mano.
"""
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import anki, config


@pytest.fixture(autouse=True)
def _nf_fresh(tmp_path):
    main._nf_reset()
    main.CON = main.db.connect(tmp_path / "t.db")


def _client(port=8977):
    return TestClient(main.app, base_url=f"http://127.0.0.1:{port}")


def _anki_closed(monkeypatch):
    monkeypatch.setattr(anki, "find_port", lambda p=None: (None, {}))


# ---------- el archivo «Ajustes para asbplayer» ----------

def test_asbplayer_settings_file_has_everything(monkeypatch):
    _anki_closed(monkeypatch)
    r = _client().get("/api/asbplayer/settings-file")
    assert r.status_code == 200
    assert "linguaminer-asbplayer.json" in r.headers["content-disposition"]
    assert r.json() == {
        "webSocketClientEnabled": True,
        "webSocketServerUrl": "ws://127.0.0.1:8977/ws",
        "ankiConnectUrl": "http://127.0.0.1:8977/ankiconnect",
        "noteType": "LinguaMiner",
        "sentenceField": "Frase",
        "wordField": "Paraula",
        "definitionField": "Definicio",
        "audioField": "Audio",
        "imageField": "Imatge",
        "sourceField": "Font",
        "streamingAutoSync": True,
        "streamingDisplaySubtitles": False,
        "streamingRecordMedia": True,
        "streamingTakeScreenshot": True,
        "streamingMediaFragmentFormat": "webp",
        "streamingAnimatedImageFps": 25,
        "maxImageWidth": 420,
        "maxImageHeight": 0,
    }


def test_settings_file_follows_the_port(monkeypatch):
    _anki_closed(monkeypatch)
    got = _client(8990).get("/api/asbplayer/settings-file").json()
    assert got["ankiConnectUrl"] == "http://127.0.0.1:8990/ankiconnect"
    assert got["webSocketServerUrl"] == "ws://127.0.0.1:8990/ws"


def test_settings_file_uses_the_note_type_in_anki(monkeypatch):
    # quien instaló antes del cambio de nombre tiene «CatalaMiner»
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}))
    monkeypatch.setattr(anki, "model_in_use", lambda: "CatalaMiner")
    assert _client().get("/api/asbplayer/settings-file").json()["noteType"] == "CatalaMiner"
    assert config.NOTE_TYPE == "LinguaMiner"

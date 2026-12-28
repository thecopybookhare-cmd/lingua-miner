"""The Netflix guide: the settings file for asbplayer and what the guide needs
to know to tick off each step by itself.

asbplayer doesn't let another program change its settings, but it imports a
partial file (Settings → Misc → "Import Settings") and only changes the keys it
carries. LinguaMiner provides it with everything set, so that nobody has to
adjust twelve settings by hand.
"""
import json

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


# ---------- the "LinguaMiner settings for asbplayer" file ----------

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
    # whoever installed before the rename has «CatalaMiner»
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}))
    monkeypatch.setattr(anki, "model_in_use", lambda: "CatalaMiner")
    assert _client().get("/api/asbplayer/settings-file").json()["noteType"] == "CatalaMiner"
    assert config.NOTE_TYPE == "LinguaMiner"


# ---------- what the guide knows ----------

def _hub(monkeypatch, **kw):
    from tests.test_netflix import FakeHub
    hub = FakeHub(**kw)
    monkeypatch.setattr(main.asbws, "HUB", hub)
    return hub


def _guide():
    return _client().get("/api/netflix/guide").json()


def test_guide_starts_empty(monkeypatch):
    _anki_closed(monkeypatch)
    hub = _hub(monkeypatch)
    hub.connected = False
    g = _guide()
    assert (g["asb"], g["subs"], g["ext"], g["notes"], g["big_image"]) == (False,) * 5
    assert g["image"] is None
    assert g["ws_url"] == "ws://127.0.0.1:8977/ws"
    assert g["anki_url"] == "http://127.0.0.1:8977/ankiconnect"
    assert g["note_type"] == "LinguaMiner"
    assert g["language"]["code"] == main._lang() and g["language"]["name"]


def test_guide_sees_asbplayer_and_subtitles(monkeypatch):
    _anki_closed(monkeypatch)
    _hub(monkeypatch)
    g = _guide()
    assert g["asb"] and g["subs"]
    _hub(monkeypatch, media=[{"id": "m1", "title": "Netflix", "active": True,
                              "loadedSubtitles": []}])
    g = _guide()
    assert g["asb"] and not g["subs"], "conectado, pero sin subtítulos cargados"


def test_guide_sees_the_extension(monkeypatch):
    _anki_closed(monkeypatch)
    _hub(monkeypatch)
    monkeypatch.setattr(main, "_asb_open", lambda name=None, site=None, title=None: "s1")
    c = _client()
    assert c.post("/api/asbplayer/open", json={}).status_code == 200
    assert not _guide()["ext"], "la ventana de LinguaMiner no es la extensión"
    assert c.post("/api/asbplayer/open", json={"site": "netflix"}).status_code == 200
    assert _guide()["ext"]


def test_guide_sees_a_note(monkeypatch):
    from tests.test_netflix import EXT, _capture_body
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}))
    monkeypatch.setattr(anki, "forward", lambda payload, pref=None: {"result": 1, "error": None})
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: ["LinguaMiner::Català"])
    monkeypatch.setattr(main.translate, "sentence", lambda t: "ES")
    hub = _hub(monkeypatch)
    hub.connected = False
    assert not _guide()["notes"]
    body = _capture_body("Que comenci.", "Génesis S01E01 Episodio 1 - ca - Catalán [CC].nfimsc (00h09m05.4s)")
    body["params"]["note"]["fields"]["Paraula"] = "comenci"
    _client().post("/ankiconnect", content=json.dumps(body), headers={"Origin": EXT})
    assert _guide()["notes"], "asbplayer ya llega con la dirección de AnkiConnect"


def test_guide_reports_the_last_image(monkeypatch):
    from tests import imgbytes
    _anki_closed(monkeypatch)
    hub = _hub(monkeypatch)
    hub.connected = False
    main._nf_image_seen(imgbytes.vp8x(3420, 2148), quiet=True)
    g = _guide()
    assert g["image"] == {"width": 3420, "height": 2148} and g["big_image"]


# ---------- opening the extension folder ----------

def test_reveal_extension_opens_the_folder(monkeypatch):
    import sys
    calls = []
    monkeypatch.setattr(main.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    r = _client().post("/api/netflix/reveal-extension")
    assert r.status_code == 200 and r.json()["ok"]
    folder = config.EXTENSION_DIR             # selected, not opened: it is what has to be chosen
    assert calls == [{"darwin": ["open", "-R", str(folder)],
                      "win32": f'explorer /select,"{folder}"'}.get(
                          sys.platform, ["xdg-open", str(folder.parent)])]
    assert config.EXTENSION_DIR.name == "extension" and (config.EXTENSION_DIR / "manifest.json").is_file()


def test_reveal_without_the_folder_is_404(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(main.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    monkeypatch.setattr(config, "EXTENSION_DIR", tmp_path / "nope")
    r = _client().post("/api/netflix/reveal-extension")
    assert r.status_code == 404 and r.json()["error_key"] == "err.no_extension"
    assert calls == []


def test_reveal_is_host_only():
    assert "/api/netflix/reveal-extension" in main._ADMIN_POSTS


def test_the_guide_warns_before_overwriting_asbplayer_settings():
    # the file changes asbplayer's Anki settings and turns off its subtitles on
    # every website: whoever already uses asbplayer with Anki has to know that
    # beforehand (final review of the branch, Dec 2026)
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "static" / "i18n.js").read_text(encoding="utf-8")
    texts = re.findall(r'"nfg\.s2": "((?:[^"\\]|\\.)*)"', src)
    assert len(texts) == 3, "es, ca y en"
    for text, export in zip(texts, ("Exportar Ajustes", "Export Settings", "Export Settings"),
                            strict=True):
        assert export in text, text
        assert "Solo cambia lo que LinguaMiner necesita" not in text


def test_guide_carries_the_store_url(monkeypatch):
    _anki_closed(monkeypatch)
    monkeypatch.setattr(config, "EXTENSION_STORE_URL", "")
    assert _client().get("/api/netflix/guide").json()["ext_store_url"] == ""
    monkeypatch.setattr(config, "EXTENSION_STORE_URL",
                        "https://chromewebstore.google.com/detail/abc")
    assert _client().get("/api/netflix/guide").json()["ext_store_url"].endswith("/abc")

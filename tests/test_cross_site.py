"""Anti CSRF: a website open in the host's browser can't touch the app. It is a
local client with Host localhost, so only the Origin gives it away."""
from fastapi.testclient import TestClient

from app import main, share

EVIL = {"Origin": "https://evil.example"}


def client(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def test_other_site_cannot_start_sharing(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(share, "start", lambda: started.append(1) or {})
    c = client(tmp_path)
    r = c.post("/api/share/start", headers=EVIL)
    assert r.status_code == 403
    assert r.json()["error_key"] == "err.cross_site"
    assert started == []


def test_other_site_cannot_upload_or_delete(tmp_path):
    c = client(tmp_path)
    r = c.post("/api/sessions/text", headers=EVIL,
               files={"file": ("x.txt", b"Hola.", "text/plain")})
    assert r.status_code == 403
    assert c.delete("/api/sessions/abc", headers=EVIL).status_code == 403


def test_null_origin_is_refused(tmp_path):
    c = client(tmp_path)
    r = c.post("/api/share/stop", headers={"Origin": "null"})
    assert r.status_code == 403


def test_same_origin_and_no_origin_still_work(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "stop", lambda: {"running": False})
    c = client(tmp_path)
    # the app itself (TestClient sends Host: testserver)
    assert c.post("/api/share/stop",
                  headers={"Origin": "http://testserver"}).status_code == 200
    # curl, desktop programs: no Origin
    assert c.post("/api/share/stop").status_code == 200
    # reading changes nothing: a GET with a foreign Origin passes
    assert c.get("/api/sessions", headers=EVIL).status_code == 200


def test_same_origin_on_the_share_port(tmp_path, monkeypatch):
    """In sharing mode the app is served on the LAN IP: its Origin is that IP,
    not localhost."""
    monkeypatch.setattr(share, "stop", lambda: {"running": False})
    c = client(tmp_path)
    h = {"Host": "192.168.1.20:8978", "Origin": "http://192.168.1.20:8978"}
    assert c.post("/api/share/stop", headers=h).status_code == 200
    h["Origin"] = "http://192.168.1.20:8977"            # another port = another website
    assert c.post("/api/share/stop", headers=h).status_code == 403


def test_ankiconnect_keeps_its_own_origin_rules(tmp_path):
    """asbplayer comes from its website or its extension: ankiproxy decides."""
    c = client(tmp_path)
    r = c.post("/ankiconnect", headers={"Origin": "https://app.asbplayer.dev"},
               content=b'{"action":"version","version":6}')
    assert r.status_code != 403
    r = c.post("/ankiconnect", headers=EVIL,
               content=b'{"action":"version","version":6}')
    assert r.json()["result"] is None                  # rejected by ankiproxy


def test_other_site_cannot_make_the_app_work_with_an_image_tag(tmp_path, monkeypatch):
    """<img src="http://127.0.0.1:8977/api/tts?text=…"> on any page: it can't read
    the answer, but every new text left an audio file on the disk."""
    spoken = []
    monkeypatch.setattr(main.tts, "speak", lambda t: spoken.append(t) or "x.wav")
    c = client(tmp_path)
    r = c.get("/api/tts?text=hola", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403 and r.json()["error_key"] == "err.cross_site"
    assert spoken == []
    assert c.get("/media/x.jpg", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    # the app itself, the address bar, another program, and a proxy of ours
    for h in ({"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"}, {},
              {"Sec-Fetch-Site": "same-site"}):
        assert c.get("/api/tts?text=hola", headers=h).status_code == 200


def test_the_extension_can_still_open_the_app_inside_netflix(tmp_path):
    c = client(tmp_path)
    for path in ("/?embed=netflix", "/app.js"):
        assert c.get(path, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200

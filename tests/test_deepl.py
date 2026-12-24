"""DeepL with each person's own key (optional).

The app's translator doesn't understand colloquial French: «Je vais les laisser
cogiter» came out «Voy a dejar que cojamos» (21 Dec 2026). DeepL says «que se lo
piensen». It is only used if the user sets their key, and only for the line of
the word being opened and the card's line: the rest of the episode stays local.
"""
import json
import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, deepl

KEY = "12345678-aaaa-bbbb-cccc-1234567890ab:fx"
FR = "Je vais les laisser cogiter."
ES = {FR: "Voy a dejar que se lo piensen."}


class _Fake:
    """A fake DeepL that speaks real HTTP."""

    def __init__(self):
        self.calls, self.status, self.good = [], 200, KEY
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _go(self, body):
                fake.calls.append((self.path, body))
                ok = self.headers.get("Authorization") == f"DeepL-Auth-Key {fake.good}"
                code = fake.status if ok else 403
                out = ({"character_count": 1200, "character_limit": 1000000}
                       if self.path == "/v2/usage" else {"translations": [
                           {"text": ES.get(t, "¿?")} for t in body.get("text", [])]})
                data = json.dumps(out if code == 200 else {"message": "no"}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self): self._go({})

            def do_POST(self):
                n = int(self.headers["Content-Length"])
                self._go(json.loads(self.rfile.read(n)))
        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def texts(self):
        return [b for p, b in self.calls if p == "/v2/translate"]


@pytest.fixture
def fake(monkeypatch):
    f = _Fake()
    monkeypatch.setattr(deepl, "FREE", f.url)
    monkeypatch.setattr(deepl, "PRO", f.url)
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    yield f
    f.srv.shutdown()
    f.srv.server_close()


@pytest.fixture
def api(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(main.translate, "sentence", lambda t: "Voy a dejar que cojamos.")
    monkeypatch.setattr(main.translate, "translate", lambda t: t)
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary({}))
    monkeypatch.setattr(main.ipa, "ipa", lambda w: "")
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda sel, ctx="": [])
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return TestClient(main.app)


def _session():
    segs = [{"start": float(i), "end": i + 1.0, "text": t, "words": []}
            for i, t in enumerate(["Ils hésitent.", FR, "Ils viendront."])]
    return main.db.create_session(
        main.CON, language="fr", title="t", source_type="text", media_path="", srt_source="text",
        model_size="-", duration_secs=3.0, transcript_json=json.dumps(segs))


def _look(api, sid, sentence=FR):
    with patch("app.main.nlp.selection_info",
               return_value={"lemma": "cogiter", "pos": "VERB", "separable": ""}):
        return api.post("/api/lookup", json={
            "selection": "cogiter", "sentence": sentence, "session_id": sid,
            "segment_index": 1, "seg_start": 1.0}).json()


# ---------- the key ----------

def test_without_a_key_nothing_is_sent(fake, api):
    r = _look(api, _session())
    assert r["sentence_es"] == "Voy a dejar que cojamos." and r["sentence_by"] == ""
    assert fake.calls == [] and api.get("/api/deepl").json() == {"set": False}


def test_a_good_key_is_checked_saved_and_never_shown(fake, api):
    r = api.post("/api/deepl", json={"key": f"  {KEY}\n"})
    assert r.json() == {"set": True, "used": 1200, "limit": 1000000, "problem": ""}
    assert json.loads(config.DEEPL_PATH.read_text(encoding="utf-8"))["key"] == KEY
    if os.name != "nt":
        assert stat.S_IMODE(config.DEEPL_PATH.stat().st_mode) == 0o600
    assert KEY not in api.get("/api/deepl").text + api.get("/api/settings").text


@pytest.mark.parametrize("key", ["", "mi contraseña", "x" * 30, "a\r\nHost: b"])
def test_a_wrong_key_is_not_saved(fake, api, key):
    r = api.post("/api/deepl", json={"key": key})
    assert r.status_code == 400 and r.json()["error_key"] == "err.deepl_key"
    assert not config.DEEPL_PATH.exists()


def test_a_wrong_key_does_not_replace_the_good_one(fake, api):
    api.post("/api/deepl", json={"key": KEY})
    assert api.post("/api/deepl", json={"key": "y" * 36}).status_code == 400
    assert api.get("/api/deepl").json()["set"] is True


def test_no_internet_is_not_called_a_bad_key(fake, api, monkeypatch):
    monkeypatch.setattr(deepl, "FREE", "http://127.0.0.1:1")
    monkeypatch.setattr(deepl, "PRO", "http://127.0.0.1:1")
    r = api.post("/api/deepl", json={"key": KEY})
    assert r.status_code == 502 and r.json()["error_key"] == "err.deepl_net"


def test_removing_the_key_deletes_the_file(fake, api):
    api.post("/api/deepl", json={"key": KEY})
    assert api.post("/api/deepl/remove").json() == {"set": False}
    assert not config.DEEPL_PATH.exists()
    n = len(fake.calls)
    _look(api, _session())
    assert len(fake.calls) == n


def test_guests_cannot_touch_the_key():
    assert {"/api/deepl", "/api/deepl/remove"} <= main._ADMIN_POSTS


# ---------- the translation ----------

@pytest.fixture
def keyed(fake, api):
    api.post("/api/deepl", json={"key": KEY})
    fake.calls.clear()
    return api


def test_the_line_of_the_word_comes_from_deepl_with_its_context(fake, keyed):
    r = _look(keyed, _session())
    assert r["sentence_es"] == ES[FR] and r["sentence_by"] == "deepl"
    (body,) = fake.texts()
    assert body["text"] == [FR]
    assert body["source_lang"] == "FR" and body["target_lang"] == "ES"
    assert body["context"] == "Ils hésitent.\nIls viendront."


def test_the_same_line_is_paid_for_once(fake, keyed):
    sid = _session()
    _look(keyed, sid)
    deepl._MEMO.clear()                    # another day: it stays in the session
    assert _look(keyed, sid)["sentence_by"] == "deepl"
    # and the dual line shows it too, without asking for anything
    r = keyed.post(f"/api/sessions/{sid}/segments/1/translate?start=1").json()
    assert r["text_es"] == ES[FR] and len(fake.texts()) == 1


def test_a_line_already_translated_here_gets_better(fake, keyed):
    sid = _session()
    keyed.post(f"/api/sessions/{sid}/segments/1/translate?start=1")
    assert _look(keyed, sid)["sentence_es"] == ES[FR]


def test_the_rest_of_the_episode_stays_on_this_computer(fake, keyed):
    sid = _session()
    for i in range(3):
        keyed.post(f"/api/sessions/{sid}/segments/{i}/translate?start={i}")
    assert fake.texts() == []


def test_the_card_uses_it_and_does_not_pay_again(fake, keyed):
    sid = _session()
    _look(keyed, sid)
    segs = json.loads(main.db.get_session(main.CON, sid)["transcript_json"])
    with patch("app.main.nlp.selection_info",
               return_value={"lemma": "cogiter", "pos": "VERB", "separable": ""}), \
            patch("app.main.piper_tts.speak", return_value=""):
        p = main._text_preview(main.db.get_session(main.CON, sid), segs, 1, "cogiter")
    assert p["frase_es"] == ES[FR] and len(fake.texts()) == 1


@pytest.mark.parametrize("status,problem", [(456, "quota"), (403, "key"), (500, "net")])
def test_when_deepl_fails_the_app_translates_and_says_why(fake, keyed, status, problem):
    fake.status = status
    sid = _session()
    r = _look(keyed, sid)
    assert r["sentence_es"] == "Voy a dejar que cojamos." and r["sentence_by"] == ""
    _look(keyed, sid, "Autre phrase.")
    assert len(fake.texts()) == 1, "no se insiste en cada palabra"
    fake.status = 200
    assert keyed.get("/api/deepl").json()["problem"] == problem


def test_a_language_deepl_does_not_have_stays_local(fake, keyed):
    fake.status = 400
    assert _look(keyed, _session())["sentence_by"] == ""
    fake.status = 200
    assert keyed.get("/api/deepl").json()["problem"] == ""

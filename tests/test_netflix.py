"""Netflix desde LinguaMiner: asbplayer conectado por WebSocket hace de grabadora.

- El episodio llega como sesión (get-subtitles) y tocar una línea hace saltar
  Netflix (seek-timestamp).
- Ctrl+Shift+Z en Netflix (exportar sin palabra) no va a Anki: la línea, con
  su audio y su imagen, se marca en la sesión y la interfaz salta a ella.
- Una tarjeta de una línea sin capturar pide a asbplayer que grabe esa línea
  y la añada a la nota (mine-subtitle, postMineAction 2, noteId).
"""
import base64
import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import app.main as main
from app import anki, asbws, config
from tests import imgbytes

EXT = "chrome-extension://hkledmpjpaehamkiehglnbelcpdflcab"
TRACK = "Génesis S01E01 Episodio 1 - ca - Catalán [CC].nfimsc"
CUES = [
    {"text": "Va.\nDigues-ne una.", "start": 477_000, "end": 479_500, "track": 0},
    {"text": "Que comenci amb Guérard.", "start": 544_000, "end": 546_000, "track": 0},
    {"text": "Saps qui és, no?", "start": 546_200, "end": 548_000, "track": 0},
]


NETFLIX = {"id": "m1", "type": "streaming", "title": "Netflix", "active": True,
           "loadedSubtitles": [{"trackNumber": 0, "fileName": TRACK}]}


class FakeHub:
    """asbplayer conectado, con un vídeo de Netflix y sus subtítulos.

    `capture`: al pedirle «exportar tarjeta» (postMineAction 3) graba la línea
    donde quedó el último salto y la manda a /ankiconnect sin palabra, como
    hace asbplayer de verdad."""

    def __init__(self, cues=CUES, published=True, media=None, capture=True, picture=b"JPG"):
        self.connected = True
        self.picture = picture
        self.cues = cues
        self.published = published
        self.media = media if media is not None else [NETFLIX]
        self.capture = capture
        self.at = 0.0
        self.calls = []

    def call(self, method, params=None, timeout=5.0):
        params = params or {}
        self.calls.append((method, params))
        if method == "get-bound-media":
            return {"media": self.media}
        if method == "get-subtitles":
            return {"subtitles": self.cues}
        if method == "seek-timestamp":
            self.at = params["timestamp"]
        if method == "mine-subtitle":
            if self.published and self.capture and params.get("postMineAction") == 3:
                h, rest = divmod(self.at, 3600)
                m, s = divmod(rest, 60)
                main._ankiconnect(_capture_body(
                    params["fields"]["Frase"],
                    f"{TRACK} ({int(h):02d}h{int(m):02d}m{s:04.1f}s)", self.picture))
            return {"published": self.published}
        return {}

    def methods(self):
        return [m for m, _ in self.calls]


@pytest.fixture(autouse=True)
def _nf_fresh():
    main._nf_reset()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    config.MEDIA_DIR.mkdir()
    main.CON = main.db.connect(tmp_path / "t.db")
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "ca"})
    monkeypatch.setattr(main.translate, "sentence", lambda t: "ES")
    monkeypatch.setattr(main, "_word_info", lambda sel, frase: {
        "lemma": sel.lower(), "pos": "VERB", "headword": "", "gloss_key": sel.lower(),
        "word_es": "es"})
    monkeypatch.setattr(main, "_definition_text", lambda *a: "")
    monkeypatch.setattr(main.nlp, "zipf", lambda w: 4.0)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(main, "_ASB_EVENTS", [])
    monkeypatch.setattr(main, "_ASB_N", 0)
    # Anki cerrado salvo que el test diga otra cosa: la tecla no lo necesita
    monkeypatch.setattr(anki, "find_port", lambda p=None: (None, {}))
    return c


def _offline(monkeypatch):
    hub = FakeHub()
    hub.connected = False
    monkeypatch.setattr(asbws, "HUB", hub)
    return hub


def _online(monkeypatch, **kw):
    hub = FakeHub(**kw)
    monkeypatch.setattr(asbws, "HUB", hub)
    return hub


def _capture_body(frase, source, picture=b"JPG"):
    """La nota que manda asbplayer al exportar sin palabra, con audio e imagen."""
    pic_name = "asbp_x.webp" if picture[:4] == b"RIFF" else "asbp_x.jpeg"
    return {"action": "addNote", "version": 6, "params": {"note": {
        "deckName": "Netflix", "modelName": config.NOTE_TYPE_LEGACY, "tags": [],
        "fields": {"Frase": frase, "Font": source},
        "options": {"allowDuplicate": True},
        "audio": {"filename": "asbp_x.mp3", "data": base64.b64encode(b"MP3").decode(),
                  "fields": ["Audio"]},
        "picture": {"filename": pic_name, "data": base64.b64encode(picture).decode(),
                    "fields": ["Imatge"]}}}}


def _capture(c, frase="Que comenci amb Guérard.<br>Saps qui és, no?",
             source=f"{TRACK} (00h09m05.4s)"):
    """Lo que manda asbplayer con Ctrl+Shift+Z: sin palabra, con audio e imagen."""
    body = _capture_body(frase, source)
    return c.post("/ankiconnect", content=json.dumps(body),
                  headers={"Origin": EXT, "Content-Type": "text/plain"})


def _session(sid):
    s = main.db.get_session(main.CON, sid)
    return s, json.loads(s["transcript_json"])


# ---------- piezas ----------

def test_source_and_title_from_asbplayer():
    assert main._asb_source(f"{TRACK} (00h09m05.4s)") == (TRACK, 545.4)
    assert main._asb_source("sin hora") == ("sin hora", None)
    assert main._asb_title(TRACK) == "Génesis S01E01 Episodio 1"
    assert main._asb_title("Dark S01E01.srt") == "Dark S01E01"
    assert main._asb_track_lang(TRACK) == "ca"


# ---------- la tecla en Netflix ----------

def test_the_key_sends_the_line_to_linguaminer_not_to_anki(env, monkeypatch):
    _offline(monkeypatch)
    forwarded = []
    monkeypatch.setattr(anki, "forward", lambda *a: forwarded.append(a))
    r = _capture(env)
    assert r.json() == {"result": "→ LinguaMiner", "error": None}
    assert forwarded == [], "ni hace falta Anki abierto"
    ev = env.get("/api/asbplayer/events?after=0").json()["events"]
    (e,) = ev
    s, segs = _session(e["session_id"])
    assert s["title"] == "Génesis S01E01 Episodio 1" and s["source_type"] == "asbplayer"
    seg = segs[e["segment_index"]]
    assert seg["text"] == "Que comenci amb Guérard. Saps qui és, no?"
    assert (config.MEDIA_DIR / seg["audio_file"]).read_bytes() == b"MP3"
    assert (config.MEDIA_DIR / seg["image_file"]).read_bytes() == b"JPG"
    assert seg["audio_file"].startswith("asb-"), "la limpieza de previews no lo toca"
    assert e["track_lang"] == "", "subtítulos en catalán y estudias catalán"


def test_a_typed_word_still_goes_straight_to_anki(env, monkeypatch):
    _offline(monkeypatch)
    sent = []
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}))
    monkeypatch.setattr(anki, "forward", lambda payload, pref=None: sent.append(payload)
                        or {"result": 1, "error": None})
    body = {"action": "addNote", "version": 6, "params": {"note": {
        "deckName": "N", "modelName": config.NOTE_TYPE,
        "fields": {"Paraula": "comenci", "Frase": "Que comenci."}}}}
    env.post("/ankiconnect", content=json.dumps(body), headers={"Origin": EXT})
    assert len(sent) == 1
    assert env.get("/api/asbplayer/events?after=0").json()["events"] == []


def test_with_asbplayer_connected_the_whole_episode_comes(env, monkeypatch):
    _online(monkeypatch)
    _capture(env)
    (e,) = env.get("/api/asbplayer/events?after=0").json()["events"]
    s, segs = _session(e["session_id"])
    assert [x["text"] for x in segs] == ["Va. Digues-ne una.", "Que comenci amb Guérard.",
                                         "Saps qui és, no?"]
    assert e["segment_index"] == 1, "la línea que sonaba en 9:05"
    assert segs[1]["audio_file"] and "audio_file" not in segs[0]
    assert all(x["tokens"] for x in segs)


def test_capturing_the_same_line_twice_does_not_duplicate_it(env, monkeypatch):
    _offline(monkeypatch)
    _capture(env)
    _capture(env)
    evs = env.get("/api/asbplayer/events?after=0").json()["events"]
    assert len(evs) == 2 and evs[0]["session_id"] == evs[1]["session_id"]
    _, segs = _session(evs[0]["session_id"])
    assert len(segs) == 1


def test_subtitles_in_another_language_are_flagged(env, monkeypatch):
    _offline(monkeypatch)
    env.post("/api/settings", json={"language": "fr"})
    _capture(env)
    (e,) = env.get("/api/asbplayer/events?after=0").json()["events"]
    assert e["track_lang"] == "ca"


def test_events_start_from_now_and_survive_a_restart(env, monkeypatch):
    _offline(monkeypatch)
    _capture(env)
    assert env.get("/api/asbplayer/events").json()["last"] == 1
    assert env.get("/api/asbplayer/events?after=1").json()["events"] == []
    assert len(env.get("/api/asbplayer/events?after=99").json()["events"]) == 1


# ---------- el episodio en LinguaMiner ----------

def test_open_the_episode_and_seek(env, monkeypatch):
    hub = _online(monkeypatch)
    sid = env.post("/api/asbplayer/open", json={}).json()["session_id"]
    s, segs = _session(sid)
    assert len(segs) == 3 and [x["para"] for x in segs] == [0, 1, 2]
    assert env.post("/api/asbplayer/seek", json={"session_id": sid,
                                                 "segment_index": 2}).json() == {"ok": True}
    assert hub.calls[-1] == ("seek-timestamp", {"timestamp": 546.2, "mediaId": "m1"})


def test_reopening_keeps_the_captured_lines(env, monkeypatch):
    _online(monkeypatch)
    _capture(env)
    sid = env.post("/api/asbplayer/open", json={}).json()["session_id"]
    _, segs = _session(sid)
    assert segs[1]["audio_file"]


# Los subtítulos [CC] de Netflix dicen quién habla y qué suena. En la prueba
# real, 254 de las 781 líneas de Génesis traían algo así.
CC_CUES = [
    {"text": "[onades]", "start": 1_000, "end": 3_000, "track": 0},
    {"text": "[Lola] Si l'avi i el papa saben que m'has portat a El Bulli, et mataran.",
     "start": 4_000, "end": 7_000, "track": 0},
    {"text": "[en català] Lola, què passa?", "start": 812_760, "end": 814_200, "track": 0},
]


def test_netflix_cc_annotations_are_not_dialogue(env, monkeypatch):
    """Fuera, como en los demás reproductores: salían en la línea, se traducían
    con ella y acababan en los ejemplos de las tarjetas."""
    _online(monkeypatch, cues=CC_CUES)
    sid = env.post("/api/asbplayer/open", json={}).json()["session_id"]
    _, segs = _session(sid)
    assert [x["text"] for x in segs] == [
        "Si l'avi i el papa saben que m'has portat a El Bulli, et mataran.",
        "Lola, què passa?"]
    assert [x["para"] for x in segs] == [0, 1]


def test_reopening_an_old_import_cleans_it_and_keeps_the_media(env, monkeypatch):
    """Un episodio que la v1.42 trajo con anotaciones se limpia al volver a
    abrirlo, y las líneas ya grabadas conservan su audio y su imagen."""
    _online(monkeypatch, cues=CC_CUES[2:])
    sid = env.post("/api/asbplayer/open", json={}).json()["session_id"]
    _, segs = _session(sid)
    segs[0].update(text="[en català] Lola, què passa?", audio_file="asb-x.mp3")
    main.db.update_transcript(main.CON, sid, json.dumps(segs), "-", "asbplayer",
                              main.nlp.TOK_VERSION)
    env.post("/api/asbplayer/open", json={})
    _, segs = _session(sid)
    assert segs[0]["text"] == "Lola, què passa?"
    assert segs[0]["audio_file"] == "asb-x.mp3"


def test_a_captured_line_without_the_episode_is_cleaned_too(env, monkeypatch):
    _offline(monkeypatch)
    _capture(env, frase="[Lola] Doncs que em matin.", source=f"{TRACK} (00h00m10.0s)")
    (e,) = env.get("/api/asbplayer/events?after=0").json()["events"]
    _, segs = _session(e["session_id"])
    assert [x["text"] for x in segs] == ["Doncs que em matin."]


def test_open_without_asbplayer_says_so(env, monkeypatch):
    _offline(monkeypatch)
    r = env.post("/api/asbplayer/open", json={})
    assert r.status_code == 409 and r.json()["error_key"] == "err.asb_offline"
    hub = _online(monkeypatch, cues=[])
    assert env.post("/api/asbplayer/open", json={}).json()["error_key"] == "err.asb_no_media"
    assert hub.methods()[-1] == "get-subtitles"


# ---------- tarjetas ----------

def _sent_with_note_id(monkeypatch, note_id=777):
    def flush():
        for card in main.db.pending_cards(main.CON):
            main.db.mark_card_sent(main.CON, card["id"], note_id)
        return 1
    monkeypatch.setattr(main, "_flush", flush)


def test_card_of_a_captured_line_carries_its_audio_and_image(env, monkeypatch):
    hub = _online(monkeypatch)
    _sent_with_note_id(monkeypatch)
    _capture(env)
    (e,) = env.get("/api/asbplayer/events?after=0").json()["events"]
    sid, idx = e["session_id"], e["segment_index"]
    p = env.post("/api/cards/preview", json={"session_id": sid, "segment_index": idx,
                                             "selection": "comenci"}).json()
    _, segs = _session(sid)
    assert p["audio_file"] == segs[idx]["audio_file"]
    assert p["image_file"] == segs[idx]["image_file"]
    assert p["font"] == "Génesis S01E01 Episodio 1 @ 9:04"
    r = env.post("/api/cards", json={**{k: p[k] for k in (
        "paraula", "lema", "pos", "paraula_es", "frase", "frase_es", "audio_file",
        "image_file", "font")}, "session_id": sid, "segment_index": idx}).json()
    assert r["netflix"] == "captured"
    assert "mine-subtitle" not in hub.methods(), "ya tiene su audio"


def test_card_of_another_line_asks_asbplayer_to_record_it(env, monkeypatch):
    hub = _online(monkeypatch)
    _sent_with_note_id(monkeypatch, 777)
    sid = env.post("/api/asbplayer/open", json={}).json()["session_id"]
    r = env.post("/api/cards/mine", json={"session_id": sid, "segment_index": 0,
                                          "selection": "Digues"}).json()
    assert r["netflix"] == "requested"
    seek, mine = hub.calls[-2], hub.calls[-1]
    assert seek == ("seek-timestamp", {"timestamp": 477.05, "mediaId": "m1"})
    assert mine[0] == "mine-subtitle"
    assert mine[1]["postMineAction"] == 2 and mine[1]["noteId"] == 777
    assert mine[1]["mediaId"] == "m1" and mine[1]["fields"]["Frase"]


def test_without_anki_or_asbplayer_the_card_still_saves(env, monkeypatch):
    _online(monkeypatch)
    sid = env.post("/api/asbplayer/open", json={}).json()["session_id"]
    monkeypatch.setattr(main, "_flush", lambda: 0)          # Anki cerrado
    r = env.post("/api/cards/mine", json={"session_id": sid, "segment_index": 0,
                                          "selection": "Digues"}).json()
    assert r["netflix"] == "pending" and r["pending"] == 1
    _sent_with_note_id(monkeypatch)
    asbws.HUB.connected = False
    r = env.post("/api/cards/mine", json={"session_id": sid, "segment_index": 2,
                                          "selection": "Saps"}).json()
    assert r["netflix"] == "offline"


def test_other_sessions_do_not_talk_to_asbplayer(env, monkeypatch):
    hub = _online(monkeypatch)
    sid = main.db.create_session(main.CON, title="t", source_type="text", media_path="x",
                                 srt_source="text", model_size="-", duration_secs=1,
                                 transcript_json=json.dumps([{"start": 0, "end": 1,
                                                              "text": "Hola", "tokens": []}]),
                                 language="ca")
    cid = main.db.create_card(main.CON, session_id=sid, segment_index=0, paraula="Hola",
                              lema="hola", pos="", paraula_es="", frase="Hola", frase_es="",
                              freq_rank="", audio_file="", image_file="", font="")
    assert main._asb_after_card(sid, 0, cid, False, "Hola") == ""
    assert hub.calls == []


# ---------- la conexión ----------

def test_web_pages_cannot_pose_as_asbplayer(env):
    with pytest.raises(WebSocketDisconnect):
        with env.websocket_connect("/ws", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_text()


def test_guests_cannot_open_or_seek():
    assert {"/api/asbplayer/open", "/api/asbplayer/seek"} <= main._ADMIN_POSTS


def test_real_hub_ping_and_a_call(env, monkeypatch):
    """El hub de verdad, con asbplayer simulado al otro lado del WebSocket."""
    hub = asbws.Hub()
    monkeypatch.setattr(asbws, "HUB", hub)
    with env.websocket_connect("/ws", headers={"Origin": EXT}) as ws:
        ws.send_text("PING")
        assert ws.receive_text() == "PONG"
        assert hub.connected
        out = {}

        def server_side():
            out["r"] = hub.call("get-bound-media", timeout=3)
        t = threading.Thread(target=server_side)
        t.start()
        req = json.loads(ws.receive_text())
        assert req["jsonrpc"] == "2.0" and req["method"] == "get-bound-media"
        ws.send_text(json.dumps({"jsonrpc": "2.0", "id": req["id"],
                                 "result": {"media": []}}))
        t.join(5)
        assert out["r"] == {"media": []}
    for _ in range(50):
        if not hub.connected:
            break
        threading.Event().wait(0.05)
    assert not hub.connected
    with pytest.raises(asbws.NotConnected):
        hub.call("get-bound-media")


def _answer_one_call(ws, hub, method="get-bound-media"):
    """hub.call desde otro hilo, contestado por `ws`; devuelve el resultado."""
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", hub.call(method, timeout=3)))
    t.start()
    req = json.loads(ws.receive_text())
    ws.send_text(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": {"media": []}}))
    t.join(5)
    return out.get("r")


def test_a_test_connection_from_asbplayer_settings_does_not_drop_the_real_one(env, monkeypatch):
    """La pestaña Misc de los ajustes de asbplayer, donde está «Importar
    ajustes», abre su propia conexión al mostrarse: un PING y se cierra. La
    de la extensión sigue abierta, contestando PINGs, así que no reconecta.
    Si el hub la olvida, la capa de Netflix recibe 409 hasta reiniciar la
    app (le pasó al usuario el 4-dic, al importar el archivo de ajustes)."""
    hub = asbws.Hub()
    monkeypatch.setattr(asbws, "HUB", hub)
    with env.websocket_connect("/ws", headers={"Origin": EXT}) as extension:
        extension.send_text("PING")
        assert extension.receive_text() == "PONG"
        with env.websocket_connect("/ws", headers={"Origin": EXT}) as probe:
            probe.send_text("PING")
            assert probe.receive_text() == "PONG"
        assert hub.connected
        assert _answer_one_call(extension, hub) == {"media": []}


def test_a_newer_connection_takes_the_calls(env, monkeypatch):
    """Cuando asbplayer reconecta, las peticiones van a la conexión nueva."""
    hub = asbws.Hub()
    monkeypatch.setattr(asbws, "HUB", hub)
    with env.websocket_connect("/ws", headers={"Origin": EXT}) as old:
        old.send_text("PING")
        assert old.receive_text() == "PONG"
        with env.websocket_connect("/ws", headers={"Origin": EXT}) as new:
            new.send_text("PING")
            assert new.receive_text() == "PONG"
            assert _answer_one_call(new, hub) == {"media": []}


# ---------- el overlay sobre Netflix: grabar antes de la tarjeta ----------

TRACK2 = "Génesis S01E02 Episodio 2 - ca - Catalán [CC].nfimsc"


def _open(c, **body):
    return c.post("/api/asbplayer/open", json=body)


def _capture_line(c, sid, idx):
    return c.post("/api/asbplayer/capture", json={"session_id": sid, "segment_index": idx})


def test_capture_records_line_before_card(env, monkeypatch):
    hub = _online(monkeypatch)
    sid = _open(env).json()["session_id"]
    r = _capture_line(env, sid, 1)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["segment_index"] == 1
    assert body["audio_file"].startswith("asb-") and body["audio_file"].endswith(".mp3")
    assert body["image_file"].startswith("asb-") and body["image_file"].endswith(".jpeg")
    assert (config.MEDIA_DIR / body["audio_file"]).exists()
    assert (config.MEDIA_DIR / body["image_file"]).exists()
    seek, mine = hub.calls[-2], hub.calls[-1]
    assert seek == ("seek-timestamp", {"timestamp": 544.05, "mediaId": "m1"})
    assert mine[0] == "mine-subtitle"
    assert mine[1]["postMineAction"] == 3 and mine[1]["mediaId"] == "m1"
    assert mine[1]["fields"]["Frase"] == "Que comenci amb Guérard."
    card = env.post("/api/cards/mine", json={"session_id": sid, "segment_index": 1,
                                             "selection": "comenci"}).json()
    assert card["netflix"] == "captured"
    assert hub.methods().count("mine-subtitle") == 1, "la tarjeta no vuelve a grabar"


def test_capture_event_is_quiet(env, monkeypatch):
    _online(monkeypatch)
    sid = _open(env).json()["session_id"]
    assert _capture_line(env, sid, 1).status_code == 200
    _capture(env)                                        # Ctrl+Shift+Z de siempre
    events = env.get("/api/asbplayer/events?after=0").json()["events"]
    assert [e["quiet"] for e in events] == [True, False]


def test_capture_timeout_504(env, monkeypatch):
    _online(monkeypatch, capture=False)
    monkeypatch.setattr(main, "_asb_capture_timeout", lambda seg: 0.05)
    sid = _open(env).json()["session_id"]
    r = _capture_line(env, sid, 1)
    assert r.status_code == 504 and r.json()["error_key"] == "err.asb_capture_timeout"
    assert not main._ASB_QUIET, "la marca se quita aunque falle"


def test_capture_not_published_502(env, monkeypatch):
    hub = _online(monkeypatch)
    sid = _open(env).json()["session_id"]
    hub.published = False
    r = _capture_line(env, sid, 1)
    assert r.status_code == 502 and r.json()["error_key"] == "err.asb_offline"


def test_capture_offline_409(env, monkeypatch):
    _online(monkeypatch)
    sid = _open(env).json()["session_id"]
    _offline(monkeypatch)
    r = _capture_line(env, sid, 1)
    assert r.status_code == 409 and r.json()["error_key"] == "err.asb_offline"


def test_capture_bad_segment_400(env, monkeypatch):
    _online(monkeypatch)
    sid = _open(env).json()["session_id"]
    r = _capture_line(env, sid, 9)
    assert r.status_code == 400 and r.json()["error_key"] == "err.bad_segment"
    assert r.json()["error_args"] == [2]
    assert _capture_line(env, "nope", 0).status_code == 404


def test_open_netflix_skips_other_tabs(env, monkeypatch):
    tutorial = {"id": "t1", "type": "streaming", "title": "asbplayer - Welcome",
                "active": True, "loadedSubtitles": [
                    {"trackNumber": 0, "fileName": "asbplayer Tutorial - Asbplayer Tutorial.srt"}]}
    bare = {**NETFLIX, "active": False, "loadedSubtitles": []}
    hub = _online(monkeypatch, media=[tutorial, bare])
    r = _open(env, site="netflix")
    assert r.status_code == 404 and r.json()["error_key"] == "err.asb_no_media"
    hub.media = [tutorial, {**NETFLIX, "active": False}]
    sid = _open(env, site="netflix").json()["session_id"]
    s, _ = _session(sid)
    assert s["title"] == "Génesis S01E01 Episodio 1"
    assert hub.calls[-1] == ("get-subtitles", {"mediaId": "m1", "trackNumbers": [0]})


def test_open_title_hint(env, monkeypatch):
    ep2 = {"id": "m2", "type": "streaming", "title": "Netflix", "active": False,
           "loadedSubtitles": [{"trackNumber": 0, "fileName": TRACK2}]}
    hub = _online(monkeypatch, media=[NETFLIX, ep2])
    sid = _open(env, site="netflix", title="Génesis E2 Episodio 2").json()["session_id"]
    s, _ = _session(sid)
    assert s["title"] == "Génesis S01E02 Episodio 2"
    assert hub.calls[-1] == ("get-subtitles", {"mediaId": "m2", "trackNumbers": [0]})


def test_guests_cannot_capture():
    assert "/api/asbplayer/capture" in main._ADMIN_POSTS


# ---------- quién puede meter LinguaMiner en un iframe ----------

def test_frame_ancestors_header(env, monkeypatch):
    csp = env.get("/").headers.get("content-security-policy", "")
    assert "frame-ancestors 'self' chrome-extension: https://www.netflix.com" in csp
    assert "content-security-policy" not in env.get("/api/health").headers
    monkeypatch.setattr(config, "EMBED_ORIGINS", ["http://127.0.0.1:8990"])
    csp = env.get("/?embed=netflix").headers.get("content-security-policy", "")
    assert csp.endswith("https://www.netflix.com https://www.disneyplus.com http://127.0.0.1:8990")


def test_embed_origins_from_env(monkeypatch):
    monkeypatch.setenv("LINGUAMINER_EMBED_ORIGINS", "http://127.0.0.1:8990, http://localhost:1")
    assert config.embed_origins() == ["http://127.0.0.1:8990", "http://localhost:1"]
    monkeypatch.delenv("LINGUAMINER_EMBED_ORIGINS")
    assert config.embed_origins() == []


# ---------- la app incrustada sobre Netflix ----------

def test_embed_page_served(env):
    r = env.get("/?embed=netflix")
    assert r.status_code == 200
    html = r.text
    i18n, embed, app_js = (html.index(f"/{n}?v=") for n in ("i18n.js", "embed.js", "app.js"))
    assert i18n < embed < app_js, "embed.js va entre i18n.js y app.js"
    assert 'id="embed-note"' in html
    head = html[:html.index("</head>")]
    assert "embed=(netflix|disney)" in head, "la clase embed se pone antes de pintar"


# ---------- el tamaño de la imagen (asbplayer sin «Anchura máxima de captura») ----------
BIG = imgbytes.vp8x(3420, 2148)          # la ventana entera en retina: ~2 fps
SMALL = imgbytes.vp8x(420, 264)


def test_a_big_capture_image_warns_once(env, monkeypatch):
    _online(monkeypatch, picture=BIG)
    sid = _open(env).json()["session_id"]
    first = _capture_line(env, sid, 1).json()
    second = _capture_line(env, sid, 2).json()
    assert first["image_warning"] == 3420
    assert second["image_warning"] is None, "una vez por ejecución"
    # la capa ya avisó: la ventana de LinguaMiner no lo repite
    assert env.get("/api/asbplayer/events?after=0").json()["image_warning"] is None


def test_a_small_capture_image_does_not_warn(env, monkeypatch):
    _online(monkeypatch, picture=SMALL)
    sid = _open(env).json()["session_id"]
    assert _capture_line(env, sid, 1).json()["image_warning"] is None
    assert env.get("/api/asbplayer/events?after=0").json()["image_warning"] is None


def test_a_big_dialog_note_warns_the_main_window_once(env, monkeypatch):
    # una tarjeta del diálogo de asbplayer (con palabra): va a Anki, y el
    # aviso lo da la ventana de LinguaMiner
    _offline(monkeypatch)
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}))
    monkeypatch.setattr(anki, "forward", lambda payload, pref=None: {"result": 1, "error": None})
    body = _capture_body("Que comenci.", f"{TRACK} (00h09m05.4s)", BIG)
    body["params"]["note"]["fields"]["Paraula"] = "comenci"
    r = env.post("/ankiconnect", content=json.dumps(body), headers={"Origin": EXT})
    assert r.json()["error"] is None
    assert env.get("/api/asbplayer/events?after=0").json()["image_warning"] == 3420
    assert env.get("/api/asbplayer/events?after=0").json()["image_warning"] is None


def test_old_extension_notice_knows_store_from_folder():
    root = Path(__file__).resolve().parent.parent
    js = (root / "static/embed.js").read_text(encoding="utf-8")
    assert "function embedCheckExt(ext, install)" in js
    assert '"embed.ext_old_store"' in js and 'install === "development"' in js
    assert 'String(d.install || "")' in js
    i18n = (root / "static/i18n.js").read_text(encoding="utf-8")
    olds = [line for line in i18n.splitlines() if '"embed.ext_old"' in line]
    assert len(olds) == 3
    assert not any("compren" in line.lower() for line in olds), "vale para cualquier versión"

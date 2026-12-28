"""The first day of someone who has never used this: nothing should look broken,
network failures should be told in their language and the app shouldn't sit
there thinking.

The guide's interface is in test_guide.py; this is what the server answers it.
"""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, failures, languages, media, net, piper_tts, stream, translate
from tests.fakebrowser import needs_node, run_page


@pytest.fixture()
def c(tmp_path, monkeypatch):
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
    (tmp_path / "models").mkdir()
    failures.reset()
    yield TestClient(main.app)
    failures.reset()


def add_card():
    main.db.create_card(
        main.CON, session_id="s", segment_index=0, paraula="clau", lema="clau", pos="n",
        paraula_es="llave", frase="La clau.", frase_es="", freq_rank=None, audio_file="",
        image_file="", font="")


def wait_job(c, jid):
    for _ in range(200):
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("el trabajo no termina")


# ---------- the person chooses the language ----------

def test_the_language_is_not_chosen_until_someone_chooses_it(c):
    """Catalan came preselected: anyone who just pressed "Download" got the wrong
    language."""
    assert c.get("/api/settings").json()["language_chosen"] is False
    c.post("/api/settings", json={"base_language": "es"})      # the app saves it by itself
    assert c.get("/api/settings").json()["language_chosen"] is False
    c.post("/api/settings", json={"language": "ca"})
    assert c.get("/api/settings").json()["language_chosen"] is True


def test_who_already_had_a_language_is_not_asked_again(c):
    config.SETTINGS_PATH.write_text(json.dumps({"language": "fr"}), encoding="utf-8")
    assert c.get("/api/settings").json()["language_chosen"] is True


def test_the_guide_remembers_where_it_was(c):
    s = c.post("/api/settings", json={"guide": "on", "guide_where": "netflix"}).json()
    assert (s["guide"], s["guide_where"]) == ("on", "netflix")
    assert c.post("/api/settings", json={"guide": "loquesea"}).status_code == 400
    assert c.post("/api/settings", json={"guide_where": "loquesea"}).status_code == 400


# ---------- ffmpeg doesn't keep the guide waiting ----------

def test_the_guide_does_not_wait_for_ffmpeg(monkeypatch, tmp_path):
    """Downloading ffmpeg (42-72 MB) while answering the guide left it unable to
    exit."""
    go, calls = threading.Event(), []

    def fetch():
        calls.append(1)
        go.wait(5)
        return str(tmp_path / "ffmpeg"), str(tmp_path / "ffprobe")
    monkeypatch.setattr(media.shutil, "which", lambda name: None)
    monkeypatch.setattr(media, "_static_ready", lambda: False)
    monkeypatch.setattr(media, "_fetch_static", fetch)
    monkeypatch.setattr(media, "_FETCH", {"thread": None})
    t0 = time.time()
    assert media.ffmpeg_available() is False and media.ffmpeg_available() is False
    assert time.time() - t0 < 1
    go.set()
    media._FETCH["thread"].join(5)
    assert len(calls) == 1, "una sola descarga aunque se pregunte cada poco"


# ---------- the language download ----------

@pytest.fixture()
def language_download(monkeypatch):
    monkeypatch.setattr(main.spacy_models, "available", lambda n: True)
    monkeypatch.setattr(translate, "is_downloaded", lambda: False)
    for name in ("_dict",):
        monkeypatch.setattr(main, name, lambda: None)
    monkeypatch.setattr(main.forms, "lookup", lambda w: [])
    monkeypatch.setattr(main.nouns, "lookup", lambda w: [])
    monkeypatch.setattr(main.wikdict, "prepare", lambda *a, **k: None)
    monkeypatch.setattr(main.slang, "prepare", lambda *a, **k: None)
    monkeypatch.setattr(piper_tts, "is_downloaded", lambda *a: True)


def test_without_internet_the_download_says_so_in_your_language(c, language_download, monkeypatch):
    class ConnectError(Exception):          # httpx's, which doesn't inherit from OSError
        pass

    def download():
        raise RuntimeError("Got: ConnectError: [Errno 61] Connection refused") from ConnectError()
    monkeypatch.setattr(translate, "download", download)
    j = wait_job(c, c.post("/api/setup/download").json()["job_id"])
    assert (j["status"], j["key"]) == ("error", "err.no_net")


def test_another_failure_keeps_its_own_message(c, language_download, monkeypatch):
    def download():
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(translate, "download", download)
    j = wait_job(c, c.post("/api/setup/download").json()["job_id"])
    assert j["status"] == "error" and not j["key"] and "No space left" in j["message"]


def test_a_reloaded_page_finds_the_download_in_progress(c, language_download, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr(translate, "download", lambda: go.wait(5))
    assert c.get("/api/setup-status").json()["job"] is None
    jid = c.post("/api/setup/download").json()["job_id"]
    assert c.get("/api/setup-status").json()["job"] == jid
    assert c.post("/api/setup/download").json()["job_id"] == jid, "no se baja dos veces"
    go.set()
    assert wait_job(c, jid)["status"] == "done"
    assert c.get("/api/setup-status").json()["job"] is None


# ---------- what hasn't been downloaded yet isn't broken ----------

def test_a_fresh_install_has_nothing_broken(c):
    """It said "4 things are not working", with a button to report it."""
    code = languages.active_code()
    failures.warn_once(f"translate-load-{(code, 'es')}", "no pude cargar el traductor")
    failures.warn_once("spacy-xx", "sin modelo de spaCy")
    failures.warn_once(f"piper-voice-{code}", "sin voz")
    failures.warn_once("sample-build", "no pude generar el ejemplo")
    assert c.get("/api/health").json()["degraded"] == []
    failures.warn_once("anki-model", "la plantilla no es la nuestra")       # this isn't the language's
    assert c.get("/api/health").json()["degraded"] == ["la plantilla no es la nuestra"]


def test_with_the_language_downloaded_a_failure_is_a_failure(c, monkeypatch):
    monkeypatch.setattr(translate, "is_downloaded", lambda: True)
    failures.warn_once("spacy-xx", "sin modelo de spaCy")
    assert c.get("/api/health").json()["degraded"] == ["sin modelo de spaCy"]


def test_after_the_download_the_old_complaints_are_gone(c, language_download, monkeypatch):
    """What was missing is there now: no more warnings and no waiting for the
    retry."""
    key = (languages.active_code(), languages.base_code())
    failures.warn_once(f"translate-load-{key}", "no pude cargar el traductor")
    monkeypatch.setitem(translate._ENGINES, key, None)
    monkeypatch.setitem(translate._FAILED_AT, key, time.time())
    monkeypatch.setitem(piper_tts._VOICES, key[0], None)
    monkeypatch.setattr(translate, "download", lambda: None)
    assert wait_job(c, c.post("/api/setup/download").json()["job_id"])["status"] == "done"
    assert failures.active() == []
    assert key not in translate._ENGINES and key not in translate._FAILED_AT
    assert key[0] not in piper_tts._VOICES


# ---------- Anki, before connecting it for the first time ----------

def test_anki_is_new_until_a_card_reaches_it(c, monkeypatch):
    monkeypatch.setattr(main.anki, "find_port", lambda p=None: (None, {}))
    assert c.get("/api/anki/status").json()["used"] is False
    add_card()
    assert c.get("/api/anki/status").json()["used"] is False, "en cola todavía no ha llegado"
    main.CON.execute("UPDATE cards SET status='sent', anki_note_id=7")
    assert c.get("/api/anki/status").json()["used"] is True


def test_setup_status_says_if_there_is_a_card(c):
    assert c.get("/api/setup-status").json()["has_cards"] is False
    add_card()
    assert c.get("/api/setup-status").json()["has_cards"] is True


# ---------- the store listings open in Chrome ----------

@pytest.fixture()
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "_in_chrome", lambda url: calls.append(url) or True)
    return calls


def test_store_pages_open_in_chrome_not_in_safari(c, opened, monkeypatch):
    monkeypatch.setattr(config, "EXTENSION_STORE_URL", "https://chromewebstore.google.com/detail/abc")
    for what in ("asbplayer", "extension"):
        assert c.post("/api/chrome/open", json={"what": what}).json()["ok"]
    assert opened == [config.ASBPLAYER_STORE_URL, "https://chromewebstore.google.com/detail/abc"]


@pytest.mark.parametrize("what", ["https://example.com", "extension", ""])
def test_only_known_pages_that_exist(c, opened, monkeypatch, what):
    monkeypatch.setattr(config, "EXTENSION_STORE_URL", "")        # no listing yet
    assert c.post("/api/chrome/open", json={"what": what}).status_code == 404
    assert opened == []


def test_opening_pages_is_host_only():
    assert "/api/chrome/open" in main._ADMIN_POSTS


# ---------- the extension is ticked when the app loads over Netflix ----------

def test_the_extension_ticks_even_if_asbplayer_does_not_work(c, monkeypatch):
    """It was only ticked when asbplayer opened the episode: if asbplayer failed,
    the guide said the other extension was missing."""
    monkeypatch.setitem(main._NF_STATE, "ext_seen", 0)
    c.get("/")
    assert c.get("/api/netflix/guide").json()["ext"] is False
    c.get("/?embed=netflix")
    assert c.get("/api/netflix/guide").json()["ext"] is True


# ---------- a link without a connection ----------

@pytest.mark.parametrize("msg, offline", [
    ("Unable to download webpage: <urlopen error [Errno 61] Connection refused>", True),
    ("Failed to resolve 'www.youtube.com' ([Errno 8] nodename nor servname provided)", True),
    ("[Errno -3] Temporary failure in name resolution", True),
    ("getaddrinfo failed", True),
    ("Unsupported URL: https://example.com", False),
    ("HTTP Error 403: Forbidden", False),
])
def test_what_counts_as_being_offline(msg, offline):
    assert net.is_offline(Exception(msg)) is offline


def test_a_link_without_internet_does_not_blame_the_site(c, monkeypatch):
    def boom(url, lang, args=None):
        raise Exception("Unable to download webpage: [Errno 61] Connection refused")
    monkeypatch.setattr(stream, "_resolve_with", boom)
    monkeypatch.setattr(stream, "is_direct", lambda url: False)
    r = c.post("/api/sessions/stream", json={"url": "https://www.youtube.com/watch?v=abc"}).json()
    j = wait_job(c, r["job_id"])
    assert (j["status"], j["key"]) == ("error", "err.link_offline")
    assert failures.active() == [], "no hay nada que actualizar ni que reportar"


# ---------- the example ----------

def test_the_sample_takes_the_title_the_page_gives_it(c, monkeypatch):
    monkeypatch.setattr(main.sample, "build_safe", lambda code: {
        "path": "/x.mp4", "duration": 3.0, "segments": [{"start": 0.0, "end": 1.0, "text": "Hola."}]})
    sid = c.post("/api/sessions/sample", json={"title": "Alemán: ejemplo"}).json()["session_id"]
    assert main.db.get_session(main.CON, sid)["title"] == "Alemán: ejemplo"
    sid = c.post("/api/sessions/sample").json()["session_id"]            # no body, as before
    assert main.db.get_session(main.CON, sid)["title"]
    assert json.loads(main.db.get_session(main.CON, sid)["transcript_json"])


# ---------- nothing is painted before knowing which language ----------

@needs_node
def test_nothing_is_painted_in_spanish_for_someone_with_the_app_in_english(tmp_path):
    """The bar and the cards were painted before the settings arrived, in Spanish:
    with the app in English, "Anki is not responding" showed up in 5 out of
    every 8 startups."""
    early = run_page(tmp_path, hold=["/api/settings", "/api/anki/status"], steps=[
        {"reply": "/api/settings"}, {"reply": "/api/anki/status"}])
    assert early["errors"] == [], "Anki se pregunta después de los ajustes"
    late = run_page(tmp_path, hold=["/api/settings", "/api/anki/status"], steps=[
        {"reply": "/api/anki/status"}, {"reply": "/api/settings"}])
    assert late["errors"] == ["nadie pidió /api/anki/status"]


def test_the_page_has_no_loose_spanish():
    """Texts that stayed in Spanish with the app in English."""
    from pathlib import Path
    js = (Path(main.__file__).parent.parent / "static" / "app.js").read_text(encoding="utf-8")
    for loose in ("`Subiendo…", '"pulsa una tecla…"', '["Espacio"', '"fallo de red"'):
        assert loose not in js, loose


# ---------- the settings, read and written at once ----------

def test_settings_can_be_read_while_they_are_being_saved(c):
    """The page saves where the guide is up to while asking about Anki: the read
    found the file half written and answered with a 500 error."""
    c.post("/api/settings", json={"language": "fr"})
    stop, wrong = threading.Event(), []

    def read():
        while not stop.is_set():
            try:
                if main._settings()["language"] != "fr" or languages.active_code() != "fr":
                    wrong.append("otro idioma")
            except Exception as e:                      # noqa: BLE001
                wrong.append(repr(e))
    readers = [threading.Thread(target=read) for _ in range(3)]
    for t in readers:
        t.start()
    for i in range(150):
        main.post_settings({"sub_scale": 1.0 + (i % 5) / 10})
    stop.set()
    for t in readers:
        t.join(5)
    assert wrong == []


def test_two_settings_saved_at_once_are_both_kept(c):
    def save(key, values):
        for v in values:
            main.post_settings({key: v})
            seen = main._settings()[key]
            if seen != v:
                lost.append((key, v, seen))
    lost = []
    ts = [threading.Thread(target=save, args=("guide", ["on", "done"] * 40)),
          threading.Thread(target=save, args=("guide_where", ["own", "netflix"] * 40))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    assert lost == []


def test_a_broken_settings_file_does_not_stop_the_app(c):
    config.SETTINGS_PATH.write_text('{"language": "f', encoding="utf-8")       # a power cut
    assert c.get("/api/settings").status_code == 200
    c.post("/api/settings", json={"language": "de"})
    assert c.get("/api/settings").json()["language"] == "de"
    kept = config.SETTINGS_PATH.with_name("settings.bad.json")
    assert kept.read_text(encoding="utf-8") == '{"language": "f', "lo que había, por si sirve"

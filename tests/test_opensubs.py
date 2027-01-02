"""Subtitles other people uploaded to OpenSubtitles (app/opensubs.py), found only when
the person asks for them."""
import base64
import json
import struct
import threading
from datetime import UTC
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import config, languages, main, opensubs

SRT = "1\n00:00:01,000 --> 00:00:02,000\nIl pleut déjà.\n"


def found(file_id, *, title="The Harbour", year=2001, release="", downloads=10, match=False, files=1, feature=1, **more):
    show = {k: more.pop(k) for k in ("parent_title", "season_number", "episode_number") if k in more}
    return {"id": str(file_id), "type": "subtitle", "attributes": {
        "language": "fr", "download_count": downloads, "hearing_impaired": False, "fps": 25, "release": release,
        "moviehash_match": match, "feature_details": {"feature_id": feature, "year": year, "title": title, **show},
        "files": [{"file_id": file_id + i, "cd_number": i + 1, "file_name": release} for i in range(files)], **more}}


class Fake:
    """An OpenSubtitles that speaks real HTTP."""

    def __init__(self):
        self.asked, self.data, self.status, self.says, self.srt = [], [], {}, {}, SRT.encode()
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _say(self, code, data, kind="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _go(self, body):
                at = urlsplit(self.path)
                fake.asked.append((at.path, dict(parse_qsl(at.query)) or body, dict(self.headers), at.query))
                if at.path == "/file":
                    return self._say(200, fake.srt, "text/plain")
                code = 200 if self.headers.get("Api-Key") == "k1" else 403
                code = fake.status.get(at.path, code)
                out = ({"data": fake.data.pop(0) if fake.data else []} if at.path == "/subtitles" else
                       {"link": fake.url + "/file", "file_name": "x.srt", "remaining": 3})
                if code != 200:
                    out = fake.says.get(at.path, {"message": "no"})
                self._say(code, json.dumps(out).encode())

            def do_GET(self): self._go({})

            def do_POST(self): self._go(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def of(self, path):
        return [x for x in self.asked if x[0] == path]


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(opensubs, "API", f.url)
    monkeypatch.setattr(config, "OPENSUBTITLES_KEY", "k1")
    opensubs._GOT.clear()
    yield f
    f.srv.shutdown()
    f.srv.server_close()


@pytest.fixture
def web(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    monkeypatch.setattr(languages, "active_code", lambda: "fr")
    return TestClient(main.app)


# ---------- without a key it isn't offered ----------

def test_without_a_key_it_is_not_offered(web, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "OPENSUBTITLES_KEY_PATH", tmp_path / "own.key")
    assert web.get("/api/settings").json()["opensubs"] is True
    monkeypatch.setattr(config, "OPENSUBTITLES_KEY", "")
    assert web.get("/api/settings").json()["opensubs"] is False
    assert web.post("/api/opensubtitles/search", json={"query": "x"}).json()["error_key"] == "err.os_key"
    (tmp_path / "own.key").write_text(" k1\n", encoding="utf-8")
    assert web.get("/api/settings").json()["opensubs"] is True


def test_nor_in_a_language_it_does_not_have(monkeypatch):
    monkeypatch.setattr(config, "OPENSUBTITLES_KEY", "k1")
    assert not opensubs.enabled("yue")
    assert all(opensubs.enabled(c) for c in languages.PROFILES if c != "yue")


# ---------- searching ----------

def test_what_is_asked_for(fake):
    """As their best practices say: sorted, in lower case, without what goes without saying."""
    opensubs.search("The Harbour (2001)", "fr")
    path, query, headers, raw = fake.asked[0]
    assert query == {"ai_translated": "exclude", "foreign_parts_only": "exclude", "languages": "fr",
                     "query": "the harbour", "year": "2001"}
    assert raw.startswith("ai_translated=") and "the+harbour" in raw
    assert headers["Api-Key"] == "k1" and headers["User-Agent"].startswith("LinguaMiner v")


@pytest.mark.parametrize("lang, codes", [("pt", "pt-br,pt-pt"), ("zh", "zh-cn,zh-tw"), ("ca", "ca")])
def test_the_name_each_language_has_there(fake, lang, codes):
    opensubs.search("x", lang)
    assert fake.asked[0][1]["languages"] == codes


def test_a_year_in_the_title_is_the_title(fake):
    opensubs.search("Blade Runner 2049", "fr")
    assert fake.asked[0][1]["query"] == "blade runner 2049" and "year" not in fake.asked[0][1]


def test_an_episode(fake):
    """Its year isn't the one of the series."""
    opensubs.search("Castle Rock (2018)", "fr", 2, 3)
    asked = fake.asked[0][1]
    assert {k: v for k, v in asked.items() if "number" in k} == {"season_number": "2", "episode_number": "3"}
    assert asked["query"] == "castle rock" and "year" not in asked


def test_by_its_number_in_imdb(fake):
    """It is never mistaken for another one. Of a series, it is the whole series'."""
    fake.data = [[found(1)], [found(1)], [found(1)]]
    opensubs.search("The Harbour", "fr", imdb="tt0409184")
    assert fake.asked[0][1]["imdb_id"] == "409184" and "query" not in fake.asked[0][1]
    opensubs.search("tt0409184", "fr")
    assert fake.asked[1][1]["imdb_id"] == "409184" and "query" not in fake.asked[1][1]
    opensubs.search("Castle Rock", "fr", 1, 3, imdb="tt0409184")
    assert fake.asked[2][1]["parent_imdb_id"] == "409184" and "imdb_id" not in fake.asked[2][1]


def test_if_its_number_finds_nothing_its_name_may(fake):
    fake.data = [[], [found(1)]]
    assert len(opensubs.search("The Harbour", "fr", imdb="tt0409184")) == 1
    assert fake.asked[1][1]["query"] == "the harbour"


def test_what_comes_back(fake):
    fake.data = [[found(7, release="The.Harbour.2001.BluRay", downloads=1200),
                  found(8, title="Lies", year=2018, feature=2, hearing_impaired=True, parent_title="Castle Rock",
                        season_number=1, episode_number=3)]]
    a, b = opensubs.search("x", "fr")
    assert a == {"file_id": 7, "title": "The Harbour (2001)", "release": "The.Harbour.2001.BluRay", "downloads": 1200,
                 "deaf": False, "match": False}
    assert b["title"] == "Castle Rock S01E03 · Lies" and b["deaf"]


def test_the_ones_that_cannot_serve_are_left_out(fake):
    fake.data = [[found(1, files=2), found(5, files=0), found(6), {"attributes": None}, {}]]
    assert [x["file_id"] for x in opensubs.search("x", "fr")] == [6], "two discs are two halves of the film"


def test_the_order(fake):
    """Those of this very file, and then the films as they came, the most downloaded of each first."""
    fake.data = [[found(1, downloads=5), found(2, downloads=9), *(found(10 + i, downloads=1) for i in range(5)),
                  found(3, feature=2, downloads=99), found(4, feature=2, match=True)]]
    assert [x["file_id"] for x in opensubs.search("x", "fr")] == [4, 2, 1, 10, 11, 3], "and not ten of the same one"


# ---------- the fingerprint of a file ----------

def test_the_fingerprint_of_a_film(tmp_path):
    """Its size and the numbers of its first and last 64 KB, added up."""
    f = tmp_path / "x.mkv"
    f.write_bytes(struct.pack("<Q", 2**64 - 1) + bytes(65536 - 8) + bytes(1000) + struct.pack("<Q", 5) + bytes(65536 - 8))
    assert opensubs.fingerprint(f) == f"{(2 * 65536 + 1000 - 1 + 5):016x}"
    f.write_bytes(b"x" * 1000)
    assert opensubs.fingerprint(f) == "" and opensubs.fingerprint(tmp_path / "gone.mkv") == ""


def test_a_file_of_the_person_goes_by_its_fingerprint(web, fake, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DL_DIR", tmp_path)
    (tmp_path / "a.mp4").write_bytes(b"converted")
    (tmp_path / "a.mkv").write_bytes(bytes(140000))
    sid = main.db.create_session(main.CON, title="a", source_type="local", media_path=str(tmp_path / "a.mp4"),
                                 srt_source="none", model_size="-", duration_secs=1, transcript_json="[]", language="ca")
    web.post("/api/opensubtitles/search", json={"query": "The Harbour", "session": sid})
    asked = fake.asked[0][1]
    assert asked["moviehash"] == f"{140000:016x}", "the file as it came, not the one made from it"
    assert asked["query"] == "the harbour" and asked["languages"] == "ca", "in the language of that session"


# ---------- bringing one ----------

def test_bringing_one(web, fake):
    r = web.post("/api/opensubtitles/get", json={"file_id": 7}).json()
    assert base64.b64decode(r["file"]).decode() == SRT and r["left"] == 3
    path, body, headers, _ = fake.of("/download")[0]
    assert body == {"file_id": 7, "sub_format": "srt"}
    assert "Api-Key" not in fake.of("/file")[0][2], "the key goes only where it is asked for"


def test_the_same_one_again_spends_nothing(web, fake):
    """There are five a day."""
    for _ in range(2):
        r = web.post("/api/opensubtitles/get", json={"file_id": 7}).json()
    assert base64.b64decode(r["file"]).decode() == SRT and len(fake.of("/download")) == 1


# with names: on Windows the name of a test can't be five million letters long
@pytest.mark.parametrize("srt", [b"", b"<html>no</html>", b"x" * (opensubs.MOST + 1)], ids=["empty", "a page", "too big"])
def test_what_is_not_a_subtitle_is_not_kept(web, fake, srt):
    fake.srt = srt
    assert web.post("/api/opensubtitles/get", json={"file_id": 7}).json()["error_key"] == "err.os_failed"
    fake.srt = SRT.encode()
    assert "file" in web.post("/api/opensubtitles/get", json={"file_id": 7}).json()


def test_a_link_of_another_kind_is_not_followed(fake, monkeypatch):
    monkeypatch.setattr(opensubs, "_ask", lambda *a, **k: {"link": "file:///etc/hosts"})
    with pytest.raises(opensubs.Trouble) as e:
        opensubs.fetch(7)
    assert e.value.key == "err.os_failed"


# ---------- when it can't ----------

def test_no_more_today(web, fake, monkeypatch):
    """And when there will be: they say it in English and in their own hour."""
    from datetime import datetime, timedelta
    until = datetime.now(UTC) + timedelta(hours=7, minutes=30, seconds=20)
    fake.status["/download"] = 406
    fake.says["/download"] = {"message": "You have downloaded your allowed 5 subtitles", "remaining": 0,
                              "reset_time_utc": until.strftime("%Y-%m-%dT%H:%M:%S.000Z")}
    r = web.post("/api/opensubtitles/get", json={"file_id": 7})
    assert r.status_code == 429 and (r.json()["error_key"], r.json()["error_args"]) == ("err.os_quota", [7, 31])
    fake.says["/download"] = {"message": "x", "reset_time_utc": "soon"}
    assert web.post("/api/opensubtitles/get", json={"file_id": 7}).json()["error_key"] == "err.os_quota_day"


@pytest.mark.parametrize("status, key", [(429, "err.os_busy"), (403, "err.os_key"), (401, "err.os_key"),
                                         (503, "err.os_down"), (502, "err.os_down"), (400, "err.os_failed")])
def test_the_other_troubles(web, fake, status, key):
    fake.status["/subtitles"] = status
    assert web.post("/api/opensubtitles/search", json={"query": "x"}).json()["error_key"] == key


def test_without_internet(web, monkeypatch):
    monkeypatch.setattr(opensubs, "API", "http://127.0.0.1:9")
    assert web.post("/api/opensubtitles/search", json={"query": "x"}).json()["error_key"] == "err.os_down"


def test_an_answer_that_is_not_one(fake, monkeypatch):
    for data in ([None], ["x"], [{}]):
        fake.data = data
        assert opensubs.search("x", "fr") == []


def test_what_is_looked_for_is_not_written_down(web, fake, caplog):
    fake.status["/subtitles"] = 503
    with caplog.at_level("DEBUG", logger="linguaminer"):
        web.post("/api/opensubtitles/search", json={"query": "The Harbour"})
    assert "arbour" not in caplog.text


@pytest.mark.parametrize("path, body", [("search", {"query": "x"}), ("get", {"file_id": 1})])
def test_it_is_for_the_host(web, fake, path, body):
    """The five a day are his."""
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert guest.post(f"/api/opensubtitles/{path}", json=body).status_code == 403
    assert not fake.asked


@pytest.mark.parametrize("body", [{"query": ""}, {"query": "  "}, {"query": "x" * 301}, {"query": "x", "season": -1}])
def test_what_cannot_be_looked_for(web, fake, body):
    assert web.post("/api/opensubtitles/search", json=body).status_code == 422
    assert not fake.asked

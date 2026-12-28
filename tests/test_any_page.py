"""LinguaMiner over the video of any other page: who may frame the app, and what
such a page can and cannot ask of it.

Netflix and Disney+ are on a fixed list. Any other page gets in only with a ticket
that the extension asks for after a click on its icon.
"""
import socket

import pytest
from fastapi.testclient import TestClient

from app import anki, config, instance, main, tickets

# as Chrome sends them from the overlay's page
EXT = {"Origin": "chrome-extension://" + "a" * 32, "Sec-Fetch-Site": "cross-site"}
PAGE = "https://films.example"
USUAL = ("frame-ancestors 'self' chrome-extension: https://www.netflix.com "
         "https://www.disneyplus.com")


@pytest.fixture
def env(tmp_path, monkeypatch):
    main.CON = main.db.connect(tmp_path / "t.db")
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "ca"})
    monkeypatch.setattr(anki, "find_port", lambda p=None: (None, {}))
    monkeypatch.setattr(tickets, "_TICKETS", {})
    monkeypatch.setattr(main, "_LINKS", {})
    monkeypatch.setattr(main, "_WEB_MEDIA", {})
    main._nf_reset()
    return c


def ticket(c, *origins, headers=EXT):
    return c.post("/api/streaming/ticket", json={"origins": list(origins) or [PAGE]}, headers=headers)


def csp(c, query):
    r = c.get("/" + query)
    assert r.status_code == 200
    return r.headers["content-security-policy"]


# ---------- the extension says it is installed ----------

def ext_ticked(c):
    st = c.get("/api/netflix/guide").json()
    return st["ext"], st["sites"]


def test_the_extension_is_ticked_before_any_video(env):
    """It was only ticked once it opened over a video: whoever had just installed it was
    told that it was missing."""
    assert ext_ticked(env) == (False, [])
    r = env.post("/api/extension/hello", headers=EXT)
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == EXT["Origin"]
    assert ext_ticked(env) == (True, []), "installed, but it hasn't opened over any site yet"


def test_the_app_remembers_the_hello(env, monkeypatch):
    env.post("/api/extension/hello", headers=EXT)
    monkeypatch.setattr(main, "_NF_STATE", main._nf_fresh())        # the app, opened again
    assert ext_ticked(env) == (True, [])


@pytest.mark.parametrize("origin", [PAGE, "null", None, "http://127.0.0.1:8977", "http://testserver",
                                    "chrome-extension://short"])
def test_only_an_extension_says_hello(env, origin):
    r = env.post("/api/extension/hello", headers={"Origin": origin} if origin else {})
    assert r.status_code == 403 and "access-control-allow-origin" not in r.headers
    assert ext_ticked(env) == (False, [])


def test_guests_do_not_say_hello(env):
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert guest.post("/api/extension/hello", headers=EXT).status_code == 403
    assert ext_ticked(env) == (False, [])


# ---------- the ticket ----------

def test_a_ticket_lets_that_page_frame_the_app_and_no_other(env):
    r = ticket(env)
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == EXT["Origin"]
    assert csp(env, f"?embed=web&ticket={r.json()['ticket']}") == f"frame-ancestors chrome-extension: {PAGE}"


def test_a_player_in_a_frame_needs_the_page_around_it_too(env):
    """frame-ancestors looks at every frame above, not only at the nearest one."""
    t = ticket(env, "https://player.example", "https://films.example:8443").json()["ticket"]
    assert csp(env, f"?embed=web&ticket={t}") == (
        "frame-ancestors chrome-extension: https://player.example https://films.example:8443")


def test_a_ticket_is_good_once(env):
    t = ticket(env).json()["ticket"]
    assert PAGE in csp(env, f"?embed=web&ticket={t}")
    assert csp(env, f"?embed=web&ticket={t}") == USUAL


def test_a_ticket_does_not_wait_for_long(env, monkeypatch):
    t = ticket(env).json()["ticket"]
    now = tickets.time.monotonic()
    monkeypatch.setattr(tickets.time, "monotonic", lambda: now + tickets.TTL + 1)
    assert csp(env, f"?embed=web&ticket={t}") == USUAL


@pytest.mark.parametrize("query", ["?embed=web", "?embed=web&ticket=", "?embed=web&ticket=made-up",
                                   "?embed=web&ticket=https://films.example", "?ticket={t}", "?embed=netflix&ticket={t}",
                                   "?embed=evil&ticket={t}"])
def test_without_a_good_ticket_nothing_changes(env, query):
    t = ticket(env).json()["ticket"]
    assert csp(env, query.format(t=t)) == USUAL


@pytest.mark.parametrize("origin", [
    PAGE, "https://evil.example", "null", None, "http://127.0.0.1:8977", "http://localhost:1", "http://testserver",
    "https://app.asbplayer.dev", "chrome-extension.evil.example", "https://chrome-extension://" + "a" * 32,
    "chrome-extension://short", "chrome-extension://" + "a" * 32 + ".evil.example"])
def test_only_an_extension_gets_a_ticket(env, origin):
    """Otherwise any website could frame the app and trick people into clicking."""
    site = {"Sec-Fetch-Site": "cross-site"}
    r = ticket(env, headers=site | ({"Origin": origin} if origin else {}))
    assert r.status_code == 403 and r.json()["error_key"] == "err.cross_site"
    assert "access-control-allow-origin" not in r.headers
    assert not tickets._TICKETS
    asked = env.options("/api/streaming/ticket", headers=site | ({"Origin": origin} if origin else {}))
    assert asked.status_code == 403 and "access-control-allow-origin" not in asked.headers


def test_the_browser_asks_first(env):
    r = env.options("/api/streaming/ticket", headers=EXT)
    assert r.status_code == 204
    assert r.headers["access-control-allow-origin"] == EXT["Origin"]
    assert "content-type" in r.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("bad", [
    "*", "https:", "https://", "https://*", "https://*.example", "null", "'self'", "'none'", "",
    "https://a.example; script-src *", "https://a.example https://b.example", "https://a.example\n",
    "https://a.example\r\nX-Evil: 1", "https://a.example/path", "https://a.example/", "https://a.example?x",
    "https://me@a.example", "https://a.example:999999", "https://A.example", "https://a..example",
    "https://[::1]", "data:text/html,x", "file://", "chrome-extension://" + "b" * 32, "javascript:alert(1)",
    "https://" + "a" * 400])
def test_what_is_not_an_origin_is_refused(env, bad):
    """It ends up in a header: a space or a line break would be another rule."""
    for origins in ([bad], [PAGE, bad]):
        assert ticket(env, *origins).status_code == 422, origins
    assert not tickets._TICKETS


def test_how_many_origins_and_tickets(env):
    body = {"origins": []}
    assert env.post("/api/streaming/ticket", json=body, headers=EXT).status_code == 422
    assert ticket(env, *[PAGE] * 20).status_code == 422
    for _ in range(tickets.MOST + 20):
        last = ticket(env).json()["ticket"]
    assert len(tickets._TICKETS) == tickets.MOST
    assert PAGE in csp(env, f"?embed=web&ticket={last}")


def test_guests_get_no_ticket(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    monkeypatch.setattr(tickets, "_TICKETS", {})
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert ticket(guest).status_code == 403
    assert not tickets._TICKETS


def test_pages_that_isolate_themselves_can_hold_the_overlay(env):
    """A page with Cross-Origin-Embedder-Policy only takes frames that answer it
    too, all the way down. The app's own window goes on without it."""
    t = ticket(env).json()["ticket"]
    for query in ("?embed=netflix", f"?embed=web&ticket={t}"):
        h = env.get("/" + query).headers
        assert h["cross-origin-embedder-policy"] == "credentialless", query
        assert h["cross-origin-resource-policy"] == "cross-origin", query
    for path in ("/", "/?embed=web", "/app.js"):
        assert "cross-origin-resource-policy" not in env.get(path).headers, path


def test_the_guide_only_counts_a_page_that_got_in(env):
    env.get("/?embed=web&ticket=made-up")
    assert env.get("/api/netflix/guide").json()["ext"] is False
    t = ticket(env).json()["ticket"]
    env.get(f"/?embed=web&ticket={t}")
    g = env.get("/api/netflix/guide").json()
    assert g["ext"] is True and g["sites"] == ["web"]


# ---------- its subtitles ----------

VTT = "WEBVTT\n\n00:01.000 --> 00:03.000\nBon dia, Maria.\n\n00:04.000 --> 00:06.000\nAvui plou molt.\n"
WHERE = "https://films.example/watch?v=1"


def opened(env, **kw):
    return env.post("/api/streaming/open", json={
        "site": "web", "episode": "k3v9x", "title": "La pel·lícula", "lang": "ca", "format": "vtt",
        "text": VTT, "page": WHERE} | kw)


def listed(env):
    return env.get("/api/sessions").json()[0]


def test_the_video_of_a_page_becomes_a_session(env):
    sid = opened(env).json()["session_id"]
    row = main.db.get_session(main.CON, sid)
    assert (row["media_path"], row["source_type"], row["srt_source"]) == ("web:k3v9x", "asbplayer", "web")
    assert (listed(env)["page_url"], listed(env)["title"]) == (WHERE, "La pel·lícula")


def test_without_a_title_it_is_called_like_its_site(env):
    opened(env, title=" ")
    assert listed(env)["title"] == "films.example"
    opened(env, episode="other", title="", page="")
    assert "web" not in {s["title"] for s in env.get("/api/sessions").json()}


@pytest.mark.parametrize("page", ["javascript:alert(1)", "file:///etc/passwd", "chrome://settings", "x"])
def test_only_a_web_address_is_kept(env, page):
    assert opened(env, page=page).status_code == 200
    assert listed(env)["page_url"] == ""


def test_a_card_goes_back_to_its_page(env, monkeypatch):
    went = []
    monkeypatch.setattr(main, "_in_chrome", lambda u: went.append(u) or True)
    sid = opened(env).json()["session_id"]
    assert main._episode_url(main.db.get_session(main.CON, sid), 4.0) == WHERE


def test_a_page_seen_before_is_known(env):
    """With a file of one's own there is nothing on the page to find again."""
    ask = "/api/streaming/session?site=web&episode="
    no = {"session_id": None, "own": False, "unfinished": ""}
    assert env.get(ask + "k3v9x").json() == no
    sid = opened(env).json()["session_id"]
    assert env.get(ask + "k3v9x").json() == {"session_id": sid, "own": False, "unfinished": ""}
    assert env.get(ask + "another").json() == no
    env.post("/api/settings", json={"language": "fr"})
    assert env.get(ask + "k3v9x").json() == no
    assert env.get(ask + "../x").status_code == 422


def film(env, **kw):
    return env.post("/api/streaming/film", json={
        "episode": "k3v9x", "title": "La pel·lícula", "page": WHERE, "duration": 5400.5,
        "media": ["https://cdn.example/film.m3u8?key=secret"]} | kw)


def test_a_video_without_subtitles_gets_its_session_too(env):
    sid = film(env).json()["session_id"]
    row = main.db.get_session(main.CON, sid)
    assert (row["media_path"], row["source_type"], row["srt_source"]) == ("web:k3v9x", "asbplayer", "none")
    assert (row["transcript_json"], row["duration_secs"], row["page_url"]) == ("[]", 5400.5, WHERE)
    assert film(env).json()["session_id"] == sid, "asked twice, the same one"
    assert opened(env).json()["session_id"] == sid, "and its subtitles go there"
    assert len(env.get("/api/sessions").json()) == 1


def test_what_the_page_asked_for_stays_in_memory(env, caplog):
    """Those addresses can carry the person's session on that site."""
    sid = film(env).json()["session_id"]
    assert main.web_media(sid) == ["https://cdn.example/film.m3u8?key=secret"]
    tables = [r[0] for r in main.CON.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    assert "sessions" in tables
    assert "secret" not in "".join(str(tuple(r)) for t in tables for r in main.CON.execute(f"SELECT * FROM {t}"))
    assert "secret" not in env.get(f"/api/sessions/{sid}").text + env.get("/api/sessions").text + caplog.text
    env.delete(f"/api/sessions/{sid}")
    assert main.web_media(sid) == []


def test_only_web_addresses_and_only_a_few(env):
    good = [f"https://cdn.example/{i}.mp4" for i in range(6)]
    sid = film(env, media=["blob:https://a.example/1", "file:///etc/passwd", *good]).json()["session_id"]
    assert main.web_media(sid) == good
    assert film(env, media=["https://a.example/x.mp4"] * 50).status_code == 422
    assert film(env, duration=-1).status_code == 422


def test_ones_own_file_stays_over_what_the_page_says_later(env):
    ask = "/api/streaming/session?site=web&episode=k3v9x"
    sid = opened(env, own=True).json()["session_id"]
    assert main.db.get_session(main.CON, sid)["srt_source"] == "srt"
    assert env.get(ask).json() == {"session_id": sid, "own": True, "unfinished": ""}


def test_a_transcribed_film_is_still_of_its_page(env):
    sid = opened(env).json()["session_id"]
    main.db.save_whisper(main.CON, sid, main.db.get_session(main.CON, sid)["transcript_json"], "small", "[]")
    s = main.db.get_session(main.CON, sid)
    assert main._streaming_site(s) == "web" and main._episode_url(s, 1) == WHERE
    assert env.get("/api/streaming/session?site=web&episode=k3v9x").json() == {"session_id": sid, "own": True, "unfinished": ""}


# ---------- "Open it in LinguaMiner" ----------

LINK = "https://ok.example/videoembed/123"


@pytest.fixture
def dns(monkeypatch):
    """No name is looked up for real."""
    known = {"ok.example": "93.184.216.34", "inside.example": "192.168.1.20", "2130706433": "127.0.0.1",
             "both.example": "93.184.216.34 10.0.0.1"}

    def look(host, *_a, **_k):
        if host not in known:
            raise socket.gaierror("unknown")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in known[host].split()]
    monkeypatch.setattr(socket, "getaddrinfo", look)


def link(env, url=LINK):
    return env.post("/api/streaming/link", json={"url": url})


def test_the_window_that_comes_up_takes_the_link_once(env, dns, monkeypatch):
    shown = []
    monkeypatch.setattr(instance, "show_window", lambda: shown.append(1) or "shown")
    assert env.get("/api/asbplayer/events").json()["link"] is None
    r = link(env).json()
    assert r["window"] == "shown" and shown == [1]
    waiting = env.get("/api/asbplayer/events").json()["link"]
    assert waiting == r["id"]
    first, again = (env.post("/api/streaming/link/take", json={"id": waiting}) for _ in range(2))
    assert first.json() == {"url": LINK}
    assert again.status_code == 404, "one click, one request to the site"
    assert env.get("/api/asbplayer/events").json()["link"] is None


def test_without_a_window_a_new_tab_takes_it(env, dns, monkeypatch):
    """Another tab left open somewhere must not open it behind their back."""
    monkeypatch.setattr(instance, "show_window", lambda: "none")
    r = link(env).json()
    assert r["window"] == "none"
    assert env.get("/api/asbplayer/events").json()["link"] is None
    assert env.post("/api/streaming/link/take", json={"id": r["id"]}).json() == {"url": LINK}


def test_a_link_nobody_took_is_forgotten(env, dns, monkeypatch):
    monkeypatch.setattr(instance, "show_window", lambda: "shown")
    r = link(env).json()
    now = main.time.time()
    monkeypatch.setattr(main.time, "time", lambda: now + 3600)
    assert env.get("/api/asbplayer/events").json()["link"] is None
    assert env.post("/api/streaming/link/take", json={"id": r["id"]}).status_code == 404


@pytest.mark.parametrize("url", ["ok.example/1", "file:///etc/passwd", "javascript:alert(1)", "ftp://ok.example/x",
                                 "", "http://", "https://[bad", "blob:https://ok.example/1"])
def test_a_link_has_to_be_of_the_web(env, dns, url):
    assert link(env, url).json()["error_key"] == "err.bad_url"
    assert not main._LINKS


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8977/api/share/start", "http://localhost/x", "http://192.168.1.1/admin", "http://10.0.0.5/",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://169.254.169.254/latest", "http://0.0.0.0/", "http://router.local/",
    "http://nas/", "http://inside.example/video", "http://both.example/", "http://2130706433/", "http://user@127.0.0.1/",
    "http://100.100.1.1/", "http://machine.tail1234.ts.net/"])
def test_a_page_cannot_point_the_app_at_the_home_network(env, dns, url):
    r = link(env, url)
    assert r.status_code == 400 and r.json()["error_key"] == "err.local_link", url
    assert not main._LINKS


def test_a_name_that_does_not_resolve_is_left_to_the_usual_flow(env, dns, monkeypatch):
    """It fails there, with its own explanation."""
    monkeypatch.setattr(instance, "show_window", lambda: "none")
    assert link(env, "https://gone.example/v").status_code == 200


def test_guests_and_other_sites_cannot_use_any_of_it(env, dns):
    new = {"/api/streaming/film", "/api/streaming/ticket", "/api/streaming/link", "/api/streaming/link/take"}
    assert new <= main._ADMIN_POSTS
    r = env.post("/api/streaming/link", json={"url": LINK}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and not main._LINKS


def test_the_embed_origins_of_whoever_develops_stay(env, monkeypatch):
    monkeypatch.setattr(config, "EMBED_ORIGINS", ["http://127.0.0.1:8990"])
    assert csp(env, "?embed=web") == USUAL + " http://127.0.0.1:8990"


# ---------- a part of the subtitles ----------

def lines(env, *cues, **more):
    """The page's subtitles, as (start, text), each two seconds long. The lines saved."""
    text = "WEBVTT\n\n" + "\n\n".join(
        f"00:{int(a) // 60:02d}:{a % 60:06.3f} --> 00:{int(a + 2) // 60:02d}:{(a + 2) % 60:06.3f}\n{t}" for a, t in cues)
    r = env.post("/api/streaming/open", json={"site": "web", "episode": "film1", "title": "Film", "page": PAGE + "/x",
                                              "lang": "ca", "format": "vtt", "text": text, **more})
    assert r.status_code == 200, r.text
    s = main.db.get_session(main.CON, r.json()["session_id"])
    return s, [(x["start"], x["text"]) for x in main.json.loads(s["transcript_json"])]


def test_a_part_of_the_subtitles_adds_and_never_takes_away(env):
    """Read as the page draws them: each answer has what was seen since the page loaded."""
    s, _ = lines(env, (10, "Avui plou molt."), (20, "Anem a casa."), partial=True)
    segs = main.json.loads(s["transcript_json"])
    segs[1]["audio_file"] = "asb-1.mp3"
    main.db.update_transcript(main.CON, s["id"], main.json.dumps(segs), "-", "web", main.nlp.TOK_VERSION)
    # another day, from further on, with one line seen again a little later
    s, now = lines(env, (15, "Agafa el paraigua."), (20.3, "Anem a casa."), (30, "Bona nit."), partial=True)
    assert now == [(10, "Avui plou molt."), (15, "Agafa el paraigua."), (20, "Anem a casa."), (30, "Bona nit.")]
    segs = main.json.loads(s["transcript_json"])
    assert segs[2]["audio_file"] == "asb-1.mp3"
    assert [x["para"] for x in segs] == [0, 1, 2, 3]


def test_the_whole_subtitles_take_the_place_of_a_part(env):
    lines(env, (10.4, "Avui plou"), (50, "Bona nit."), partial=True)
    whole = [(10, "Avui plou molt."), (20, "Anem a casa."), (50, "Bona nit.")]
    assert lines(env, *whole)[1] == whole
    assert lines(env, (20.2, "Anem a casa."), partial=True)[1] == whole, "and a part doesn't undo them"


def test_what_the_page_has_does_not_replace_the_persons(env):
    """Transcribed, or a file of theirs: the page can still answer later, with a part."""
    mine = [(1, "El meu fitxer.")]
    lines(env, *mine, own=True)
    s, now = lines(env, (10, "Avui plou molt."), partial=True)
    assert (now, s["srt_source"]) == (mine, "srt")
    assert lines(env, (2, "Un altre fitxer."), own=True)[1] == [(2, "Un altre fitxer.")]


def test_the_film_lasts_what_its_video_says(env):
    assert lines(env, (10, "Avui plou molt."), partial=True, duration=5400)[0]["duration_secs"] == 5400

"""The library: in which order the videos come, and "Keep watching", the way back to what
was left half-way. The place in a film of a page (seconds, from the overlay) and the line
its lines were read up to (the reader) are two different things."""
import json
import sqlite3
from pathlib import Path

import pytest

import app.main as main
from tests.fakebrowser import needs_node, run_page, server

ROOT = Path(__file__).resolve().parents[1]

VIDEO = {"id": "v", "title": "V", "source_type": "local", "srt_source": "srt", "thumb": None, "page_url": "",
         "duration_secs": 2700, "created_at": "2026-01-01T10:00:00", "resume_pos": 0, "resumed_at": None,
         "film_pos": 0, "film_at": None, "comp_pct": 50, "new_words": 5}


def video(sid, **more):
    return {**VIDEO, "id": sid, "title": f"T-{sid}", **more}


def film(sid, **more):
    return video(sid, **{"source_type": "asbplayer", "srt_source": "netflix", **more})


def page(tmp_path, code, sessions=(), search="", answers=None):
    out = run_page(tmp_path, [{"eval": 'window.scrollTo = () => {}; setUILang("es");' + code}], search=search,
                   responses={"/api/sessions": list(sessions), **(answers or {})})
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


def new_session(kind="asbplayer", media="netflix:81", **more):
    return main.db.create_session(main.CON, **{
        "title": "V", "source_type": kind, "media_path": media, "srt_source": "netflix", "model_size": "-",
        "language": "ca", "duration_secs": 2700, "transcript_json": "[]", **more})


# ---------- the order ----------

LIST = [video("a", comp_pct=40, new_words=90, created_at="2026-01-05"),
        video("none", comp_pct=None, new_words=None, created_at="2026-01-04"),
        video("b", comp_pct=90, new_words=0, created_at="2026-01-03"),
        video("c", comp_pct=40, new_words=8, created_at="2026-01-06"),
        video("zero", comp_pct=0, new_words=200, created_at="2026-01-01")]


@needs_node
@pytest.mark.parametrize("by, ids", [
    ("recent", "c a none b zero"),
    ("easy", "b c a zero none"),            # the same %: the most recent first
    ("hard", "zero c a b none"),            # without a number, last whichever way
    ("fresh", "b c a zero none"),
])
def test_the_order_of_the_videos(tmp_path, by, ids):
    got, before = page(tmp_path, f"const l = {json.dumps(LIST)}; const s = sortVideos(l, '{by}');"
                                 "return [s.map((x) => x.id).join(' '), l.map((x) => x.id).join(' ')];")
    assert got == ids
    assert before == "a none b c zero", "the list it was given stays as it was"


ORDER = 'const order = () => [...$("session-list").innerHTML.matchAll(/data-id="(\\w+)"/g)].map((m) => m[1]).join(" ");'


@needs_node
def test_the_order_is_remembered(tmp_path):
    got = page(tmp_path, ORDER + """await loadSessions(); const was = order();
        $("lib-sort").value = "easy"; $("lib-sort").onchange();
        const now = order(), kept = localStorage.getItem("lm.lib-sort"), mark = $("session-list").dataset.sort;
        LIB_SORT = "recent"; initLibSort(); await loadSessions();
        return [was, now, kept, mark, order(), $("lib-sort").value];""", LIST)
    assert got == ["c a none b zero", "b c a zero none", "easy", "easy", "b c a zero none", "easy"]


@needs_node
def test_no_new_words_is_said_in_that_order(tmp_path):
    """The first of the list, and its card said nothing of why."""
    got = page(tmp_path, """await loadSessions(); const was = $("session-list").innerHTML;
        $("lib-sort").value = "fresh"; $("lib-sort").onchange(); return [was, $("session-list").innerHTML];""", LIST)
    assert ["0 nuevas</span>" in x.replace("90 ", "").replace("200 ", "") for x in got] == [False, True]


@needs_node
def test_an_order_that_does_not_exist_is_the_usual_one(tmp_path):
    assert page(tmp_path, """localStorage.setItem("lm.lib-sort", "constructor"); initLibSort();
        return [LIB_SORT, $("lib-sort").value];""") == ["recent", "recent"]


@needs_node
@pytest.mark.parametrize("n, hidden", [(0, True), (1, True), (2, False)])
def test_with_one_video_there_is_nothing_to_order(tmp_path, n, hidden):
    book = video("book", source_type="text")
    assert page(tmp_path, 'await loadSessions(); return $("lib-sort-box").hidden;', [*LIST[:n], book]) is hidden


@needs_node
def test_it_says_that_the_lines_seen_are_the_only_ones_counted(tmp_path):
    """The lines read as the film plays: the % is of those, not of the film."""
    code = """await loadSessions(); const out = [$("lib-sort-note").hidden];
        for (const by of ["easy", "fresh", "recent"]) { $("lib-sort").value = by; $("lib-sort").onchange(); out.push($("lib-sort-note").hidden); }
        return out;"""
    assert page(tmp_path, code, [film("w", srt_source="web"), video("a")]) == [True, False, False, True]
    assert page(tmp_path, code, [video("a"), video("b")]) == [True, True, True, True]


# ---------- the place in a film and the line it was read up to ----------

def test_the_line_and_the_place_in_the_film_are_kept_apart(tmp_path):
    c = server(tmp_path)
    sid = new_session()
    before = c.get(f"/api/sessions/{sid}").json()["updated_at"]
    main.CON.execute("UPDATE sessions SET updated_at='2020-01-01T00:00:00' WHERE id=?", (sid,))
    assert c.post(f"/api/sessions/{sid}/position", json={"pos": 12}).json()["ok"]                    # the reader
    row = c.get("/api/sessions").json()[0]
    assert (row["resume_pos"], row["film_pos"], row["film_at"]) == (12, 0, None)
    assert c.post(f"/api/sessions/{sid}/position", json={"pos": 2040.5, "film": True}).json()["ok"]  # the overlay
    row = c.get("/api/sessions").json()[0]
    assert (row["resume_pos"], row["film_pos"]) == (12, 2040.5) and row["film_at"]
    assert before and row["updated_at"] == "2020-01-01T00:00:00", "the stats of the library hang on it"


def test_the_page_a_film_was_watched_on(tmp_path, monkeypatch):
    """The address of a film in a player of another site is the player's own, which is the
    one that knows it. To go on with it, the page around: some players don't work alone."""
    c, went = server(tmp_path), []
    monkeypatch.setattr(main, "_in_chrome", lambda u: went.append(u) or True)
    sid = new_session(media="web:h1", page_url="https://player.example/embed/7")

    def here():
        return c.post("/api/netflix/open", json={"session": sid}).json() and went[-1]

    def left(page, c=c):
        return c.post(f"/api/sessions/{sid}/position", json={"pos": 600, "film": True, "page": page}).json()["ok"]

    assert here() == "https://player.example/embed/7"
    assert left("https://films.example/the-film/2#server-b") and here() == "https://films.example/the-film/2#server-b"
    assert c.get("/api/sessions").json()[0]["film_page"] == "https://films.example/the-film/2#server-b"
    # without one, or with something else, it stays
    for other in ("", "javascript:alert(1)", "file:///etc/passwd"):
        assert left(other) and here() == "https://films.example/the-film/2#server-b"
    # from another computer the place is kept, and what this Chrome will open isn't chosen
    guest = type(c)(main.app, client=("192.168.1.77", 5000))
    assert left("https://else.example/", guest) and here() == "https://films.example/the-film/2#server-b"


def test_a_place_that_is_not_a_number_is_refused(tmp_path):
    c = server(tmp_path)
    r = c.post(f"/api/sessions/{new_session()}/position", content='{"pos": 1e999, "film": true}',
               headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and c.get("/api/sessions").json()[0]["film_pos"] == 0


@needs_node
def test_a_line_left_by_an_older_version_is_not_taken_for_seconds(tmp_path):
    """Until now, a film's resume_pos was always a line: 12 isn't 0:12 of the episode."""
    path = tmp_path / "t.db"
    main.CON = main.db.connect(path)
    sid = new_session()
    main.CON.execute("UPDATE sessions SET resume_pos=1200, resumed_at='2026-01-01T10:00:00'")
    main.CON.commit()
    main.CON.close()
    old = sqlite3.connect(path)
    for col in ("film_pos", "film_at", "film_page"):
        old.execute(f"ALTER TABLE sessions DROP COLUMN {col}")
    old.commit()
    old.close()
    row = server(tmp_path).get("/api/sessions").json()[0]
    assert (row["id"], row["resume_pos"], row["film_pos"], row["film_at"]) == (sid, 1200, 0, None)
    cards, hidden = page(tmp_path, 'await loadSessions(); return [$("session-list").innerHTML, $("keep").hidden];', [row])
    assert "resume-bar" not in cards and hidden


@needs_node
def test_the_bar_on_the_card_is_the_place_in_the_film(tmp_path):
    cards = page(tmp_path, 'await loadSessions(); return $("session-list").innerHTML;',
                 [film("f", film_pos=1350, resume_pos=12), video("v", resume_pos=270)])
    assert cards.count("resume-bar") == 2 and "width:50.0%" in cards and "width:10.0%" in cards


# ---------- keep watching ----------

@needs_node
@pytest.mark.parametrize("s, there", [
    (video("x", resume_pos=1200, resumed_at="2026-01-02"), True),
    (film("x", film_pos=1200, film_at="2026-01-02"), True),
    (film("x", resume_pos=1200, resumed_at="2026-01-02"), False),        # that is a line
    (video("x", resume_pos=4, resumed_at="2026-01-02"), False),          # hardly begun
    (video("x", resume_pos=2600, resumed_at="2026-01-02"), False),       # 96 %
    (video("x", resume_pos=1150, duration_secs=1200, resumed_at="2026-01-02"), False),     # the last minute
    (video("x", resume_pos=30, duration_secs=57, resumed_at="2026-01-02"), True),          # all of it is the last minute
    (video("x", resume_pos=45, duration_secs=57, resumed_at="2026-01-02"), False),         # it would start again
    (video("x", resume_pos=1200, duration_secs=0, resumed_at="2026-01-02"), False),
    (video("x", source_type="text", resume_pos=1200, resumed_at="2026-01-02"), False),     # Reader has its own
])
def test_what_counts_as_left_half_way(tmp_path, s, there):
    assert page(tmp_path, 'await loadSessions(); return [$("keep").hidden, $("keep-list").innerHTML.includes("T-x")];',
                [s]) == [not there, there]


@needs_node
def test_the_last_three_the_latest_first(tmp_path):
    rows = [video("a", resume_pos=600, resumed_at="2026-01-02T10:00:00"),
            film("b", film_pos=2040, film_at="2026-01-04T10:00:00", duration_secs=3480, page_url="https://www.arte.tv/x"),
            video("c", resume_pos=600, resumed_at="2026-01-01T10:00:00"),
            video("d", resume_pos=24, duration_secs=57, resumed_at="2026-01-03T10:00:00")]
    html = page(tmp_path, 'await loadSessions(); return $("keep-list").innerHTML;', rows)
    at = [html.index(f"T-{x}") for x in "bda"]
    assert at == sorted(at) and "T-c" not in html
    assert "Min 34 de 58" in html and "arte.tv" in html and "0:24 de 0:57" in html


@needs_node
def test_a_title_is_text(tmp_path):
    html = page(tmp_path, 'await loadSessions(); return $("keep-list").innerHTML;',
                [video("a", title="<img src=x>", resume_pos=600, resumed_at="2026-01-02")])
    assert "<img" not in html


GO = """const posts = []; const f = fetch; fetch = (u, o) => { if (o?.method === "POST") posts.push([String(u), JSON.parse(o.body)]); return f(u, o); };
    let opened = []; openSession = async (id) => { opened.push(id); }; await loadSessions(); posts.length = 0;"""


@needs_node
def test_one_click_goes_on_with_it(tmp_path):
    rows = [video("a", resume_pos=600, resumed_at="2026-01-02"), film("b", film_pos=600, film_at="2026-01-02")]
    code = GO + 'await keepGo("a"); await keepGo("b"); return [opened, posts];'
    assert page(tmp_path, code, rows, answers={"POST /api/netflix/open": {"ok": True}}) == [
        ["a"], [["/api/netflix/open", {"session": "b"}]]]


@needs_node
@pytest.mark.parametrize("key, opens", [("err.no_page", ["b"]), ("err.host_only", ["b"]), ("err.no_chrome", [])])
def test_a_film_without_an_address_opens_its_lines(tmp_path, key, opens):
    """asbplayer's have none, and somebody else on the network can't open this Chrome."""
    code = GO + '$("toast").hidden = true; await keepGo("b"); return [opened, $("toast").hidden];'
    assert page(tmp_path, code, [film("b", film_pos=600, film_at="2026-01-02")],
                answers={"POST /api/netflix/open": {"error": "x", "error_key": key, "error_args": ["u"]}}) == [opens, bool(opens)]


# what `loadSessions` finds already painted in a list: the cards, with their buttons
CARDS = """const cards = (box, ...ids) => $(box).children = ids.map((id) => { const e = document.createElement("article"), parts = {};
      e.dataset.id = id; e.querySelector = (s) => (parts[s] ||= document.createElement("button")); return e; });
    const event = { stopPropagation() {} };"""


@needs_node
@pytest.mark.parametrize("box", ["session-list", "nf-episodes"])
def test_a_card_goes_where_keep_watching_goes(tmp_path, box):
    """The same film opened its page from one list and its lines from the other."""
    rows = [film("b", srt_source="web", page_url="https://films.example/x"), video("a")]
    code = CARDS + f'const [b, a] = cards("{box}", "b", "a");' + GO + "await b.onclick(); await a.onclick(); return [opened, posts];"
    assert page(tmp_path, code, rows, answers={"POST /api/netflix/open": {"ok": True}}) == [
        ["a"], [["/api/netflix/open", {"session": "b"}]]]


@needs_node
def test_the_lines_of_a_film_have_their_own_button(tmp_path):
    rows = [film("b", srt_source="web"), video("a"), film("none", srt_source="none")]
    code = CARDS + 'const [b] = cards("session-list", "b");' + GO + """b.querySelector(".scard-read").onclick(event);
        const html = $("session-list").innerHTML.split("<article").slice(1); return [opened, posts, html.map((x) => [/data-id="(\\w+)"/.exec(x)[1], x.includes("scard-read")])];"""
    opened, posts, has = page(tmp_path, code, rows)
    assert (opened, posts) == (["b"], [])
    assert dict(has) == {"b": True, "a": False, "none": False}, "only where there are lines, and aren't what the click opens"


@needs_node
def test_the_label_of_a_card_says_where_it_was_watched(tmp_path):
    rows = [film("b", srt_source="web", page_url="https://player.example/embed/7", film_page="https://www.films.example/the-film#b"),
            film("c", srt_source="web", page_url="https://player.example/embed/8")]
    html = page(tmp_path, 'await loadSessions(); return $("session-list").innerHTML;', rows)
    assert ">films.example<" in html and html.count(">player.example<") == 1


def test_the_film_of_a_session_opens_in_chrome(tmp_path, monkeypatch):
    c, went = server(tmp_path), []
    monkeypatch.setattr(main, "_in_chrome", lambda u: went.append(u) or True)
    page_url = "https://www.youtube.com/watch?v=x"
    for media, url in (("netflix:81", ""), ("disney:ab-1", ""), ("web:h1", page_url)):
        sid = new_session(media=media, page_url=url)
        main.db.set_film_pos(main.CON, sid, 600)
        assert c.post("/api/netflix/open", json={"session": sid}).json() == {"ok": True}
    # the site keeps its own place: it isn't told any
    assert went == ["https://www.netflix.com/watch/81", "https://www.disneyplus.com/play/ab-1", page_url]


@pytest.mark.parametrize("line, t", [(1, "?t=140"), (0, "?t=4"), (None, ""), (9, ""), (-1, "")])
def test_netflix_opens_at_a_line(tmp_path, monkeypatch, line, t):
    """When it is said in the film: its subtitles may be other ones, with their own times."""
    c, went = server(tmp_path), []
    monkeypatch.setattr(main, "_in_chrome", lambda u: went.append(u) or True)
    lines = [{"start": 0, "end": 2, "text": "Un"}, {"start": 68, "end": 70, "text": "Dos"}]
    sid, other = (new_session(media=m, page_url=u, transcript_json=json.dumps(lines)) for m, u in (("netflix:81", ""), ("web:h1", "https://films.example/x")))
    main.db.set_sync(main.CON, sid, 4, 2)
    for s in (sid, other):
        assert c.post("/api/netflix/open", json={"session": s, "line": line}).json() == {"ok": True}
    assert went == [f"https://www.netflix.com/watch/81{t}", "https://films.example/x"]


def test_a_session_without_a_page_opens_nothing(tmp_path, monkeypatch):
    c = server(tmp_path)
    monkeypatch.setattr(main, "_in_chrome", lambda u: pytest.fail(u))
    for sid in (new_session(media="Serie S01E01.srt"), new_session("local", "/x.mp4"), "nope"):
        r = c.post("/api/netflix/open", json={"session": sid})
        assert (r.status_code, r.json()["error_key"]) == (404, "err.no_page")


@needs_node
def test_coming_back_from_chrome_brings_what_was_watched(tmp_path):
    """The films watched over a page change while the window of the app is behind. Nothing is
    painted again if nothing changed: it would take away what is being clicked."""
    row = film("f", film_pos=1200, film_at="2026-01-02")
    got = page(tmp_path, """await loadSessions(); const html = $("keep-list").innerHTML;
        $("keep-list").innerHTML = "same"; await refreshLibrary(); const same = $("keep-list").innerHTML;
        LIB_SEEN = ""; VIEW = "player"; await refreshLibrary(); const busy = $("keep-list").innerHTML;
        VIEW = "list"; await refreshLibrary(); return [same, busy, $("keep-list").innerHTML === html];""", [row])
    assert got == ["same", "same", True]


# ---------- over a page, the place is saved too ----------

LINE = {"start": 10, "end": 12, "text": "Avui plou.", "tokens": [], "para": 0}
OPEN = {"title": "Uno", "source_type": "asbplayer", "srt_source": "netflix", "transcript": [LINE],
        "word_statuses": {}, "duration_secs": 2700, "resume_pos": 0}

OVER = """
  const posts = []; EMBED_ORIGIN = "x"; window.parent = { postMessage() {} };
  const f = fetch; fetch = (u, o) => { if (o?.method === "POST" && /position$/.test(u)) posts.push([String(u).split("/")[3], JSON.parse(o.body)]); return f(u, o); };
  getComputedStyle = () => ({ display: "none", visibility: "hidden" }); EMBED_CAN = new Set(["subs"]);
  const wait = async () => { for (let i = 0; i < 300; i++) await null; };
  let clock = 1e12; Date.now = () => clock;
  const plays = (t, more) => V.onState({ t, paused: false, dur: 2800, rate: 1, ...more });
  const watch = (from, secs) => { for (let i = 0; i <= secs; i++) { clock += 1000; plays(from + i); } };
  const start = async (id) => { embedEpisode({ id, title: id }); await wait(); };
  const subs = async (id) => { embedSubs({ type: "subs", id, lang: "ca", state: "ok", format: "vtt", text: "x" }); await wait(); };
"""


def over(tmp_path, code, **session):
    return page(tmp_path, OVER + code, search="?embed=netflix", answers={
        "/api/sessions/A": {**OPEN, "id": "A", **session}, "/api/sessions/B": {**OPEN, "id": "B"},
        "POST /api/streaming/open": {"session_id": "A"}, "POST /api/streaming/title": {"ok": True},
        "POST /api/asbplayer/open": {"error": "x", "error_key": "err.asb_offline"}})


@needs_node
def test_a_film_over_a_page_saves_its_place(tmp_path):
    got = over(tmp_path, """await start("1"); await subs("1"); watch(100, 60);
        const n = posts.length; plays(700.5, { paused: true }); return [n, posts[0], posts.at(-1)];""")
    n, first, last = got
    assert 4 <= n <= 7, "every ten seconds or so"
    assert first[0] == "A" and first[1]["film"] is True
    assert last == ["A", {"pos": 700.5, "film": True}], "and when it is paused"


@needs_node
def test_it_says_on_which_page_it_is_being_watched(tmp_path):
    """The one around, for a player of another site. An extension from before doesn't say it."""
    got = page(tmp_path, OVER + """const go = async (id, more) => {
          embedEpisode({ id, title: id, page: "https://player.example/7", duration: 2800, ...more }); await wait(); await subs(id);
          posts.length = 0; watch(100, 30); return posts.at(-1); };
        const said = await go("1", { tab: "https://films.example/x#b" }); return [said, await go("2")];""", search="?embed=web",
               answers={"/api/sessions/A": {**OPEN, "id": "A", "srt_source": "web"}, "POST /api/streaming/open": {"session_id": "A"}})
    assert [(sid, set(body) - {"pos"}, body.get("page")) for sid, body in got] == [
        ("A", {"film", "page"}, "https://films.example/x#b"), ("A", {"film", "page"}, "")]


@needs_node
def test_nothing_is_saved_in_the_name_of_another_episode(tmp_path):
    """The session of the episode before is still there until the next one opens."""
    got = over(tmp_path, """await start("1"); await subs("1"); watch(2000, 30); const n = posts.length;
        await start("2"); watch(5, 60); plays(66, { paused: true }); return [SESSION.id, posts.length - n];""")
    assert got == ["A", 0]


@needs_node
def test_nor_the_time_of_the_one_before_right_after_the_change(tmp_path):
    """The address changes before the player does."""
    got = over(tmp_path, """await start("1"); await subs("1"); watch(2000, 30);
        const same = embedOwnSubs; embedOwnSubs = async () => ({ ...await same(), session_id: "B" });
        await start("2"); posts.length = 0; await subs("2");
        clock += 500; plays(2031); plays(2031.5, { paused: true }); const early = posts.length;
        watch(3, 30); return [early, posts.length > 0, posts.every(([sid, p]) => sid === "B" && p.pos < 40)];""")
    assert got == [0, True, True]


@needs_node
def test_an_ad_in_the_same_player_is_not_the_film(tmp_path):
    got = over(tmp_path, """await start("1"); await subs("1"); watch(1000, 30); const n = posts.length;
        for (let i = 1; i < 30; i++) { clock += 1000; plays(i, { paused: true, dur: 30 }); } return posts.length - n;""")
    assert got == 0


@needs_node
def test_opening_it_does_not_move_the_film(tmp_path):
    got = over(tmp_path, """const sent = []; window.parent = { postMessage: (m) => sent.push(m) };
        plays(3); await start("1"); await subs("1"); return [SESSION.film_pos, sent.filter((m) => m.op === "seek").length];""",
               film_pos=1200, resume_pos=40)
    assert got == [1200, 0]


@needs_node
def test_the_reader_still_keeps_its_line(tmp_path):
    """Reading a film's lines, or a book: the line, as always."""
    lines = [{**LINE, "start": i * 3, "end": i * 3 + 2, "para": i} for i in range(60)]
    got = page(tmp_path, """const posts = []; const f = fetch; fetch = (u, o) => { if (/position$/.test(u)) posts.push(JSON.parse(o.body)); return f(u, o); };
        await openSession("A"); return [READ_PAGE, posts];""",
               answers={"/api/sessions/A": {**OPEN, "id": "A", "transcript": lines, "resume_pos": 24, "film_pos": 1200}})
    assert got == [2, [{"pos": 24}]]


# ---------- left half-way, and the site starts it from 0 ----------

LEFT = """
  const sent = []; window.parent = { postMessage: (m) => sent.push(m) };
  const says = (t, more) => embedOnMessage({ source: window.parent, origin: "x", data: { type: "state", t, paused: false, dur: 2800, rate: 1, ...more } });
  const film = (from, secs, more) => { for (let i = 0; i <= secs; i++) { clock += 1000; says(from + i, more); } };
  const still = (t, secs, more) => { for (let i = 0; i <= secs; i++) { clock += 1000; says(t, { paused: true, ...more }); } };
  const shown = () => ($("embed-left").hidden ? "" : $("el-text").textContent);
  const cmds = () => sent.filter((m) => m.type === "cmd").map((m) => (m.op === "seek" ? [m.op, m.t] : [m.op]));
  const last = () => posts.at(-1)?.[1].pos ?? null;
  initEmbed(); await start("1"); await subs("1");
"""


def left(tmp_path, code, **session):
    return over(tmp_path, LEFT + code, **{"film_pos": 2040, "film_at": "2026-12-20 10:00:00", **session})


@needs_node
def test_a_film_that_starts_again_offers_its_place(tmp_path):
    got = left(tmp_path, """film(0, 2); const early = shown(); film(3, 4); const now = shown();
        $("el-go").onclick(); const gone = shown(), asked = cmds();
        clock += 1000; says(2040.1); film(2041, 30); return [early, now, gone, asked, shown(), last() > 2060];""")
    assert got == ["", "Ibas por el min 34", "", [["seek", 2040]], "", True], "neither played nor paused: as it was"


@needs_node
def test_it_goes_there_paused_too(tmp_path):
    got = left(tmp_path, """still(0, 8); const now = shown(); $("el-go").onclick(); still(2040, 2);
        return [now, cmds(), V.paused, V.currentTime];""")
    assert got == ["Ibas por el min 34", [["seek", 2040]], True, 2040]


@needs_node
def test_nobody_answers(tmp_path):
    """It leaves by itself, and that place isn't lost until they have really watched on."""
    got = left(tmp_path, """film(0, 10); const now = shown(); film(11, 25); const later = shown();
        film(37, 60); says(98, { paused: true }); saveResume(true); const kept = posts.length;
        film(98, 40); return [now, later, kept, shown(), last() > 110];""")
    assert got == ["Ibas por el min 34", "", 0, "", True]


@needs_node
def test_paused_it_waits(tmp_path):
    got = left(tmp_path, "film(0, 8); still(8, 600); return [shown(), posts.length];")
    assert got == ["Ibas por el min 34", 0]


@needs_node
def test_closing_the_page_at_once_keeps_the_place(tmp_path):
    got = left(tmp_path, "saveResume(true); film(0, 9); says(9.5, { paused: true }); saveResume(true); return posts.length;")
    assert got == 0


@needs_node
def test_closed_with_its_cross_it_starts_again(tmp_path):
    got = left(tmp_path, """film(0, 8); $("el-close").onclick(); const gone = shown(); film(9, 12);
        return [gone, shown(), cmds(), last()];""")
    assert got[:3] == ["", "", []]
    assert 8 < got[3] < 22, "and the place follows the film"


@needs_node
@pytest.mark.parametrize("starts, there", [(2, 2035), (9, 2035), (9, 2300)])
def test_a_site_that_goes_back_by_itself(tmp_path, starts, there):
    got = left(tmp_path, f"film(0, {starts}); const was = shown(); film({there}, 20); return [was, shown(), last() >= {there}, cmds()];")
    assert got == ["Ibas por el min 34" if starts > 5 else "", "", True, []]


@needs_node
def test_a_site_that_starts_it_somewhere_else(tmp_path):
    """It has a place of its own: nothing to offer."""
    got = left(tmp_path, "film(600, 12); const was = [shown(), posts.length]; film(613, 130); return [...was, shown(), last() > 700];")
    assert got == ["", 0, "", True]


@needs_node
def test_looking_for_the_place_by_hand(tmp_path):
    got = left(tmp_path, """film(0, 8); film(600, 5); const gone = shown(); film(1200, 30); const kept = posts.length;
        film(1231, 130); return [gone, kept, shown(), last() > 1300];""")
    assert got == ["", 0, "", True]


@needs_node
def test_a_site_that_could_not_go_there(tmp_path):
    got = left(tmp_path, """film(0, 8); $("el-go").onclick(); film(9, 1);
        embedOnMessage({ source: window.parent, origin: "x", data: { type: "seek-failed" } });
        film(11, 40); return [posts.length, V.currentTime < 60];""")
    assert got == [0, True]


@needs_node
@pytest.mark.parametrize("box", ["embed-ask", "sync-box", "embed-note"])
def test_one_question_at_a_time(tmp_path, box):
    got = left(tmp_path, f"""$("{box}").hidden = false; film(0, 40); const first = shown();
        $("{box}").hidden = true; film(41, 3); const then = shown();
        $("{box}").hidden = false; film(45, 1); return [first, then, shown()];""")
    assert got == ["", "Ibas por el min 34", ""]


@needs_node
def test_not_during_an_ad(tmp_path):
    """And right after it the site may still go to its own place."""
    got = left(tmp_path, """film(0, 30, { paused: true, dur: 31 }); const ad = shown(); film(0, 1); const after = shown();
        film(2, 4); const now = shown(); film(0, 1, { paused: true, dur: 31 }); const again = shown(); film(6, 1);
        return [ad, after, now, again, shown()];""")
    assert got == ["", "", "Ibas por el min 34", "", "Ibas por el min 34"]


@needs_node
@pytest.mark.parametrize("session, dur", [
    ({"film_pos": 2760}, 2800),                 # seen to the end
    ({"film_pos": 9}, 2800),
    ({"film_pos": 0, "film_at": None}, 2800),
])
def test_nothing_to_go_back_to(tmp_path, session, dur):
    got = left(tmp_path, f"film(0, 20, {{ dur: {dur} }}); return [shown(), last() > 5];", **session)
    assert got == ["", True]


@needs_node
def test_a_broadcast_has_no_place(tmp_path):
    got = left(tmp_path, "film(0, 20, { dur: null }); return [shown(), posts.length];", duration_secs=0)
    assert got == ["", 0]


@needs_node
def test_a_short_one_says_the_second(tmp_path):
    got = left(tmp_path, "film(0, 8, { dur: 57 }); return shown();", film_pos=24, duration_secs=55)
    assert got == "Ibas por el 0:24"


@needs_node
def test_the_next_episode_takes_it_away(tmp_path):
    """And the time of the one before says nothing of this one's."""
    got = left(tmp_path, """film(0, 8); const now = shown(); await start("2"); film(9, 1); const gone = shown();
        await subs("2"); film(2100, 3); film(0, 6); return [now, gone, shown(), posts.length];""")
    assert got == ["Ibas por el min 34", "", "Ibas por el min 34", 0]


@needs_node
def test_a_hidden_tab_says_the_time_less_often(tmp_path):
    """Chrome slows it down: that is the film going on, not a jump."""
    got = page(tmp_path, """const f = { left: 2040, offer: "", seen: 0 }; const is = () => [f.offer, f.seen, f.left];
        leftNext(f, 0, 0); leftNext(f, 10, 10000); const a = is(); leftNext(f, 24, 17000, { rate: 2 }); const b = is();
        leftNext(f, 40, 18000); return [a, b, is()];""")
    assert got == [["on", 10, 2040], ["on", 24, 2040], ["off", 24, 2040]]


def test_the_offer_can_be_clicked():
    embed = (ROOT / "static" / "embed.js").read_text(encoding="utf-8")
    zones = embed[embed.index("const EMBED_ZONES"):]
    assert '"embed-left"' in zones[:zones.index("];")]

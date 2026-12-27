"""The library: where each video was left. The place in a film of a page (seconds, from the overlay) and the line
its lines were read up to (the reader) are two different things."""
import sqlite3

import app.main as main
from tests.fakebrowser import needs_node, run_page, server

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
    for col in ("film_pos", "film_at"):
        old.execute(f"ALTER TABLE sessions DROP COLUMN {col}")
    old.commit()
    old.close()
    row = server(tmp_path).get("/api/sessions").json()[0]
    assert (row["id"], row["resume_pos"], row["film_pos"], row["film_at"]) == (sid, 1200, 0, None)
    assert "resume-bar" not in page(tmp_path, 'await loadSessions(); return $("session-list").innerHTML;', [row])


@needs_node
def test_the_bar_on_the_card_is_the_place_in_the_film(tmp_path):
    cards = page(tmp_path, 'await loadSessions(); return $("session-list").innerHTML;',
                 [film("f", film_pos=1350, resume_pos=12), video("v", resume_pos=270)])
    assert cards.count("resume-bar") == 2 and "width:50.0%" in cards and "width:10.0%" in cards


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

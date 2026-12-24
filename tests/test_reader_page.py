""""Reader" and "Library": books go in theirs and videos in the other,
even though the server sends them in a single list."""
import app.main as main
from tests.fakebrowser import needs_node, run_page, server


def _session(title: str, kind: str, duration: float) -> str:
    return main.db.create_session(
        main.CON, language="ca", title=title, source_type=kind,
        media_path="", srt_source="text" if kind == "text" else "srt", model_size="-",
        duration_secs=duration, transcript_json="[]")


@needs_node
def test_books_and_videos_live_in_their_own_page(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    _session("Un vídeo", "local", 10)
    _session("Un llibre", "text", 100)
    sessions = server(tmp_path).get("/api/sessions").json()
    out = run_page(tmp_path, responses={"/api/sessions": sessions}, steps=[{"eval": (
        'setUILang("es"); await loadSessions();'
        ' const all = (n) => n.innerHTML + n.children.map(all).join("");'
        ' return [all($("session-list")), all($("book-list"))];')}])
    assert out["errors"] == [], out["errors"]
    videos, books = out["results"][0]
    assert "Un vídeo" in videos and "Un llibre" not in videos
    assert "Un llibre" in books and "Un vídeo" not in books


def test_the_last_book_read_goes_first(tmp_path):
    """"Keep reading" shows the last one that was read, not the last one added."""
    con = main.db.connect(tmp_path / "t.db")
    main.CON = con
    old, new = _session("Vell", "text", 100), _session("Nou", "text", 100)
    assert {s["id"]: s["resumed_at"] for s in main.db.list_sessions(con)} == {old: None, new: None}
    main.db.set_resume_pos(con, old, 40)
    by_id = {s["id"]: s for s in main.db.list_sessions(con)}
    assert by_id[old]["resumed_at"] and not by_id[new]["resumed_at"]

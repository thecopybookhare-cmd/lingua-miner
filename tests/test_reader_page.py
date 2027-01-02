""""Reader" and "Library": books go in theirs and videos in the other,
even though the server sends them in a single list."""
import pytest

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


# ---------- read to the end ----------

# Opens a text of `n` sentences of 10 words, left at `pos`. SENT: the positions that were
# saved; CLOCK: what waits, with its time, to be made to happen with tick().
OPEN = """
  setUILang("es"); globalThis.scrollTo = () => {};
  globalThis.SENT = []; globalThis.CLOCK = new Map(); let id = 0;
  const net = fetch;
  globalThis.fetch = (u, o) => { if (/position$/.test(u)) SENT.push(JSON.parse(o.body).pos); return net(u, o); };
  globalThis.setTimeout = (f, ms) => { CLOCK.set(++id, [f, ms]); return id; };
  globalThis.clearTimeout = (i) => CLOCK.delete(i);
  globalThis.waits = () => [...CLOCK.values()].filter(([, ms]) => ms >= 5000).map(([, ms]) => ms);
  globalThis.tick = () => { const all = [...CLOCK]; CLOCK.clear(); for (const [, [f, ms]] of all) if (ms >= 5000) f(); };
  globalThis.last = () => SENT[SENT.length - 1];
  await openSession("A");
"""


def _reading(tmp_path, n, pos, *steps, kind="text"):
    tokens = [{"t": "mot", "lemma": "mot", "is_word": True}] * 10
    book = {"id": "A", "title": "Text", "source_type": kind, "srt_source": "text", "word_statuses": {},
            "duration_secs": n, "resume_pos": pos,
            "transcript": [{"start": i, "end": i + 1, "text": "mot", "tokens": tokens, "para": i} for i in range(n)]}
    out = run_page(tmp_path, responses={"/api/sessions/A": book, "/api/sessions/B": {**book, "id": "B"},
                                        "/api/sessions/V": {**book, "id": "V", "source_type": "local", "media_url": "/v"},
                                        "POST /api/sessions/A/position": {"ok": True},
                                        "POST /api/sessions/B/position": {"ok": True}},
                   steps=[{"eval": OPEN}, *({"eval": s} for s in steps)])
    assert out["errors"] == [], out["errors"]
    return out["results"][1:]


@needs_node
def test_a_text_of_one_page_is_read_after_the_time_it_takes(tmp_path):
    """It was always at its first sentence, 0 %: «Sin empezar», however many times it was read."""
    opened, after = _reading(tmp_path, 10, 0, "return [[...SENT], waits()];", "tick(); return SENT;")
    assert opened == [[0], [15000]]          # 100 words, at 400 a minute
    assert after[-1] == 10


@needs_node
def test_a_longer_book_ends_the_same_way_at_its_last_page(tmp_path):
    first, last, after = _reading(tmp_path, 30, 0, "return waits();", "readerGo(1); readerGo(1); return [last(), waits()];",
                                  "tick(); return last();")
    assert first == [] and last == [24, [9000]] and after == 30


@needs_node
def test_opening_it_for_a_moment_does_not_count(tmp_path):
    closed, again, other, video = _reading(
        tmp_path, 10, 0, "closeSession(); return [last(), waits()];",
        'await openSession("A"); return waits().length;',
        'await openSession("B"); return waits().length;',
        # a video opened from the text, without going back to the list: its position is another thing
        'await openSession("V"); return [SESSION.id, waits()];')
    assert closed == [0, []] and again == 1 and other == 1 and video == ["V", []]


@needs_node
def test_with_another_page_in_front_the_time_starts_again(tmp_path):
    away, back = _reading(tmp_path, 10, 0, 'showPage("palabras"); tick(); return [last(), waits().length];',
                          'showPage("lector"); tick(); return last();')
    assert away == [0, 1] and back == 10


@needs_node
def test_marking_words_neither_restarts_the_time_nor_undoes_the_end(tmp_path):
    same, after = _reading(tmp_path, 10, 0, "const [k] = CLOCK.keys(); renderReader(); return CLOCK.has(k) && waits().length;",
                           "tick(); renderReader(); return [last(), waits()];")
    assert same == 1 and after == [10, []]


@needs_node
def test_a_book_that_was_read_opens_at_its_last_page_and_stays_read(tmp_path):
    opened, back = _reading(tmp_path, 30, 30, "return [READ_PAGE, last(), waits()];", "readerGo(-1); return last();")
    assert opened == [2, 30, []] and back == 12


@needs_node
def test_in_sentence_mode_the_end_is_the_last_sentence(tmp_path):
    first, last = _reading(tmp_path, 3, 0, "setReaderMode(true); return waits();",
                           "readerGo(1); readerGo(1); const w = waits(); tick(); return [w, last()];")
    assert first == [] and last == [[5000], 3]


@needs_node
def test_the_lines_of_a_film_have_no_end_to_read(tmp_path):
    [waits] = _reading(tmp_path, 3, 0, "return waits();", kind="asbplayer")
    assert waits == []


@needs_node
def test_the_list_says_which_ones_are_read(tmp_path):
    out = run_page(tmp_path, steps=[{"eval": """
      setUILang("es");
      const book = (id, resume_pos) => ({ id, title: id, source_type: "text", duration_secs: 10, resume_pos, resumed_at: "2026-01-0" + (resume_pos + 1) });
      renderBooks([book("new", 0), book("half", 5), book("done", 10)]);
      return [[...$("book-list").innerHTML.matchAll(/row-n">([^<]+)/g)].map((m) => m[1]), $("book-now").innerHTML];"""}])
    assert out["errors"] == [], out["errors"]
    rows, now = out["results"][0]
    assert rows == ["Sin empezar", "50 %", "Leído"]
    assert "half" in now                     # what goes on being read isn't what is finished


# ---------- the lines of a film ----------

def _lines(tmp_path, media, *steps, kind="asbplayer", **line):
    """The lines of a film, in the reader. POSTS: what was asked for; SAID: what sounded."""
    film = {"id": "A", "title": "Uno", "source_type": kind, "srt_source": "web", "media_path": media, "word_statuses": {},
            "duration_secs": 2700, "resume_pos": 0,
            "transcript": [{"start": 70 * i, "end": 70 * i + 2, "text": "mot", "tokens": [], "para": i, **line} for i in range(4)]}
    out = run_page(tmp_path, responses={"/api/sessions/A": film, "/api/tts": {"file": "voice.mp3"},
                                        **{f"POST /api/{x}": {"ok": True} for x in ("sessions/A/position", "netflix/open", "asbplayer/seek", "asbplayer/open")}},
                   steps=[{"eval": """setUILang("es"); globalThis.scrollTo = () => {}; globalThis.POSTS = []; globalThis.SAID = []; const net = fetch;
      globalThis.fetch = (u, o) => { if (o?.method === "POST" && !/position$/.test(u)) POSTS.push([u, JSON.parse(o.body)]); return net(u, o); };
      globalThis.Audio = class { constructor(f) { SAID.push(f); } async play() {} pause() {} };
      const stamp = (i) => { const b = element(); b.dataset.i = String(i); return b; }, element = () => document.createElement("button");
      globalThis.STAMPS = [stamp(0), stamp(2)]; $("reader-page").querySelectorAll = (s) => (s === "button.rd-ts" ? STAMPS : []);
      await openSession("A");"""}, *({"eval": s} for s in steps)])
    assert out["errors"] == [], out["errors"]
    return out["results"][1:]


@needs_node
@pytest.mark.parametrize("media, kind, shown", [
    ("netflix:81", "asbplayer", "watch"), ("disney:ab-1", "asbplayer", "watch"), ("web:h1", "asbplayer", "watch"),
    ("Serie S01E01.srt", "asbplayer", "nf"), ("", "text", "")])
def test_from_the_lines_back_to_the_video(tmp_path, media, kind, shown):
    """The button that was there asked asbplayer, which most people don't have any more."""
    seen, asked = _lines(tmp_path, media, 'return ["watch", "nf"].filter((b) => !$("reader-" + b).hidden).join(" ");',
                         '$("reader-watch").onclick(); for (let i = 0; i < 20; i++) await null; return POSTS;', kind=kind)
    assert seen == shown
    if shown == "watch":
        assert asked == [["/api/netflix/open", {"session": "A"}]]


@needs_node
@pytest.mark.parametrize("media, goes", [
    ("netflix:81", ["/api/netflix/open", {"session": "A", "line": 2}]),
    ("Serie S01E01.srt", ["/api/asbplayer/seek", {"session_id": "A", "segment_index": 2}]),
    # no address says the second: there it is only the time
    ("disney:ab-1", None), ("web:h1", None)])
def test_the_time_of_a_line_goes_to_it_where_it_can(tmp_path, media, goes):
    html, one, asked = _lines(tmp_path, media, 'return $("reader-page").innerHTML;',
                              'READ_ONE = 1; renderSentence(); return $("reader-page").innerHTML;',
                              "STAMPS[1].onclick({ stopPropagation() {} }); return POSTS;")
    assert "1:10" in html and "1:10" in one
    assert ('<button class="rd-ts' in html, '<button class="rd-ts' in one) == (bool(goes),) * 2
    if goes:
        assert asked == [goes]


@needs_node
@pytest.mark.parametrize("media, line, says, asks", [
    ("web:h1", {}, ["/media/voice.mp3"], []),
    ("netflix:81", {"audio_file": "its-own.mp3"}, ["/media/its-own.mp3"], []),          # recorded for a card
    ("Serie S01E01.srt", {}, [], [["/api/asbplayer/seek", {"session_id": "A", "segment_index": 1}]])])
def test_the_sentence_is_heard_without_asbplayer(tmp_path, media, line, says, asks):
    got = _lines(tmp_path, media, "READ_ONE = 1; renderSentence(); await saySentence(); return [SAID, POSTS];", **line)
    assert got == [[says, asks]]

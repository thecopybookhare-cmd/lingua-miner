"""Looking for subtitles on OpenSubtitles from the page (static/opensubs.js): over a video
of the web and in the app's own player."""
import base64
import shutil

import pytest

from tests.fakebrowser import run_page
from tests.test_embed_web import SESSION, SETTINGS, START

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

ON = {**SETTINGS, "language": "fr", "opensubs": True}
SEARCH, GET = "/api/opensubtitles/search", "/api/opensubtitles/get"
ROWS = [{"file_id": 7, "title": "The Harbour (2001)", "release": "The.Harbour.<2001>", "downloads": 12400, "deaf": False, "match": False},
        {"file_id": 8, "title": "The Harbour (2001)", "release": "Other", "downloads": 3, "deaf": True, "match": True}]
FILE = base64.b64encode(b"1\n00:00:01,000 --> 00:00:02,000\nIl pleut.\n").decode()
VIDEO = {**SESSION, "title": "The.Harbour.2001.1080p.BluRay.x264-X.mkv", "source_type": "local", "srt_source": "none", "transcript": []}
WITH_LINES = {"/api/sessions/A": {**VIDEO, "srt_source": "track", "transcript": SESSION["transcript"]}}

MORE = """
  const rows = () => [...$('os-list').children], said = () => $('os-says').textContent;
  const timed = []; syncAuto = async () => { timed.push(SESSION.id); };
  const go = async () => { await osSearch(); await wait(); };
  const subs2 = async (state) => { embedSubs({ type: 'subs', id: EMBED_EP, lang: 'fr', state }); await wait(); };
  // what goes inside something is kept, as in a browser
  const made = document.createElement;
  document.createElement = (k) => { const e = made(k); e.children = []; e.append = (...x) => e.children.push(...x); return e; };
  $('os-list').replaceChildren = (...x) => { $('os-list').children = x; };
"""


def page(tmp_path, code, *, web=True, **responses):
    answers = {"/api/settings": ON, "/api/sessions/A": SESSION if web else VIDEO,
               "/api/streaming/session": {"session_id": None, "own": False},
               "POST /api/streaming/open": {"session_id": "A"}, "POST /api/streaming/film": {"session_id": "A"},
               "POST /api/streaming/title": {"ok": True}, "/api/sessions/A/tracks": {"tracks": [], "pictures": False},
               "POST /api/sessions/A/subtitles": {"segments": 900},
               f"POST {SEARCH}": {"results": ROWS}, f"POST {GET}": {"file": FILE, "left": 3}} | responses
    r = run_page(tmp_path, [{"eval": START + MORE + code}], search="?embed=web&ticket=t" if web else "", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


NONE = "await start({ title: 'Watch The Harbour (2001) - Watch Free' }); await subs2('none');\n"
OPEN = NONE + "await run('opensubs');\n"



# ---------- the name of the film ----------

@pytest.mark.parametrize("title, name, season, episode", [
    ("Asterix & Obelix: Mission Cleopatra (2002) - Watch Free", "Asterix & Obelix: Mission Cleopatra (2002)", "", ""),
    ("BPM (Beats per Minute) — Cinema Embed", "BPM (Beats per Minute)", "", ""),
    ("Russian Dolls (2005) — BikiniFlix", "Russian Dolls (2005)", "", ""),
    ("Watch The Matrix Reloaded", "The Matrix Reloaded", "", ""),
    ("Home Alone 2: Lost in New York", "Home Alone 2: Lost in New York", "", ""),
    ("tt0409184 | Byse", "tt0409184", "", ""),
    ("Osmosis E2 Alma gemela", "Osmosis", "", "2"),
    ("Le.Fabuleux.Destin.d.Amelie.Poulain.2001.FRENCH.1080p.BluRay.x264-GRP.mkv", "Le Fabuleux Destin d Amelie Poulain (2001)", "", ""),
    ("Castle.Rock.S01E03.WEBRip.x264-TBS.mkv", "Castle Rock", "1", "3"),
    ("Castle Rock (2018) S02 E10 - Clean", "Castle Rock (2018)", "2", "10"),
    ("Lupin 1x05 HD", "Lupin", "1", "5"),
    ("Dark - Season 1 Episode 2 - Lies", "Dark", "1", "2"),
    ("Dark Saison 2 Épisode 4 en streaming", "Dark", "2", "4"),
    ("Ver Dark Temporada 3 Capítulo 8 online gratis", "Dark", "3", "8"),
    ("Ver Amélie online gratis | MiWeb", "Amélie", "", ""),
    ("ok.example | The Piano Teacher", "The Piano Teacher", "", ""),
    ("2001: A Space Odyssey (1968)", "2001: A Space Odyssey (1968)", "", ""),
    ("1917 (2019)", "1917 (2019)", "", ""),
    ("1917", "1917", "", ""),
    ("Blade Runner 2049", "Blade Runner 2049", "", ""),
    ("Spider-Man: No Way Home", "Spider-Man: No Way Home", "", ""),
    ("The Watch", "The Watch", "", ""),
    ("Free Willy", "Free Willy", "", ""),
    ("Movie.Night_2012_720p.mp4", "Movie Night (2012)", "", ""),
    ("", "", "", ""),
])
def test_the_name_of_the_film(tmp_path, title, name, season, episode):
    """Pages and files write a lot around it."""
    got = page(tmp_path, f"return osGuess({title!r}, 'ok.example');")
    assert (got["name"], got["season"], got["episode"]) == (name, season, episode)


# ---------- over a page ----------

def test_it_is_one_more_thing_that_can_be_done(tmp_path):
    assert page(tmp_path, NONE + "return offers();") == ["transcribe", "opensubs", "open", "file"]
    off = {"/api/settings": {**ON, "opensubs": False}}
    assert page(tmp_path, NONE + "return offers();", **off) == ["transcribe", "open", "file"]


def test_an_encrypted_video_can_have_them_too(tmp_path):
    """It can't be listened to: they are the only ones it will have."""
    assert page(tmp_path, "await start({ locked: true }); await subs2('none'); return offers();") == ["opensubs", "file"]


def test_nothing_is_sent_until_it_is_asked_for(tmp_path):
    got = page(tmp_path, OPEN + "return [$('os-q').value, $('os-box').hidden, at('" + SEARCH + "').length];")
    assert got == ["The Harbour (2001)", False, 0]


def test_looking_for_them(tmp_path):
    got = page(tmp_path, OPEN + f"$('os-s').value = '1'; $('os-e').value = '3'; await go(); return [at('{SEARCH}'), rows().map((b) => b.textContent + b.children.map((x) => x.textContent).join('/'))];")
    assert got[0] == [{"query": "The Harbour (2001)", "season": 1, "episode": 3, "imdb": "", "session": ""}]
    first, second = got[1]
    assert "The Harbour (2001)" in first and "The.Harbour.<2001>" in first and "12" in first
    assert "deaf" in second.lower() and "your copy" in second.lower()


def test_its_number_goes_with_it_until_the_name_is_changed(tmp_path):
    page_ = "await start({ title: 'The Harbour', page: 'https://ok.example/embed/tt0409184?x=1' }); await subs2('none'); await run('opensubs');"
    got = page(tmp_path, page_ + f"await go(); $('os-q').value = 'Another'; await go(); return at('{SEARCH}').map((b) => b.imdb);")
    assert got == ["tt0409184", ""]


def test_choosing_one_puts_it_on_and_on_time(tmp_path):
    got = page(tmp_path, OPEN + f"""await go(); rows()[0].onclick(); await wait(); await wait();
      return [at('{GET}'), at('/api/streaming/open')[0], $('embed-ask').hidden, $('os-box').hidden, timed, $('toast').textContent];""")
    asked, put, ask, box, timed, toast = got
    assert asked == [{"file_id": 7}]
    assert put["own"] and put["format"] == "file" and put["text"] == FILE
    assert ask and box and timed == ["A"] and "3" in toast


def test_those_of_this_very_file_are_already_on_time(tmp_path):
    assert page(tmp_path, OPEN + "await go(); rows()[1].onclick(); await wait(); await wait(); return timed;") == []


def test_on_an_encrypted_video_nobody_listens(tmp_path):
    got = page(tmp_path, "await start({ locked: true }); await subs2('none'); await run('opensubs'); await go(); rows()[0].onclick(); await wait(); await wait(); return [timed, $('sync-box').hidden];")
    assert got == [[], False], "but they can be put on time by hand"


def test_there_are_none(tmp_path):
    got = page(tmp_path, OPEN + "await go(); return [rows().length, said()];", **{f"POST {SEARCH}": {"results": []}})
    assert got[0] == 0 and "French" in got[1] and "The Harbour" in got[1]


@pytest.mark.parametrize("where, then", [(SEARCH, ""), (GET, "rows()[0].onclick(); await wait();")])
def test_if_it_cannot_be_it_says_why_and_it_can_be_tried_again(tmp_path, where, then):
    no = {"error": "x", "error_key": "err.os_quota", "error_args": [7, 31]}
    got = page(tmp_path, OPEN + f"await go(); {then} return [said(), $('os-go').disabled, rows().every((b) => !b.disabled), $('embed-ask').hidden];",
               **{f"POST {where}": no})
    assert "7" in got[0] and "31" in got[0] and got[1:] == [False, True, False]


def test_going_back(tmp_path):
    got = page(tmp_path, OPEN + "await go(); $('os-back').onclick(); return [$('os-box').hidden, $('embed-ask').hidden, offers().length];")
    assert got == [True, False, 4]


def test_the_page_answering_again_does_not_take_it_away(tmp_path):
    got = page(tmp_path, OPEN + "$('os-q').value = 'Half writt'; await subs2('none'); webMore({ page: WEB.page, duration: 5 }); return [$('os-box').hidden, $('os-q').value];")
    assert got == [False, "Half writt"]


def test_another_film_begins_again(tmp_path):
    got = page(tmp_path, OPEN + "await go(); await start({ id: 'e2', title: 'Another' }); const shut = $('os-box').hidden; await subs2('none'); await run('opensubs'); return [shut, $('os-q').value, rows().length];")
    assert got == [True, "Another", 0]


def test_what_arrives_late_is_of_the_film_before(tmp_path):
    got = page(tmp_path, OPEN + "const p = osSearch(); await start({ id: 'e2', title: 'Another' }); await p; await wait(); return [rows().length, said()];")
    assert got == [0, ""]


# ---------- in the app's own window ----------

def test_in_the_apps_own_player(tmp_path):
    got = page(tmp_path, f"""await openSession('A'); await wait(); $('retranscribe-btn').onclick(); const offer = $('os-btn').hidden;
      $('os-btn').onclick(); const name = $('os-q').value, on = !$('os-box').hidden; await go();
      const form = []; FormData = class {{ append(...x) {{ form.push([x[0], x[2]]); }} }};
      rows()[0].onclick(); await wait(); await wait();
      return [offer, name, on, at('{SEARCH}')[0].session, form, posts.some((p) => p[0] === '/api/sessions/A/subtitles'), $('os-box').hidden, timed];""", web=False, **WITH_LINES)
    assert got == [False, "The Harbour (2001)", True, "A", [["file", "opensubtitles.srt"]], True, True, ["A"]]


def test_a_video_without_lines_offers_it(tmp_path):
    assert page(tmp_path, "await openSession('A'); await wait(); return $('os-btn').hidden;", web=False) is False


def test_it_is_not_offered_where_it_cannot_be(tmp_path):
    off = {"/api/settings": {**ON, "opensubs": False}}
    assert page(tmp_path, "await openSession('A'); await wait(); return $('os-btn').hidden;", web=False, **off) is True


def test_leaving_the_offer_shuts_it(tmp_path):
    assert page(tmp_path, "await openSession('A'); await wait(); $('os-btn').onclick(); setPanelMode('words'); return $('os-box').hidden;", web=False) is True


def test_the_credit_their_terms_ask_for():
    """Word for word, and where the subtitles are looked for: without it they can take the key away."""
    from pathlib import Path
    html = (Path(__file__).parent.parent / "static/index.html").read_text(encoding="utf-8")
    box = html.split('id="os-box"', 1)[1].split("</form>", 1)[1].split("</div>\n        </div>", 1)[0]
    assert 'Subtitles provided by <a href="https://opensubtitles.com" target="_blank" rel="noopener">OpenSubtitles.com</a>' in box

"""The list of «Best words» in the side column (static/best.js), its notice when the film
ends, and making the cards of the ticked ones."""
import shutil

import pytest

from tests.test_best_words import _line
from tests.test_player_layout import _by_id
from tests.test_sync_box import FILM, page

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

KNOWN = dict.fromkeys(("je", "le", "et", "la", "maison", "avec", "grand"), "known")
WORDS = ("grenier", "lampe", "tapis", "porte", "table", "chaise", "verre", "fleur", "arbre", "route", "ville", "pomme")
SEGS = [_line(f"Je et la maison avec {w}.", 10 * i, 10 * i + 4, **{w: f"NOUN:{6 - i / 10}"}) for i, w in enumerate(WORDS)]
CLIP = {**FILM, "source_type": "local", "media_url": "/m", "duration_secs": 120, "transcript": SEGS, "word_statuses": KNOWN}
HAVE, BRIEF, STATE = "/api/cards/batch", "/api/words/brief", "/api/words/status"

MINE = """
  const film = (t, dur = 120, ended = false) => { V.currentTime = t; V.duration = dur; V.ended = ended; bestEnd(); };
  const rows = () => [...$('best-list').innerHTML.matchAll(/class="bw" data-l="([^"]+)"/g)].map((m) => m[1]);
  WIDE.matches = true;                     // a wide window: the column is beside the video
  const ticked = () => [...$('best-list').innerHTML.matchAll(/data-k="tick" checked/g)].length;
"""
OPEN = "await openSession('A'); await wait(); posts.length = 0;\n"


def app(tmp_path, code, session=CLIP, **answers):
    """In the app's own player."""
    return page(tmp_path, MINE + OPEN + code, site="", session=session, **{
        HAVE: {"job_id": None, "words": []},
        f"POST {BRIEF}": {"words": [{"word": "", "es": f"es {i}"} for i in range(5)]}, **answers})


def test_the_chip_opens_the_list_with_the_first_ten_ticked(tmp_path):
    got = app(tmp_path, """$('rec-chip').onclick(); await wait();
      return [PANEL_MODE, $('best-view').hidden, $('subs').hidden, rows(), ticked()];""")
    assert got == ["best", False, True, list(WORDS), 10]
    tabs = [b.attrs["id"] for b in _by_id("panel-tabs").walk() if b.tag == "button"]
    assert tabs == ["tab-subs", "tab-words", "tab-best"]


def test_a_row_has_the_line_with_the_word_marked(tmp_path):
    twice = {**CLIP, "transcript": [*SEGS, _line("Le grenier et la grand maison.", 130, 134)]}
    html = app(tmp_path, "setPanelTab('best'); await wait(); return $('best-list').innerHTML;", twice)
    first = html.split('class="bw"')[1]
    assert '<mark class="rec-w1">grenier</mark>.' in first and "×2" in first
    assert "×" not in html.split('class="bw"')[2], "once goes without saying"


def test_the_meanings_are_asked_for_a_few_at_a_time_and_once(tmp_path):
    got = app(tmp_path, f"""setPanelTab('best'); await wait(); setPanelTab('subs'); setPanelTab('best'); await wait();
      return [at('{BRIEF}').map((b) => b.words.length), at('{BRIEF}')[0].words[0]];""")
    assert got == [[5, 5, 2], {"segment_index": 0, "seg_start": 0, "selection": "grenier", "lemma": "grenier"}]
    # the fake page doesn't see what is put in a row that is already there
    assert "es 0" in app(tmp_path, "setPanelTab('best'); await wait(); renderBest(); return $('best-list').innerHTML;")


def test_nothing_is_asked_for_until_the_list_is_seen(tmp_path):
    assert app(tmp_path, "return posts.length;") == 0


def test_the_german_noun_goes_with_its_article(tmp_path):
    html = app(tmp_path, "setPanelTab('best'); await wait(); renderBest(); return $('best-list').innerHTML;",
               **{f"POST {BRIEF}": {"words": [{"word": "der <Handschuh>", "es": "el guante"}]}})
    assert "der &lt;Handschuh&gt;" in html


def test_what_has_a_card_is_not_there(tmp_path):
    assert app(tmp_path, "setPanelTab('best'); await wait(); return rows();",
               **{HAVE: {"job_id": None, "words": ["grenier", "ville"]}}) == [w for w in WORDS if w not in ("grenier", "ville")]


def test_i_know_it_takes_it_off_and_ticks_no_other(tmp_path):
    got = app(tmp_path, f"""setPanelTab('best'); await wait(); await bestKnown('lampe');
      return [rows().includes('lampe'), ticked(), at('{STATE}')];""", **{f"POST {STATE}": {"ok": True, "lemma": "lampe", "status": "known"}})
    assert got == [False, 9, [{"lemma": "lampe", "status": "known"}]]


def test_all_none_and_one_by_one(tmp_path):
    got = app(tmp_path, """setPanelTab('best'); await wait(); const n = [];
      bestAll(true); n.push(ticked()); bestAll(false); n.push(ticked()); bestTick('tapis', true);
      updateComp(); n.push(ticked()); return n;""")
    assert got == [12, 0, 1], "and it stays when the list is painted again"


def test_the_line_goes_to_its_moment(tmp_path):
    """Also with the subtitles moved."""
    late = {**CLIP, "sub_offset": 5}
    got = app(tmp_path, "setPanelTab('best'); await wait(); bestGo('tapis'); return [V.currentTime, CUR];", late)
    assert got == [pytest.approx(25.01), 2]


def test_with_nothing_to_offer_it_says_why(tmp_path):
    says = "setPanelTab('best'); await wait(); return [$('best-empty').textContent, $('best-empty').hidden, $('best-head').hidden];"
    hard = {**CLIP, "word_statuses": {}, "transcript": [_line("Le grenier avec lampe et tapis.")]}
    few = app(tmp_path, says, hard)
    over = app(tmp_path, says, {**CLIP, "word_statuses": KNOWN | dict.fromkeys(WORDS, "known")})
    assert "one or two" in few[0] and few[1:] == [False, True]
    assert "already" in over[0]


# ---------- when the film ends ----------

NOTE = "const note = () => ($('best-note').hidden ? '' : $('bn-go').textContent);\n"


def test_at_the_end_a_notice_offers_them(tmp_path):
    got = app(tmp_path, NOTE + """const got = [];
      for (const [t, dur, ended] of [[50, 120], [113.8, 120], [115, 120], [60, 120], [116, 120], [120, 120, true]]) {
        film(t, dur, ended); await wait(); got.push(note()); }
      $('bn-go').onclick(); return [got, note(), PANEL_MODE, columnShown()];""")
    n = "12 words to save"
    assert got == [["", "", n, "", n, n], "", "best", True], "after the last line, and gone when going back"


def test_closed_it_does_not_come_back(tmp_path):
    assert app(tmp_path, NOTE + """film(116); await wait(); $('bn-close').onclick();
      film(50); film(117); await wait(); return note();""") == ""


def test_no_notice_when_it_makes_no_sense(tmp_path):
    ends = NOTE + "film(116, DUR); await wait(); return note();"
    assert app(tmp_path, ends.replace("DUR", "5400")) == "", "the lines end long before the film: they aren't all there"
    assert app(tmp_path, ends.replace("DUR", "120"), {**CLIP, "word_statuses": KNOWN | dict.fromkeys(WORDS, "known")}) == ""
    assert app(tmp_path, NOTE + "LIVE = { sid: 'A' }; film(116); await wait(); return note();") == "", "still being transcribed"
    assert app(tmp_path, NOTE + "setPanelTab('best'); await wait(); film(116); await wait(); return note();") == "", "it is on view"


def test_over_a_page_too(tmp_path):
    got = page(tmp_path, MINE + NOTE + """await start(); await embedShow('A'); await wait();
      V.onState({ t: 119.8, paused: false, dur: 120, rate: 1 }); bestEnd(); await wait(); const a = note();
      $('bn-go').onclick(); await wait(); return [a, PANEL_MODE, $('side-panel').hidden, EMBED_ZONES.includes('best-note')];""",
               session={**CLIP, "source_type": "asbplayer"}, **{HAVE: {"job_id": None, "words": []}, f"POST {BRIEF}": {"words": []}})
    assert got == ["12 words to save", "best", False, True]

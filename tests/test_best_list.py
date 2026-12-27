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


# ---------- the cards of the ticked ones ----------

JOB = """
  // the job as the server tells it, one answer each time it is asked; what waits doesn't
  let told = [], asks = 0; const real = fetch;
  let tell = () => Promise.resolve(told.length > 1 ? told.shift() : told[0]);
  fetch = (u, o) => (String(u).startsWith('/api/jobs/J') ? (asks++, tell().then((j) => ({ ok: true, status: 200, json: async () => j }))) : real(u, o));
  setTimeout = (f) => { Promise.resolve().then(f); return 0; };
  const made = (w, more) => ({ lemma: w, word: w, lema: w, status: 'learning', voice: true, queued: false, ...more });
  const job = (n, total, result, status = 'running') => ({ status, key: 'job.cards', args: [n, total], progress: n / total, result });
  refreshAnki = () => {}; const toasts = () => ($('toast').textContent ? [$('toast').textContent, $('toast').className] : []);
  const says = () => $('best-says').textContent;
"""
MAKE = f"POST {HAVE}"


def _made(tmp_path, code, session=CLIP, **answers):
    return app(tmp_path, JOB + "setPanelTab('best'); await wait(); posts.length = 0;\n" + code, session,
               **{MAKE: {"job_id": "J"}, f"POST {HAVE}/J/stop": {"ok": True}, **answers})


def test_the_button_says_how_many(tmp_path):
    got = _made(tmp_path, """const b = () => [$('best-make').textContent, $('best-make').disabled]; const n = [b()];
      bestAll(false); n.push(b()); bestTick('lampe', true); n.push(b()); return n;""")
    assert got == [["Make 10 cards", False], ["Make cards", True], ["Make 1 card", False]]


def test_one_job_with_the_ticked_words_and_the_time_of_the_film(tmp_path):
    got = _made(tmp_path, f"""told = [job(1, 2, null), job(2, 2, {{ total: 2, made: [made('grenier')], missed: [], stopped: false }}),
        job(2, 2, {{ total: 2, made: [made('grenier'), made('lampe')], missed: [], stopped: false }}, 'done')];
      bestAll(false); bestTick('grenier', true); bestTick('lampe', true);
      bestMake(); bestMake(); await wait();
      return [at('{HAVE}'), rows().slice(0, 2), says(), toasts(), STATUS.grenier, $('best-make').disabled];""",
                {**CLIP, "sub_offset": 5, "sub_rate": 1.05})
    ask = [{"segment_index": i, "seg_start": 10 * i, "selection": WORDS[i], "lemma": WORDS[i]} for i in (0, 1)]
    assert got == [[{"session_id": "A", "words": ask, "offset": 5, "rate": 1.05}], ["tapis", "porte"], "2 cards made.", [], "learning",
                   True], "and no other word is ticked for a second go"


def test_while_it_works_it_says_so_and_can_be_stopped(tmp_path):
    got = _made(tmp_path, f"""told = [job(3, 10, {{ total: 10, made: [made('grenier'), made('lampe')], missed: [], stopped: false }})];
      let go; const first = tell; tell = () => (asks > 1 ? new Promise((r) => {{ go = r; }}) : first());
      bestMake(); await wait();
      const during = [$('best-now').textContent, $('best-make').hidden, $('best-job').hidden, rows().length, ticked(),
        $('best-list').innerHTML.split('disabled').length - 1];
      await bestStop(); const stopping = [$('best-stop').disabled, at('{HAVE}/J/stop').length];
      go(job(3, 10, {{ total: 10, made: ['grenier', 'lampe', 'tapis'].map((w) => made(w)), missed: [], stopped: true }}, 'done')); await wait();
      return [during, stopping, says(), ticked(), $('best-make').hidden];""")
    assert got[0] == ["Making cards: 3 of 10", True, False, 10, 8, 16], "what was sent can't be changed any more"
    assert got[1:] == [[True, 1], "Stopped. 3 cards made.", 7, False], "the rest are still ticked, to go on"


def test_at_the_end_it_says_which_were_not_made(tmp_path):
    got = _made(tmp_path, """told = [job(5, 5, { total: 5, stopped: false, made: [made('grenier', { voice: false }), made('lampe', { queued: true })],
        missed: [{ lemma: 'tapis', word: 'tapis', why: 'failed' }, { lemma: 'porte', word: 'porte', why: 'dup' }, { lemma: 'table', word: 'table', why: 'gone' }] }, 'done')];
      await bestMake(); return [says(), rows().slice(0, 2), bestPicked().slice(0, 2).map((r) => r.lemma)];""")
    assert got[0] == ("2 cards made. They will go to Anki when you open it. Without voice: grenier. "
                      "Could not be made: tapis, table. Already had a card: porte.")
    assert got[1:] == [["tapis", "table"], ["tapis", "table"]], "the ones that failed can be tried again"


def test_with_the_list_closed_a_notice_says_it(tmp_path):
    done = "told = [job(1, 1, { total: 1, made: [made('grenier')], missed: [], stopped: false }, 'done')];"
    assert _made(tmp_path, done + "const p = bestMake(); hideColumn(); $('side-panel').hidden = true; await p; return toasts();") == ["1 card made.", "ok"]


def test_when_it_can_not_start_or_is_lost(tmp_path):
    got = _made(tmp_path, "await bestMake(); return [says() !== '', BEST_JOB, ticked()];", **{MAKE: {"error": "x"}})
    assert got == [True, None, 10]
    got = _made(tmp_path, "told = [{ error: 'not found' }]; await bestMake(); return [says(), BEST_JOB];")
    assert got[0] and got[1] is None


def test_the_page_reloaded_finds_the_job(tmp_path):
    got = app(tmp_path, JOB + """told = [job(4, 4, { total: 4, made: [made('grenier')], missed: [], stopped: false }, 'done')];
      setPanelTab('best'); await wait(); return [asks, says(), rows()[0]];""", **{HAVE: {"job_id": "J", "words": []}})
    assert got == [1, "1 card made.", "lampe"]

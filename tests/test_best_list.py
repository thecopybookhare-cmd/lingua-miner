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


NOTE = "const note = () => ($('best-note').hidden ? '' : $('bn-go').textContent);\n"


def test_with_nothing_to_offer_it_says_why(tmp_path):
    says = "setPanelTab('best'); await wait(); return [$('best-empty').textContent, $('best-empty').hidden, $('best-head').hidden];"
    over = app(tmp_path, says, {**CLIP, "word_statuses": KNOWN | dict.fromkeys(WORDS, "known")})
    assert "already" in over[0] and over[1:] == [False, True]


HARD = _line("Le grenier avec lampe et tapis.", 110, 114)


def test_a_beginner_chooses_from_harder_lines(tmp_path):
    """They come after the others, said to be so, and nobody ticked them."""
    code = """setPanelTab('best'); await wait(); const html = $('best-list').innerHTML;
      const got = [rows(), ticked(), html.split('class="bw-few"').map((x) => x.split('class="bw"').length - 1), $('best-make').textContent];
      const last = html.split('class="bw"').pop();
      bestAll(true); got.push(ticked()); film(116); return [got, last, html];"""
    got, last, html = app(tmp_path, code, {**CLIP, "transcript": [_line("Je et la maison avec porte.", 0, 4), HARD]})
    assert got == [["porte", "grenier", "lampe", "tapis"], 1, [1, 3], "Make 1 card", 4]
    assert "several new words" in html
    assert '<mark class="new">tapis</mark>' in last, "blue is for one of two"
    only = app(tmp_path, code, {**CLIP, "transcript": [HARD]})[0]
    assert only == [["grenier", "lampe", "tapis"], 0, [0, 3], "Make cards", 3]
    assert "bw-few" not in app(tmp_path, code)[2]


def test_the_notice_counts_those_too(tmp_path):
    assert app(tmp_path, NOTE + "film(116); await wait(); return note();", {**CLIP, "transcript": [HARD]}) == "3 words to save"


# ---------- when the film ends ----------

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
    ends = """await start(); await embedShow('A'); await wait();
      V.onState({ t: DUR - 0.1, paused: false, dur: DUR, rate: 1 }); bestEnd(); await wait(); return note();"""
    for dur, says in ((114, "12 words to save"), (15, "")):      # the last line ends with the film; and an ad
        assert page(tmp_path, MINE + NOTE + ends.replace("DUR", str(dur)), session={**CLIP, "source_type": "asbplayer"},
                    **{HAVE: {"job_id": None, "words": []}}) == says


# ---------- the cards of the ticked ones ----------

JOB = """
  // the job as the server tells it, one answer each time it is asked; what waits doesn't
  let told = [], asks = 0; const real = fetch;
  let tell = () => Promise.resolve(told.length > 1 ? told.shift() : told[0]);
  fetch = (u, o) => (String(u).startsWith('/api/jobs/J') ? (asks++, tell().then((j) => ({ ok: true, status: 200, json: async () => j }))) : real(u, o));
  const made = (w, more) => ({ lemma: w, word: w, lema: w, status: 'learning', voice: true, queued: false, ...more });
  const job = (n, total, result, status = 'running') => ({ status, key: 'job.cards', args: [n, total], progress: n / total, result });
  refreshAnki = () => {}; const toasts = () => ($('toast').textContent ? [$('toast').textContent, $('toast').className] : []);
  const says = () => $('best-says').textContent;
"""
# Nothing waits, and nothing gets tired of waiting. Once the page is open: starting, it tries again and again
FAST = "setTimeout = (f, ms) => { if (ms < 5000) Promise.resolve().then(f); return 0; };\n"
MAKE = f"POST {HAVE}"


def _made(tmp_path, code, session=CLIP, **answers):
    return app(tmp_path, JOB + FAST + "setPanelTab('best'); await wait(); posts.length = 0;\n" + code, session,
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
                      "You can record them again in Statistics. "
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
    got = app(tmp_path, JOB + FAST + """told = [job(4, 4, { total: 4, made: [made('grenier')], missed: [], stopped: false }, 'done')];
      setPanelTab('best'); await wait(); return [asks, says(), rows()[0]];""", **{HAVE: {"job_id": "J", "words": []}})
    assert got == [1, "1 card made.", "lampe"]


# ---------- over a page: each line is played again ----------

SITE = JOB + """
  FormData = class { constructor() { this.d = {}; } append(k, v) { this.d[k] = v; } };
  // the page: its film does what it is told, and the extension records
  const site = { t: 100, paused: false }, cards = [], seen = []; let REC = () => ({ from: 0.2, until: 4.2 }), CARD = () => ({});
  const state = () => V.onState({ ...site, dur: 120, rate: 1 });
  window.parent = { postMessage: (m) => { sent.push(m);
    if (m.op === 'seek') site.t = m.t; else if (m.op === 'pause' || m.op === 'play') site.paused = m.op === 'pause';
    else if (m.op === 'record') { site.t = m.end; seen.push([$('side-panel').hidden, embedKnows()]);
      Promise.resolve().then(() => { state(); NF_RECORDING.done(REC(m)); }); return; } else return;
    state(); } };
  const net = fetch; fetch = (u, o) => { const ok = (j) => Promise.resolve({ ok: true, status: 200, json: async () => j });
    if (u === '/api/streaming/clip') return ok({ segment_index: +o.body.d.segment_index, audio_file: 'a.webm', image_file: 'a.webp' });
    if (u !== '/api/cards/mine') return net(u, o);
    const b = JSON.parse(o.body); cards.push(b);
    return ok({ lema: b.selection, paraula: b.selection, word_status: 'learning', sent_now: true, voice: !!SEGS[b.segment_index].audio_file, ...CARD(b) }); };
  const recorded = () => sent.filter((m) => m.op === 'record').map((m) => m.start);
  const pick = (...l) => { bestAll(false); for (const x of l) bestTick(x, true); };
  await start(); await embedShow('A'); await wait(); EMBED_FILM.at = 0; state(); showColumn(); setPanelTab('best'); await wait(); sent.length = 0;
""" + FAST
SHOW = {**CLIP, "source_type": "asbplayer"}


def over(tmp_path, code, session=SHOW, **answers):
    return page(tmp_path, MINE + SITE + code, session=session, **{
        HAVE: {"job_id": None, "words": []}, f"POST {BRIEF}": {"words": []}, **answers})


def test_over_a_page_it_says_first_what_it_takes(tmp_path):
    got = over(tmp_path, """const look = () => [$('best-warn').hidden, $('best-tells').textContent, $('best-make').hidden];
      pick('grenier', 'lampe', 'tapis'); const n = [look()]; await bestMake(); n.push(look());
      bestAll(true); n.push(look()); $('best-cancel').onclick(); n.push(look()); return [n, sent, cards, BEST_JOB];""")
    (before, asked, more, after), sent, cards, job = got
    assert before[0] is True and before[2] is False
    assert asked == [False, "Every line has to be played again: about 30 seconds. Don't touch the video.", True]
    assert "about 2 minutes" in more[1], "it goes with what is ticked"
    assert after[0] is True and after[2] is False
    assert (sent, cards, job) == ([], [], None), "nothing moves until they say so"


def test_over_a_page_each_line_is_recorded_and_the_film_goes_back(tmp_path):
    late = {**SHOW, "sub_offset": 2}
    got = over(tmp_path, """pick('grenier', 'tapis'); await bestMake(); await bestMake(true);
      return [recorded(), cards, seen, [site.t, site.paused], $('side-panel').hidden, says(), MINING, $('best-tape').hidden];""", late)
    assert got[0] == [2, 22]
    assert got[1] == [{"session_id": "A", "segment_index": i, "seg_start": 10 * i, "selection": WORDS[i], "paraula_es": "",
                       "offset": 2, "rate": 1, "replay": False, "kind": "word"} for i in (0, 2)]
    assert got[2] == [[True, False]] * 2, "with the column away, and the place of a line isn't that of the film"
    assert got[3] == [pytest.approx(100, abs=0.5), False], "where it was, and playing"
    assert got[4:] == [False, "2 cards made.", 0, True]


def test_over_a_page_it_leaves_the_dictation_first(tmp_path):
    """Both move the film line by line: the one that was on would take it back to its own."""
    got = over(tmp_path, """document.hasFocus = () => false; startDict(); const on = !!DICT; site.t = 100; state(); sent.length = 0;
      pick('grenier', 'tapis'); await bestMake(true); return [on, DICT, recorded(), says(), $('dict-box').hidden];""")
    assert got == [True, None, [0, 20], "2 cards made.", True]


def test_over_a_page_a_paused_film_stays_paused(tmp_path):
    got = over(tmp_path, "site.paused = true; state(); pick('grenier'); await bestMake(true); return [site.t, site.paused];")
    assert got == [100, True]
    # it had ended: not at the very end, where the page would go on to the next one
    got = over(tmp_path, "site.paused = true; site.t = 120; state(); pick('grenier'); await bestMake(true); return [site.t, site.paused];")
    assert got == [118, True]


def test_over_a_page_two_words_of_a_line_are_recorded_once(tmp_path):
    two = {**SHOW, "transcript": [_line("Je et la grenier avec lampe.", 0, 4)]}
    assert over(tmp_path, "await bestMake(true); return [recorded().length, cards.length];", two) == [1, 2]


def test_over_a_page_what_was_recorded_asks_nothing(tmp_path):
    have = {**SHOW, "transcript": [{**SEGS[0], "audio_file": "x.webm"}, *SEGS[1:]]}
    got = over(tmp_path, "pick('grenier'); await bestMake(); return [sent.filter((m) => m.type === 'cmd'), cards.length, says()];", have)
    assert got == [[], 1, "1 card made."]


def test_over_a_page_without_leave_to_record_it_is_asked_once(tmp_path):
    got = over(tmp_path, """REC = () => ({ error: 'not-allowed' }); pick('grenier', 'lampe', 'tapis'); await bestMake(true);
      return [recorded().length, cards.length, says()];""")
    assert got[:2] == [1, 3], "the cards are made as one by hand would be"
    assert "3 cards made. Without voice: grenier, lampe, tapis." in got[2]


def test_over_a_page_one_that_fails_does_not_stop_the_rest(tmp_path):
    pick = "pick('grenier', 'lampe', 'tapis', 'porte', 'table'); await bestMake(true); return [recorded(), cards.length];"
    assert over(tmp_path, "REC = (m) => (m.start === 10 ? { error: 'slow' } : { from: 0, until: 4 });" + pick) == [[0, 10, 20, 30, 40], 5]
    assert over(tmp_path, "REC = (m) => (m.start >= 10 ? { error: 'slow' } : { from: 0, until: 4 });" + pick) == [[0, 10, 20], 5]
    got = over(tmp_path, "CARD = (b) => (b.segment_index ? {} : { error: 'x' }); pick('grenier', 'lampe'); await bestMake(true); return [says(), ticked()];")
    assert got == ["1 card made. Could not be made: grenier.", 1]


def test_over_a_page_it_can_be_stopped(tmp_path):
    got = over(tmp_path, """REC = () => { bestStop(); return { from: 0, until: 4 }; }; pick('grenier', 'lampe', 'tapis'); await bestMake(true);
      return [recorded().length, cards.length, says(), site.t, ticked()];""")
    assert got == [1, 1, "Stopped. 1 card made.", pytest.approx(100, abs=0.5), 2]


def test_over_a_page_another_episode_ends_it(tmp_path):
    got = over(tmp_path, """REC = () => { EMBED_EP = 'e2'; site.t = 3; return { from: 0, until: 4 }; }; pick('grenier', 'lampe'); await bestMake(true);
      return [recorded().length, cards.length, site.t, BEST_JOB, MINING, $('best-tape').hidden];""")
    assert got == [1, 0, 3, None, 0, True], "that film isn't here any more: the new one isn't moved"

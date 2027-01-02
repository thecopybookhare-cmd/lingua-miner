"""The notice that the lines are in another language than the one studied
(static/other-language.js): in the app's player, in its reader and over a page."""
import json
import shutil

import pytest

from tests.fakebrowser import ROOT, run_page
from tests.test_embed_web import START

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

LINES = [{"start": 1.0, "end": 2.0, "text": "Il pleut encore.", "tokens": [], "para": 0, "text_es": "nonsense"},
         {"start": 3.0, "end": 4.0, "text": "On rentre ?", "tokens": [], "para": 1}]
FILM = {"id": "A", "title": "Film", "source_type": "local", "srt_source": "srt", "model_size": "-", "media_url": "/media-file/A",
        "transcript": LINES, "word_statuses": {"rain": "known"}, "duration_secs": 5400, "resume_pos": 0, "language": "en",
        "seems": "fr", "whisper_done": "[]", "live_job": None, "kept": False}
SETTINGS = {"language": "en", "languages": [{"code": "en", "name": "English"}, {"code": "fr", "name": "French"}], "ui_lang": "es",
            "whisper_models": ["small", "large-v3"], "default_whisper": "small", "base_language_effective": "es"}
READY = {"checks": {"translator": True, "dictionary": True, "forms": True, "spacy": True, "anki": True, "ffmpeg": True},
         "has_sessions": True, "has_cards": True}

# a small server: it remembers the language
MORE = """
  let FAIL = false, SAME = false, STOPPING = 0;
  const now = { ...FILM }, settings = { ...MINE }, asks = [], opened = [], played = [], guides = [];
  const inner = fetch, json = (x) => Promise.resolve({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(x)) });
  fetch = (u, o) => {
    const path = String(u).split('?')[0], post = o?.method === 'POST', body = post && o.body ? JSON.parse(o.body) : null;
    asks.push((post ? 'POST ' : '') + path);
    if (path === '/api/settings' && !post) return json(settings);
    if (path === '/api/sessions/A') return json(now);
    if (path === '/api/sessions/A/language') {
      posts.push([path, body]);
      if (FAIL) return json({ error: 'x', error_key: 'err.net' });
      if (body.language !== now.language) Object.assign(now, { word_statuses: { pluie: 'learning' }, transcript: now.transcript.map(({ text_es, ...x }) => x) });
      settings.language = now.language = body.language;
      if (!SAME) now.seems = '';
      return json({ ok: true });
    }
    if (path === '/api/sessions/A/transcribe') {
      posts.push([path, body]);
      return json(STOPPING-- > 0 ? { error: 'x', error_key: 'err.transcribe_stopping' } : { job_id: 'J2' });
    }
    return inner(u, o);
  };
  setVideoSrc = async (u) => { opened.push(u); };
  V.pause = () => played.push('pause'); V.play = () => played.push('play');
  openGuide = async (s) => { guides.push(s); };
  let LAST = null, PUT = [];
  $('toast').appendChild = (b) => { LAST = b; };
  const told = () => ($('toast').hidden ? [] : [$('toast').className, $('toast').textContent]);
  for (const id of ['video-wrap', 'reader-page']) $(id).before = (b) => PUT.push([id, b.id]);
  const notice = () => ($('other-lang').hidden ? '' : $('ol-text').textContent);
  // the wait between two tries; the rest of the timers don't matter here
  const later = setTimeout; setTimeout = (f, ms, ...a) => (ms === 2000 ? (Promise.resolve().then(f), 0) : later(f, ms, ...a));
  window.scrollTo = () => {};
  const press = async (id) => { await $(id).onclick(); await wait(); };
  const show = async () => { await openSession('A'); await wait(); };
"""


def page(tmp_path, code, *, embed="", film=None, **responses):
    answers = {"/api/settings": SETTINGS, "/api/setup-status": READY, "/api/sessions/A/tracks": {"tracks": [], "pictures": False},
               "/api/streaming/session": {"session_id": None, "own": False}, "POST /api/streaming/open": {"session_id": "A"},
               "POST /api/streaming/title": {"ok": True}, "/api/cards/batch": {}} | responses
    setup = START + f"const FILM = {json.dumps({**FILM, **(film or {})})}, MINE = {json.dumps(SETTINGS)};\n" + MORE
    r = run_page(tmp_path, [{"eval": setup + code}], search=f"?embed={embed}&ticket=t" if embed else "", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


SAYS = "Estos subtítulos parecen estar en francés, y estás estudiando inglés."


# ---------- in the app's player ----------

def test_it_says_which_language_and_offers_to_change(tmp_path):
    got = page(tmp_path, "await show(); return [notice(), $('ol-move').textContent, played, PUT];")
    assert got == [SAYS, "Pasar el vídeo a francés", [], [["video-wrap", "other-lang"]]]


def test_nothing_is_said_when_all_is_well(tmp_path):
    assert page(tmp_path, "await show(); return notice();", film={"seems": ""}) == ""


def test_left_as_it_is_it_goes_away_and_does_not_come_back(tmp_path):
    """Also if an answer that was on its way still says it."""
    got = page(tmp_path, """SAME = true; await show(); await press('ol-leave'); const a = notice();
      await refreshTranscript(); const b = notice(); await show();
      return [a, b, notice(), at('/api/sessions/A/language'), SETTINGS.language, told()];""")
    assert got == ["", "", "", [{"language": "en"}], "en", []]


def test_the_video_changes_to_it_without_stopping(tmp_path):
    got = page(tmp_path, """await show(); const before = [ES_CACHE[0], opened.length];
      await press('ol-move');
      return { before, after: [ES_CACHE[0], opened.length], posts: at('/api/sessions/A/language'), lang: [SETTINGS.language, SESSION.language],
        notice: notice(), status: STATUS, played, guides, told: told(), lines: SEGS.length, library: asks.includes('/api/sessions') };""")
    assert got["before"] == ["nonsense", 1]
    assert got["after"] == [None, 1], "its translations go, and the video isn't loaded again"
    assert got["posts"] == [{"language": "fr"}]
    assert got["lang"] == ["fr", "fr"] and got["notice"] == "" and got["status"] == {"pluie": "learning"}
    assert got["played"] == [] and got["guides"] == [] and got["lines"] == 2 and got["library"]
    assert got["told"] == ["ok", "Hecho: ahora estás estudiando francés."]


def test_while_it_changes_it_is_said_and_cannot_be_pressed_twice(tmp_path):
    got = page(tmp_path, """await show(); const going = $('ol-move').onclick();
      const during = [notice(), $('ol-move').disabled, $('ol-leave').disabled];
      await going; await wait();
      return [during, $('ol-move').disabled, $('ol-leave').disabled];""")
    assert got == [["Pasando el vídeo a francés…", True, True], False, False]


def test_without_its_dictionaries_it_goes_where_the_language_menu_goes(tmp_path):
    missing = {**READY, "checks": {**READY["checks"], "dictionary": False}}
    got = page(tmp_path, "await show(); await press('ol-move'); return [guides, told()];", **{"/api/setup-status": missing})
    assert got == [["lang"], []]


def test_if_it_cannot_be_done_it_stays(tmp_path):
    got = page(tmp_path, """FAIL = true; await show(); await press('ol-move');
      return [notice(), $('ol-move').disabled, told()[0], SETTINGS.language, guides];""")
    assert got == [SAYS, False, "err", "en", []]


def test_lines_arriving_in_pieces(tmp_path):
    """Before there are enough it isn't known, and later ones can say otherwise."""
    got = page(tmp_path, """now.seems = ''; await show(); const a = notice();
      now.seems = 'fr'; await refreshTranscript(); const b = notice();
      now.seems = ''; await refreshTranscript();
      return [a, b, notice()];""")
    assert got == ["", SAYS, ""]


def test_what_is_being_transcribed_goes_on_in_its_language(tmp_path):
    """The window under way has to finish first."""
    got = page(tmp_path, """const followed = []; followLive = async (sid, jid) => { followed.push([sid, jid]); LIVE = { sid, jid }; };
      await show(); STOPPING = 2; await press('ol-move'); await wait();
      return [posts.filter((p) => p[0].endsWith('/transcribe')).map((p) => p[1].model), followed];""",
               film={"srt_source": "whisper", "model_size": "large-v3", "live_job": "J1"})
    assert got == [["large-v3"] * 3, [["A", "J1"], ["A", "J2"]]]


def test_a_video_just_brought_in_says_this_before_the_rest(tmp_path):
    got = page(tmp_path, "await openNew('A'); await wait(); return [notice(), told()];")
    assert got == [SAYS, []]


def test_in_the_reader_it_goes_over_its_lines(tmp_path):
    """The lines of a film of Chrome, read in the app."""
    got = page(tmp_path, """renderReader = () => {}; await show(); const a = [notice(), PUT]; await press('ol-move');
      return [a, notice(), SESSION.language, opened];""", film={"source_type": "asbplayer", "srt_source": "web"})
    assert got == [[SAYS, [["reader-page", "other-lang"]]], "", "fr", []]


# ---------- over a page ----------

WEB = {"source_type": "asbplayer", "srt_source": "web"}
OPENED = """await start(); embedReport(); embedSubs({ type: 'subs', id: 'e1', lang: 'en', state: 'ok', format: 'vtt', text: 'x', partial: true });
  await wait(); webClose();
"""
WANTS = "sent.filter((m) => m.type === 'want').map((m) => m.lang)"


def test_over_a_page_it_is_said_too(tmp_path):
    got = page(tmp_path, OPENED + "return [notice(), EMBED_ZONES.includes('other-lang'), played, sent.some((m) => m.op === 'pause')];",
               embed="web", film=WEB)
    assert got == [SAYS, True, [], False]


def test_over_a_page_its_lines_go_on_arriving(tmp_path):
    """The page calls them English: they are still asked for by that name, and saved as French."""
    got = page(tmp_path, OPENED + """await press('ol-move'); embedReport();
      embedSubs({ type: 'subs', id: 'e1', lang: 'en', state: 'ok', format: 'vtt', text: 'x and more', partial: true }); await wait();
      return [""" + WANTS + """, at('/api/streaming/open').map((b) => [b.lang, b.text]), SETTINGS.language, guides];""",
               embed="web", film=WEB)
    assert got == [["en"], [["en", "x"], ["fr", "x and more"]], "fr", []]


def test_the_next_episode_is_asked_for_in_the_new_language(tmp_path):
    got = page(tmp_path, OPENED + """await press('ol-move'); embedReport(); now.seems = 'fr'; await refreshTranscript();
      embedEpisode({ id: 'e2', title: 'Two', page: 'https://ok.example/2', duration: 60 }); embedReport();
      return [""" + WANTS + ", $('other-lang').hidden];", embed="web", film=WEB)
    assert got == [["en", "fr"], True]


def test_with_a_file_of_ones_own_the_page_is_asked_for_the_right_ones(tmp_path):
    got = page(tmp_path, OPENED + "await press('ol-move'); embedReport(); return " + WANTS + ";",
               embed="web", film={**WEB, "srt_source": "srt"})
    assert got == ["en", "fr"]


def test_opened_another_day_it_remembers_what_the_page_calls_them(tmp_path):
    """What the page answered to the first question, in French, doesn't count."""
    got = page(tmp_path, """settings.language = SETTINGS.language = now.language = 'fr'; now.seems = '';
      embedReport(); await start(); embedSubs({ type: 'subs', id: 'e1', lang: 'fr', state: 'none' }); await wait();
      const reading = [asked(), $('embed-note').hidden];
      embedSubs({ type: 'subs', id: 'e1', lang: 'en', state: 'ok', format: 'vtt', text: 'x' }); await wait();
      return [""" + WANTS + """, reading, at('/api/streaming/open').map((b) => b.lang)];""", embed="web", film=WEB,
               **{"/api/streaming/session": {"session_id": "A", "own": False, "unfinished": "", "label": "en"}})
    assert got == [["fr", "en"], ["", False], ["fr"]]


def test_over_a_page_what_is_missing_is_downloaded_from_there(tmp_path):
    missing = {**READY, "checks": {**READY["checks"], "spacy": False}}
    got = page(tmp_path, OPENED + """await press('ol-move'); const a = [guides, told()[1], LAST.textContent];
      let got = 0; setupDownload = async () => { got++; }; const n = asks.length; await LAST.onclick(); await wait();
      return [a, got, asks.slice(n).includes('/api/sessions/A')];""", embed="web", film=WEB, **{"/api/setup-status": missing})
    assert got[0][0] == [] and "diccionarios" in got[0][1] and got[0][2] == "Descargar"
    assert got[1:] == [1, True], "and its words are split again"


def test_over_a_page_it_waits_for_its_turn():
    """They all go in the same corner: what the page is being asked comes first."""
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    rule = next(x for x in css.splitlines() if x.endswith("#other-lang { display: none; }") and x.startswith("body.embed:has"))
    for other in ("embed-note", "embed-ask", "embed-left", "sync-box", "best-note"):
        assert f"#{other}" in rule


def test_subtitles_in_your_own_language_are_not_what_you_study(tmp_path):
    """Spanish subtitles, for somebody who speaks Spanish: nobody wants to switch to them."""
    r = page(tmp_path, "await show(); const a = [notice(), $('ol-move').hidden]; now.seems = 'fr'; SESSION.seems = 'fr'; otherLanguage(); "
                       "return [...a, notice(), $('ol-move').hidden];", film={"seems": "es"})
    assert r == ["Estos subtítulos están en español, y estás estudiando inglés. Elige otros subtítulos, o transcribe el vídeo.", True,
                 "Estos subtítulos parecen estar en francés, y estás estudiando inglés.", False]

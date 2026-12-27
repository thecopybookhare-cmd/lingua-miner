"""The overlay over any other page (?embed=web, static/embed-web.js): the page's
subtitles, a file of one's own, or the video opened in LinguaMiner."""
import base64
import shutil
from pathlib import Path

import pytest

from tests.fakebrowser import run_page

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

LINE = {"start": 10, "end": 12, "text": "Avui plou.", "tokens": [], "para": 0}
SESSION = {"id": "A", "title": "Uno", "source_type": "asbplayer", "srt_source": "web",
           "transcript": [LINE], "word_statuses": {}, "duration_secs": 60, "resume_pos": 0}
SETTINGS = {"language": "ca", "languages": [{"code": "ca", "name": "Catalan"}], "ui_lang": "en"}
PAGE = "https://ok.example/videoembed/1"

START = """
  let MUTE = false;
  const sent = [], posts = [], tabs = []; EMBED_ORIGIN = 'x'; window.parent = { postMessage: (m) => { sent.push(m);
    if (m.type === 'want-media' && !MUTE) webMedia({ id: EMBED_EP, media: ['https://cdn.example/a.m3u8?k=secret'] }); } };
  const f = fetch; fetch = (u, o) => { if (o && o.method === 'POST') posts.push([String(u), typeof o.body === 'string' ? JSON.parse(o.body) : '']); return f(u, o); };
  window.open = (u) => { tabs.push(u); return {}; };
  getComputedStyle = () => ({ display: 'none', visibility: 'hidden' });
  EMBED_CAN = new Set(['subs', 'record']);
  const wait = async () => { for (let i = 0; i < 300; i++) await null; await new Promise((r) => setImmediate(r)); };
  setImmediate = (r) => Promise.resolve().then(r);
  const asked = () => ($('embed-ask').hidden ? '' : $('ea-text').textContent);
  const offers = () => ($('embed-ask').hidden ? [] : webOptions().map((o) => o.id));
  const run = async (id) => { await webOptions().find((o) => o.id === id).run(); await wait(); };
  const subs = async (state, more) => { embedSubs({ type: 'subs', id: 'e1', lang: 'ca', state, ...more }); await wait(); };
  const at = (url, last) => posts.filter((p) => p[0] === url).map((p) => p[1]);
  const start = async (more) => { embedEpisode({ id: 'e1', title: 'Film', page: 'PAGE', duration: 5400, locked: false, ...more }); await wait(); };
""".replace("PAGE", PAGE)


def page(tmp_path, code, **responses):
    answers = {"/api/settings": SETTINGS, "/api/sessions/A": SESSION,
               "/api/streaming/session": {"session_id": None, "own": False},
               "POST /api/streaming/open": {"session_id": "A"}, "POST /api/streaming/film": {"session_id": "A"},
               "POST /api/streaming/title": {"ok": True},
               "POST /api/streaming/link": {"id": "L1", "window": "shown"}}
    answers.update({k.replace("__", " ").replace("_S_", "/"): v for k, v in responses.items()})
    r = run_page(tmp_path, [{"eval": START + code}], search="?embed=web&ticket=t", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


def test_the_subtitles_of_the_page_open_the_video(tmp_path):
    got = page(tmp_path, """await start(); const reading = $('embed-note').textContent;
      await subs('ok', { format: 'vtt', text: 'x' });
      return [reading, SEGS.map((s) => s.text), asked(), at('/api/streaming/open')[0], at('/api/asbplayer/open').length];""")
    reading, lines, asked, body, asb = got
    assert "ok.example" in reading
    assert (lines, asb) == (["Avui plou."], 0)
    assert "Which ones" in asked, "and it can be transcribed instead (test_which_lines.py)"
    assert body == {"site": "web", "episode": "e1", "title": "Film", "page": PAGE, "lang": "ca", "format": "vtt",
                    "text": "x", "own": False, "chosen": False, "partial": False, "duration": 5400}


def test_without_subtitles_it_says_what_can_be_done(tmp_path):
    got = page(tmp_path, "await start(); await subs('none'); return [asked(), offers(), posts.map((p) => p[0])];")
    assert "ok.example" in got[0] and "Catalan" in got[0]
    assert got[1] == ["transcribe", "open", "file"]
    assert not [p for p in got[2] if p.startswith("/api/streaming")], "looking at it creates nothing"


def test_it_says_which_other_languages_there_are(tmp_path):
    got = page(tmp_path, "await start(); await subs('none', { langs: ['en', 'es', '<b>'] }); return asked();")
    assert "English" in got and "Spanish" in got


def test_an_encrypted_video_is_not_opened_elsewhere(tmp_path):
    assert page(tmp_path, "await start({ locked: true }); await subs('none'); return offers();") == ["file"]
    # it can be known later, with the note already on screen
    got = page(tmp_path, """await start(); await subs('none');
      embedOnMessage({ source: window.parent, origin: 'x', data: { type: 'more', id: 'e1', page: 'PAGE', locked: true } });
      return offers();""".replace('PAGE', PAGE))
    assert got == ["file"]


def test_open_it_in_linguaminer(tmp_path):
    got = page(tmp_path, """await start(); await subs('none'); V._confirmed = false;
      await run('open'); return [at('/api/streaming/link'), tabs, sent.filter((m) => m.op === 'pause').length, asked()];""")
    assert got[:3] == [[{"url": PAGE}], [], 1]
    got = page(tmp_path, "await start(); await subs('none'); await run('open'); return [at('/api/streaming/link').length, tabs];",
               **{"POST__/api/streaming/link": {"id": "L1", "window": "none"}})
    assert got == [1, ["/#link=L1"]]


def test_it_is_asked_only_once_even_with_two_clicks(tmp_path):
    got = page(tmp_path, """await start(); await subs('none');
      const o = webOptions().find((x) => x.id === 'open'); o.run(); o.run(); await wait();
      return at('/api/streaming/link').length;""")
    assert got == 1


def test_ones_own_file(tmp_path):
    got = page(tmp_path, """await start(); await subs('none');
      await webFile('Film.ca.srt', new TextEncoder().encode('1\\n00:00:10,000 --> 00:00:12,000\\nAvui plou.').buffer); await wait();
      return [at('/api/streaming/open')[0], SEGS.length, asked()];""")
    assert got[0]["own"] is True and got[0]["format"] == "file"
    assert "Avui plou." in base64.b64decode(got[0]["text"]).decode()
    assert got[1:] == [1, ""]


def test_the_page_does_not_take_over_ones_own_file(tmp_path):
    got = page(tmp_path, """await start(); await subs('none');
      await webFile('a.srt', new TextEncoder().encode('x').buffer); await wait();
      await subs('ok', { format: 'vtt', text: 'of the page' }); return at('/api/streaming/open').length;""")
    assert got == 1
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'of the page' });
      return [at('/api/streaming/open').length, SEGS.length];""",
               **{"/api/streaming/session": {"session_id": "A", "own": True}})
    assert got == [0, 1], "of another day"


def test_a_file_that_is_not_subtitles_says_so(tmp_path):
    got = page(tmp_path, """await start(); await subs('none');
      await webFile('photo.jpg', new Uint8Array([1, 2]).buffer); await wait();
      return [at('/api/streaming/open').length, $('toast').textContent, offers()];""")
    assert got[0] == 0 and got[1] and got[2] == ["transcribe", "open", "file"]


def test_the_file_goes_to_the_app_as_it_is(tmp_path):
    """It reads it like one attached in its own window (subs.read_text), and not the page:
    two places guessing the encoding ended up guessing different things."""
    raw = bytes(range(256)) * 40
    got = page(tmp_path, f"""await start(); await subs('none');
      await webFile('a.srt', new Uint8Array({list(raw)}).buffer); await wait(); return at('/api/streaming/open')[0].text;""")
    assert base64.b64decode(got) == raw


def test_more_lines_of_the_same_page_replace_the_ones_there(tmp_path):
    """A page can give its subtitles in pieces."""
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x' });
      let opened = 0; const f2 = fetch; fetch = (u, o) => { if (String(u) === '/api/sessions/A') opened++; return f2(u, o); };
      await subs('ok', { format: 'vtt', text: 'x y' }); return opened;""")
    assert got == 1


def test_asbplayer_is_left_out_of_other_pages(tmp_path):
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x' });
      const p = nfCapture(0); await wait();
      NF_RECORDING.done({ error: 'not-allowed' }); await wait();
      const again = sent.filter((m) => m.op === 'record').map((m) => m.wait);
      if (NF_RECORDING) NF_RECORDING.done({ error: 'not-allowed' }); await p;
      return [again, at('/api/asbplayer/capture').length];""")
    assert got == [[True], 0]


def test_what_was_asked_for_only_goes_with_the_choice(tmp_path):
    """webFilm(): the session of a film without lines, for whoever transcribes it."""
    got = page(tmp_path, "await start(); await subs('none'); const before = sent.some((m) => m.type === 'want-media'), id = await webFilm(); return [before, id, at('/api/streaming/film')];")
    assert got == [False, "A", [{"episode": "e1", "title": "Film", "page": PAGE, "duration": 5400,
                          "media": ["https://cdn.example/a.m3u8?k=secret"]}]]


def test_an_extension_that_does_not_answer_does_not_stop_it(tmp_path):
    got = page(tmp_path, """await start(); await subs('none'); MUTE = true; const p = webFilm(); await wait();
      webMedia({ id: 'another', media: ['https://cdn.example/x.m3u8'] }); await wait(); const early = at('/api/streaming/film').length;
      WEB_ASKING.done([]); await p; return [early, at('/api/streaming/film')[0].media];""")
    assert got == [0, []]


# ---------- transcribing it here ----------

EMPTY = {**SESSION, "srt_source": "none", "transcript": [], "live_job": None}
HEARD = {"POST /api/sessions/A/transcribe": {"job_id": "j1"}, "/api/sessions/A": EMPTY}
# the job: what it says in each round. By default, it writes a line and ends
JOB = """const rounds = ROUNDS; const f3 = fetch; let polled = 0, line = false; setTimeout = (fn, ms) => { if (ms < 5000) Promise.resolve().then(fn); return 1; };
  const say = (x) => Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => x });
  fetch = (u, o) => { if (String(u) === '/api/jobs/j1') { const j = rounds[Math.min(polled++, rounds.length - 1)]; line = line || j.rev > 0; return say(j); }
    if (String(u) === '/api/sessions/A' && line) return say({ ...SES, srt_source: 'whisper' }); return f3(u, o); };
  for (const id of ['card-panel', 'side-panel', 'help-view', 'conj-view', 'word-pop']) $(id).hidden = true;
"""
GOOD = [{"status": "running", "progress": .1, "rev": 0, "key": "job.first_sound", "args": [10]}, {"status": "running", "progress": .5, "rev": 1, "key": "job.live", "args": [50]},
        {"status": "done", "progress": 1, "rev": 1, "result": {"segments": 1}}]
BAD = [{"status": "error", "progress": 0, "rev": 0, "message": "x", "key": "err.web_audio", "args": ["ok.example"]}]


def heard(tmp_path, code, rounds=GOOD, ses=None, **more):
    import json
    return page(tmp_path, JOB.replace("ROUNDS", json.dumps(rounds)).replace("SES", json.dumps(ses or SESSION)) + code, **{**HEARD, **more})


def test_transcribe_it_here(tmp_path):
    got = heard(tmp_path, """await start(); await subs('none'); V._t = 300; V._from = 300; await run('transcribe');
      return [at('/api/streaming/film').length, at('/api/sessions/A/transcribe'), SEGS.map((s) => s.text), asked(), sent.filter((m) => m.op === 'pause').length];""")
    films, asked, lines, note, pauses = got
    assert films == 1 and lines == ["Avui plou."] and note == ""
    assert [set(a) for a in asked] == [{"model", "start", "kept"}] and asked[0]["start"] >= 0
    assert pauses == 0, "the film goes on"


def test_the_page_does_not_take_over_what_is_being_transcribed(tmp_path):
    got = heard(tmp_path, """await start(); await subs('none'); await run('transcribe');
      await subs('ok', { format: 'vtt', text: 'of the page' }); return at('/api/streaming/open').length;""")
    assert got == 0


def test_if_it_cannot_be_heard_the_note_comes_back(tmp_path):
    got = heard(tmp_path, """await start(); await subs('none'); await run('transcribe');
      return [asked(), offers(), $('progress-pill').hidden];""", rounds=BAD)
    assert "ok.example" in got[0] and "sound" in got[0], "and says why"
    assert got[1] == ["file"], "without what has just failed, nor opening it in the app, which would find the same"
    assert got[2] is True, "said once"


def test_if_it_cannot_be_heard_the_ones_there_are_can_be_put_on_time(tmp_path):
    """Whoever asks for a transcription because they are late gets what does work there."""
    got = heard(tmp_path, """EMBED_CAN.add('hear'); await start(); await subs('ok', { format: 'vtt', text: 'x' }); SEGS = [{ start: 1, end: 2, text: 'x', tokens: [] }];
      SESSION = { ...SESSION, srt_source: 'web' }; webChoose(); const before = offers(); await run('transcribe'); SEGS = [{ start: 1, end: 2, text: 'x', tokens: [] }]; webChoose(); const after = offers();
      run('sync'); await wait(); return [before, after, $('sync-box').hidden, $('embed-ask').hidden, sent.filter((m) => m.op === 'hear').length];""", rounds=BAD)
    assert "sync" not in got[0] and "sync" in got[1] and "open" not in got[1]
    assert got[2:] == [False, True, 1]


def test_a_page_that_brings_its_subtitles_after_a_failure(tmp_path):
    got = heard(tmp_path, """await start(); await subs('none'); await run('transcribe');
      await subs('ok', { format: 'vtt', text: 'of the page' }); return at('/api/streaming/open').length;""", rounds=BAD)
    assert got == 1


def test_a_transcription_left_halfway_goes_on(tmp_path):
    got = heard(tmp_path, "await start(); await wait(); return [at('/api/sessions/A/transcribe').map((b) => b.model), at('/api/streaming/film').length, asked()];",
                **{"/api/streaming/session": {"session_id": "A", "own": True, "unfinished": "large-v3"}, "/api/sessions/A": {**SESSION, "srt_source": "whisper"}})
    assert got == [["large-v3"], 1, ""]
    got = heard(tmp_path, "await start(); await wait(); return at('/api/sessions/A/transcribe').length;",
                **{"/api/streaming/session": {"session_id": "A", "own": True, "unfinished": ""}, "/api/sessions/A": {**SESSION, "srt_source": "whisper"}})
    assert got == 0


def test_the_next_film_leaves_the_one_being_transcribed(tmp_path):
    """The answer about the first film arrives with the second on screen."""
    got = heard(tmp_path, """await start(); await subs('none'); const o = webOptions().find((x) => x.id === 'transcribe'); const p = o.run();
      embedEpisode({ id: 'e2', title: 'Another', page: 'https://ok.example/2', duration: 60 }); await p; await wait();
      return [WEB_OWN === true, SEGS.length];""")
    assert got == [False, 0]


SAID = """const told = []; let bare = false; $('gp-bar').removeAttribute = (k) => { bare = k === 'value'; };
  const show = showProgress; showProgress = (v, m, e) => { bare = false; show(v, m, e); told.push([bare ? null : $('gp-bar').value, m]); };
  let now = 0; Date.now = () => now += 10000;
"""


def test_the_bar_moves_without_a_figure_until_there_is_one(tmp_path):
    rounds = [{"status": "running", "progress": -1, "rev": 0, "key": "job.asking", "args": ["ok.example"]},
              {"status": "running", "progress": .4, "rev": 0, "key": "job.first_sound", "args": [40]}, *GOOD[1:]]
    got = heard(tmp_path, SAID + "await start(); await subs('none'); await run('transcribe'); return told;", rounds=rounds)
    assert got[1][0] is None and "ok.example" in got[1][1]
    assert got[2][0] == .4 and "40" in got[2][1]


def test_the_time_left_is_of_what_is_being_counted(tmp_path):
    """From the first lines at 90 % to the film at 2 % and 4 %, ten seconds apart."""
    say = [("job.first_sound", .1), ("job.first_listen", .9), ("job.live", .02), ("job.live", .04)]
    rounds = [{"status": "running", "progress": p, "rev": 0, "key": k, "args": [round(p * 100)]} for k, p in say]
    got = heard(tmp_path, SAID + "await start(); await subs('none'); await run('transcribe'); return told.map((x) => x[1]);", rounds=[*rounds, GOOD[-1]])
    assert "under a minute" in got[2] and "left" not in got[3] and "minute" not in got[3]
    minutes = int(got[4].split("~")[1].split()[0])
    assert 6 <= minutes <= 30 and ". ·" not in got[4], got[4]


def test_lines_for_what_has_gone_by_are_announced(tmp_path):
    """In full screen all that was seen was a film without subtitles."""
    code = SAID + """await start(); await subs('none'); V._t = %s; V._from = V._t; const stays = [], put = $('progress-pill').classList.toggle; $('progress-pill').classList.toggle = (k, on) => { if (k === 'stays') stays.push(!!on); return put(k, on); }; $('toast').textContent = '';
      const p = run('transcribe'); await p; return [told.map((x) => x[1]), $('toast').textContent, stays];"""
    more = {**SESSION, "srt_source": "whisper", "whisper_done": "[[0, 60]]"}
    rounds = [GOOD[0], GOOD[1], GOOD[1], GOOD[1], GOOD[2]]
    behind, last, stays = heard(tmp_path, code % 90, rounds=rounds, ses=more)
    assert "1:00" in behind[-2] and " A " in behind[-2]
    assert stays == [False, False, True, True, False], "also with the mouse still"
    assert " A " in last, "when it ends, how to see them"
    fine, last, stays = heard(tmp_path, code % 2, rounds=rounds, ses=more)
    assert not [x for x in fine if "1:00" in x] and last == "" and not any(stays)
    css = (Path(__file__).parents[1] / "static/style.css").read_text(encoding="utf-8")
    [rule] = [x for x in css.split("}") if "#progress-pill" in x and "hide-ctl" in x]
    assert ":not(.stays)" in rule


# ---------- the app's own window ----------

def window(tmp_path, code, **responses):
    r = run_page(tmp_path, [{"eval": code}], search="", responses={
        "/api/settings": SETTINGS, "POST /api/streaming/link/take": {"url": PAGE},
        "POST /api/sessions/stream": {"job_id": "j"}, **responses})
    assert not r["errors"], r["errors"]
    return r["results"][0]


CALLS = """const posts = []; const f = fetch;
  fetch = (u, o) => { if (o && o.method === 'POST') posts.push([String(u), JSON.parse(o.body)]); return f(u, o); };
  pollJob = async () => null; const wait = async () => { for (let i = 0; i < 300; i++) await null; };
"""


def test_the_window_opens_the_link_like_a_pasted_one(tmp_path):
    got = window(tmp_path, CALLS + "document.hidden = false; await pollNetflix(); await wait(); return [posts, $('yt-url').value];",
                 **{"/api/asbplayer/events": {"last": 0, "events": [], "connected": False, "link": "L1"}})
    assert got == [[["/api/streaming/link/take", {"id": "L1"}], ["/api/sessions/stream", {"url": PAGE}]], PAGE]


def test_a_tab_in_the_background_leaves_it(tmp_path):
    got = window(tmp_path, CALLS + "document.hidden = true; await pollNetflix(); await wait(); return posts;",
                 **{"/api/asbplayer/events": {"last": 0, "events": [], "connected": False, "link": "L1"}})
    assert got == []


def test_a_link_already_taken_is_not_opened_again(tmp_path):
    got = window(tmp_path, CALLS + "await openLink('L1'); await wait(); return posts.map((p) => p[0]);",
                 **{"POST /api/streaming/link/take": {"error": "not found"}})
    assert got == ["/api/streaming/link/take"]


def test_the_badge_is_the_site(tmp_path):
    got = window(tmp_path, """return [
      sourceBadge({ source_type: 'asbplayer', srt_source: 'web', page_url: 'https://www.films.example/x?a=1' }).t,
      sourceBadge({ source_type: 'asbplayer', srt_source: 'whisper', page_url: 'https://films.example/x' }).t,
      sourceBadge({ source_type: 'asbplayer', srt_source: 'netflix', page_url: '' }).t];""")
    assert got == ["films.example", "films.example", "Netflix"]


def test_keys_of_the_page_go_back_to_it(tmp_path):
    """After a click on the overlay the keyboard is in it: M still mutes."""
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x' });
      const press = (key, more) => webKeyBack({ key, code: key, keyCode: 1, isTrusted: true, target: { tagName: 'BODY' }, ...more });
      for (const id of ['card-panel', 'side-panel', 'help-view', 'conj-view', 'word-pop']) $(id).hidden = true;
      sent.length = 0; press('m'); press('d'); press('f'); press('m', { ctrlKey: true }); press('m', { isTrusted: false });
      press('m', { target: { tagName: 'INPUT' } });
      return sent.filter((m) => m.type === 'key-back').map((m) => m.key);""")
    assert got == ["m"]


def test_the_line_of_a_small_video(tmp_path):
    got = page(tmp_path, """await start(); const put = []; document.documentElement.style.setProperty = (k, v) => put.push([k, v]);
      for (const bottom of [29, 0, "9px; color: red"]) embedOnMessage({ source: window.parent, origin: 'x', data: { type: 'line', bottom } });
      return put.filter(([k]) => k === '--embed-sub-bottom').map(([, v]) => v);""")
    assert got == ["29px", "13%", "13%"]


def test_a_page_that_does_not_let_tabs_open(tmp_path):
    got = page(tmp_path, """window.open = () => null; const said = () => [$('toast').textContent, $('toast').className];
      await start(); await subs('none'); await run('open'); return said();""", **{"POST___S_api_S_streaming_S_link": {"id": "L1", "window": ""}})
    assert "doesn't let tabs open" in got[0] and "err" in got[1]


MORE = {**SESSION, "transcript": [{**LINE, "start": 5, "end": 7, "text": "Bon dia."}, LINE, {**LINE, "start": 20, "end": 22, "text": "Adéu."}]}


def test_more_lines_come_without_opening_it_again(tmp_path):
    """With a part of the subtitles, a new answer every few seconds: the same line stays,
    and so do the offset and the video."""
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x', partial: true });
      for (const id of ['card-panel', 'side-panel', 'help-view', 'conj-view', 'word-pop']) $(id).hidden = true;
      CUR = 0; setOffset(0.3); sent.length = 0; const before = fetch;
      fetch = (u, o) => (String(u).endsWith('/api/sessions/A') ? Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => (MORE) }) : before(u, o));
      await subs('ok', { format: 'vtt', text: 'xy', partial: true });
      return [SEGS.map((s) => s.text), CUR, OFFSET, sent.filter((m) => m.type === 'cmd'), at('/api/streaming/open').map((b) => [b.text, b.partial, b.duration])];"""
               .replace("MORE", __import__("json").dumps(MORE)))
    assert got == [["Bon dia.", "Avui plou.", "Adéu."], 1, 0.3, [], [["x", True, 5400], ["xy", True, 5400]]]


def test_more_lines_wait_for_the_card(tmp_path):
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x', partial: true });
      MINING = 1; await subs('ok', { format: 'vtt', text: 'xy', partial: true }); return at('/api/streaming/open').length;""")
    assert got == 1


def test_it_says_once_that_there_is_only_a_part(tmp_path):
    got = page(tmp_path, """const said = []; const box = $('toast'); await start();
      for (const text of ['x', 'xy']) { box.textContent = ''; await subs('ok', { format: 'vtt', text, partial: true }); said.push(box.textContent); }
      return said;""")
    assert "as they appear" in got[0]
    assert got[1] == ""


def test_what_is_still_being_read_is_not_a_part(tmp_path):
    """All its subtitles can be read: they only take a while."""
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x', partial: 'reading' });
      return [$('toast').textContent, at('/api/streaming/open').map((b) => b.partial)];""")
    assert "as they appear" not in got[0] and got[1] == [True]


def test_the_page_asked_for_too_many_things(tmp_path):
    got = page(tmp_path, "await start(); await subs('none', { missed: true }); const a = asked(); await subs('failed', { missed: true }); return [a, asked()];")
    assert all("Reload the page" in x for x in got)
    assert "Reload the page" not in page(tmp_path, "await start(); await subs('none'); return asked();")


def test_it_says_when_there_is_a_line_on_screen(tmp_path):
    """content.js needs it to bring back the page's own line when there is none here."""
    got = page(tmp_path, """await start(); await subs('ok', { format: 'vtt', text: 'x', partial: true }); sent.length = 0;
      for (const n of [-1, -1, 0, 0, -1]) { CUR = n; embedReport(); } return sent.filter((m) => m.type === 'showing').map((m) => m.on);""")
    assert got == [True, False] or got == [False, True, False]

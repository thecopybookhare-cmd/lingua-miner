"""static/embed.js with the extension that needs no asbplayer: its subtitles
become the session, and its recordings the card's audio and image."""
import re
import shutil
from pathlib import Path

import pytest

from tests.fakebrowser import run_page

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

LINE = {"start": 10, "end": 12, "text": "Avui plou.", "tokens": [], "para": 0}
SESSION = {"id": "A", "title": "Uno", "source_type": "asbplayer", "srt_source": "netflix",
           "transcript": [LINE], "word_statuses": {}, "duration_secs": 60, "resume_pos": 0}
OFFLINE = {"error": "x", "error_key": "err.asb_offline"}
CLIP = {"segment_index": 0, "audio_file": "a.mp3", "image_file": "a.webp", "image_warning": None}

START = """
  const sent = [], form = {}; EMBED_ORIGIN = 'x'; window.parent = { postMessage: (m) => sent.push(m) };
  FormData = class { append(k, v) { form[k] = typeof v === 'object' ? 'file' : v; } };
  atob = () => 'x'; getComputedStyle = () => ({ display: 'none', visibility: 'hidden' });
  EMBED_CAN = new Set(CAN);
  const wait = async () => { for (let i = 0; i < 300; i++) await null; };
  const note = () => $('embed-note').hidden ? '' : $('embed-note').textContent + $('embed-note').innerHTML;
  const subs = (state, more) => embedSubs({ type: 'subs', id: '1', lang: 'ca', state, ...more });
  const recorded = (r) => { const c = sent.filter((m) => m.op === 'record').pop();
    NF_RECORDING.done({ type: 'recorded', id: c.id, ...r }); };
  embedEpisode({ id: '1', title: 'Uno' }); await wait();
"""


def page(tmp_path, code, can='["subs", "record"]', **responses):
    answers = {"/api/sessions/A": SESSION, "POST /api/streaming/open": {"session_id": "A"},
               "POST /api/asbplayer/open": OFFLINE, "POST /api/asbplayer/capture": OFFLINE,
               "POST /api/streaming/clip": CLIP}
    answers.update({k.replace("__", " ").replace("_S_", "/"): v for k, v in responses.items()})
    r = run_page(tmp_path, [{"eval": START.replace("CAN)", can + ")") + code}],
                 search="?embed=netflix", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


def test_its_subtitles_open_the_episode_without_asbplayer(tmp_path):
    got = page(tmp_path, "const before = SEGS.length; subs('ok', {format: 'ttml', text: 'x'});"
                         "await wait(); return [before, SEGS.map((s) => s.text), note()];")
    assert got == [0, ["Avui plou."], ""]


def test_those_of_another_episode_are_left_out(tmp_path):
    got = page(tmp_path, "embedSubs({type: 'subs', id: '9', lang: 'ca', state: 'ok', text: 'x'});"
                         "await wait(); return [SEGS.length, EMBED_SUBS];")
    assert got == [0, None]


@pytest.mark.parametrize("state, key", [("none", "embed.subs_none"), ("pictures", "embed.subs_pictures"),
                                        ("failed", "embed.subs_failed")])
def test_it_says_why_there_are_no_lines(tmp_path, state, key):
    got = page(tmp_path, f"subs('{state}'); await wait(); return [embedWhy()[0], SEGS.length];")
    assert got == [key, 0]


def test_an_old_extension_goes_on_with_asbplayer(tmp_path):
    assert page(tmp_path, "await wait(); return embedWhy()[0];", can="[]") == "embed.asb_offline"


OPEN = "subs('ok', {format: 'ttml', text: 'x'}); await wait();"


def test_the_card_takes_the_recording(tmp_path):
    got = page(tmp_path, OPEN + """
      const p = nfCapture(0); await wait();
      const asked = sent.filter((m) => m.op === 'record').map((m) => [m.wait, m.start, m.end]);
      recorded({ audio: 'QQ==', image: 'QQ==', from: 0.3, until: 2.3 });
      const r = await p; return [asked, form, SEGS[0].audio_file, SEGS[0].image_file, NF_CAPTURING];""")
    assert got == [[[False, 10, 12]],
                   {"session_id": "A", "segment_index": 0, "seg_start": 10, "start": 0.3, "end": 2.3,
                    "audio": "file", "image": "file"}, "a.mp3", "a.webp", False]


def test_it_only_asks_for_the_click_when_asbplayer_is_not_there(tmp_path):
    code = OPEN + """
      const p = nfCapture(0); await wait(); recorded({ error: 'not-allowed' }); await wait(); await wait();
      const asked = sent.filter((m) => m.op === 'record').map((m) => m.wait);
      if (NF_RECORDING) recorded({ error: 'not-allowed' });
      const r = await p; return [asked, r && r.audio_file];"""
    assert page(tmp_path, code) == [[False, True], None]
    assert page(tmp_path, code, **{"POST__/api/asbplayer/capture": CLIP | {"audio_file": "asb.mp3"}}) == [
        [False], "asb.mp3"]


@pytest.mark.parametrize("key", ["err.asb_no_media", "err.asb_slow", "err.asb_capture_timeout"])
def test_when_asbplayer_fails_the_extension_records(tmp_path, key):
    """asbplayer was open without this episode, and nobody asked for the click: the
    card came out without voice or picture, again and again."""
    failed = {"POST__/api/asbplayer/capture": {"error": "x", "error_key": key}}
    start = OPEN + """
      $('toast').textContent = '';
      const posts = []; const f = fetch; fetch = (u, o) => { if (o && o.method === 'POST') posts.push(String(u)); return f(u, o); };
      const p = nfCapture(0); await wait(); recorded({ error: 'not-allowed' }); await wait(); await wait();
      const asked = sent.filter((m) => m.op === 'record').map((m) => m.wait);"""
    got = page(tmp_path, start + """
      if (NF_RECORDING) recorded({ audio: 'QQ==', image: 'QQ==', from: 0.3, until: 2.3 });
      const r = await p; return [asked, posts, r && r.audio_file, $('toast').textContent];""", **failed)
    assert got == [[False, True], ["/api/asbplayer/capture", "/api/streaming/clip"], "a.mp3", ""]
    # and if it can't either, the notice is the one that says what to do
    got = page(tmp_path, start + """
      if (NF_RECORDING) recorded({ error: 'not-allowed' });
      return [await p, $('toast').textContent, t('err.rec_allow')];""", **failed)
    assert got[0] is None and got[1] == got[2]


def test_the_app_waits_as_long_as_the_extension(tmp_path):
    """Two clicks with Chrome's question in between, the seek and the line: if the
    app gave up before, the card was made while it was still recording."""
    code = (Path(__file__).resolve().parent.parent / "extension/record.js").read_text(encoding="utf-8")
    click, seek = (int(re.search(rf"\b{k} = (\d+)", code)[1]) for k in ("WAIT_MS", "SEEK_MS"))
    got = page(tmp_path, OPEN + """
      const waits = []; setTimeout = (f, ms) => { waits.push(ms); return 0; };
      const p = nfOwn(SEGS[0], true); recorded({ error: 'slow' }); await p; return waits;""")
    assert max(got) >= 3 * click + seek + 2 * 2000 + 8000


def test_the_extension_is_told_the_language_once(tmp_path):
    got = page(tmp_path, "sent.length = 0; embedReport(); embedReport();"
                         "return sent.filter((m) => m.type === 'want').length;")
    assert got <= 1


def test_a_late_title_renames_the_session(tmp_path):
    got = page(tmp_path, OPEN + """
      const seen = []; const f = fetch; fetch = (u, o) => { seen.push([String(u), o && o.body]); return f(u, o); };
      embedTitle({ id: '9', title: 'Otro' }); embedTitle({ id: '1', title: 'Uno E2' }); await wait();
      return [SESSION.title, EMBED_TITLE, seen];""",
               **{"POST__/api/streaming/title": {"ok": True}})
    assert got[:2] == ["Uno E2", "Uno E2"]
    assert [u for u, _ in got[2]] == ["/api/streaming/title"]


@pytest.mark.parametrize("title, sent", [("Uno E2 Dos", ["POST /api/streaming/title"]), ("Netflix", []), ("Uno", [])])
def test_an_episode_opened_again_gets_the_title_it_has_now(tmp_path, title, sent):
    """The session kept the one from its first day, when it came out wrong."""
    got = page(tmp_path, f"embedTitle({{ id: '1', title: '{title}' }}); await wait();"
                         "subs('ok', {format: 'ttml', text: 'x'}); await wait(); return SESSION.title;",
               **{"POST__/api/streaming/title": {"ok": True}})
    assert got == (title if sent else "Uno")

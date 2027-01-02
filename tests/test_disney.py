"""Disney+: the same overlay as on Netflix.

What changes is the site: the <video> clock is not the film's (the real test,
24 Dec 2026: 243 s against 320 s), seeking and pausing go through its player,
and there are ads. The extension really runs on a fake page
(tests/fakestream.js).
"""
import json
import subprocess

import pytest

from app import asbws, main
from tests.fakebrowser import NODE, ROOT, needs_node, run_page
from tests.test_netflix import FakeHub, _nf_fresh, _open, _session, env  # noqa: F401

DISNEY_URL = "https://www.disneyplus.com"
SUBS = "Te Amo, Beth Cooper - English · [CC].vtt"
DISNEY = {"id": "d1", "type": "streaming", "title": "Te Amo, Beth Cooper | Disney+",
          "active": True, "loadedSubtitles": [{"trackNumber": 0, "fileName": SUBS}]}
NETFLIX = {"id": "m1", "type": "streaming", "title": "Netflix", "active": True,
           "loadedSubtitles": [{"trackNumber": 0, "fileName": "Génesis - ca - Catalán.nfimsc"}]}


# ---------- the extension ----------

def stream(tmp_path, steps, *, host, path, title, page_js):
    sc = tmp_path / "escena.json"
    sc.write_text(json.dumps({"host": host, "path": path, "title": title,
                              "files": [page_js, "content.js"], "steps": steps}), encoding="utf-8")
    r = subprocess.run([NODE, str(ROOT / "tests" / "fakestream.js"), str(ROOT / "extension"), str(sc)],
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def netflix(tmp_path, steps, path="/watch/81234567"):
    setup = """
      const v = w.v = w.video({ currentTime: 12.5, paused: false });
      const box = new w.El("div"); box.box = w.FULL; w.doc.body.appendChild(box); box.appendChild(v);
      w.box = box;
      w.nodes["video"] = v;
      const t = new w.El("div"); t.textContent = "Génesis  E1 Episodio 1";
      w.nodes['[data-uia="video-title"]'] = t;
      w.seeks = [];
      w.win.netflix = { appContext: { state: { playerApp: { getAPI: () => ({ videoPlayer: {
        getAllPlayerSessionIds: () => ["s"],
        getVideoPlayerBySessionId: () => ({ seek: (ms) => w.seeks.push(ms) }) } }) } } } };
    """
    return stream(tmp_path, [setup, *steps], host="www.netflix.com", path=path,
                  title="Netflix", page_js="page.js")[1:]


PLAY = "/es-419/play/2f9f33ac-4e6b-419c-aa54-1943051aee38"


def disney(tmp_path, steps, path=PLAY):
    """Like the real page: an empty <video> ahead of the good one, and the film
    clock only in the player (ms, and in jumps of 250 ms)."""
    setup = """
      const blank = w.video({ readyState: 0, duration: NaN });
      const v = w.v = w.video({ className: "hive-video", currentTime: 243, duration: Infinity, paused: false });
      w.nodes["video"] = [blank, v];
      w.nodes["disney-web-player video"] = [blank, v];
      w.calls = [];
      w.shift = 77;
      w.info = { playheadPositionMs: 320000, programDurationMs: 6164116 };
      w.player = { timeline: { info: w.info },
        seek: (ms) => { w.calls.push(["seek", ms]); },
        play: () => { w.calls.push(["play"]); v.paused = false; },
        pause: () => { w.calls.push(["pause"]); v.paused = true; } };
      w.nodes["disney-web-player"] = Object.assign(new w.El("disney-web-player"), { mediaPlayer: w.player });
      w.badge = new w.El("ad-badge-overlay");
      w.badge.shadowRoot = { children: [] };
      w.nodes["ad-badge-overlay"] = w.badge;
      let acc = 0;
      w.onTime = (ms) => {
        if (v.paused) return;
        v.currentTime += ms / 1000;
        acc += ms;
        if (acc >= 250) { acc = 0; w.info.playheadPositionMs = (v.currentTime + w.shift) * 1000; }
      };
    """
    return stream(tmp_path, [setup, *steps], host="www.disneyplus.com", path=path,
                  title="Te Amo, Beth Cooper | Disney+", page_js="page-disney.js")[1:]


UP = "w.tick(500); w.load(); w.app({ type: 'session' }); w.app({ type: 'keys', list: ['q'], fsKey: 'f' });"


@needs_node
def test_netflix_stays_the_same(tmp_path):
    up, state, cmds, css, where, src = netflix(tmp_path, [
        UP + "return w.sent('episode')[0];",
        "return w.sent('state').at(-1);",
        """w.app({ type: 'cmd', op: 'seek', t: 9.5 }); w.app({ type: 'cmd', op: 'pause' });
           w.app({ type: 'cmd', op: 'play' }); w.app({ type: 'cmd', op: 'rate', r: 0.75 });
           return [w.seeks, w.v.calls, w.v.playbackRate];""",
        "return w.css();",
        "return w.frame().parentElement === w.box;",
        "return w.frame().src;"])
    assert up == {"type": "episode", "id": "81234567", "title": "Génesis E1 Episodio 1"}
    assert state == {"type": "state", "t": 12.5, "paused": False, "dur": 100, "rate": 1}
    assert cmds == [[9500], ["pause", "play"], 0.75]
    assert css == ".player-timedtext { display: none !important; }"
    assert where is True
    assert "site=netflix" in src and "port=8977" in src


@needs_node
def test_the_parts_of_the_title_do_not_run_together(tmp_path):
    """Netflix writes the show, «E9» and the episode each in its own element, with
    no space between them: the session was called «¿…sucio?E9La gran final»."""
    sent = netflix(tmp_path, [UP + """
        const el = w.nodes['[data-uia="video-title"]'];
        for (const s of ['¿Juego limpio o sucio?', 'E9', 'La gran final']) {
          const c = new w.El('span'); c.textContent = s; el.appendChild(c); }
        el.textContent = el.children.map((c) => c.textContent).join('');
        w.tick(500); return w.sent('title').map((m) => m.title);"""])[0]
    assert sent == ["¿Juego limpio o sucio? E9 La gran final"]


@needs_node
def test_the_title_that_arrives_late_is_sent_too(tmp_path):
    """Netflix only writes the title while its controls show, and on changing episode
    the previous one stays a moment: the second one was saved under the first's name."""
    first, late, again, hidden = netflix(tmp_path, [
        UP + "return w.sent('title');",
        """w.nodes['[data-uia="video-title"]'].textContent = 'Génesis E2 Episodio 2'; w.tick(500);
           return w.sent('title');""",
        "w.tick(500); w.tick(500); return w.sent('title').length;",
        # without the controls, all that is left is the name of the site
        "delete w.nodes['[data-uia=\"video-title\"]']; w.tick(500); return w.sent('title').length;"])
    assert first == []
    assert late == [{"type": "title", "id": "81234567", "title": "Génesis E2 Episodio 2"}]
    assert (again, hidden) == (1, 1)


@needs_node
def test_nothing_is_left_when_the_extension_goes(tmp_path):
    """Reloaded or turned off in chrome://extensions with the film open, Chrome kills
    its page and paints it grey, over the whole film (25 Dec 2026)."""
    got = netflix(tmp_path, [
        "w.tick(1000); w.load(); w.app({ type: 'session' }); return [!!w.frame(), !!w.css()];",
        "w.win.chrome.runtime.id = undefined; w.tick(1000); return [!!w.frame(), !!w.css()];",
        # another episode, without reloading the page
        """w.location.pathname = '/browse'; w.tick(1000); w.location.pathname = '/watch/5';
           w.tick(30000); return [!!w.frame(), w.doc.documentElement.hasAttribute('data-linguaminer')];"""])
    assert got == [[True, True], [False, False], [False, False]]


@needs_node
def test_disney_mounts_with_its_episode(tmp_path):
    up, src, where, css = disney(tmp_path, [
        UP + "return w.sent('episode')[0];", "return w.frame().src;",
        # the video and the controls sit in different branches of the page: inside
        # the video's one, the overlay would end up underneath
        "return w.frame().parentElement === w.doc.body;", "return w.css();"])
    assert up == {"type": "episode", "id": "2f9f33ac-4e6b-419c-aa54-1943051aee38",
                  "title": "Te Amo, Beth Cooper"}
    assert "site=disney" in src
    assert where is True
    assert "timed-text-override-region" in css and "display: none !important" in css


@needs_node
@pytest.mark.parametrize("path,on", [
    ("/play/2f9f33ac-4e6b", True), ("/es-419/play/2f9f33ac-4e6b", True),
    ("/en-gb/video/2f9f33ac", True), ("/es-419/browse/entity-2f9f", False),
    ("/es-419/home", False), ("/", False)])
def test_disney_only_while_watching(tmp_path, path, on):
    assert disney(tmp_path, ["w.tick(500); return !!w.frame();"], path=path) == [on]


@needs_node
def test_disney_clock_is_the_films(tmp_path):
    ts, dur = disney(tmp_path, [
        UP + """w.tick(2000); const at = [];
          for (let i = 0; i < 20; i++) { w.tick(100); at.push([w.sent('state').at(-1).t, w.v.currentTime + 77]); }
          return at;""",
        "return w.sent('state').at(-1).dur;"])
    for got, real in ts:
        assert abs(got - real) < 0.12, "a la vez que la voz, sin los tirones de 250 ms"
    assert dur == pytest.approx(6164.116)


@needs_node
def test_disney_reads_its_subtitles_without_asbplayer(tmp_path):
    """page-disney-subs.js finds them; content.js asks for them and passes them on."""
    asked, sent = disney(tmp_path, [
        """w.asked = []; w.doc.addEventListener('linguaminer:want-subs', (e) => w.asked.push(JSON.parse(e.detail)));
           w.tick(1000); w.load(); w.app({ type: 'want', lang: 'en' }); return w.asked;""",
        """w.doc.dispatchEvent(new w.win.CustomEvent('linguaminer:subs', { detail: JSON.stringify(
             { key: 'k', film: 'd1', lang: 'en', state: 'ok', label: 'English [CC]', format: 'vtt', text: 'WEBVTT' }) }));
           return w.sent('subs');"""])
    assert asked == [{"lang": "en", "have": ""}]
    assert [(s["id"], s["state"], s["format"], s["text"]) for s in sent] == [(PLAY.split("/")[-1], "ok", "vtt", "WEBVTT")]


@needs_node
def test_disney_clock_says_what_is_heard(tmp_path):
    """To choose between the Spanish of Spain and Latin America's."""
    ask = """let d; w.doc.addEventListener('linguaminer:clock', (e) => { d = JSON.parse(e.detail); });
             w.doc.dispatchEvent(new w.win.CustomEvent('linguaminer:ask-clock')); return d.spoken;"""
    assert disney(tmp_path, [ask, "w.player.audio = { selectedLanguage: 'es-419' };" + ask]) == ["", "es-419"]


@needs_node
def test_disney_clock_follows_a_jump(tmp_path):
    """A seek changes the difference between the two clocks (measured: the <video>
    starts counting from somewhere else)."""
    (after,) = disney(tmp_path, [
        UP + """w.tick(1000); w.v.currentTime = 5; w.shift = 1495; w.info.playheadPositionMs = 1500000;
          w.tick(1000); return [w.sent('state').at(-1).t, w.v.currentTime + 1495];"""])
    assert after[0] == pytest.approx(after[1], abs=0.12)


@needs_node
def test_disney_clock_stays_put_while_paused(tmp_path):
    """The pause falls between two jumps: the time mustn't go backwards later."""
    (got,) = disney(tmp_path, [
        UP + """w.tick(2000); while (w.v.currentTime + 77 - w.info.playheadPositionMs / 1000 < 0.18) w.tick(50);
          w.v.paused = true; w.tick(100); w.v.dispatchEvent(new Event('pause'));
          const a = w.sent('state').at(-1).t; w.tick(5000); return [a, w.sent('state').at(-1).t, w.v.currentTime + 77];"""])
    assert got[0] == pytest.approx(got[2], abs=0.06) and got[1] == pytest.approx(got[0], abs=0.01)


@needs_node
def test_disney_commands_go_through_its_player(tmp_path):
    (calls, touched) = disney(tmp_path, [
        UP + """w.app({ type: 'cmd', op: 'seek', t: 400.25 }); w.app({ type: 'cmd', op: 'pause' });
          w.app({ type: 'cmd', op: 'play' }); return w.calls;""",
        "return w.v.calls;"])
    assert calls == [["seek", 400250], ["pause"], ["play"]]
    assert touched == []


@needs_node
def test_disney_says_when_it_cannot_jump(tmp_path):
    (sent,) = disney(tmp_path, [
        UP + """w.player.seek = undefined; w.app({ type: 'cmd', op: 'seek', t: 4 });
          return w.sent('seek-failed').length;"""])
    assert sent == 1


@needs_node
def test_nothing_of_ours_during_an_ad(tmp_path):
    before, during, after = disney(tmp_path, [
        UP + "return [w.key('q'), w.frame().style.visibility || ''];",
        """const b = new w.El('div'); b.box = { width: 60, height: 20 }; w.badge.shadowRoot.children = [b];
           w.tick(500); return [w.key('q'), w.key('f'), w.frame().style.visibility, w.css(), w.sent('state').at(-1).paused];""",
        """w.badge.shadowRoot.children = []; w.tick(500);
           return [w.key('q'), w.frame().style.visibility || '', !!w.css(), w.sent('state').at(-1).paused];"""])
    assert before == [True, ""]
    assert during == [False, False, "hidden", "", True], "ni capa, ni teclas, ni sus subtítulos escondidos"
    assert after == [True, "", True, False]


@needs_node
def test_an_empty_ad_badge_is_not_an_ad(tmp_path):
    (seen,) = disney(tmp_path, [
        """const st = new w.El('style'); st.box = { width: 0, height: 0 }; const e = new w.El('div');
           w.badge.shadowRoot.children = [st, e];""" + UP + "return w.frame().style.visibility || '';"])
    assert seen == ""


@needs_node
def test_an_ad_gives_the_keyboard_and_the_player_back(tmp_path):
    """After a click on the overlay, the keyboard is inside the iframe, now
    invisible."""
    focus, calls, failed = disney(tmp_path, [
        UP + """const b = new w.El('div'); b.box = { width: 60, height: 20 }; w.badge.shadowRoot.children = [b];
           w.focus.length = 0; w.tick(500); return w.focus;""",
        """for (const op of ['play', 'pause', 'seek']) w.app({ type: 'cmd', op, t: 5 }); return w.calls;""",
        "return w.sent('seek-failed').length;"])
    assert focus == ["blur", "page"]
    assert calls == [], "el anuncio no se pausa ni se salta"
    assert failed == 1, "y la línea vuelve a donde estaba"


@needs_node
def test_the_film_and_not_the_ads_video(tmp_path):
    """After an ad, the first <video> may stay loaded and paused."""
    (state,) = disney(tmp_path, [
        UP + """const ads = w.nodes['disney-web-player video'][0]; ads.readyState = 4; ads.currentTime = 3;
           w.tick(1000); const s = w.sent('state').at(-1); return [s.paused, s.t - (w.v.currentTime + 77)];"""])
    assert state[0] is False
    assert abs(state[1]) < 0.12


SLOW_SEEK = """w.player.seek = (ms) => { w.calls.push(["seek", ms]);
  return new Promise((ok, no) => { w.landed = ok; w.refused = no; }); };"""


@needs_node
@pytest.mark.parametrize("end", ["landed()", "refused(new Error('x'))"])
def test_play_waits_for_the_jump(tmp_path, end):
    """D seeks and plays: asked in the middle of the seek, play could cut it short."""
    (during, after) = disney(tmp_path, [
        SLOW_SEEK + UP + """w.app({ type: 'cmd', op: 'seek', t: 400 }); w.app({ type: 'cmd', op: 'play' });
          await null; return [...w.calls];""",
        f"w.{end}; for (let i = 0; i < 20; i++) await null; return w.calls;"])
    assert during == [["seek", 400000]]
    assert after == [["seek", 400000], ["play"]]


@needs_node
def test_a_pause_during_the_jump_is_the_last_word(tmp_path):
    (calls,) = disney(tmp_path, [
        SLOW_SEEK + UP + """for (const op of ['seek', 'play', 'pause']) w.app({ type: 'cmd', op, t: 400 });
          w.landed(); for (let i = 0; i < 20; i++) await null; return w.calls;"""])
    assert calls == [["seek", 400000], ["pause"]]


@needs_node
def test_without_a_clock_disney_keeps_its_subtitles(tmp_path):
    """If they change their player: better theirs than nothing."""
    before, after = disney(tmp_path, [
        "w.nodes['disney-web-player'].mediaPlayer = null;" + UP + "w.tick(1000); return [w.css(), w.key('q')];",
        "w.nodes['disney-web-player'].mediaPlayer = w.player; w.tick(500); return [!!w.css(), w.key('q')];"])
    assert before == ["", False]
    assert after == [True, True]


@needs_node
def test_their_full_screen_and_back(tmp_path):
    inside, out = disney(tmp_path, [
        UP + """const box = w.box = new w.El('div'); box.className = 'caja'; w.doc.body.appendChild(box);
           w.doc.fullscreenElement = box; w.tick(500); return [w.frame().parentElement === box, [...w.moved]];""",
        "w.doc.fullscreenElement = null; w.tick(500); return [w.frame().parentElement === w.doc.body, w.moved];"])
    assert inside == [True, ["caja"]], "sin recargar la app: el editor conserva lo escrito"
    assert out == [True, ["caja", "BODY"]]


@needs_node
def test_full_screen_of_a_component(tmp_path):
    """The browser names the component; what you see is inside it."""
    (ok,) = disney(tmp_path, [
        UP + """const host = new w.El('div'), root = new w.El('raiz'), real = new w.El('div');
           w.doc.body.appendChild(host); root.appendChild(real); root.host = host;
           host.shadowRoot = root; root.fullscreenElement = real; w.doc.fullscreenElement = host;
           w.tick(500); const n = w.moved.length; w.tick(1000);
           return [real.children.length, n, w.moved.length];"""])
    assert ok == [1, 1, 1], "dentro, y no una vez cada medio segundo"


@needs_node
def test_a_jump_disney_refuses_is_told(tmp_path):
    first, second = disney(tmp_path, [
        UP + """w.player.seek = (ms) => (ms > 5000 ? Promise.reject(new Error('no')) : Promise.resolve());
           w.app({ type: 'cmd', op: 'seek', t: 9 }); w.app({ type: 'cmd', op: 'seek', t: 4 });
           await new Promise((r) => setImmediate(r)); return w.sent('seek-failed').length;""",
        "w.app({ type: 'cmd', op: 'seek', t: 9 }); await new Promise((r) => setImmediate(r)); return w.sent('seek-failed').length;"])
    assert first == 0, "el que se cambió por otro no cuenta"
    assert second == 1


@needs_node
def test_typing_inside_a_component_is_typing(tmp_path):
    (got,) = disney(tmp_path, [UP + "return [w.key('q', new w.El('input')), w.key('q')];"])
    assert got == [False, True]


@needs_node
def test_after_a_pause_the_clock_does_not_step_back(tmp_path):
    """With auto-pause, going back repeated it: it took two Spaces."""
    (got,) = disney(tmp_path, [
        UP + """w.tick(2000); while (w.v.currentTime + 77 - w.info.playheadPositionMs / 1000 < 0.18) w.tick(50);
          w.v.paused = true; w.tick(3000); const a = w.sent('state').at(-1).t;
          w.v.paused = false; w.v.dispatchEvent(new Event('play')); return [a, w.sent('state').at(-1).t];"""])
    assert got[1] >= got[0] - 0.02


@needs_node
def test_between_episodes_disney_shows_its_own(tmp_path):
    (got,) = disney(tmp_path, [
        UP + "w.app({ type: 'waiting' }); const a = [w.css(), w.key('q')]; w.app({ type: 'session' }); return [a, !!w.css()];"])
    assert got == [["", False], True]


def test_manifest_reaches_disney_only_to_watch():
    m = json.loads((ROOT / "extension/manifest.json").read_text(encoding="utf-8"))
    by = {c["js"][0]: c for c in m["content_scripts"]}
    assert by["page-disney.js"]["matches"] == [DISNEY_URL + "/*"]
    assert by["page-disney.js"]["world"] == "MAIN"
    assert by["page.js"]["matches"] == ["https://www.netflix.com/*"]


def test_overlay_only_loads_known_sites():
    js = (ROOT / "extension/overlay.js").read_text(encoding="utf-8")
    assert "embed=${SITE}" in js
    assert "netflix|disney" in js, "lo de la dirección no pasa tal cual a la app"


# ---------- the overlay inside the app ----------

JUMP = """
  const v = new RemoteVideo(); const seen = [];
  v.onState({ t: 100, paused: false, dur: 6000, rate: 1 });
  v.addEventListener("seeked", () => seen.push(v.currentTime));
  v.currentTime = 400;
"""


def _embed(tmp_path, site, code):
    r = run_page(tmp_path, [{"eval": JUMP + code}], search=f"?embed={site}")
    return r["results"][0]


@needs_node
def test_a_slow_jump_on_disney_does_not_flicker(tmp_path):
    """Disney+ is slow to seek: meanwhile, the subtitle is already the target's."""
    wait = """const real = performance.now.bind(performance); performance.now = () => real() + 4000;
              v.onState({ t: 100.4, paused: false, dur: 6000, rate: 1 }); return [EMBED_SITE.name, Math.round(v.currentTime)];"""
    assert _embed(tmp_path, "disney", wait) == ["Disney+", 400]
    assert _embed(tmp_path, "netflix", wait) == ["Netflix", 100]


@needs_node
def test_a_failed_jump_goes_back_at_once(tmp_path):
    code = "v.seekFailed(); v.onState({ t: 100.4, paused: false, dur: 6000, rate: 1 }); return Math.round(v.currentTime);"
    assert _embed(tmp_path, "disney", code) == 100


@needs_node
def test_a_jump_changed_from_disneys_bar(tmp_path):
    """Line 400 was requested and, before arriving, its bar was clicked at 900."""
    code = """const go = (t) => v.onState({ t, paused: false, dur: 6000, rate: 1 });
      go(100.1); go(100.2); const a = Math.round(v.currentTime);
      go(900); go(900.1); go(900.2); return [a, Math.round(v.currentTime)];"""
    assert _embed(tmp_path, "disney", code) == [400, 900]


@needs_node
@pytest.mark.parametrize("site", ["netflix", "disney"])
def test_a_jump_that_lands_early_is_already_there(tmp_path, site):
    """Disney+ lands up to a quarter of a second before (25 Dec 2026), and there are
    0.08 s between one line and the next: it was still in the previous one."""
    code = """const at = (t) => { v.onState({ t, paused: false, dur: 6000, rate: 1 }); return v.currentTime; };
      return [at(399.7) >= 400, at(399.95) >= 400, Math.abs(at(400.1) - 400.1) < 0.05, Math.abs(at(300) - 300) < 0.05];"""
    assert _embed(tmp_path, site, code) == [True] * 4


@needs_node
def test_after_landing_early_it_can_go_anywhere(tmp_path):
    code = """const at = (t) => { v.onState({ t, paused: false, dur: 6000, rate: 1 }); return v.currentTime; };
      at(399.8); return [Math.abs(at(300) - 300) < 0.05, Math.abs(at(300.1) - 300.1) < 0.05];"""
    assert _embed(tmp_path, "disney", code) == [True, True]


@needs_node
def test_d_goes_on_to_the_next_line_each_time(tmp_path):
    """The previous line showed again, and D from there went to the same one."""
    code = """
      const line = (start, end, text) => ({ start, end, text, tokens: [], para: 0 });
      SESSION = { id: "A" }; SEGS = [line(10, 12, "uno"), line(12.083, 14, "dos"), line(14.083, 16, "tres")];
      const at = (t) => { V.onState({ t, paused: false, dur: 6000, rate: 1 }); return SEGS[CUR]?.text; };
      const got = [at(11)]; nextSeg(); got.push(at(11.6), at(11.95)); nextSeg(); got.push(at(13.6), at(14.2));
      // asked just before the end: the film goes on past the target, and then lands
      SEGS.push(line(16.083, 18, "cuatro")); got.push(at(15.95)); nextSeg(); got.push(at(16.0), at(16.2), at(15.7), at(15.9));
      return got;"""
    r = run_page(tmp_path, [{"eval": code}], search="?embed=disney")
    assert r["results"][0] == ["uno", "dos", "dos", "tres", "tres", "tres"] + ["cuatro"] * 4


NEXT = """
  const sent = []; EMBED_ORIGIN = 'x'; window.parent = { postMessage: (m) => sent.push(m.type) };
  const late = () => { const real = Date.now; Date.now = () => real() + 61000; };
  const line = () => (CUR >= 0 ? SEGS[CUR].text : null);
  const at = (t) => V.onState({ t, paused: false, dur: 6000, rate: 1 });
  const wait = async () => { for (let i = 0; i < 200; i++) await null; };
  embedEpisode({ id: '1', title: 'Uno' }); await wait(); at(11);
  const before = line(); sent.length = 0;
  embedEpisode({ id: '2', title: 'Dos' }); await wait(); at(11.1);
"""


def _next(tmp_path, site, code):
    ep = {"id": "A", "title": "Uno", "source_type": "asbplayer", "srt_source": "asbplayer-disney",
          "transcript": [{"start": 10, "end": 12, "text": "Vieja.", "tokens": [], "para": 0}],
          "word_statuses": {}, "duration_secs": 6000, "resume_pos": 0}
    new = {**ep, "id": "B", "transcript": [{**ep["transcript"][0], "text": "Nueva."}]}
    r = run_page(tmp_path, [{"eval": NEXT + code}], search=f"?embed={site}", responses={
        "/api/sessions/A": ep, "/api/sessions/B": new,
        "POST /api/asbplayer/open": {"session_id": "A"}})
    assert not r["errors"], r["errors"]
    return r["results"][0]


@needs_node
@pytest.mark.parametrize("site", ["disney", "netflix"])
def test_the_next_episode_drops_the_old_lines(tmp_path, site):
    """asbplayer carries on for a while with the previous one's track."""
    got = _next(tmp_path, site, "return [before, line(), sent, $('embed-note').hidden];")
    assert got == ["Vieja.", None, ["waiting"], False]


@needs_node
def test_on_disney_it_waits_until_you_pick_the_track(tmp_path):
    """The track is picked by hand, and its file carries the episode's name."""
    code = "late(); await embedOpen(); at(11.2); return line();"
    assert _next(tmp_path, "disney", code) is None
    assert _next(tmp_path, "netflix", code) == "Vieja.", "allí carga sola: a los 60 s es la buena"


@needs_node
def test_a_card_being_made_stays_in_its_episode(tmp_path):
    code = """EMBED_ORIGIN = null; const seen = []; const real = fetch;
      fetch = (u, o) => {
        if (String(u).includes('capture')) SESSION = { ...SESSION, id: 'B' };
        if (String(u).includes('cards/mine')) seen.push(JSON.parse(o.body).session_id);
        return real(u, o); };
      SEGS = [{ start: 10, end: 12, text: 'Vieja.', tokens: [] }];
      await mineQuick(0, 'Vieja'); return seen;"""
    assert _next(tmp_path, "disney", code) == ["A"]


@needs_node
def test_the_library_says_where_it_is_from(tmp_path):
    r = run_page(tmp_path, [{"eval": """return ["asbplayer", "asbplayer-disney"].map((srt_source) =>
        sourceBadge({ source_type: "asbplayer", srt_source }).t)"""}])
    assert r["results"][0] == ["Netflix", "Disney+"]


# ---------- the app ----------

def _online(monkeypatch, media, **kw):
    hub = FakeHub(media=media, **kw)
    monkeypatch.setattr(asbws, "HUB", hub)
    return hub


def test_disney_can_frame_the_app(env):  # noqa: F811
    csp = env.get("/?embed=disney").headers["content-security-policy"]
    assert DISNEY_URL in csp.split() and "https://www.netflix.com" in csp.split()
    head = env.get("/?embed=disney").text.split("</head>")[0]
    assert "embed=(netflix|disney|web)" in head


def test_the_guide_sees_the_extension_from_disney(env):  # noqa: F811
    assert env.get("/api/netflix/guide").json()["ext"] is False
    env.get("/?embed=disney")
    assert env.get("/api/netflix/guide").json()["ext"] is True


def test_each_site_opens_its_own_tab(env, monkeypatch):  # noqa: F811
    hub = _online(monkeypatch, [NETFLIX, {**DISNEY, "active": False}])
    sid = _open(env, site="disney", title="Te Amo, Beth Cooper").json()["session_id"]
    assert _session(sid)[0]["title"] == "Te Amo, Beth Cooper"
    assert hub.calls[-1] == ("get-subtitles", {"mediaId": "d1", "trackNumbers": [0]})
    hub.media = [NETFLIX]
    assert _open(env, site="disney").status_code == 404, "nunca el de Netflix"
    hub.media = [DISNEY]
    assert _open(env, site="netflix").status_code == 404, "y al revés"


def test_a_disney_session_says_disney(env, monkeypatch):  # noqa: F811
    _online(monkeypatch, [DISNEY])
    sid = _open(env, site="disney").json()["session_id"]
    assert _session(sid)[0]["srt_source"] == "asbplayer-disney"
    assert _open(env, site="disney").json()["session_id"] == sid, "la misma al volver"
    assert _session(sid)[0]["srt_source"] == "asbplayer-disney"
    row = next(s for s in env.get("/api/sessions").json() if s["id"] == sid)
    assert row["srt_source"] == "asbplayer-disney"


def test_opened_without_the_extension_it_is_disney_too(env, monkeypatch):  # noqa: F811
    _online(monkeypatch, [DISNEY])
    sid = _open(env).json()["session_id"]
    s, _ = _session(sid)
    assert (s["title"], s["srt_source"]) == ("Te Amo, Beth Cooper", "asbplayer-disney")


class SlowSeek(FakeHub):
    """Disney+ is slow to reach the seek: asbplayer (1.25+) tells the clock."""

    def __init__(self, late=3, clock=True, **kw):
        super().__init__(**kw)
        self.late, self.clock = late, clock

    def call(self, method, params=None, timeout=5.0):
        if method == "get-playback-state":
            self.calls.append((method, params or {}))
            if not self.clock:
                raise asbws.AsbError("Method not found")
            self.late -= 1
            at = self.at if self.late < 0 else 3.0
            return {"playbackState": {"currentTimeMs": at * 1000, "paused": False}}
        return super().call(method, params, timeout)


def _capture_on(env, monkeypatch, hub):  # noqa: F811
    monkeypatch.setattr(asbws, "HUB", hub)
    monkeypatch.setattr(main, "_asb_capture_timeout", lambda seg: 0.05)
    sid = _open(env, site="disney" if hub.media == [DISNEY] else "netflix").json()["session_id"]
    env.post("/api/asbplayer/capture", json={"session_id": sid, "segment_index": 1})
    return [m for m in hub.methods() if m not in ("get-bound-media", "get-subtitles")]


def test_the_card_waits_for_disney_to_arrive(env, monkeypatch):  # noqa: F811
    calls = _capture_on(env, monkeypatch, SlowSeek(late=3, media=[DISNEY]))
    assert calls == ["seek-timestamp", *["get-playback-state"] * 4, "mine-subtitle"]


def test_an_older_asbplayer_still_records(env, monkeypatch):  # noqa: F811
    calls = _capture_on(env, monkeypatch, SlowSeek(clock=False, media=[DISNEY]))
    assert calls == ["seek-timestamp", "get-playback-state", "mine-subtitle"]


def test_netflix_cards_do_not_ask_for_the_clock(env, monkeypatch):  # noqa: F811
    assert _capture_on(env, monkeypatch, SlowSeek(media=[NETFLIX])) == ["seek-timestamp", "mine-subtitle"]


# the line that gets recorded has to be the requested one

def _cue(text, start, end):
    return {"text": text, "start": int(start * 1000), "end": int(end * 1000), "track": 0}


NEAR = [_cue("Come here.", 10.0, 10.9), _cue("What did you say?", 11.0, 12.5),
        _cue("Nothing.", 60.0, 61.0)]


class Player(FakeHub):
    """asbplayer on a player that takes `late` s to seek. It records what is
    playing where the video IS, which is what the real one does. `answers`: what
    it does with get-playback-state the first few times ("slow": no reply)."""

    def __init__(self, k, at, late, answers=(), media=None):
        super().__init__(cues=NEAR, media=media or [DISNEY])
        self.k, self.pos, self.late, self.answers = k, at, late, list(answers)
        self.jump, self.heard = None, []

    def call(self, method, params=None, timeout=5.0):
        if self.jump and self.k.t >= self.jump[1]:
            self.pos, self.jump = self.jump[0], None
        if method == "seek-timestamp":
            self.jump = (params["timestamp"], self.k.t + self.late)
        if method == "get-playback-state":
            if self.answers and self.answers.pop(0) == "slow":
                self.k.t += timeout
                raise asbws.NoAnswer("asbplayer no contestó a get-playback-state")
            return {"playbackState": {"currentTimeMs": self.pos * 1000, "paused": True}}
        if method == "mine-subtitle":
            self.heard.append(next((c["text"] for c in self.cues
                                    if c["start"] <= self.pos * 1000 < c["end"]), ""))
            self.at = self.pos
        return super().call(method, params, timeout)


@pytest.fixture
def clock(monkeypatch):
    class K:
        t = 1000.0

        def sleep(self, d):
            self.t += d
    k = K()
    monkeypatch.setattr("time.sleep", k.sleep)
    monkeypatch.setattr("time.monotonic", lambda: k.t)
    monkeypatch.setattr(main, "_asb_wait_capture", lambda *a: None)
    return k


def _record(env, monkeypatch, hub, line=0):  # noqa: F811
    monkeypatch.setattr(asbws, "HUB", hub)
    sid = _open(env, site="disney").json()["session_id"]
    return env.post("/api/asbplayer/capture", json={"session_id": sid, "segment_index": line})


def test_the_next_line_is_not_the_line(env, monkeypatch, clock):  # noqa: F811
    """The line lasts 0.9 s and the video is already on the next one: it hasn't
    arrived yet."""
    hub = Player(clock, at=11.2, late=5)
    _record(env, monkeypatch, hub)
    assert hub.heard == ["Come here."]


def test_a_jump_that_never_arrives_records_nothing(env, monkeypatch, clock):  # noqa: F811
    hub = Player(clock, at=60.2, late=30)
    r = _record(env, monkeypatch, hub)
    assert hub.heard == [], "mejor sin audio que con el de otra frase"
    assert (r.status_code, r.json()["error_key"]) == (504, "err.asb_slow")


def test_one_slow_answer_is_not_an_old_asbplayer(env, monkeypatch, clock):  # noqa: F811
    hub = Player(clock, at=60.2, late=6, answers=["ok", "slow", "slow"])
    _record(env, monkeypatch, hub)
    assert hub.heard == ["Come here."]


def test_an_asbplayer_without_a_clock_that_never_answers_still_records(env, monkeypatch, clock):  # noqa: F811
    hub = Player(clock, at=60.2, late=1, answers=["slow"] * 20)
    _record(env, monkeypatch, hub)
    assert hub.heard == ["Come here."]


def test_a_card_without_a_capture_waits_too(env, monkeypatch, clock):  # noqa: F811
    """With two windows there is no prior recording: asbplayer fills the note."""
    hub = Player(clock, at=60.2, late=3)
    monkeypatch.setattr(asbws, "HUB", hub)
    monkeypatch.setattr(main.db, "card_note_id", lambda con, cid: 777)
    monkeypatch.setattr(main, "_flush", lambda: 0)
    sid = _open(env, site="disney").json()["session_id"]
    env.post("/api/cards/mine", json={"session_id": sid, "segment_index": 0, "selection": "Come"})
    assert hub.heard == ["Come here."]


def test_with_the_film_closed_the_other_tab_is_left_alone(env, monkeypatch, clock):  # noqa: F811
    hub = Player(clock, at=10, late=0, media=[DISNEY, NETFLIX])
    monkeypatch.setattr(asbws, "HUB", hub)
    disney_sid = _open(env, site="disney").json()["session_id"]
    netflix_sid = _open(env, site="netflix").json()["session_id"]
    for sid, left in ((disney_sid, NETFLIX), (netflix_sid, DISNEY)):
        hub.media, hub.calls = [left], []
        body = {"session_id": sid, "segment_index": 0}
        for url in ("/api/asbplayer/capture", "/api/asbplayer/seek"):
            r = env.post(url, json=body)
            assert (r.status_code, r.json()["error_key"]) == (404, "err.asb_no_media"), url
        assert set(hub.methods()) == {"get-bound-media"}, "ni salta ni graba en la otra"


@needs_node
def test_a_second_press_does_not_record_again(tmp_path):
    r = run_page(tmp_path, [{"eval": """
      SESSION = { id: "s", source_type: "asbplayer" };
      SEGS = [{ start: 1, end: 2, text: "a", tokens: [] }];
      let n = 0; const real = fetch;
      fetch = (u, o) => { if (String(u).includes("capture")) n++; return real(u, o); };
      mineQuick(0, "a"); mineQuick(0, "a"); mine(0, "a"); return n;"""}],
        search="?embed=disney", hold=("POST /api/asbplayer/capture",),
        responses={"POST /api/asbplayer/capture": {"segment_index": 0}})
    assert r["results"][0] == 1


# which film it is

def _tab(tid, film):
    return {**DISNEY, "id": tid, "title": f"{film} | Disney+",
            "loadedSubtitles": [{"trackNumber": 0, "fileName": f"{film} - English · [CC].vtt"}]}


@pytest.mark.parametrize("film, other", [("Frozen", "Frozen 2"), ("Toy Story", "Toy Story 3")])
def test_the_film_and_not_its_sequel(monkeypatch, film, other):
    _online(monkeypatch, [_tab("b", other), _tab("a", film)])
    assert main._asb_media(None, "disney", film)["id"] == "a"
    assert main._asb_media(None, "disney", other)["id"] == "b"


def test_the_app_offers_the_film_by_its_name(env, monkeypatch):  # noqa: F811
    """An "Open here" at the top of the Netflix page, without the end of the subtitle file name."""
    _online(monkeypatch, [DISNEY])
    assert env.get("/api/netflix/guide").json()["offer"] == {"name": SUBS, "title": "Te Amo, Beth Cooper"}
    _open(env, site="disney")
    assert env.get("/api/netflix/guide").json()["offer"] is None, "ya la enseña la capa"
    _open(env, site="otra")
    assert main._NF_STATE["layer"] == {"disney"}, "solo webs que conoce"


def test_a_trailer_on_youtube_is_not_disney():
    assert main._asb_site({"title": "Loki | Official Trailer | Disney+ - YouTube"}) == ""
    assert main._asb_site(DISNEY) == "disney"


def test_a_film_without_a_name_is_not_called_netflix():
    assert main._asb_title(" - English · [CC].vtt", "disney") == "Disney+"


def test_another_film_with_the_same_name_does_not_keep_the_audio():
    """Two films with the same title share the file name."""
    old = [{"start": 600, "end": 602, "text": "Remember who you are.", "audio_file": "a.mp3"}]
    new = [{"start": 600.4, "end": 602.4, "text": "Look at the stars."}]
    main._asb_merge_media(old, new)
    assert "audio_file" not in new[0]
    same = [{"start": 600.4, "end": 602.4, "text": "Remember who you are!"}]
    main._asb_merge_media(old, same)
    assert same[0]["audio_file"] == "a.mp3"


# ---------- the store package ----------

def test_the_store_package_only_asks_for_netflix():
    """The first store version asks only for Netflix (decided on 24 Dec)."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_extension as b
    assert b.problems() == []
    files = b.read_files()
    m = json.loads(files["manifest.json"])
    assert "disney" not in json.dumps(m)
    assert [c["js"] for c in m["content_scripts"]] == [["record.js", "content.js"], ["page.js", "page-subs.js"]]
    assert not [f for f in files if "disney" in f]


@needs_node
def test_while_recording_only_what_holds_the_video_is_left(tmp_path):
    # other extensions hang their buttons from <html>, outside the page's body
    marks = """[w.v, w.box, w.doc.body, w.doc.documentElement, w.bar].map((e) => e.hasAttribute('data-linguaminer-video'))"""
    before, during, css, after = netflix(tmp_path, [
        "w.bar = new w.El('div'); w.doc.body.appendChild(w.bar);" + UP + f"return {marks};",
        "w.win.LMRecord = { line: async (io) => { w.io = io; return {}; } };"
        "w.app({ type: 'cmd', op: 'record', id: 1, start: 1, end: 2 });"
        f"w.io.alone(true); return {marks};",
        "return w.css('linguaminer-only-video');",
        f"w.io.alone(false); return [...{marks}, w.css('linguaminer-only-video')];"])
    assert before == [False] * 5
    assert during == [True, True, True, True, False]
    assert css == "[data-linguaminer-video] > :not([data-linguaminer-video]) { opacity: 0 !important; }"
    assert after == [False] * 5 + [""]

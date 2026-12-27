"""The translation under the line, blurred until it is asked for: optional, off by
default, with its switch in the player's menu and in Settings, and a key."""
import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config
from tests.fakebrowser import run_page
from tests.test_embed_web import SESSION, SETTINGS
from tests.test_player_layout import I18N_JS, _base, _by_id
from tests.test_style_tokens import _css, _rules

ROOT = Path(__file__).resolve().parent.parent
APP_JS = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

LINES = [{"start": 10 * i, "end": 10 * i + 4, "text": f"Línia {i}.", "tokens": [], "para": i,
          "text_es": f"Línea {i}.", "es_b": "es"} for i in range(1, 5)]
FILM = {**SESSION, "transcript": LINES, "source_type": "local", "media_url": "/media-file/A", "srt_source": "srt"}
KEYS = dict(main.DEFAULT_SETTINGS["keymap"])

# what the page would have in a real browser: classes and attributes that can be read
MORE = """
  const posts = [], notes = []; const f = fetch;
  fetch = (u, o) => { if (o && o.method === 'POST' && String(u) === '/api/settings') posts.push(JSON.parse(o.body)); return f(u, o); };
  const real = (el) => { const cls = new Set(), att = {};
    el.classList = { toggle: (c, v = !cls.has(c)) => { cls[v ? 'add' : 'delete'](c); }, add: (c) => cls.add(c),
      remove: (c) => cls.delete(c), contains: (c) => cls.has(c) };
    el.setAttribute = (k, v) => { att[k] = String(v); }; el.removeAttribute = (k) => { delete att[k]; };
    el.getAttribute = (k) => att[k] ?? null; return el; };
  const es = real($('overlay-es')), sw = real($('blur-btn')), dual = real($('dual-btn'));
  const covered = () => es.classList.contains('covered');
  const mouse = (over, pointerType = 'mouse') => es[over ? 'onpointerenter' : 'onpointerleave']({ pointerType });
  lineToast = (m) => notes.push(m);
"""


def page(tmp_path, code, *, settings=None, site="", session=FILM, **responses):
    answers = {"/api/settings": {**SETTINGS, "keymap": KEYS, **(settings or {})}, "/api/sessions/A": session,
               "POST /api/settings": {}} | responses
    r = run_page(tmp_path, [{"eval": MORE + code}], search=f"?embed={site}&ticket=t" if site else "", responses=answers)
    assert not r["errors"], r["errors"]
    return r["results"][0]


ON = {"dual_blur": True}
OPEN = "await openSession('A'); setCur(0);\n"


# ---------- the setting and the key ----------

def client(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def test_off_until_asked_for_and_remembered(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/settings").json()["dual_blur"] is False
    assert c.post("/api/settings", json={"dual_blur": 1}).status_code == 400
    try:
        assert c.post("/api/settings", json={"dual_blur": True}).json()["dual_blur"] is True
        assert c.get("/api/settings").json()["dual_blur"] is True
    finally:
        c.post("/api/settings", json={"dual_blur": False})


def test_a_letter_already_taken_stays_with_its_owner(tmp_path):
    """Whoever had put V on something else, before V meant this: two actions on one key,
    and then no key could be changed (they can't repeat)."""
    c = client(tmp_path)
    before = config.read_settings()
    try:
        config.write_settings({**before, "keymap": {"next": "v", "prev": "x"}})
        km = c.get("/api/settings").json()["keymap"]
        assert km["next"] == "v" and km["prev"] == "x"
        assert km["reveal"] not in ("k", "y"), "those two have a fixed use"
        assert len(set(km.values())) == len(km)
        r = c.post("/api/settings", json={"keymap": {"mine": "z"}})
        assert r.status_code == 200 and r.json()["keymap"]["mine"] == "z"
        # chosen by hand, it is like any other
        assert c.post("/api/settings", json={"keymap": {"reveal": "h"}}).json()["keymap"]["reveal"] == "h"
    finally:
        config.write_settings(before)


def test_the_same_keys_on_both_sides():
    js = re.search(r"const DEFAULT_KEYMAP = (\{.*?\});", APP_JS, re.S).group(1)
    assert dict(re.findall(r'(\w+): "(\w)"', js)) == KEYS
    actions = re.search(r"const ACTIONS = \[(.*?)\]", APP_JS, re.S).group(1)
    assert set(re.findall(r'"(\w+)"', actions)) == set(KEYS), "each one can be changed in Settings"


# ---------- the switch ----------

def test_the_switch_is_under_the_dual_one():
    items = [n.attrs.get("id") for n in _by_id("more-menu").children]
    assert items.index("blur-btn") == items.index("dual-btn") + 1
    b = _by_id("blur-btn")
    assert b.attrs.get("role") == "menuitemcheckbox" and b.attrs.get("aria-checked") == "false"
    assert b.attrs.get("class") == _by_id("dual-btn").attrs.get("class")
    assert _by_id("set-blur").attrs.get("type") == "checkbox"


@needs_node
def test_turning_it_on_brings_the_translation_and_off_takes_it_away(tmp_path):
    got = page(tmp_path, OPEN + """const seen = () => [DUAL, covered(), sw.getAttribute('aria-checked'), $('set-blur').checked];
      const a = seen(); sw.onclick(); const b = seen(); sw.onclick(); const c = seen();
      $('set-blur').checked = true; $('set-blur').onchange(); const d = seen();
      $('set-blur').checked = false; $('set-blur').onchange(); return [a, b, c, d, seen(), posts];""")
    off, on = [False, False, "false", False], [True, True, "true", True]
    assert got == [off, on, off, on, off, [{"dual_blur": v} for v in (True, False, True, False)]]


@needs_node
def test_turning_it_off_leaves_the_translation_as_it_was(tmp_path):
    """What the person had, or asked for meanwhile, stays; what the blurring brought, goes."""
    flip = "await setBlur(true); await setBlur(false); "
    seen = "return [DUAL, HIDE_ES, es.hidden];"
    assert page(tmp_path, OPEN + "setDual(true); " + flip + seen) == [True, False, False]
    assert page(tmp_path, OPEN + "setDual(true); toggleHidden(true); " + flip + seen) == [True, True, True]
    assert page(tmp_path, OPEN + "await setBlur(true); setDual(false); setDual(true); await setBlur(false); " + seen) == [True, False, False]
    assert page(tmp_path, OPEN + "await setBlur(true); setDual(false); await setBlur(false); " + seen) == [False, False, True]
    # a film opened with it on: without the setting, the translation was only there blurred
    assert page(tmp_path, OPEN + "await setBlur(false); " + seen, settings=ON) == [False, False, True]
    assert page(tmp_path, OPEN + "await setBlur(false); " + seen, settings={**ON, "dual_default": True}) == [True, False, False]


@needs_node
def test_a_translation_hidden_with_the_key_comes_back_too(tmp_path):
    got = page(tmp_path, OPEN + "setDual(true); toggleHidden(true); setBlur(true); return [HIDE_ES, es.hidden, covered()];")
    assert got == [False, False, True]


@needs_node
@pytest.mark.parametrize("site", ["", "netflix", "web"])
def test_the_next_film_starts_the_same_way(tmp_path, site):
    """Also with "translation underneath on open" off: blurred, but there."""
    code = OPEN + "return [DUAL, es.hidden, covered(), es.getAttribute('aria-hidden')];"
    assert page(tmp_path, code, settings=ON, site=site) == [True, False, True, "true"]
    assert page(tmp_path, code, site=site) == [False, True, False, None]


@needs_node
def test_a_guest_can_use_it_without_an_error(tmp_path):
    """On somebody else's LinguaMiner the settings can't be changed: it lasts the visit."""
    code = OPEN + "$('toast').textContent = ''; await setBlur(true); return [covered(), $('toast').textContent];"
    no = {"error": "x", "error_key": "err.host_only"}
    assert page(tmp_path, code, **{"POST /api/settings": no}) == [True, ""]
    assert page(tmp_path, code, **{"POST /api/settings": {"error": "disk full"}}) == [True, "disk full"]


@needs_node
def test_it_says_how_to_see_it(tmp_path):
    """Also when the translation goes with the blurring: it might look like the wrong thing."""
    keys = {"keymap": {**KEYS, "dual": "h"}}
    code = OPEN + "await setBlur(true, true); await setBlur(false, true); return notes;"
    on = "Translation blurred: hover it or press V to see it"
    assert page(tmp_path, code, settings=keys) == [on, "Translation removed: press H to show it"]
    assert page(tmp_path, OPEN + "setDual(true); " + code.removeprefix(OPEN)) == [on, "Translation no longer blurred"]
    hidden = OPEN + "setDual(true); toggleHidden(true); notes.length = 0; " + code.removeprefix(OPEN)
    assert page(tmp_path, hidden)[1] == "Translation removed: press ⇧W to show it"


# ---------- seeing it ----------

@needs_node
def test_the_mouse_clears_it_only_while_it_is_there(tmp_path):
    got = page(tmp_path, OPEN + """const out = []; mouse(true); out.push(covered(), es.getAttribute('aria-hidden'));
      mouse(false); out.push(covered()); mouse(true, 'touch'); out.push(covered()); return out;""", settings=ON)
    assert got == [False, None, True, True], "a finger is a tap, not a mouse left there"


@needs_node
def test_the_key_uncovers_this_line_and_not_the_next(tmp_path):
    got = page(tmp_path, OPEN + """const out = []; revealEs(); out.push(covered()); renderOverlay(); out.push(covered());
      setCur(-1); setCur(0); out.push(covered());          // a gap, and the same line again
      revealEs(); out.push(covered()); revealEs();
      setCur(1); out.push(covered()); setCur(0); out.push(covered()); return out;""", settings=ON)
    assert got == [False, False, False, True, True, True]


@needs_node
def test_a_tap_uncovers_it(tmp_path):
    assert page(tmp_path, OPEN + "es.onclick(); const a = covered(); es.onclick(); return [a, covered()];",
                settings=ON) == [False, True]


@needs_node
def test_with_nothing_blurred_the_key_does_nothing(tmp_path):
    got = page(tmp_path, OPEN + """setDual(true); revealEs(); await setBlur(true); const a = covered();
      setDual(false); revealEs(); setDual(true); return [a, covered()];""")
    assert got == [True, True], "what wasn't in sight doesn't come uncovered later"


@needs_node
def test_it_lets_the_film_and_the_words_be(tmp_path):
    """Under a mouse left on the translation, the next line may be shorter and a word end
    up there: it doesn't open by itself, nor stop the film."""
    got = page(tmp_path, OPEN + """PTR.x = 5; PTR.y = 6; V.pause = () => { throw new Error('paused'); };
      mouse(true); const pop = $('word-pop').hidden; setCur(1); const a = { ...HOVER_MUTE };
      HOVER_MUTE = null; mouse(false); setCur(2); return [pop, a, HOVER_MUTE];""", settings=ON)
    assert got == [True, {"x": 5, "y": 6}, None]


@needs_node
def test_the_controls_wait_for_the_mouse_and_do_not_come_by_themselves(tmp_path):
    """In full screen the line goes up and down with them: hidden under a mouse left on the
    translation, the line left the mouse, they came back, and so on for ever."""
    code = OPEN + """const wrap = real($('video-wrap')); let n = 0; wakeControls = () => { n++; }; setDual(true);
      mouse(true); mouse(false); const out = [n, esPeek()];
      wrap.classList.add('hide-ctl'); mouse(true); out.push(esPeek()); mouse(false); out.push(n); return out;"""
    assert page(tmp_path, code, settings=ON) == [1, False, True, 1]
    assert page(tmp_path, code) == [0, False, False, 0], "without blurring, as always"


def test_the_words_window_shows_its_own():
    """Whoever clicks a word is asking: only the line under the subtitle is blurred. And
    it's covered at once: on its way, the next line could be read."""
    assert _base("#overlay-es.covered", "color") == "transparent"
    rules = [(s, d) for sels, d in _rules(_css()) for s in sels if ".covered" in s]
    assert {s for s, _d in rules} == {"#overlay-es.covered", "#overlay-es:not(.covered)"}
    assert all("transition" not in d for s, d in rules if s == "#overlay-es.covered")
    assert _base("#overlay-es", "transition") is None


# ---------- over a page ----------

def test_the_bar_over_a_page_has_the_same_switch():
    """There is no menu there: the bar that comes down with the mouse at the top."""
    b = _by_id("nf-blur")
    assert b in list(_by_id("nf-bar").walk())
    assert b.tag == "button" and b.attrs.get("type") == "button" and b.attrs.get("aria-pressed") == "false"
    assert b.attrs.get("class") == _by_id("nf-sync").attrs.get("class")
    assert I18N_JS.count(f'"{b.attrs["data-i18n"]}":') == 3
    # on or off is a mark, the one of the menu, and not only a colour
    for state in ("", '[aria-pressed="true"]'):
        menu = "#more-menu .mi.toggle" + state.replace("aria-pressed", "aria-checked") + "::before"
        assert [d for sels, d in _rules(_css()) if menu in sels] == [d for sels, d in _rules(_css()) if f"#nf-blur{state}::before" in sels]


def test_the_bar_goes_in_a_narrow_video():
    """Three buttons and the words: what doesn't fit goes to another row, not out of sight."""
    assert _base("body.embed #nf-bar", "flex-wrap") == "wrap"
    assert _base("#nf-tools", "flex-wrap") == "wrap"
    assert "100vw - 32px" in _base("body.embed #nf-bar", "max-width")


@needs_node
def test_the_notice_goes_under_the_bar(tmp_path):
    """It came out over the button just pressed, and the bar is taller in a narrow video."""
    got = page(tmp_path, OPEN + """const at = {}; document.body.style.setProperty = (k, v) => { at[k] = v; };
      const bar = real($('nf-bar')); bar.hidden = false; bar.offsetTop = 56; bar.offsetHeight = 134;
      nfBarHover(true); return [bar.classList.contains('show'), at];""", site="web")
    assert got == [True, {"--nf-end": "190px"}]
    assert _base("body.embed:has(#nf-bar.show) #toast", "top") == "calc(var(--nf-end, 103px) + 10px)"


@needs_node
def test_the_bar_goes_after_resting_on_it(tmp_path):
    """Pressing a button tells it that the pointer left (the page lost the keyboard). It is
    still there; when it does go, in one move or out of the window, there may be no other word."""
    got = page(tmp_path, OPEN + """let next = null; clearTimeout = () => { next = null; };
      setTimeout = (f, ms) => { if (ms === NFB_HIDE_MS) next = f; return 1; };
      const second = () => { const f = next; next = null; if (f) f(); };
      const bar = real($('nf-bar')); bar.hidden = false;
      bar.getBoundingClientRect = () => ({ left: 100, right: 700, top: 56, bottom: 103 });
      const shown = () => bar.classList.contains('show'), rest = () => {
        nfBarHover(true); [EMBED_PX, EMBED_PY] = [400, 80]; nfBarFollow(400, 80); nfBarHover(false); second(); second(); };
      rest(); const on = shown(); [EMBED_PX, EMBED_PY] = [420, 400]; nfBarFollow(420, 400); second(); const below = shown();
      rest(); EMBED_RELEASED = -1000; embedRelease(); second(); return [on, below, shown()];""", site="web")
    assert got == [True, False, False]


@needs_node
@pytest.mark.parametrize("site", ["netflix", "web"])
def test_the_button_of_the_bar(tmp_path, site):
    got = page(tmp_path, OPEN + """const sent = []; EMBED_ORIGIN = 'x'; window.parent = { postMessage: (m) => sent.push(m.type) };
      const b = real($('nf-blur')); let left = 0; b.blur = () => { left++; };
      const press = (detail) => b.onclick({ detail, currentTarget: b });
      const seen = () => [covered(), b.getAttribute('aria-pressed'), sw.getAttribute('aria-checked'), $('set-blur').checked, DUAL];
      press(1); const on = seen(); press(0); const off = seen(); sw.onclick(); const menu = seen();
      return [on, off, menu, posts, left, sent.includes('cmd'), notes.length, b.title];""", site=site)
    on, off = [True, "true", "true", True, True], [False, "false", "false", False, False]
    assert got == [on, off, on, [{"dual_blur": True}, {"dual_blur": False}, {"dual_blur": True}],
                   1, False, 3, "Blur the translation (⇧V)"], "with the mouse, the keyboard goes back to the film"


@needs_node
def test_over_a_page_it_has_its_key(tmp_path):
    keys = page(tmp_path, "return embedKeys().list;", site="netflix")
    assert KEYS["reveal"] in keys
    assert json.dumps(keys).count(f'"{KEYS["reveal"]}"') == 1

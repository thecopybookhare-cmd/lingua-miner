"""PR 4 · task 1: the player with the video on the left and a 270 px column."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_shell import ROOT_NODE, _by_id, _fn
from tests.test_style_tokens import _css, _decl, _rules

I18N_JS = (Path(__file__).resolve().parent.parent / "static" / "i18n.js").read_text(encoding="utf-8")
APP_JS_PATH = Path(__file__).resolve().parent.parent / "static" / "app.js"
APP_JS = APP_JS_PATH.read_text(encoding="utf-8")


def _contains(outer, inner):
    return any(n is inner for n in outer.walk())


def test_side_panel_holds_the_column():
    side, video_col = _by_id("side-panel"), _by_id("video-col")
    assert not _contains(video_col, side)
    assert _by_id("stage") is side.parent
    for i in ("panel-tabs", "subs", "words-view", "subs-empty"):
        assert _contains(side, _by_id(i)), i
    assert "hidden" not in side.attrs
    assert "hidden" in _by_id("subs-empty").attrs


def test_panel_tabs_are_a_segmented_selector():
    tabs = _by_id("panel-tabs")
    assert tabs.attrs.get("role") == "group"
    assert [b.attrs["id"] for b in tabs.walk() if b.tag == "button"] == ["tab-subs", "tab-words", "tab-best"]
    assert _decl(".ptab.on", "background") == "var(--seg-on)"
    assert _decl("#panel-tabs", "background") == "var(--well)"


def test_side_panel_is_the_spec_column():
    assert _base("#side-panel", "width") == "270px"
    assert _base("#side-panel", "background") == "var(--surf)"
    assert "var(--line)" in (_base("#side-panel", "border-left") or "")


def _base(selector, prop):
    """The value of the rule that is exactly `selector` (the first: not the
    fullscreen, embed or @media one)."""
    for sels, decls in _rules(_css()):
        if selector in sels and prop in decls:
            return decls[prop]
    return None


def test_video_corner():
    assert _base("#video-wrap", "border-radius") == "10px"


def test_line_times():
    assert _decl(".seg .time", "font-size") == "13px"
    assert _decl(".seg .time", "color") == "var(--dim)"
    assert _decl(".seg .time", "font-variant-numeric") == "tabular-nums"


def test_help_line_is_gone():
    assert not [n for n in ROOT_NODE.walk() if n.attrs.get("id") == "help-line"]
    assert "help-line" not in _css()
    assert "help-line" not in APP_JS


def _media(query):
    """The body of an @media; the width accepts "1099px" or "1099.98px"."""
    css = _css()
    pat = re.escape("@media (" + query + ")").replace("px", r"(?:\.98)?px", 1)
    m = re.search(pat + r"\s*\{", css)
    assert m, query
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[m.end():i - 1]


def test_narrow_rules():
    mid = _rules(_media("max-width: 1099px"))
    hides = [d for sels, d in mid
             if any("#side-panel" in s and ":not(.col-open)" in s for s in sels)]
    assert hides and hides[0].get("display") == "none"
    low = dict((s, d) for sels, d in _rules(_media("max-width: 759px")) for s in sels)
    assert low["#stage"].get("flex-direction") == "column"
    # below 760 px the column goes under the video, always in view
    assert any("#side-panel" in s and d.get("display") == "block" for s, d in low.items())


def test_set_panel_mode_shows_one_view():
    m = re.search(r"function setPanelMode\(mode\) \{(.*?)\n\}\n", APP_JS, re.S)
    assert m
    body = m.group(1)
    for ident in ("subs", "words-view", "card-panel", "subs-empty"):
        assert ident in body, ident
    assert ".hidden" in body
    wrap = re.search(r"function setPanelTab\(t\) \{(.*?)\n\}\n", APP_JS, re.S).group(1)
    assert "setPanelMode(" in wrap


def test_toggle_browser_uses_col_open_when_narrow():
    body = re.search(r"function toggleBrowser\(\) \{(.*?)\n\}\n", APP_JS, re.S).group(1)
    assert "col-open" in body and "WIDE.matches" in body
    assert 'matchMedia("(min-width: 1100px)")' in APP_JS


# ---------- task 2: transcribing from the column ----------
def test_empty_column_offers_transcription():
    empty = _by_id("subs-empty")
    assert _contains(empty, _by_id("model-select"))
    btn = _by_id("transcribe-btn")
    assert _contains(empty, btn)
    assert "primary" in btn.attrs.get("class", "").split()
    labels = [n for n in empty.walk() if n.tag == "label" and n.attrs.get("for") == "subs-input"]
    assert labels, "falta la etiqueta de #subs-input dentro de #subs-empty"


def test_subs_input_outside_hidden_containers():
    """WebKit may refuse to open the picker of an input inside a hidden subtree."""
    inp = _by_id("subs-input")
    assert not _contains(_by_id("subs-empty"), inp)
    assert inp.parent is _by_id("player")       # neither the column nor the video: they get hidden
    assert "hidden" not in inp.attrs


def test_empty_column_texts():
    want = {
        "es": ("Este vídeo aún no tiene subtítulos", "o adjunta un .srt"),
    }
    for key in ("pl.empty_title", "pl.empty_hint", "pl.attach_srt"):
        assert I18N_JS.count(f'"{key}":') == 3, key
    for text in want["es"]:
        assert text in I18N_JS
    assert "pl.no_transcript" not in I18N_JS and "pl.no_transcript" not in APP_JS


def test_live_wait_lives_in_the_empty_column():
    body = _fn("renderSegs")
    assert "pl.live_wait" not in body and "pl.no_transcript" not in body
    assert 'setPanelMode("empty")' in body
    assert "pl.live_wait" in _fn("renderEmpty")
    i = APP_JS.index('$("transcribe-btn").onclick')
    handler = APP_JS[i:APP_JS.index("\n};", i)]
    assert "start" in handler and "followLive(" in handler


def test_subtitles_tab_without_lines_keeps_the_offer():
    body = _fn("setPanelTab")
    guard = body.index("!SEGS.length")
    assert guard < body.index("setPanelMode(t)")
    head = body[guard:body.index("setPanelMode(t)")]
    assert 'setPanelMode("empty")' in head and "renderEmpty()" in head and 'PANEL_TAB = "subs"' in head


# ---------- task 3: the controls and the "More" menu ----------
def _inside(outer_id, ids):
    outer = _by_id(outer_id)
    return [i for i in ids if not _contains(outer, _by_id(i))]


def test_controls_outside_the_menu():
    ctl, menu = _by_id("controls"), _by_id("more-menu")
    for i in ("play-btn", "time-cur", "seek", "prev-btn", "replay-btn", "next-btn",
              "speed-btn", "fs-btn", "more-btn"):
        n = _by_id(i)
        assert _contains(ctl, n), i
        assert not _contains(menu, n), i


def test_more_menu_holds_the_rest():
    menu = _by_id("more-menu")
    assert menu.attrs.get("role") == "menu"
    assert _contains(_by_id("controls"), menu)
    assert not _inside("more-menu", (
        "quality-wrap", "dual-btn", "autopause-btn", "condensed-btn", "offset-ctl",
        "browser-btn", "retranscribe-btn", "attach-btn", "condensed-dl", "shortcuts-btn", "sync-open"))
    assert not [n for n in ROOT_NODE.walk() if n.attrs.get("id") == "player-top"]
    assert "player-top" not in _css()


def test_menu_items_are_menu_roles():
    toggles = ("dual-btn", "autopause-btn", "condensed-btn", "browser-btn")
    actions = ("retranscribe-btn", "attach-btn", "condensed-dl", "shortcuts-btn",
               "offset-minus", "offset-plus", "quality-btn", "sync-open")
    for i in toggles:
        n = _by_id(i)
        assert n.tag == "button" and n.attrs.get("role") == "menuitemcheckbox", i
        assert n.attrs.get("aria-checked") in ("true", "false"), i
    for i in actions:
        n = _by_id(i)
        assert n.tag == "button" and n.attrs.get("role") == "menuitem", i
    more = _by_id("more-btn")
    assert more.attrs.get("aria-haspopup") == "menu"
    assert more.attrs.get("aria-controls") == "more-menu"
    assert more.attrs.get("aria-expanded") == "false"
    assert "hidden" in _by_id("more-menu").attrs


def test_menu_texts_are_translated():
    for i in ("dual-btn", "autopause-btn", "condensed-btn", "browser-btn", "retranscribe-btn",
              "attach-btn", "condensed-dl", "shortcuts-btn", "sync-open"):
        keys = [n.attrs["data-i18n"] for n in _by_id(i).walk() if n.attrs.get("data-i18n")]
        assert keys, i
    for key in ("pl.more", "pl.retranscribe", "pl.attach_menu", "pl.redo_title", "pl.redo_hint",
                "pl.prev", "pl.replay", "pl.next", "pl.sync"):
        assert I18N_JS.count(f'"{key}":') == 3, key
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="i-more"' in html


def test_prev_replay_next_have_words():
    for i, key in (("prev-btn", "pl.prev"), ("replay-btn", "pl.replay"), ("next-btn", "pl.next")):
        n = _by_id(i)
        assert any(c.attrs.get("data-i18n") == key for c in n.walk()), i
        assert any(c.tag == "svg" for c in n.walk()), i


def test_seek_in_accent():
    assert _base("#seek", "accent-color") == "var(--acc)"


def test_controls_below_the_video():
    ctl = _by_id("controls")
    assert _contains(_by_id("video-col"), ctl)
    assert not _contains(_by_id("video-wrap"), ctl)
    assert _base("#controls", "position") in (None, "static", "relative")


def test_controls_float_in_fullscreen():
    rules = _rules(_css())
    fs = [(s, d) for sels, d in rules for s in sels
          if "#controls" in s and ("#video-col:fullscreen" in s or "#video-col.fake-fs" in s)]
    assert any(d.get("position") == "absolute" for s, d in fs)
    for scope in ("#video-col:fullscreen", "#video-col.fake-fs"):
        hide = [d for s, d in fs if s.startswith(scope) and "hide-ctl" in s]
        assert hide and hide[0].get("opacity") == "0", scope
    # outside fullscreen, nothing hides the controls
    for sels, _d in rules:
        for s in sels:
            if "hide-ctl" in s and "#controls" in s:
                assert "fullscreen" in s or "fake-fs" in s, s
    # and the line only moves up above them in fullscreen
    for sels, _d in rules:
        for s in sels:
            if ":not(.hide-ctl) #overlay-sub" in s:
                assert any(k in s for k in ("fullscreen", "fake-fs", "body.embed")), s


def test_more_menu_floats():
    assert _base("#more-menu", "background") == "var(--pop)"
    assert "1px solid" in _base("#more-menu", "border")
    assert _base("#more-menu", "border-radius") == "10px"
    assert _base("#more-menu", "box-shadow") == "var(--shadow-pop)"
    assert "150ms" in (_base("#more-menu:not([hidden])", "animation") or "")
    assert "prefers-reduced-motion" in _css()


def test_more_menu_js():
    assert "function openMoreMenu(" in APP_JS and "function closeMoreMenu(" in APP_JS
    main = APP_JS.index("// the sidebar (⌃⌘S")
    esc = APP_JS.index('e.key === "Escape"', main)
    block = APP_JS[esc:esc + 400]
    assert "closeMoreMenu()" in block and '$("more-btn").focus()' in block
    assert block.index("closeMoreMenu()") < block.index("closePopup()")
    assert '$("shortcuts-btn").onclick' in APP_JS and "toggleHelp()" in APP_JS[APP_JS.index('$("shortcuts-btn").onclick'):][:120]
    assert '$("subs-input").click()' in APP_JS
    assert "popupsOpen" not in _fn("openMoreMenu") + _fn("closeMoreMenu")


def test_redo_offer():
    body = _fn("renderEmpty")
    assert "redo" in body.lower() and "SEGS.length" in body
    i = APP_JS.index('$("retranscribe-btn").onclick')
    handler = APP_JS[i:APP_JS.index("\n};", i)]
    assert 'setPanelMode("empty")' in handler and "model-select" in handler and "focus" in handler
    assert "transcribe-btn" not in handler.replace('"retranscribe-btn"', "")   # doesn't transcribe at the same time
    j = APP_JS.index('$("redo-cancel").onclick')
    assert "setPanelMode(PANEL_TAB)" in APP_JS[j:j + 120]
    empty = _by_id("subs-empty")
    for i2 in ("redo-title", "redo-hint", "redo-cancel"):
        assert _contains(empty, _by_id(i2)), i2
    assert _by_id("redo-cancel").attrs.get("data-i18n") == "btn.cancel"
    assert "primary" not in _by_id("redo-cancel").attrs.get("class", "").split()


# ---------- task 3, fix round 1 ----------
def test_subs_input_has_no_hidden_ancestor():
    """The file picker doesn't hang from the column or the video (which get
    hidden)."""
    inp = _by_id("subs-input")
    n, ancestors = inp.parent, []
    while n is not None:
        ancestors.append(n.attrs.get("id"))
        n = n.parent
    assert "side-panel" not in ancestors and "video-col" not in ancestors, ancestors
    assert "player" in ancestors
    assert any(n2.attrs.get("for") == "subs-input" for n2 in _by_id("subs-empty").walk())


def test_fullscreen_hides_the_cursor_with_the_controls():
    hits = [d for sels, d in _rules(_css())
            if any("hide-ctl" in s and "#video-wrap" in s and "#controls" not in s
                   and ("fullscreen" in s or "fake-fs" in s) for s in sels)
            and d.get("cursor") == "none"]
    assert hits


def test_menu_close_mutes_word_hover_until_the_pointer_moves():
    assert "HOVER_MUTE" in _fn("closeMoreMenu")
    i = APP_JS.index("tok.onmouseenter = () => {")
    assert "HOVER_MUTE" in APP_JS[i:i + 200]
    j = APP_JS.index('document.addEventListener("mousemove"')
    assert "HOVER_MUTE = null" in APP_JS[j:j + 300]


def test_narrow_video_column_drops_the_button_words():
    assert _base("#controls", "container-type") == "inline-size"
    css = _css()
    m = re.search(r"@container\s*\(max-width:\s*(\d+)px\)\s*\{(?=\s*\.ctl-txt)", css)
    assert m and int(m.group(1)) >= 450
    depth, j = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(css[j], 0)
        j += 1
    body = css[m.end():j - 1]
    assert ".ctl-txt" in body and "display: none" in body
    for i in ("prev-btn", "replay-btn", "next-btn"):   # the accessible name stays in the title
        assert _by_id(i).attrs.get("data-i18n-title")


# ---------- task 4: the comprehension meter ----------

def _comp_parts(root):
    def cls(c):
        return [n for n in root.walk() if c in n.classes]
    return cls


def test_comp_replaces_the_chip():
    assert not [n for n in ROOT_NODE.walk() if n.attrs.get("id") == "comp-chip"]
    comp = _by_id("comp")
    assert _contains(_by_id("title-right"), comp)
    cls = _comp_parts(comp)
    track = cls("comp-track")
    assert len(track) == 1
    for c in ("comp-k", "comp-l", "comp-n"):
        assert len([n for n in track[0].walk() if c in n.classes]) == 1, c
    assert len([n for n in track[0].walk() if "comp-mark" in n.classes]) == 3
    assert len(cls("comp-text")) == 1
    assert "hidden" in comp.attrs and comp.attrs.get("data-i18n-title")


def test_nf_bar_uses_the_same_component():
    bar = _by_id("nf-bar")
    cls = _comp_parts(bar)
    assert len(cls("comp-track")) == 1 and len(cls("comp-text")) == 1
    assert cls("comp-text")[0] is _by_id("nf-bar-text")
    assert "nfb" not in _css().replace("#nf-bar-text", "")
    assert "nfb-" not in APP_JS


def test_comp_colors():
    assert _decl(".comp-k", "background") == "var(--acc)"
    assert _decl(".comp-l", "background") == "var(--w-learn)"
    assert _decl(".comp-n", "background") == "var(--w-new)"
    assert _decl(".comp-track", "background") == "var(--track)"
    assert _decl(".comp-track", "height") == "6px"
    assert _decl(".comp-track", "border-radius") == "3px"


def test_comp_marks_at_60_75_90():
    marks = [n for n in _by_id("comp").walk() if "comp-mark" in n.classes]
    assert [n.attrs.get("style", "").replace(" ", "").rstrip(";") for n in marks] == [
        "left:60%", "left:75%", "left:90%"]
    marks = [n for n in _by_id("nf-bar").walk() if "comp-mark" in n.classes]
    assert len(marks) == 3


def test_comp_text():
    for lang, new in (("es", "{0} nuevas"), ("ca", "{0} noves"), ("en", "{0} new")):
        assert f'"comp.new": "{new}"' in I18N_JS, lang
    assert '"comp.text": "Entiendes el {0} %"' in I18N_JS
    assert I18N_JS.count('"comp.text":') == 3 and I18N_JS.count('"comp.new":') == 3
    for gone in ("chip.comp", "nfb.text", "tip.comp_chip"):
        assert f'"{gone}"' not in I18N_JS and gone not in APP_JS


def test_comp_renderer_is_shared():
    body = _fn("renderComp")
    assert ".comp-text" in body and "data-level" in body or "dataset.level" in body
    for fn in ("updateComp", "renderNfBar"):
        assert "renderComp(" in _fn(fn), fn


def test_rec_chip_is_not_a_pill():
    chip = _by_id("rec-chip")
    assert chip.tag == "button" and chip.attrs.get("type") == "button"
    assert "badge" not in chip.classes


def test_title_bar_width_steps():
    css = _css()
    assert _base("#titlebar", "container-type") == "inline-size"
    steps = {}
    for m in re.finditer(r"@container\s*\(max-width:\s*(\d+)px\)\s*\{", css):
        depth, j = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        body = css[m.end():j - 1]
        for sel in (".comp-new", ".comp-level", ".rec-words"):
            if sel in body and "display: none" in body:
                steps[sel] = int(m.group(1))
    assert set(steps) == {".comp-new", ".comp-level", ".rec-words"}
    assert steps[".comp-new"] > steps[".comp-level"] > steps[".rec-words"]


def test_title_gives_way_not_the_meter():
    # a long file name: the title is cut with an ellipsis;
    # whatever is on the right keeps its content width
    for sel in ("#title-right", ".comp", "#rec-chip"):
        assert _decl(sel, "flex") == "none", sel
    assert _decl("#page-title", "min-width") == "0"
    assert _decl("#page-title", "overflow") == "hidden"
    assert _decl("#page-title", "text-overflow") == "ellipsis"
    assert _decl("#page-title", "flex") in (None, "0 1 auto", "1 1 auto")


# ---------- task 5: the word popup ----------

def test_word_pop_is_dark_and_floats():
    # R8: 12 px, not 10 (spec §3 and test_corner_radii)
    assert _decl("#word-pop", "color-scheme") == "dark"
    assert _decl("#word-pop", "width") == "345px"
    assert _decl("#word-pop", "background") == "var(--pop)"
    assert _decl("#word-pop", "border-radius") == "12px"
    assert _decl("#word-pop", "box-shadow") == "var(--shadow-pop)"


def test_create_card_is_the_one_purple_action():
    card, edit = _by_id("wp-card"), _by_id("wp-edit")
    assert "primary" in card.classes
    assert "primary" not in edit.classes
    for btn, key in ((card, "wp.create"), (edit, "wp.edit_first")):
        label, kbd = btn.children            # the text and, after it, its key
        assert label.attrs.get("data-i18n") == key and kbd.tag == "kbd"
    # the accessible name is the visible text: no aria-label
    assert "aria-label" not in card.attrs and "aria-label" not in edit.attrs
    for i in ("wp-card", "wp-edit"):
        assert not any(n.tag == "svg" for n in _by_id(i).walk()), i
    for lang_marker in ('"wp.create": "Crear tarjeta"', '"wp.edit_first": "Editar antes"'):
        assert lang_marker in I18N_JS
    assert len(re.findall(r'"wp\.create":', I18N_JS)) == 3
    assert len(re.findall(r'"wp\.edit_first":', I18N_JS)) == 3
    assert _decl("#wp-edit", "border-color") == "var(--btn-line)"


def test_status_stripes():
    base = "#wp-status button::after"
    assert _decl(base, "background") == "transparent"
    assert _decl('#wp-status [data-st="unknown"]::after', "background") == "var(--w-new)"
    assert _decl('#wp-status [data-st="learning"]::after', "background") == "var(--w-learn)"
    for st in ("known", "ignored"):
        assert _decl(f'#wp-status [data-st="{st}"]::after', "background") is None
    # a single greyish selector with 6 px corners and no box lines on .on
    assert _decl("#wp-status", "background") == "var(--well)"
    assert _decl("#wp-status button", "border-radius") == "6px"
    for sels, _d in _rules(_css()):
        if any(s.startswith("#wp-status button.on[") for s in sels):
            raise AssertionError("queda una raya inset en .on")
    # the chosen state is announced
    assert 'setAttribute("aria-pressed"' in _fn("markStatusButtons")


def test_tracking_key_still_5():
    assert '"5": "tracking"' in APP_JS
    assert APP_JS.count('"5": "tracking"') == 2


def test_word_pop_stays_inside_the_video():
    # R9: with the anchor inside #video-wrap, the popup is clipped to its
    # rectangle. If positionPopup stops reading #video-wrap (or branching
    # on the anchor), this test fails.
    body = _fn("positionPopup")
    assert '$("video-wrap")' in body
    assert re.search(r"\.contains\(\s*anchorEl\s*\)", body)
    assert "getBoundingClientRect" in body
    assert "maxWidth" in body


# ---------- task 5, fix round ----------

def test_word_pop_picks_its_side_by_room_inside_the_video():
    # F1: inside the video, above/below is decided with the space bounded by
    # the video; outside, with the window's. If `roomAbove = rect.top`
    # comes back as the only comparison, this test fails.
    body = _fn("positionPopup")
    assert re.search(r"rect\.top\s*-\s*gap\s*-\s*topLimit", body)
    assert re.search(r"bottomLimit\s*-\s*rect\.bottom\s*-\s*gap", body)
    assert body.index("topLimit =") < body.index("const above")
    assert body.index("bottomLimit =") < body.index("const above")
    above = body[body.index("const above"):].split(";", 1)[0]
    assert "inVideo" in above


def test_word_pop_does_not_clip_its_arrow():
    # F2: #word-pop doesn't clip (the arrow is at -8 px, outside the box); the
    # scrolling lives in #wp-body, which doesn't contain the arrow
    assert _decl("#word-pop", "overflow-y") in (None, "visible")
    assert _decl("#word-pop", "overflow") in (None, "visible")
    assert _decl("#word-pop", "display") == "flex"
    assert _decl("#word-pop", "flex-direction") == "column"
    assert _decl("#word-pop[hidden]", "display") == "none"
    assert _decl("#wp-body", "overflow-y") == "auto"
    assert _decl("#wp-body", "min-height") == "0"
    assert _decl("#wp-body", "overscroll-behavior") == "contain"
    pop, body, arrow = _by_id("word-pop"), _by_id("wp-body"), _by_id("wp-arrow")
    assert body.parent is pop and arrow.parent is pop
    assert not _contains(body, arrow)
    for i in ("wp-word", "wp-status", "wp-examples", "wp-card"):
        assert _contains(body, _by_id(i)), i


def test_word_pop_has_the_speaker_beside_the_word_and_no_cross():
    """As in the mock-up: the word, its speaker next to it and nothing else on top.
    It closes with Esc, on clicking outside or on going back to the video."""
    pop = _by_id("word-pop")
    head = next(n for n in pop.walk() if "wp-head" in n.classes)
    assert [n.attrs["id"] for n in head.walk() if n.attrs.get("id")] == [
        "wp-word", "wp-replay", "wp-say", "wp-ipa"]
    assert "wp-close" not in (APP_JS_PATH.parent / "index.html").read_text(encoding="utf-8") + APP_JS
    assert _by_id("wp-ipa").parent is _by_id("wp-say")   # clicking the phonetics pronounces it
    assert _decl("#word-pop .wp-head", "flex-wrap") == "wrap"


def test_word_pop_reads_in_the_order_of_the_mockup():
    """Word, what it is (and the table of a verb), the sentence, senses, creating the
    card and its status; the rest, collapsed at the end."""
    pop = _by_id("word-pop")
    order = [n.attrs["id"] for n in pop.walk() if n.attrs.get("id") in (
        "wp-word", "wp-meta", "wp-sentence-es", "wp-senses", "wp-card", "wp-edit",
        "wp-status", "wp-more", "wp-examples", "wp-conj-btn", "wp-dict")]
    assert order == ["wp-word", "wp-meta", "wp-conj-btn", "wp-sentence-es", "wp-senses", "wp-card",
                     "wp-edit", "wp-status", "wp-more", "wp-examples", "wp-dict"]
    more = _by_id("wp-more")
    assert more.tag == "details" and "open" not in more.attrs
    for i in ("wp-gloss", "wp-examples", "wp-dict", "wp-def"):
        assert _contains(more, _by_id(i)), i
    row = next(n for n in pop.walk() if "wp-icons" in n.classes)
    assert [n.attrs["id"] for n in row.walk() if n.tag == "button"] == ["wp-card", "wp-edit"]
    assert _decl("#wp-card", "flex") == "1"
    assert _decl("#wp-edit", "flex") == "1"
    # the word doesn't give up its width to the IPA: that one neither grows nor shrinks
    assert _decl("#wp-ipa", "flex") in (None, "none", "0 0 auto")
    # and it still breaks if on its own it is wider than the row
    assert _decl("#wp-word", "overflow-wrap") == "anywhere"
    assert _decl(".wp-ic", "flex") == "none"



# ---------- task 6: the card editor in the column ----------
def test_card_panel_in_the_column():
    """Fails while #card-panel hangs from #video-col."""
    assert _contains(_by_id("side-panel"), _by_id("card-panel"))
    assert not _contains(_by_id("video-col"), _by_id("card-panel"))
    assert "hidden" in _by_id("card-panel").attrs


def test_card_actions():
    """Fails while the button says "Add to Anki" (card.add)."""
    send, cancel = _by_id("c-send"), _by_id("c-cancel")
    assert "primary" in send.classes
    assert send.attrs.get("data-i18n") == "card.create"
    row = send.parent
    assert "actions" in row.classes and cancel.parent is row
    assert row.children.index(cancel) < row.children.index(send)
    for lang in ('"card.create": "Crear tarjeta (⏎)"', '"card.create": "Crea la targeta (⏎)"',
                 '"card.create": "Make card (⏎)"'):
        assert lang in I18N_JS, lang
    assert "card.add" not in I18N_JS and "card.add" not in APP_JS


def test_card_panel_is_not_floating():
    """Fails while the base rule of #card-panel has a shadow or position: fixed."""
    assert _base("#card-panel", "box-shadow") is None
    assert _base("#card-panel", "position") != "fixed"
    assert _base("#card-panel", "background") == "var(--surf)"


def test_card_panel_floats_in_the_reader_and_in_fullscreen():
    """R13/R14: where no column is painted, the editor floats as before."""
    for host in ("#reader > #card-panel", "#video-col > #card-panel"):
        for prop, want in (("position", "fixed"), ("width", "350px"), ("height", "100vh"),
                           ("background", "var(--pop)"), ("box-shadow", "var(--shadow-pop)"),
                           ("z-index", "40")):
            found = None
            for sels, decls in _rules(_css()):
                if host in sels and prop in decls:
                    found = decls[prop]
            assert found == want, (host, prop, found)
        assert "var(--pop-line)" in (_base(host, "border-left") or "")


def test_card_panel_hidden_is_what_popups_watch():
    """Fails if setPanelMode stops using .hidden on #card-panel or popupsOpen stops
    checking it."""
    body = _fn("setPanelMode")
    assert '$("card-panel").hidden = mode !== "card"' in body
    assert re.search(r'const popupsOpen = .*!\$\("card-panel"\)\.hidden', APP_JS)


def test_card_tabs_hidden_while_the_editor_is_in_the_column():
    """R15: no tabs with the editor; only Cancel, Esc or creating close it."""
    assert '$("panel-tabs").hidden = mode === "card"' in _fn("setPanelMode")
    assert any("#panel-tabs[hidden]" in s and d.get("display") == "none"
               for s, d in _rules(_css()))
    assert "hidden" not in re.search(r"function setPanelTab\(t\) \{(.*?)\n\}\n", APP_JS, re.S).group(1)
    assert "hasta la tarea 6" not in APP_JS


def test_card_host_is_one_function():
    """R14: reader → #reader; fullscreen or fake-fs → #video-col; otherwise →
    #side-panel."""
    body = _fn("cardHost")
    assert body.index("FLOAT_READER") < body.index("fullscreenElement") < body.index("side-panel")
    assert "fake-fs" in body and 'return $("video-col")' in body and 'return $("reader")' in body
    # every place that enters or leaves fullscreen repositions the editor
    assert "placeCard()" in _fn("placeFloaters")
    assert "placeCard()" in _fn("setFakeFs")
    assert "placeCard()" in re.search(r'"fullscreenchange", \(\) => \{(.*?)\n\}\);', APP_JS, re.S).group(1)
    assert "setFakeFs(" in _fn("toggleFullscreen")
    assert 'classList.remove("fake-fs")' not in APP_JS.replace(_fn("setFakeFs"), "")
    assert 'classList.add("fake-fs")' not in APP_JS.replace(_fn("setFakeFs"), "")
    # the new spot is decided in one place: opening and repositioning use placeCard
    assert "placeCard()" in _fn("openCard")


def test_toggle_browser_does_nothing_with_the_editor_in_the_column():
    """R16: fails if toggleBrowser stops bailing out with the editor open in the
    column."""
    body = _fn("toggleBrowser")
    assert "cardInColumn()" in body
    assert body.index("cardInColumn()") < body.index("col-open")
    assert "return" in body[:body.index("col-open")]
    assert "keepCardPainted()" in re.search(r"WIDE\.addEventListener\(\"change\", (.*?)\n", APP_JS).group(1)
    assert "showColumn()" in _fn("keepCardPainted")


def test_card_open_saves_once_and_close_restores():
    """R17: the mode and the column are saved once; closing restores them."""
    placed = _fn("placeCard")
    assert re.search(r"entering = !CARD_SAVE;.*\n\s*if \(entering\) CARD_SAVE = \{ mode: .*shown: columnShown\(\)", placed)
    assert "CARD_SAVE =" not in _fn("openCard")
    closed = _fn("restoreColumn")
    for part in ("CARD_SAVE", "hideColumn()", "showColumn()", "PANEL_TAB", "SEGS.length",
                 "scrollBrowserTo(CUR)"):
        assert part in closed, part
    assert closed.index("CARD_SAVE = null") > closed.index("const s = CARD_SAVE")
    assert "restoreColumn()" in _fn("closeCard")
    assert "closeCard()" in _fn("closeSession")
    assert 'hidden = true; $("word-pop")' not in _fn("closeSession")
    assert APP_JS.count('$("c-cancel").onclick = () => closeCard()') == 1
    assert "closeCard()" in _fn("sendCard")
    esc = APP_JS[APP_JS.index('if (e.key === "Escape") {\n    // pages'):]
    assert "closeCard()" in esc[:300]
    assert '$("card-panel").hidden = true' not in APP_JS.replace(_fn("closeCard"), "")


def test_card_opening_scrolls_to_the_editor():
    """R18: opening scrolls the column to the start of the editor; below 760 px,
    brings the column into view."""
    body = _fn("openCard")
    assert "scrollIntoView" in body and "759.98px" in body
    assert "cardToTop()" in _fn("placeCard")
    assert 'behavior: "instant"' in _fn("cardToTop")   # #side-panel has scroll-behavior: smooth


def test_card_actions_stay_at_the_foot():
    """R18: Cancel and Create stay visible while the content scrolls."""
    assert _base("#card-panel .actions", "position") == "sticky"
    assert _base("#card-panel .actions", "bottom") == "0"
    assert _base("#card-panel .actions", "background") == "inherit"


def test_card_fits_the_narrow_column():
    """R18: nothing sticks out of the 270 px (254 of usable width)."""
    assert _base("#card-panel", "min-width") in (None, "0")
    assert _base("#c-audio", "min-width") == "0"
    row = _by_id("c-audio").parent
    assert "audio-row" in row.classes
    assert _base("#card-panel .audio-row", "flex-wrap") == "wrap"


# ---------- task 6, round 1: only closeCard() closes the editor ----------
def _src(name):
    """The full text of `function name(…) {…}` in app.js."""
    start = APP_JS.index(f"function {name}(")
    body = _fn(name)
    return APP_JS[start:APP_JS.index(body, start) + len(body)]


def _line(prefix):
    i = APP_JS.index(prefix)
    return APP_JS[i:APP_JS.index("\n", i)]


def _run_card(script):
    """Runs the editor state (real functions from app.js) with a minimal DOM; returns
    the JSON."""
    code = "\n".join([
        "const els = {};",
        "class El { constructor(id){ this.id=id; this.hidden=false; this.parentNode=null; this.scrollTop=0; this.log=[];"
        " this._c=new Set(); this.classList={contains:(c)=>this._c.has(c), add:(c)=>this._c.add(c),"
        " remove:(c)=>this._c.delete(c), toggle:(c,on)=>{ (on===undefined?!this._c.has(c):on)?this._c.add(c):this._c.delete(c); }}; }"
        " append(e){ e.parentNode=this; } scrollIntoView(o){ this.log.push(['into',o]); } scrollTo(o){ this.log.push(['to',o]); } }",
        "const $ = (id) => els[id] || (els[id] = new El(id));",
        "for (const id of ['side-panel','video-col','reader','card-panel','panel-tabs','tab-subs','tab-words',"
        "'subs','words-view','subs-empty','stage','browser-btn']) $(id);",
        "$('card-panel').parentNode = $('side-panel'); $('card-panel').hidden = true;",
        "$('side-panel').classList.add('x');",
        "let EMBED = false, SEGS = [{start:1}], CUR = 0, PANEL_TAB = 'subs', PANEL_MODE = 'subs', REDO = false, HOVER_MUTE = null;",
        "const PTR = { x: 0, y: 0 };",
        "let NARROW = false; const window = {matchMedia: () => ({matches: NARROW})};",
        "const WIDE = {matches: true}; const document = {fullscreenElement: null};",
        "const calls = {empty: 0}; function renderEmpty(){ calls.empty++; } function renderWords(){}",
        "function scrollBrowserTo(){} function syncBrowserBtn(){} function osClose(){}",
        "let FLOAT_READER = false, WIDE_HIDDEN = false;",
        _line("let CARD_SAVE"),
        _line("const cardHome"), _line("const cardInColumn"),
        *[_src(n) for n in ("cardHost", "placeCard", "restoreColumn", "openCard", "closeCard", "columnShown",
                            "showColumn", "hideColumn", "setPanelMode", "cardToTop", "crossWide")],
        script,
    ])
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="sin node")


@needs_node
def test_card_state_survives_a_view_change_and_closes_to_empty():
    """F1: setPanelMode("empty") with the editor open doesn't hide it or leave
    CARD_SAVE stale."""
    r = _run_card("""
      openCard();
      SEGS = []; setPanelMode('empty');                   // renderSegs sin líneas
      const open = !$('card-panel').hidden, mode = PANEL_MODE, saved = CARD_SAVE.mode;
      closeCard();
      const after = {mode: PANEL_MODE, save: CARD_SAVE, empty: calls.empty, hidden: $('card-panel').hidden,
                     tabs: $('panel-tabs').hidden, subsEmpty: $('subs-empty').hidden};
      SEGS = [{start:1}]; setPanelMode('subs'); openCard();   // el siguiente abre con valores nuevos
      console.log(JSON.stringify({open, mode, saved, after, again: CARD_SAVE}));
    """)
    assert r["open"] and r["mode"] == "card" and r["saved"] == "empty"
    assert r["after"] == {"mode": "empty", "save": None, "empty": 1, "hidden": True,
                          "tabs": False, "subsEmpty": False}
    assert r["again"]["mode"] == "subs"


@needs_node
def test_card_closes_to_the_tab_when_lines_arrive():
    r = _run_card("""
      SEGS = []; PANEL_MODE = 'empty'; $('subs-empty').hidden = false;
      openCard();
      SEGS = [{start:1}];                                  // llegan líneas: renderSegs no hace nada visible
      closeCard();
      console.log(JSON.stringify({mode: PANEL_MODE, subs: $('subs').hidden, save: CARD_SAVE}));
    """)
    assert r == {"mode": "subs", "subs": False, "save": None}


@needs_node
def test_card_saves_once_and_pad_reopen_keeps_it():
    r = _run_card("""
      PANEL_TAB = PANEL_MODE = 'words';
      openCard(); openCard();                              // «‹+» con el editor abierto
      const s = {...CARD_SAVE}; closeCard();
      console.log(JSON.stringify({s, mode: PANEL_MODE}));
    """)
    assert r["s"]["mode"] == "words" and r["mode"] == "words"


def test_opening_another_session_closes_the_editor():
    """F1/R26: another session closes the editor before changing SESSION; the same one
    (reload) keeps it."""
    body = _fn("openSession")
    guard = "if (s.id !== SESSION?.id) closeCard();"
    assert guard in body
    assert body.index("s.error") < body.index(guard) < body.index("SESSION = s;")


@needs_node
def test_narrow_open_brings_the_column_not_the_card_into_view():
    """F2: scrollIntoView on a card taller than the column scrolled it to the end."""
    r = _run_card("""
      NARROW = true; openCard();
      console.log(JSON.stringify({card: $('card-panel').log, panel: $('side-panel').log}));
    """)
    assert r["card"] == []
    assert ["to", {"top": 0, "behavior": "instant"}] in r["panel"]
    assert ["into", {"block": "nearest"}] in r["panel"]


@needs_node
def test_card_entering_the_column_shows_its_top_but_replacing_does_not_move_it():
    """F5: coming back from fullscreen leaves the editor at the top; a repeated
    placeCard() doesn't touch the scroll."""
    r = _run_card("""
      openCard();                                   // en la columna
      const first = $('side-panel').log.length;
      placeCard(); openCard();                      // idempotente (‹+ / +›): sin scroll nuevo
      const same = $('side-panel').log.length;
      document.fullscreenElement = $('video-col'); fullscreen = true; placeCard();   // flota
      $('side-panel').log.length = 0;
      document.fullscreenElement = null; placeCard();                                // vuelve
      console.log(JSON.stringify({first, same, back: $('side-panel').log}));
    """.replace("fullscreen = true; ", ""))
    assert r["first"] == 1 and r["same"] == 1
    assert r["back"] == [["to", {"top": 0, "behavior": "instant"}]]


def test_card_actions_flush_and_on_one_row():
    """F3/R28: no strip under the buttons; Cancel and Create in a single row."""
    assert _base("#card-panel .actions", "flex-wrap") == "nowrap"
    assert _base("#card-panel .actions", "gap") == "6px"
    assert _base("#card-panel .actions button", "font-size") == "13px"
    assert _base("#card-panel .actions button", "padding") == "10px 6px"
    assert _base("#card-panel .actions #c-cancel", "flex") == "0 1 auto"
    assert _base("#card-panel .actions #c-send", "flex") == "1 1 auto"
    # the scrolling container leaves no padding below the footer
    assert _base("#side-panel:has(> #card-panel:not([hidden]))", "padding-bottom") == "0"
    assert _base("#reader > #card-panel", "padding") == "18px 18px 0"


def test_card_sentences_show_three_lines():
    """F4: the 70-character sentence needs three lines in 245 px."""
    assert _by_id("c-frase").attrs["rows"] == "3" and _by_id("c-frase-es").attrs["rows"] == "3"
    for i in ("c-definicio", "c-exemples", "c-notes"):
        assert _by_id(i).attrs["rows"] == "2", i


# ---------- task 7: the line over the video and the notices ----------

def test_line_is_white_on_dim_black():
    assert _base("#overlay-ca", "color") == "var(--on-video)"
    assert _base("#overlay-ca", "background") == "var(--video-shade)"
    assert _base("#overlay-ca", "font-weight") == "600"


def test_general_toast_top_left():
    assert _base("#toast", "position") == "fixed"
    assert _base("#toast", "top") and _base("#toast", "left")
    assert _base("#toast", "bottom") is None
    assert _base("#toast", "transform") is None          # no longer centred with translate
    assert _base("#toast", "max-width")                  # long text wraps


def test_general_toast_clears_the_docked_sidebar():
    """With the sidebar docked (200 px) the notice starts to its right; floating (<
    760 px), it doesn't."""
    assert _base("#app:not(.sb-hidden) ~ #toast", "left") == "210px"
    narrow = _media("max-width: 759.98px")
    assert re.search(r"#app:not\(\.sb-hidden\) ~ #toast\s*\{\s*left:\s*10px", narrow)


def test_embed_toast_keeps_its_top_centre():
    assert _base("body.embed #toast", "top") == "18px"
    assert _base("body.embed #toast", "left") == "50%"
    assert _base("body.embed #toast", "transform") == "translateX(-50%)"
    # the docked sidebar rule outweighs `body.embed #toast`: the embed one matches it
    assert _base("body.embed #app ~ #toast", "left") == "50%"


def test_line_toast_exists():
    ln = _by_id("line-toast")
    assert _contains(_by_id("video-wrap"), ln)
    assert ln.parent is _by_id("overlay-sub")
    assert _by_id("overlay-sub").children[0] is ln       # first: sits just above the line
    assert "hidden" in ln.attrs
    assert ln.attrs.get("role") == "status"


def test_line_toast_look():
    assert _base("#line-toast", "pointer-events") == "none"
    assert _base("#line-toast", "color-scheme") == "dark"
    assert _base("#line-toast", "background") == "var(--pop)"
    assert _base("#line-toast", "border-radius") == "12px"
    assert int(_base("#line-toast", "font-size").removesuffix("px")) >= 13
    assert _base("#line-toast[hidden]", "display") == "none"
    assert _base("#line-toast.err", "border-color") == "var(--err)"


def test_notices_animate_150ms_and_not_with_reduced_motion():
    css = _css()
    assert "@keyframes notice-in" in css
    # translate (not transform): the Netflix notice keeps its translateX(-50%)
    kf = css[css.index("@keyframes notice-in"):]
    kf = kf[:kf.index("}\n}") + 3]
    assert "transform" not in kf and "translate:" in kf
    anims = {}
    for sels, decls in _rules(css):
        for s in sels:
            if s in ("#toast:not([hidden])", "#line-toast:not([hidden])") and "animation" in decls:
                anims[s] = decls["animation"]
    # inside no-preference: no top-level rule animates them
    top = [b for b in re.findall(r"(?m)^(#toast|#line-toast)\s*\{[^}]*animation", css)]
    assert not top
    assert anims == {"#toast:not([hidden])": "notice-in 150ms ease",
                     "#line-toast:not([hidden])": "notice-in 150ms ease"}
    assert re.search(r"@media \(prefers-reduced-motion: no-preference\) \{[^@]*#toast:not\(\[hidden\]\)", css)


# the task's four are in test_key_answers_use_line_toast; these are the rest of decision 6
KEY_ANSWERS = ["ts.card_making", "ts.card_sent", "ts.card_queued", "ts.card_dup", "ts.card_added",
               "ts.card_queue"]
STAY_GENERAL = ["ts.card_gone", "ts.link_copied", "ts.report_copied", "ts.report_manual", "ts.nf_pick",
                "ts.nf_line", "ts.synced", "ts.anki_none", "ts.marked"]


def _calls(key):
    return [ln.strip() for ln in APP_JS.split("\n") if f't("{key}"' in ln and "toast(" in ln.lower()]


@pytest.mark.parametrize("key", ["ts.copied", "ts.hover", "ts.condensed_on", "ts.no_recs"])
def test_key_answers_use_line_toast(key):
    calls = _calls(key)
    assert calls, key
    for ln in calls:
        assert "lineToast(" in ln, ln
        assert not re.search(r"\btoast\(", ln), ln


@pytest.mark.parametrize("key", KEY_ANSWERS)
def test_every_answer_next_to_the_line_goes_to_line_toast(key):
    for ln in _calls(key):
        assert "lineToast(" in ln and not re.search(r"\btoast\(", ln), ln


@pytest.mark.parametrize("key", STAY_GENERAL)
def test_other_notices_stay_in_the_general_toast(key):
    calls = _calls(key)
    assert calls, key
    for ln in calls:
        assert re.search(r"\btoast\(", ln) and "lineToast(" not in ln, ln


def test_set_status_success_goes_to_line_toast():
    body = _src("setStatus")
    assert "lineToast(`\"${r.lemma}\"" in body
    assert re.search(r"toast\(errMsg\(r\), \"err\"\)", body) and "lineToast(errMsg" not in body


def test_no_error_goes_to_line_toast():
    assert not re.search(r"lineToast\(\s*errMsg", APP_JS)
    # the Netflix notice from embed.js doesn't change
    assert "lineToast" not in (APP_JS_PATH.parent / "embed.js").read_text(encoding="utf-8")


def _run_line_toast(script):
    code = "\n".join([
        "const els = {}; const timers = []; let now = 0;",
        "class El { constructor(id){ this.id=id; this.hidden=true; this.textContent=''; this.className=''; } }",
        "const $ = (id) => els[id] || (els[id] = new El(id));",
        "const setTimeout = (f, ms) => { timers.push({f, ms, off:false}); return timers.length; };",
        "const clearTimeout = (h) => { if (h && timers[h-1]) timers[h-1].off = true; };",
        "const fire = () => { for (const t of timers) if (!t.off) { t.off = true; t.f(); } };",
        "let EMBED = false, VIEW = 'player', PAGE = 'biblioteca'; const out = [];",
        "const toast = (m, c) => out.push(['toast', m, c]);",
        _line("let LINE_TOAST_T"),
        _src("lineToast"), _src("hideLineToast"),
        script,
    ])
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_line_toast_paints_for_1_6_seconds():
    r = _run_line_toast("""
      lineToast('hola');
      const a = {t: $('line-toast').textContent, cls: $('line-toast').className, hidden: $('line-toast').hidden,
                 ms: timers.map(t => t.ms)};
      fire();
      console.log(JSON.stringify({a, after: $('line-toast').hidden, out}));
    """)
    assert r["a"] == {"t": "hola", "cls": "ok", "hidden": False, "ms": [1600]}
    assert r["after"] is True and r["out"] == []


@needs_node
def test_line_toast_keeps_the_class_and_a_second_call_replaces_the_first():
    r = _run_line_toast("""
      lineToast('uno', 'err'); lineToast('dos');
      console.log(JSON.stringify({t: $('line-toast').textContent, cls: $('line-toast').className,
        hidden: $('line-toast').hidden, live: timers.filter(t => !t.off).length, total: timers.length}));
    """)
    assert r == {"t": "dos", "cls": "ok", "hidden": False, "live": 1, "total": 2}


@needs_node
@pytest.mark.parametrize("setup", ["EMBED = true", "VIEW = 'reader'", "VIEW = 'list'", "PAGE = 'ajustes'"])
def test_line_toast_falls_back_to_the_general_toast(setup):
    r = _run_line_toast(f"""
      {setup};
      lineToast('hola', 'err');
      console.log(JSON.stringify({{out, hidden: $('line-toast').hidden, timers: timers.length}}));
    """)
    assert r == {"out": [["toast", "hola", "err"]], "hidden": True, "timers": 0}


@needs_node
def test_hide_line_toast_leaves_nothing_painted():
    r = _run_line_toast("""
      lineToast('hola'); hideLineToast();
      console.log(JSON.stringify({hidden: $('line-toast').hidden, live: timers.filter(t => !t.off).length}));
    """)
    assert r == {"hidden": True, "live": 0}


def test_closing_the_session_clears_the_line_toast():
    assert "hideLineToast()" in _src("closeSession")


# ---------- task 7, fix round 1 ----------

def test_every_animation_name_has_its_keyframes():
    """F1: deleting an @keyframes that another rule still uses removes its animation
    silently."""
    css = _css()
    defined = set(re.findall(r"@keyframes\s+([\w-]+)", css))
    used = set()
    for _sels, decls in _rules(css):
        for prop in ("animation", "animation-name"):
            for part in (decls.get(prop) or "").split(","):
                for tok in part.split():
                    if re.fullmatch(r"[a-zA-Z_-][\w-]*", tok) and not re.fullmatch(
                            r"ease|ease-in|ease-out|ease-in-out|linear|infinite|none|forwards|backwards|both|"
                            r"normal|reverse|alternate|paused|running", tok):
                        used.add(tok)
    assert used and used <= defined, used - defined


def test_progress_pill_keeps_its_entry_keyframes():
    css = _css()
    kf = css[css.index("@keyframes toast-in"):]
    assert "translate(-50%, 8px)" in kf[:kf.index("}\n}") + 3]


def test_only_the_line_is_bold_not_the_translation():
    """F2 (R31): weight 600 belongs to #overlay-ca; #overlay-es keeps its own."""
    shared = [d for sels, d in _rules(_css()) if "#overlay-ca" in sels and "#overlay-es" in sels]
    assert shared and all("font-weight" not in d for d in shared)
    assert _base("#overlay-ca", "font-weight") == "600"
    assert _base("#overlay-es", "font-weight") is None


def test_line_toast_is_out_of_the_flow_above_the_line():
    """F3 + F4 (R32): doesn't shrink the line and is painted over the word popup (z
    60)."""
    assert _base("#line-toast", "position") == "absolute"
    assert _base("#line-toast", "bottom") == "calc(100% + 8px)"
    assert _base("#line-toast", "width") == "fit-content"
    assert _base("#line-toast", "left") == "0" and _base("#line-toast", "right") == "0"
    assert _base("#line-toast", "margin") == "0 auto"
    assert _base("#line-toast", "max-width") == "92%"
    assert _base("#line-toast", "flex") is None
    z = int(_base("#line-toast", "z-index"))
    assert int(_base("#word-pop", "z-index")) < z < int(_base("#toast", "z-index"))


def test_overlay_sub_does_not_clip_and_makes_no_stacking_context():
    """The notice leaves #overlay-sub and is painted over #word-pop: no clipping or
    stacking context."""
    for sels, decls in _rules(_css()):
        if "#overlay-sub" in sels or "#video-wrap" in sels:
            for prop in ("z-index", "transform", "filter", "opacity", "isolation", "will-change", "contain"):
                assert prop not in decls, (sels, prop)
            if "#overlay-sub" in sels:
                assert "overflow" not in decls, sels
    # the line and the translation clip themselves: the 72 % limit still holds back a
    # very long line
    assert all(_base(sel, "overflow") == "hidden" for sel in ("#overlay-ca", "#overlay-es"))
    assert _base("#overlay-sub", "max-height") == "72%"


# ---- Netflix: the bar and the notices with the look of floating things ----

CONTENT_JS = (Path(__file__).resolve().parent.parent / "extension" / "content.js").read_text(encoding="utf-8")
STYLE_CSS = (Path(__file__).resolve().parent.parent / "static" / "style.css").read_text(encoding="utf-8")


def test_nf_bar_floats():
    """The comprehension bar floats like the rest: --pop, 1 px border, 10 px."""
    assert _decl("body.embed #nf-bar", "background") == "var(--pop)"
    assert _decl("body.embed #nf-bar", "border") == "1px solid var(--pop-line)"
    assert _decl("body.embed #nf-bar", "border-radius") == "10px"


def test_no_page_can_put_a_white_sheet_behind_the_overlay():
    """Chrome paints the frame opaque if its scheme isn't the one of what is in it, and
    "normal" is the page's: with <meta name="color-scheme" content="dark">, the film was gone."""
    css = re.search(r"\n    frame\.style\.cssText = (.*?);\n", CONTENT_JS, re.S)[1]
    assert "color-scheme:only light!important" in css and "background:transparent!important" in css


def test_embed_note_same_style():
    """The app's notice inside the iframe has the same as the bar."""
    assert _decl("#embed-note", "background") == "var(--pop)"
    assert _decl("#embed-note", "border") == "1px solid var(--pop-line)"
    assert _decl("#embed-note", "border-radius") == "10px"


def _dark_token(name):
    """The dark value of the token: what follows the comma of light-dark(light,
    dark)."""
    m = re.search(rf"--{re.escape(name)}:\s*(.*?);", STYLE_CSS)
    assert m, name
    val = m.group(1)
    if "light-dark(" not in val:
        return val.strip()
    head, _, rest = val.partition("light-dark(")
    depth, cut = 0, None
    for i, ch in enumerate(rest):
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            cut = i
            break
    return " ".join((head + rest[cut + 1:].rsplit(")", 1)[0]).split())


def _note_css():
    m = re.search(r"function note\(text, ms = 4000\) \{.*?cssText = (.*?);\n", CONTENT_JS, re.S)
    assert m, "note() no encontrada"
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))


def test_content_note_style():
    """note() lives on the Netflix page, without the tokens: its values are written
    out and have to match those of the dark block in style.css."""
    css = _note_css().lower()
    decls = dict(d.split(":", 1) for d in css.split(";") if ":" in d)
    bg, ink, line = (_dark_token(t).lower() for t in ("pop", "ink", "pop-line"))
    assert decls["background"] == bg
    assert decls["color"] == ink
    assert decls["border"] == f"1px solid {line}"
    assert decls["box-shadow"] == f"{_dark_token('shadow-pop')}".lower()
    assert decls["border-radius"] == "10px"
    assert decls["padding"] == "8px 14px"
    assert "line-height" not in decls  # a line-height before font is lost: it goes inside
    assert decls["font"].startswith("600 13px/1.4 ")
    assert decls["width"] == "max-content"
    assert "-apple-system" in decls["font"] and "system-ui" in decls["font"]
    assert decls["max-width"] == "min(420px,calc(100vw - 32px))"
    assert decls["box-sizing"] == "border-box"
    order = [d.split(":", 1)[0].strip() for d in css.split(";") if ":" in d]
    assert "line-height" not in order[: order.index("font")], "font lo reiniciaría"
    for gone in ("#16182a", "999px", "#333a58"):
        assert gone not in css
    # what doesn't change
    assert decls["top"] == "16px" and decls["z-index"] == "2147483001"
    assert decls["pointer-events"] == "none"


# ---------- the final review ----------
@needs_node
def test_column_survives_crossing_1100():
    out = _run_card("""
      const st = () => [$('side-panel').hidden, columnShown()], r = [];
      hideColumn(); WIDE.matches = false; crossWide(); r.push(st());      // escondida al estrechar
      showColumn(); r.push(st());                                         // y G la trae
      hideColumn(); WIDE.matches = true; crossWide(); r.push(st());       // en ancho sigue escondida
      showColumn(); WIDE.matches = false; crossWide(); r.push($('side-panel').hidden);
      console.log(JSON.stringify(r));""")
    assert out == [[False, False], [False, True], [True, False], False]


@needs_node
def test_file_input_is_a_tab_stop_only_with_the_offer():
    out = _run_card("""
      const r = []; for (const m of ['subs', 'empty', 'words']) { setPanelMode(m); r.push($('subs-input').tabIndex); }
      console.log(JSON.stringify(r));""")
    assert out == [-1, 0, -1]


def test_video_without_lines_opens_the_column():
    assert re.search(r"if \(!EMBED && !SEGS\.length\) showColumn\(\);.*\n  renderSegs\(\);", APP_JS)


def test_scroll_only_moves_the_lines():
    assert 'PANEL_MODE !== "subs"' in _fn("scrollBrowserTo")


def test_more_menu_fits_above_the_button_and_shows_the_real_keys():
    assert "maxHeight" in _fn("openMoreMenu") and "pl.transcribe" in _fn("openMoreMenu")
    assert "km[a]" in _fn("syncMenuKeys") and "syncMenuKeys();" in _fn("applySettings")


def test_menu_items_outside_the_video_leave_fullscreen():
    for item in ("browser", "shortcuts", "retranscribe"):
        body = APP_JS.split(f'$("{item}-btn").onclick = ', 1)[1][:400]
        assert "leaveFullscreen()" in body, item


def test_toast_is_painted_in_real_fullscreen():
    assert "document.fullscreenElement || document.body" in APP_JS


def test_list_rows_do_not_reach_the_card_editor():
    """The editor and two popups have used `.row` from the start: the look of list
    rows is only for what goes inside `.rows`."""
    loose = [s for sels, _d in _rules(_css()) for s in sels
             if re.match(r"\.row(?![\w-])", s)]
    assert loose == []
    assert _decl(".rows > .row", "display") == "flex"


def test_opening_the_editor_mutes_word_hover():
    """The line shifts when it opens: the word left under the mouse doesn't open by
    itself."""
    assert "HOVER_MUTE" in _fn("openCard")

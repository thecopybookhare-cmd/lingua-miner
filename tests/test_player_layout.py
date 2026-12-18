"""PR 4 · tarea 1: el reproductor con el vídeo a la izquierda y una columna de 270 px."""
import re
from pathlib import Path

from tests.test_shell import ROOT_NODE, _by_id, _fn
from tests.test_style_tokens import _css, _decl, _rules

I18N_JS = (Path(__file__).resolve().parent.parent / "static" / "i18n.js").read_text(encoding="utf-8")
APP_JS = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text(encoding="utf-8")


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
    assert [b.attrs["id"] for b in tabs.walk() if b.tag == "button"] == ["tab-subs", "tab-words"]
    assert _decl(".ptab.on", "background") == "var(--seg-on)"
    assert _decl("#panel-tabs", "background") == "var(--well)"


def test_side_panel_is_the_spec_column():
    assert _base("#side-panel", "width") == "270px"
    assert _base("#side-panel", "background") == "var(--surf)"
    assert "var(--line)" in (_base("#side-panel", "border-left") or "")


def _base(selector, prop):
    """El valor de la regla que es exactamente `selector` (la primera: no la de pantalla completa, embed ni @media)."""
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
    """El cuerpo de un @media; la anchura acepta «1099px» o «1099.98px»."""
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
    # por debajo de 760 px la columna va debajo del vídeo, siempre a la vista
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


# ---------- tarea 2: transcribir desde la columna ----------
def test_empty_column_offers_transcription():
    empty = _by_id("subs-empty")
    assert _contains(empty, _by_id("model-select"))
    btn = _by_id("transcribe-btn")
    assert _contains(empty, btn)
    assert "primary" in btn.attrs.get("class", "").split()
    labels = [n for n in empty.walk() if n.tag == "label" and n.attrs.get("for") == "subs-input"]
    assert labels, "falta la etiqueta de #subs-input dentro de #subs-empty"


def test_subs_input_outside_hidden_containers():
    """WebKit puede negarse a abrir el selector de un input dentro de un subárbol oculto."""
    inp = _by_id("subs-input")
    assert not _contains(_by_id("subs-empty"), inp)
    assert inp.parent is _by_id("side-panel")   # #player nace oculto: lo que cuenta es la columna
    assert "hidden" not in inp.attrs


def test_empty_column_texts():
    want = {
        "es": ("Este vídeo aún no tiene subtítulos", "Transcríbelo con Whisper o adjunta un .srt"),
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

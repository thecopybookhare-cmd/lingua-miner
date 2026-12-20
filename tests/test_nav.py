"""Lógica de navegación de static/nav.js (rutas, historial, barra lateral, teclas).

El módulo es puro (sin DOM): se prueba con node, igual que en el navegador.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NAV = ROOT / "static" / "nav.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")

PAGES = ["biblioteca", "netflix", "lector", "palabras", "estadisticas", "nivel",
         "tutoriales", "ajustes"]


def nav(expr):
    """Evalúa `expr` con N = require(nav.js) y devuelve el JSON resultante."""
    code = (
        f"const N = require({json.dumps(str(NAV))}); "
        f"process.stdout.write(JSON.stringify({expr}))"
    )
    out = subprocess.run(
        ["node", "-e", code], capture_output=True, text=True, check=True, timeout=30
    )
    return json.loads(out.stdout)


def test_pages_and_routes():
    assert nav("N.PAGES") == PAGES
    home = {"page": "biblioteca", "section": None}
    for h in ("", "#", "#nada"):
        assert nav(f"N.parseHash({json.dumps(h)})") == home
    assert nav('N.parseHash("#Estadisticas")')["page"] == "estadisticas"
    assert nav('N.parseHash("#ajustes/anki")') == {"page": "ajustes", "section": "anki"}
    assert nav('N.hashFor("nivel")') == "#nivel"
    assert nav('N.hashFor("ajustes", "anki")') == "#ajustes/anki"
    for p in PAGES:
        assert nav(f'N.parseHash(N.hashFor("{p}"))')["page"] == p


def test_back_from_a_video_closes_it():
    r = nav('N.reconcile({page:"biblioteca",session:null},{page:"biblioteca",session:"a"})')
    assert r == {"page": "biblioteca", "open": None, "close": True}


def test_forward_reopens_the_video():
    r = nav('N.reconcile({page:"biblioteca",session:"a"},{page:"biblioteca",session:null})')
    assert r["open"] == "a"
    assert r["close"] is False


def test_other_pages_keep_the_session():
    r = nav('N.reconcile({page:"ajustes",session:null},{page:"biblioteca",session:"a"})')
    assert r == {"page": "ajustes", "open": None, "close": False}
    r = nav('N.reconcile({page:"biblioteca",session:"a"},{page:"ajustes",session:"a"})')
    assert r["open"] is None
    assert r["close"] is False


def test_switching_videos_in_history():
    r = nav('N.reconcile({page:"biblioteca",session:"b"},{page:"biblioteca",session:"a"})')
    assert r["open"] == "b"
    assert r["close"] is False


def test_books_live_in_the_reader_page():
    """Un libro abierto vive en Lector; un vídeo, en Biblioteca."""
    assert nav('["player","reader","list"].map(N.homeOf)') == ["biblioteca", "lector", "biblioteca"]
    # Adelante hacia un libro cerrado lo vuelve a abrir
    r = nav('N.reconcile({page:"lector",session:"a",view:"reader"},{page:"lector",session:null})')
    assert r == {"page": "lector", "open": "a", "close": False}
    # Atrás desde el libro a la lista (la de Lector o la de Biblioteca) lo cierra
    for page in ("lector", "biblioteca"):
        r = nav(f'N.reconcile({{page:"{page}",session:null}},'
                '{page:"lector",session:"a",view:"reader"})')
        assert r == {"page": page, "open": None, "close": True}, page


def test_the_other_list_keeps_the_session():
    """Con un libro abierto, Biblioteca enseña su lista y el libro espera: esa
    entrada guarda la sesión, pero no es la suya y no la abre."""
    r = nav('N.reconcile({page:"biblioteca",session:"a",view:"reader"},'
            '{page:"lector",session:"a",view:"reader"})')
    assert r == {"page": "biblioteca", "open": None, "close": False}
    r = nav('N.reconcile({page:"biblioteca",session:"a",view:"reader"},{page:"ajustes",session:null})')
    assert r == {"page": "biblioteca", "open": None, "close": False}


def test_layouts():
    assert nav("[1280, 1100].map(N.layoutFor)") == ["wide", "wide"]
    assert nav("[1099, 760].map(N.layoutFor)") == ["medium", "medium"]
    assert nav("[759, 400].map(N.layoutFor)") == ["narrow", "narrow"]


def test_sidebar_hides_itself_for_a_video_below_1100():
    r = nav(
        """(() => {
          let s = {pref: "shown", auto: false, overlay: false};
          s = N.sidebarStep(s, {type: "openSession"}, "medium");
          const hidden = N.sidebarShown(s, "medium");
          s = N.sidebarStep(s, {type: "toggle"}, "medium");
          const shown = N.sidebarShown(s, "medium");
          const pref = s.pref;
          let w = {pref: "shown", auto: false, overlay: false};
          w = N.sidebarStep(w, {type: "openSession"}, "wide");
          return {hidden, shown, pref, wide: N.sidebarShown(w, "wide")};
        })()"""
    )
    assert r == {"hidden": False, "shown": True, "pref": "shown", "wide": True}


def test_toggle_is_remembered():
    r = nav(
        """(() => {
          let s = {pref: "shown", auto: false, overlay: false};
          s = N.sidebarStep(s, {type: "toggle"}, "wide");
          const a = s.pref;
          s = N.sidebarStep(s, {type: "toggle"}, "wide");
          const b = s.pref;
          let m = {pref: "shown", auto: false, overlay: false};
          m = N.sidebarStep(m, {type: "openSession"}, "medium");
          m = N.sidebarStep(m, {type: "closeSession"}, "medium");
          return {a, b, back: N.sidebarShown(m, "medium")};
        })()"""
    )
    assert r == {"a": "hidden", "b": "shown", "back": True}


def test_toggle_brings_back_a_sidebar_hidden_twice():
    r = nav(
        """(() => {
          let s = {pref: "hidden", auto: false, overlay: false};
          s = N.sidebarStep(s, {type: "openSession"}, "medium");
          s = N.sidebarStep(s, {type: "toggle"}, "medium");
          return {shown: N.sidebarShown(s, "medium"), pref: s.pref};
        })()"""
    )
    assert r == {"shown": True, "pref": "shown"}


def test_narrow_is_an_overlay():
    r = nav(
        """(() => {
          const out = [];
          let s = {pref: "shown", auto: false, overlay: false};
          const step = (t) => { s = N.sidebarStep(s, {type: t}, "narrow"); };
          out.push(N.sidebarShown(s, "narrow"));
          step("toggle"); out.push(N.sidebarShown(s, "narrow"));
          step("choose"); out.push(N.sidebarShown(s, "narrow"));
          step("toggle"); step("escape"); out.push(N.sidebarShown(s, "narrow"));
          return {out, pref: s.pref};
        })()"""
    )
    assert r == {"out": [False, True, False, False], "pref": "shown"}


def test_step_does_not_mutate():
    r = nav(
        """(() => {
          const s = {pref: "shown", auto: false, overlay: false};
          const before = JSON.stringify(s);
          for (const t of ["toggle", "openSession", "closeSession", "choose", "escape"]) {
            for (const l of ["wide", "medium", "narrow"]) N.sidebarStep(s, {type: t}, l);
          }
          return before === JSON.stringify(s);
        })()"""
    )
    assert r is True


def test_sidebar_shortcut():
    def sc(ev, mac):
        return nav(f"N.isSidebarShortcut({json.dumps(ev)}, {json.dumps(mac)})")

    assert sc({"key": "s", "ctrlKey": True, "metaKey": True}, True) is True
    assert sc({"key": "s", "ctrlKey": True, "metaKey": True, "shiftKey": True}, True) is False
    assert sc({"key": "s", "metaKey": True}, True) is False
    assert sc({"key": "S", "ctrlKey": True, "shiftKey": True}, False) is True
    assert sc({"key": "s", "ctrlKey": True}, False) is False
    assert sc({"key": "s", "ctrlKey": True, "metaKey": True}, False) is False


def test_keys_go_to_what_is_on_screen():
    def kt(page, view, blocked=False):
        return nav(
            f"N.keysTarget({{page:{json.dumps(page)},view:{json.dumps(view)},blocked:{json.dumps(blocked)}}})"
        )

    assert kt("biblioteca", "player") == "player"
    assert kt("lector", "reader") == "reader"
    assert kt("biblioteca", "reader") is None       # la lista, con el libro detrás
    assert kt("lector", "player") is None
    assert kt("ajustes", "player") is None
    assert kt("biblioteca", "list") is None
    assert kt("biblioteca", "player", True) is None


def test_nav_is_loaded_before_app():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert html.index('src="/nav.js') < html.index('src="/app.js')
    sw = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")
    assert '"/nav.js"' in sw

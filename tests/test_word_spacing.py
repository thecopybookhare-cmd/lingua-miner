"""Contracciones partidas por el tokenizador («d» + «els», «a» + «l»): las dos
piezas se leen juntas, sin hueco, en todas las vistas del texto.

tokenHtml() marca la juntura (nsr en la pieza de la izquierda, nsl en la de la
derecha) y el CSS les quita el relleno de ese lado. La regla solo existía
para el subtítulo sobre el vídeo (#overlay-ca): en la transcripción y en el
lector, «dels» se veía «d els».

La prueba pinta cada vista con el código de la página (fakebrowser) y calcula
con style.css el relleno y el margen con que acaba cada pieza.
"""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.fakebrowser import needs_node, run_page

STATIC = Path(__file__).resolve().parent.parent / "static"

# «Dels avis.» tal como lo parte spaCy en catalán: «D» + «els», sin espacio
SEG = {"start": 0.0, "end": 2.0, "text": "Dels avis.", "tokens": [
    {"t": "D", "ws": "", "is_word": True, "lemma": "de"},
    {"t": "els", "ws": " ", "is_word": True, "lemma": "el"},
    {"t": "avis", "ws": "", "is_word": True, "lemma": "avi"},
    {"t": ".", "ws": "", "is_word": False},
]}

# vista: (cómo la pinta la página, id del elemento donde queda el texto)
VIEWS = {
    "subtítulo sobre el vídeo": ("CUR = 0; renderOverlay();", "overlay-ca"),
    "transcripción": ("renderSegs();", "subs"),
    "lector": ("renderReader();", "reader-page"),
}

# ---------- el HTML: cada palabra con la cadena de elementos que la contiene ----------

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "source", "track", "wbr"}


class _Tree(HTMLParser):
    """Recorre HTML apuntando, para cada id y para cada palabra (.t), los
    elementos que la contienen: (etiqueta, id, clases), de fuera adentro."""

    def __init__(self, prefix=()):
        super().__init__()
        self.stack = list(prefix)
        self.ids: dict[str, list] = {}
        self.words: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        a = dict(attrs)
        node = (tag, a.get("id"), frozenset((a.get("class") or "").split()))
        self.stack.append(node)
        if node[1]:
            self.ids[node[1]] = list(self.stack)
        if "t" in node[2]:
            self.words.append({"text": "", "chain": list(self.stack)})

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.words and self.stack and "t" in self.stack[-1][2]:
            self.words[-1]["text"] += data


def _page_chain(box_id: str) -> list:
    """Los elementos de index.html que envuelven a `box_id`, él incluido."""
    p = _Tree()
    p.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    return p.ids[box_id]


def _words(html: str, box_id: str) -> dict[str, list]:
    p = _Tree(prefix=_page_chain(box_id))
    p.feed(html)
    return {w["text"]: w["chain"] for w in p.words}

# ---------- el CSS: la cascada, solo para el espacio a los lados ----------

SIDES = ("padding-left", "padding-right", "margin-left", "margin-right")
# lo que no sabe leer: si una regla que llega a una palabra lo usa, la prueba
# falla en vez de dar por buena una cascada que no ha calculado
UNKNOWN_PROPS = re.compile(r"^(padding|margin)-(inline|block)")
STATE = re.compile(r":(hover|focus|active|focus-visible|focus-within)\b")
COMPOUND = re.compile(r"^([a-z][a-z0-9-]*|\*)?((?:[#.][\w-]+)*)$", re.I)


def _compound(text: str):
    """«span#x.a.b» → ("span", ["x"], ["a", "b"]); None si no lo sabe leer."""
    m = COMPOUND.match(text)
    if not m:
        return None
    tag = None if m.group(1) in (None, "*") else m.group(1).lower()
    return tag, re.findall(r"#([\w-]+)", m.group(2)), re.findall(r"\.([\w-]+)", m.group(2))


def _hit(comp, node) -> bool:
    tag, ids, classes = comp
    return ((tag is None or tag == node[0]) and all(i == node[1] for i in ids)
            and set(classes) <= node[2])


def _expand(prop: str, value: str) -> dict[str, str]:
    """`padding: 1px 2px` → {padding-left: 2px, padding-right: 2px}."""
    if prop in SIDES:
        return {prop: value}
    if prop in ("padding", "margin"):
        v = value.split()
        right = v[1] if len(v) > 1 else v[0]
        left = v[3] if len(v) == 4 else right
        return {f"{prop}-left": left, f"{prop}-right": right}
    return {}


def _rules() -> list[tuple[list[str], dict, list[str]]]:
    """(selectores, {lado: (valor, !important)}, propiedades sin leer) de cada
    regla de style.css, en orden; también las de dentro de @media."""
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "style.css").read_text(encoding="utf-8"),
                 flags=re.S)
    out = []
    for m in re.finditer(r"([^{}]*)\{([^{}]*)\}", css):
        sel = m.group(1).rsplit(";", 1)[-1].strip()      # tras un @import …;
        if not sel or sel.startswith("@"):
            continue
        sides, unknown = {}, []
        for decl in m.group(2).split(";"):
            if ":" not in decl:
                continue
            prop, value = (s.strip() for s in decl.split(":", 1))
            prop = prop.lower()
            important = "!important" in value
            value = value.replace("!important", "").strip()
            if UNKNOWN_PROPS.match(prop):
                unknown.append(prop)
            for side, v in _expand(prop, value).items():
                if important or not sides.get(side, ("", False))[1]:
                    sides[side] = (v, important)
        if sides or unknown:
            out.append(([s.strip() for s in sel.split(",")], sides, unknown))
    return out


def _specificity(sel: str, chain: list):
    """La especificidad de `sel` si casa con el último elemento de `chain`
    (solo descendientes); None si no casa; "?" si llega a él con una sintaxis
    que la prueba no sabe evaluar."""
    if STATE.search(sel):
        return None                      # :hover y compañía: no es el reposo
    if "::" in sel:
        return None                      # ::before y compañía: otra caja, no la palabra
    # ¿puede llegar al elemento? Se mira su último tramo sin pseudoclases
    last = re.split(r"\s*[>+~]\s*|\s+", sel)[-1]
    loose = _compound(re.sub(r"::?[\w-]+(\([^)]*\))?|\[[^\]]*\]", "", last))
    if loose is None or not _hit(loose, chain[-1]):
        return None
    comps = [_compound(part) for part in sel.split()]
    if re.search(r"[>+~\[:]", sel) or None in comps:
        return "?"
    *outer, subject = comps
    i = len(chain) - 2
    for comp in reversed(outer):
        while i >= 0 and not _hit(comp, chain[i]):
            i -= 1
        if i < 0:
            return None
        i -= 1
    return (sum(len(c[1]) for c in comps), sum(len(c[2]) for c in comps),
            sum(c[0] is not None for c in comps))


def _computed(chain: list, side: str) -> str:
    """Lo que gana la cascada para `side` en el último elemento de `chain`."""
    best = None
    for order, (selectors, sides, unknown) in enumerate(_rules()):
        for sel in selectors:
            spec = _specificity(sel, chain)
            if spec is None:
                continue
            assert spec != "?" and not unknown, (
                f"la prueba no sabe evaluar «{sel}» ({', '.join(unknown) or 'selector'})")
            if side in sides:
                value, important = sides[side]
                key = (important, spec, order)
                if best is None or key > best[0]:
                    best = (key, value)
    return best[1] if best else "0"


def _px(value: str) -> float:
    m = re.match(r"-?[\d.]+", value)
    assert m, f"valor que la prueba no sabe medir: {value!r}"
    return float(m.group())

# ---------- la prueba ----------


@needs_node
@pytest.mark.parametrize("view", VIEWS)
def test_contraction_pieces_have_no_gap_between_them(tmp_path, view):
    render, box = VIEWS[view]
    out = run_page(tmp_path, steps=[{"eval": (
        f"SEGS = [{json.dumps(SEG)}]; {render} return $({json.dumps(box)}).innerHTML;")}])
    assert out["errors"] == [], out["errors"]
    html = out["results"][0]
    words = _words(html, box)
    d, els = words["D"], words["els"]

    # la página marca la juntura y no deja ningún espacio entre las piezas
    assert "nsr" in d[-1][2] and "nsl" in els[-1][2]
    assert re.search(r">D</span><span class=\"t [^\"]*\bnsl\b", html), html

    # el lado de fuera conserva el relleno de la vista: la cascada se aplica
    assert _px(_computed(d, "padding-left")) > 0
    assert _px(_computed(els, "padding-right")) > 0

    # y en la juntura no queda hueco
    gaps = {f"«D» {s}": _computed(d, s) for s in ("padding-right", "margin-right")}
    gaps |= {f"«els» {s}": _computed(els, s) for s in ("padding-left", "margin-left")}
    assert all(_px(v) == 0 for v in gaps.values()), f"{view}: {gaps}"

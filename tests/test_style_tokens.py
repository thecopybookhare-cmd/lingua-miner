"""Colour tokens of style.css: values from the spec, dark fallback, contrast.

The helpers above (_raw, _css, _rules, _decl, _tokens, _fallback, _light,
_dark, _contrast) are reused by the other redesign tests.
"""
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "static"
START, END = "/* tokens: start */", "/* tokens: end */"
SUPPORTS = "@supports not (color: light-dark(#000, #fff))"


def _raw() -> str:
    return (STATIC / "style.css").read_text(encoding="utf-8")


def _strip_comments(s: str) -> str:
    return re.sub(r"/\*.*?\*/", "", s, flags=re.S)


def _token_region() -> str:
    raw = _raw()
    a, b = raw.index(START), raw.index(END)
    return _strip_comments(raw[a + len(START):b])


def _css() -> str:
    raw = _raw()
    a, b = raw.index(START), raw.index(END)
    return _strip_comments(raw[:a] + raw[b + len(END):])


def _blocks(css: str) -> list[tuple[str, str]]:
    """(prelude, body) of each top-level block of `css`."""
    out, depth, start, last = [], 0, 0, 0
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append((css[last:start].strip(), css[start + 1:i]))
                last = i + 1
    return out


def _decls(body: str) -> dict[str, str]:
    d: dict[str, str] = {}
    depth, cur = 0, ""
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == ";" and depth == 0:
            _add_decl(d, cur)
            cur = ""
        else:
            cur += ch
    _add_decl(d, cur)
    return d


def _add_decl(d: dict[str, str], text: str) -> None:
    if ":" in text and text.strip():
        k, v = text.split(":", 1)
        d[k.strip()] = " ".join(v.split())


def _split_top(s: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return parts


def _rules(css: str) -> list[tuple[list[str], dict[str, str]]]:
    """Rules in order, including those inside @media and @supports."""
    out: list[tuple[list[str], dict[str, str]]] = []
    for prelude, body in _blocks(css):
        if prelude.startswith(("@media", "@supports")):
            out.extend(_rules(body))
        elif prelude.startswith("@"):
            continue  # @font-face, @keyframes…
        else:
            sels = [" ".join(p.split()) for p in _split_top(prelude)]
            out.append(([s for s in sels if s], _decls(body)))
    return out


def _decl(selector: str, prop: str) -> str | None:
    found = None
    for sels, decls in _rules(_css()):
        if prop in decls and any(
            s == selector or s.endswith(" " + selector) for s in sels
        ):
            found = decls[prop]
    return found


def _tokens() -> dict[str, str]:
    for sels, decls in _rules(_token_region()):
        if sels == [":root"]:
            return decls
    raise AssertionError("no hay :root en la región de tokens")


def _fallback() -> dict[str, str]:
    for prelude, body in _blocks(_token_region()):
        if " ".join(prelude.split()) == SUPPORTS:
            for sels, decls in _rules(body):
                if sels == [":root"]:
                    return decls
    raise AssertionError("no hay :root dentro del @supports de respaldo")


def _ld(v: str, side: int) -> str:
    out, i = "", 0
    while True:
        j = v.find("light-dark(", i)
        if j < 0:
            return out + v[i:]
        k, depth = j + len("light-dark("), 1
        while depth:
            depth += {"(": 1, ")": -1}.get(v[k], 0)
            k += 1
        args = _split_top(v[j + len("light-dark("):k - 1])
        out += v[i:j] + args[side].strip()
        i = k


def _light(v: str) -> str:
    return _ld(v, 0)


def _dark(v: str) -> str:
    return _ld(v, 1)


def _rgba(c: str) -> tuple[float, float, float, float]:
    c = c.strip()
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(x * 2 for x in h)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
    m = re.fullmatch(r"rgba?\(([^)]*)\)", c)
    assert m, c
    p = [x.strip() for x in m.group(1).split(",")]
    return float(p[0]), float(p[1]), float(p[2]), float(p[3]) if len(p) > 3 else 1.0


def _lum(rgb) -> float:
    def f(u):
        u /= 255
        return u / 12.92 if u <= 0.03928 else ((u + 0.055) / 1.055) ** 2.4
    r, g, b = (f(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg: str, bg: str | list[str], base: str = "#FFFFFF") -> float:
    """WCAG contrast. `bg` as a list = layers, from the top one to the bottom one."""
    layers = [bg] if isinstance(bg, str) else list(bg)
    under = _rgba(base)[:3]
    for layer in reversed(layers):
        r, g, b, a = _rgba(layer)
        under = tuple(a * x + (1 - a) * u for x, u in zip((r, g, b), under, strict=True))
    r, g, b, a = _rgba(fg)
    top = tuple(a * x + (1 - a) * u for x, u in zip((r, g, b), under, strict=True))
    hi, lo = sorted((_lum(top), _lum(under)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _norm(v: str) -> str:
    return re.sub(r"\s+", "", v).lower()


SPEC = {
    "--bg": ("#FFFFFF", "#1E1E1E"),
    "--side": ("#F5F5F7", "#262628"),
    "--sel": ("#E3E3E8", "#3A3A3C"),
    "--surf": ("#FBFBFD", "#232325"),
    "--well": ("#E9E9EE", "#1C1C1E"),
    "--track": ("#E3E3E8", "#3A3A3C"),
    "--tile": ("#F0F0F4", "#2C2C2E"),
    "--ink": ("#1D1D1F", "#F5F5F7"),
    "--dim": ("#6E6E73", "#98989D"),
    "--line": ("#D2D2D7", "#38383A"),
    "--btn-line": ("#8E8E93", "#8E8E93"),
    "--acc": ("#6C5CE7", "#8B7CF8"),
    "--acc-fill": ("#6C5CE7", "#6C5CE7"),
    "--acc-soft": ("rgba(108,92,231,.10)", "rgba(139,124,248,.17)"),
    "--ok": ("#248A3D", "#7BC67E"),
    "--err": ("#C5221F", "#FF6B5E"),
    "--pop": ("#F6F6F8", "#2C2C2E"),
    "--pop-line": ("#D2D2D7", "#48484A"),
    "--w-new": ("#E0564D", "#E0564D"),
    "--w-learn": ("#B07D00", "#F2C230"),
    "--w-learn-bg": ("#FFF1B8", "rgba(242,194,48,.22)"),
    "--w-rec": ("#248A3D", "#7BC67E"),
    "--w-rec2": ("#2F6FD6", "#8FB4FF"),
    "--w-rec-bg": ("#DCF2E1", "rgba(123,198,126,.22)"),
    "--w-rec2-bg": ("#E1ECFF", "rgba(143,180,255,.22)"),
    "--on-video": ("#FFFFFF", "#FFFFFF"),
    "--video-shade": ("rgba(0,0,0,.6)", "rgba(0,0,0,.6)"),
    "--on-acc": ("#FFFFFF", "#FFFFFF"),
    "--seg-on": ("#FFFFFF", "#3A3A3C"),
    "--qr-bg": ("#FFFFFF", "#FFFFFF"),
    "--video-bg": ("#000000", "#000000"),
}
SHADOW_POP = "0 8px 24px light-dark(rgba(0,0,0,.18), rgba(0,0,0,.5))"


def _color_tokens() -> dict[str, str]:
    return {k: v for k, v in _tokens().items() if k.startswith("--")}


def test_tokens_match_the_spec():
    toks = _color_tokens()
    assert set(toks) == set(SPEC) | {"--shadow-pop"}
    for name, (light, dark) in SPEC.items():
        assert _norm(toks[name]) == _norm(f"light-dark({light}, {dark})"), name
    assert _norm(toks["--shadow-pop"]) == _norm(SHADOW_POP)


def test_fallback_is_the_dark_column():
    assert SUPPORTS in " ".join(_token_region().split())
    fb = _fallback()
    assert fb["color-scheme"] == "dark"
    toks = _color_tokens()
    assert {k for k in fb if k.startswith("--")} == set(toks)
    for name, v in toks.items():
        assert _norm(fb[name]) == _norm(_dark(v)), name


CASES = [
    ("--ink", ["--bg", "--surf", "--pop", "--sel"], 4.5),
    ("--dim", ["--bg", "--side", "--surf", "--pop"], 4.5),
    ("--acc", ["--bg", "--surf"], 4.5),
    ("--acc", ["--side", "--track", "--pop"], 3),
    ("--on-acc", ["--acc-fill"], 4.5),
    ("--err", ["--bg", "--pop"], 4.5),
    ("--btn-line", ["--bg", "--surf", "--pop"], 3),
    ("--w-new", ["--bg", "--pop"], 3),
    ("--w-learn", ["--bg", "--pop"], 3),
    ("--w-rec", ["--bg"], 3),
    ("--w-rec2", ["--bg"], 3),
    ("--ok", ["--bg"], 3),
]


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_contrast(mode):
    pick = _light if mode == "light" else _dark
    t = {k: pick(v) for k, v in _color_tokens().items()}
    for fg, bgs, minimum in CASES:
        for bg in bgs:
            got = _contrast(t[fg], t[bg])
            assert got >= minimum, f"{mode}: {fg} sobre {bg} = {got:.2f} < {minimum}"
    got = _contrast(t["--w-learn"], [t["--w-learn-bg"], t["--bg"]])
    assert got >= 3, f"{mode}: --w-learn sobre su marcador = {got:.2f}"
    for line, mark in (("--w-rec", "--w-rec-bg"), ("--w-rec2", "--w-rec2-bg")):
        got = _contrast(t[line], [t[mark], t["--bg"]])
        assert got >= 3, f"{mode}: {line} sobre su marcador = {got:.2f}"
    for mark in ("--w-rec-bg", "--w-rec2-bg"):
        got = _contrast(t["--ink"], [t[mark], t["--bg"]])
        assert got >= 4.5, f"{mode}: --ink sobre {mark} = {got:.2f}"
    got = _contrast(t["--ink"], [t["--acc-soft"], t["--surf"]])
    assert got >= 4.5, f"{mode}: --ink sobre la línea activa = {got:.2f}"
    # R15: the transcript lines are --dim; with a marked word or under the
    # cursor they become --ink, which must be readable on those backgrounds.
    for mark in ("--w-learn-bg", "--w-rec-bg", "--w-rec2-bg"):
        got = _contrast(t["--ink"], [t[mark], t["--surf"]])
        assert got >= 4.5, f"{mode}: --ink sobre {mark} en la transcripción = {got:.2f}"
    got = _contrast(t["--ink"], t["--sel"])
    assert got >= 4.5, f"{mode}: --ink sobre --sel = {got:.2f}"


def test_color_scheme_roots():
    assert _tokens()["color-scheme"] == "light dark"
    assert _decl("html.embed", "color-scheme") == "normal"
    assert _decl("html.embed body", "color-scheme") == "dark"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<meta name="color-scheme"' not in html


def test_theme_color_follows_the_mode():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    metas = re.findall(r'<meta name="theme-color"[^>]*>', html)
    assert len(metas) == 2
    found = {}
    for m in metas:
        content = re.search(r'content="([^"]*)"', m).group(1)
        media = re.search(r'media="([^"]*)"', m).group(1)
        found[media] = content
    assert found == {
        "(prefers-color-scheme: light)": "#FFFFFF",
        "(prefers-color-scheme: dark)": "#1E1E1E",
    }
    manifest = (STATIC / "manifest.webmanifest").read_text(encoding="utf-8")
    assert re.search(r'"background_color":\s*"#1E1E1E"', manifest)
    assert re.search(r'"theme_color":\s*"#1E1E1E"', manifest)


# ---------- word states (task 2) ----------

WORD_STATES = [
    (".t", "text-underline-offset", ".24em"),
    (".t", "text-decoration-skip-ink", "none"),
    (".t.st-unknown", "text-decoration", "underline var(--w-new)"),
    (".t.st-unknown", "text-decoration-thickness", ".08em"),
    (".t.st-learning", "text-decoration", "underline var(--w-learn)"),
    (".t.st-learning", "text-decoration-thickness", ".08em"),
    (".t.st-learning", "background", "var(--w-learn-bg)"),
    (".t.st-tracking", "text-decoration", "underline dotted var(--acc)"),
    (".t.st-tracking", "text-decoration-thickness", ".12em"),
    (".t.st-ignored", "opacity", ".45"),
    (".t.rec-w1", "text-decoration", "underline var(--w-rec)"),
    (".t.rec-w1", "text-decoration-thickness", ".17em"),
    (".t.rec-w2", "text-decoration", "underline dashed var(--w-rec2)"),
    (".t.rec-w2", "text-decoration-thickness", ".12em"),
    (".t.rec-w1", "background", "var(--w-rec-bg)"),
    (".t.rec-w2", "background", "var(--w-rec2-bg)"),
    (".t.wp-cur", "outline", "1px solid currentColor"),
    (".t.wp-cur", "outline-offset", "1px"),
]


@pytest.mark.parametrize("selector,prop,value", WORD_STATES)
def test_word_states(selector, prop, value):
    assert _decl(selector, prop) == value


def test_word_states_have_no_border_and_rec_wins():
    rules = _rules(_css())
    for sels, decls in rules:
        for s in sels:
            if re.search(r"\.t\.(st-|rec-w)", s):
                assert "border-bottom" not in decls, s
    def idx(sel):
        return max(i for i, (sels, _) in enumerate(rules) if sel in sels)
    assert idx(".t.rec-w1") > idx(".t.st-unknown")
    assert idx(".t.rec-w2") > idx(".t.st-unknown")


# ---------- floating things and things over the video (task 3) ----------

OVER_VIDEO = ["#video-col", "#word-pop", "#toast", "#line-toast", "#nf-bar", "#embed-note", "#sync-box", "#embed-ask", "#embed-left", "#best-note", "#best-tape"]
FLOATING = [
    "dialog", ".modal-box", "#word-pop", "#app-gone", "#toast", "#line-toast", "#progress-pill",
    "#more-menu", "#lang-menu", "#reader > #card-panel", "#video-col > #card-panel",
    "#embed-note", "#embed-ask", "#embed-left", "#sync-box", "#best-note", "#best-tape", "#nf-bar", ".tip",
    "body.embed #other-lang",            # over a page; in the app it is a strip
]


@pytest.mark.parametrize("selector", OVER_VIDEO)
def test_over_video_is_dark(selector):
    assert _decl(selector, "color-scheme") == "dark"


def _merged(selector: str) -> dict[str, str]:
    """Declarations of `selector` (equal to it or ending in it), the last one wins."""
    out: dict[str, str] = {}
    for sels, decls in _rules(_css()):
        if any(s == selector or s.endswith(" " + selector) for s in sels):
            out.update(decls)
    return out


def _last_background(selector: str) -> str | None:
    found = None
    for sels, decls in _rules(_css()):
        if any(s == selector or s.endswith(" " + selector) for s in sels):
            for prop in ("background", "background-color"):
                if prop in decls:
                    found = decls[prop]
    return found


@pytest.mark.parametrize("selector", FLOATING)
def test_floating_look(selector):
    m = _merged(selector)
    assert m.get("box-shadow") == "var(--shadow-pop)", selector
    bg = _last_background(selector)
    assert bg is not None and bg.endswith("var(--pop)"), (selector, bg)
    assert any(
        k.startswith("border") and "var(--pop-line)" in v for k, v in m.items()
    ), selector


def _is_floating(sel: str) -> bool:
    return any(sel == f or sel.endswith(" " + f) for f in FLOATING)


def _blur(shadow: str) -> float:
    s = re.sub(r"var\([^)]*\)|rgba?\([^)]*\)|#[0-9a-fA-F]+|\binset\b", " ", shadow)
    nums = [t for t in s.split() if re.fullmatch(r"-?[\d.]+(px)?", t)]
    return float(nums[2].removesuffix("px")) if len(nums) > 2 else 0.0


def test_shadows_only_on_floating():
    for sels, decls in _rules(_css()):
        floating = all(_is_floating(s) for s in sels)
        value = decls.get("box-shadow")
        if value is None:
            continue
        if floating:
            continue
        assert "var(--shadow-pop)" not in value, sels
        if value.strip() == "none":
            continue
        for shadow in _split_top(value):
            assert _blur(shadow) == 0, (sels, shadow)


def test_page_children_of_video_col_follow_the_system():
    # #video-col is dark; the editor hangs from it when floating in fullscreen and is
    # over the page
    for sel in ("#card-panel",):
        assert _decl(sel, "color-scheme") == "light dark", sel


def test_page_reset_is_scoped_to_the_app_not_the_netflix_layer():
    # in embed they inherit "dark" from html.embed body: the reset can't reach them
    for sel in ("#card-panel",):
        for sels, decls in _rules(_css()):
            if "color-scheme" not in decls:
                continue
            for s in sels:
                if s == sel or s.endswith(" " + sel):
                    assert s == f"html:not(.embed) {sel}", s
        assert _decl(sel, "color-scheme") == "light dark", sel


# ---------- task 4: nothing hand-written outside the tokens ----------

_NAMED = (
    r"(?<![-\w])(black|white|red|green|blue|gray|grey|yellow|orange|purple|pink)"
    r"(?![-\w])"
)


def test_no_written_colors_in_css():
    bad = []
    for sels, decls in _rules(_css()):
        for prop, value in decls.items():
            if re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(", value) or re.search(
                _NAMED, value
            ):
                bad.append((sels, prop, value))
    assert not bad, bad


def test_no_old_color_names():
    names = r"--(vio-soft|vio|panel2|panel|fg|amber|red|green|rec-blue|known)\b"
    assert not re.findall(names, _raw())


def _bg_of(decls: dict[str, str]) -> str:
    return " ".join(
        v for k, v in decls.items() if k in ("background", "background-color")
    )


ICON_ONLY = {".badge.up .ic", ".done > .nfg-mark", ".nfg-step.warn .nfg-mark"}


def test_no_weak_text_pairs():
    bad = []
    for sels, d in _rules(_css()):
        color, bg = d.get("color"), _bg_of(d)
        if color == "var(--dim)" and re.search(r"var\(--(tile|sel)\)", bg):
            bad.append((sels, "dim on tile/sel"))
        if color == "var(--acc)" and re.search(
            r"var\(--(side|pop|tile|sel|well)\)", bg
        ):
            bad.append((sels, "acc on side/pop/tile/sel/well"))
        if color in (
            "var(--ok)", "var(--w-new)", "var(--w-learn)", "var(--w-rec)",
            "var(--w-rec2)",
        ) and not set(sels) <= ICON_ONLY:
            bad.append((sels, f"text color {color}"))
    assert not bad, bad


# Links that sit on --pop (modal-box, dialogs, popup, panels): the accent
# doesn't reach 4.5:1 as text there, so they go in ink with an underline.
ON_POP_LINKS = [".nfg-foot a", ".asb-guide"]


@pytest.mark.parametrize("selector", ON_POP_LINKS)
def test_no_accent_text_on_pop(selector):
    m = _merged(selector)
    assert m.get("color") == "var(--ink)", selector
    assert m.get("text-decoration") == "underline", selector
    assert m.get("text-underline-offset") == ".2em", selector


def test_active_line_timestamp_uses_ink():
    # sobre --acc-soft, ni --dim ni --acc llegan a 4,5:1
    assert _decl(".seg.active .time", "color") == "var(--ink)"
    assert _decl(".seg.active .time:hover", "color") == "var(--ink)"
    assert _decl(".seg.active .time:hover", "text-decoration") == "underline"
    assert _decl(".seg.active .time:hover", "text-underline-offset") == ".2em"


# ---------- colours in the JS ----------
JS_FILES = ["app.js", "embed.js"]


@pytest.mark.parametrize("name", JS_FILES)
def test_no_written_colors_in_js(name):
    src = (STATIC / name).read_text(encoding="utf-8")
    hexes = re.findall(r"""["'`][^"'`\n]*#[0-9a-fA-F]{3,8}\b""", src)
    assert not hexes, hexes
    assert not re.search(r"rgba?\(", src)
    assert not re.search(r"hsla?\(", src)


def test_svg_colors_go_through_style():
    src = "".join((STATIC / f).read_text(encoding="utf-8") for f in ("app.js", "pages.js"))
    # var() and ${} inside an SVG presentation attribute is not reliable
    assert not re.search(r'(fill|stroke|stop-color)="\$\{', src)
    assert not re.search(r'(fill|stroke|stop-color)="var\(', src)
    # the chart colour goes in the stylesheet, with the theme variables
    for sel, prop in ((".chart .bar.on", "fill"), (".chart .line", "stroke"), (".chart .grid", "stroke")):
        assert "var(--" in (_decl(sel, prop) or ""), sel


# ---------- type and shape (§3) ----------
SYSTEM_FONT = 'system-ui, -apple-system, "SF Pro Text", "Segoe UI", sans-serif'


def _all_decls() -> list[tuple[list[str], dict[str, str]]]:
    return _rules(_css())


def test_system_font():
    assert "Sora" not in _raw()
    assert not (STATIC / "fonts").exists() or not list((STATIC / "fonts").glob("*Sora*"))
    root = [d for s, d in _all_decls() if s == [":root"] and "--font" in d]
    assert root and root[-1]["--font"] == SYSTEM_FONT
    assert _decl("body", "font") == "15px/1.5 var(--font)"
    for _, decls in _all_decls():
        fam = decls.get("font-family")
        if fam is not None:
            assert fam in ("inherit", "var(--font)") or "monospace" in fam, fam


def test_no_old_form_names():
    css = _css()
    for name in ("--display", "--body", "--radius"):
        assert name not in css, name


def test_no_pills():
    for sels, decls in _all_decls():
        for prop in ("border-radius",):
            for v in re.findall(r"(\d+(?:\.\d+)?)px", decls.get(prop, "")):
                assert float(v) < 20, (sels, decls[prop])


def test_no_spaced_caps():
    css = _css()
    assert "letter-spacing" not in css
    assert not re.search(r"text-transform:\s*uppercase", css)
    for sels, decls in _all_decls():
        w = decls.get("font-weight", "")
        if w.isdigit():
            assert int(w) <= 700, (sels, w)


def test_focus_ring():
    assert _decl(":focus-visible", "outline") == "2px solid var(--acc)"
    assert _decl(":focus-visible", "outline-offset") == "2px"
    assert _decl(":focus-visible", "border-radius") is None


def _exact(selector: str, prop: str) -> str | None:
    """Like _decl, but only rules whose selector is exactly `selector`
    (without the fullscreen or embed variants)."""
    found = None
    for sels, decls in _all_decls():
        if prop in decls and selector in sels:
            found = decls[prop]
    return found


def test_corner_radii():
    for sel in (".sense", "#wp-status button", ".toast-do", "#gp-close",
                ".share-url", ".filebtn", ".yt input", ".badge"):
        assert _exact(sel, "border-radius") == "6px", sel
    assert [d["border-radius"] for sl, d in _all_decls() if sl == ["button"] and "border-radius" in d] == ["6px"]
    for sel in (".scard", "#video-wrap", "#controls",
                "#onboarding .onb-card", "#reader-page"):
        assert _exact(sel, "border-radius") == "10px", sel
    for sel in ("#word-pop", "dialog", ".modal-box", "#toast", "#line-toast",
                "#progress-pill"):
        assert _exact(sel, "border-radius") == "12px", sel
    for sel in ("#reader-bar", "#reader-fill"):
        assert _exact(sel, "border-radius") == "2px", sel
    assert _exact(".comp-track", "border-radius") == "3px"
    assert _exact("body.embed #nf-bar", "border-radius") == "10px"
    assert _exact("body.embed #side-panel", "border-radius") == "12px"
    assert _exact("#embed-note", "border-radius") == "10px"


def test_kbd_keys():
    for sel in (".help-row kbd", ".keybtn"):
        assert _decl(sel, "border") == "1px solid var(--btn-line)", sel
        assert _decl(sel, "border-radius") == "4px", sel
        assert _decl(sel, "font-size") == "12px", sel
        assert _decl(sel, "background") == "none", sel


def test_tabular_numbers_and_sizes():
    for sel in (".seg .time", "#controls .tlabel", ".scard .dur", ".rd-ts",
                ".search-ts", ".fig-v", "#nf-bar"):
        assert _decl(sel, "font-variant-numeric") == "tabular-nums", sel
    assert _decl(".page-h", "font-size") == "24px"
    assert _decl(".page-h", "font-weight") == "700"
    assert _decl(".fig-v", "font-size") == "28px"
    assert _decl(".fig-v", "font-weight") == "700"


# ---------- final review (R15–R23) ----------

@pytest.mark.parametrize("state", [".st-learning", ".rec-w1", ".rec-w2", ":hover"])
def test_transcript_marked_words_use_ink(state):
    assert _decl(f".seg .t{state}", "color") == "var(--ink)"


def test_rec_chip_is_a_quiet_text_button():
    assert _decl("#rec-chip", "border-color") == "transparent"
    assert _decl("#rec-chip", "background") is None
    assert _decl("#rec-chip .rec-num", "text-decoration") == "underline var(--w-rec)"


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_secondary_hover_is_visible_on_floating_surfaces(mode):
    pick = _light if mode == "light" else _dark
    t = {k: pick(v) for k, v in _color_tokens().items()}
    for selector in ("button:hover", ".filebtn:hover", ".sense:hover", "#wp-edit:hover"):
        bg = _decl(selector, "background")
        assert bg == "var(--sel)", (selector, bg)
    for base in ("--pop", "--bg", "--surf"):
        assert t["--sel"].lower() != t[base].lower(), (mode, base)


def test_accent_text_only_on_listed_backgrounds():
    assert _decl(".search-hit:hover .search-ts", "color") == "var(--ink)"


def test_help_legend_swatches_show_the_word_look():
    assert _decl(".rec-sw.green", "background") == "var(--w-rec-bg)"
    assert _decl(".rec-sw.blue", "background") == "var(--w-rec2-bg)"
    assert _decl(".rec-sw.green", "border-bottom") == "3px solid var(--w-rec)"
    assert _decl(".rec-sw.blue", "border-bottom") == "3px dashed var(--w-rec2)"


def test_rec_chip_tip_says_highlighted_and_underlined():
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    tips = re.findall(r'"tip\.rec_chip": "([^"]*)"', js)
    assert len(tips) == 3
    for needle in ("se resalta y se subraya", "es ressalta i se subratlla", "is highlighted and underlined"):
        assert any(needle in t for t in tips), needle


def test_refind_anchor_looks_in_the_source_container():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    body = js[js.index("function refindAnchor"):js.index("function markPopWord")]
    assert "#reader-page .rd-s" in body and "#seg-" in body and "#overlay-ca" in body
    assert "reanchorPopup" in js[js.index("function renderSegs"):js.index("function renderOverlay")]


def test_reanchor_popup_respects_a_dismissed_popup():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    body = js[js.index("function reanchorPopup"):].split("\n}\n")[0]
    assert "WP.hidden" in body


def test_chosen_status_keeps_an_accent_border():
    assert _decl("#wp-status button.on", "background") == "var(--sel)"
    assert _decl("#wp-status button.on", "border-color") == "var(--acc)"


def test_the_hidden_netflix_bar_takes_its_shadow_with_it():
    """Hidden above, its shadow peeked over the edge: a dark smudge over Netflix
    the whole time."""
    top = float(_exact("body.embed #nf-bar", "top").removesuffix("px"))
    up = float(re.search(r"calc\(-100% - ([\d.]+)px\)",
                         _exact("body.embed #nf-bar", "transform")).group(1))
    y, blur = (float(n) for n in re.match(
        r"0 ([\d.]+)px ([\d.]+)px", _tokens()["--shadow-pop"]).groups())
    assert top - up + y + blur <= 0

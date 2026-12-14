"""Sin emojis en la interfaz; iconos nuevos del sprite y aviso de licencia."""
import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"

# emojis y símbolos pictográficos; las flechas, ⇧ ⌃ ⏎ ● ○ no cuentan
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u23E9-\u23FA"
    "\u25B6\u25C0\uFE0F\ud800-\udfff]"
)


def _decode_escapes(text: str) -> str:
    """Sustituye los \\uXXXX (y pares de sustitutos) por el carácter."""
    def pair(m):
        hi, lo = int(m.group(1), 16), int(m.group(2), 16)
        return chr(0x10000 + ((hi - 0xD800) << 10) + (lo - 0xDC00))
    text = re.sub(r"\\u(d[89ab][0-9a-f]{2})\\u(d[c-f][0-9a-f]{2})", pair, text, flags=re.I)
    text = re.sub(r"\\u\{([0-9a-f]+)\}", lambda m: chr(int(m.group(1), 16)), text, flags=re.I)
    return re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m.group(1), 16)), text, flags=re.I)


@pytest.mark.parametrize("name", ["index.html", "i18n.js", "app.js", "embed.js"])
def test_no_emoji(name):
    text = _decode_escapes((STATIC / name).read_text(encoding="utf-8"))
    found = [
        (i, line.strip()[:80])
        for i, line in enumerate(text.splitlines(), 1)
        if EMOJI.search(line)
    ]
    assert not found, found


@pytest.mark.parametrize("name", ["main.py", "ytdlp.py"])
def test_no_emoji_in_server_strings(name):
    # los textos que el servidor manda a la interfaz tampoco llevan emojis;
    # los docstrings y comentarios (que no llegan a la interfaz) quedan fuera
    tree = ast.parse((ROOT / "app" / name).read_text(encoding="utf-8"))
    docs = {
        id(n.body[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
    }
    found = [
        (n.lineno, n.value[:60])
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and id(n) not in docs
        and EMOJI.search(n.value)
    ]
    assert not found, found


def test_icon_license_notice():
    notice = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "Lucide" in notice and "ISC" in notice
    assert "Feather" in notice and "MIT" in notice
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    m = re.search(r"<!--[^>]*THIRD_PARTY_NOTICES\.md[^>]*-->\s*<svg hidden", html)
    assert m, "falta el comentario de licencia justo antes del sprite"


@pytest.mark.parametrize(
    "icon", ["i-tv", "i-check", "i-alert", "i-sidebar", "i-library", "i-gauge"]
)
def test_new_icons(icon):
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert f'<symbol id="{icon}" viewBox="0 0 24 24"' in html


def test_anki_up_key_in_all_languages():
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    for s in ("Anki conectado", "Anki connectat", "Anki connected"):
        assert f'"anki.up": "{s}"' in js


def test_aria_sync_only_on_pad_buttons():
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    assert 'setAttribute("aria-label", el.title)' not in js
    assert "data-i18n-aria" in js or "i18nAria" in js
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    tags = re.findall(r"<[^>]*data-i18n-aria=[^>]*>", html)
    ids = sorted(re.search(r'id="([^"]+)"', tag).group(1) for tag in tags)
    assert ids == ["pad-after", "pad-before", "sb-toggle", "sidebar"]
    for tag in tags:
        title = re.search(r'data-i18n-title="([^"]+)"', tag)
        if title:
            assert f'data-i18n-aria="{title.group(1)}"' in tag
    assert 'id="wp-replay" class="wp-ic" title="Repetir segmento (S)"' in html
    assert re.search(r'id="wp-replay"[^>]*aria-label="Repetir segmento"', html)


def test_geo_blocked_names_settings():
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    settings = re.findall(r'"nav\.settings": "([^"]+)"', js)
    geo = re.findall(r'"err\.geo_blocked": "([^"]+)"', js)
    assert len(settings) == len(geo) == 3
    for st, g in zip(settings, geo, strict=True):
        assert f"{st} → " in g

"""Release invariant: the assets' cache-bust must go up with the version.

If `static/index.html` references `app.js?v=X` with an old X, browsers (and the
desktop WKWebView) serve the cached JS/CSS and users who already used an earlier
version never receive the fixes. This test ties `?v=` to the version in
`pyproject.toml` so it doesn't fall behind again.
"""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _project_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


def test_index_cache_bust_matches_version():
    # explicit utf-8: on Windows read_text() uses cp1252 and the HTML has à/emojis
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    versions = set(re.findall(r"\?v=([0-9]+\.[0-9]+\.[0-9]+)", html))
    assert versions, "index.html debería usar cache-bust ?v=… en sus assets"
    assert versions == {_project_version()}, (
        f"cache-bust {versions} no coincide con la versión "
        f"{_project_version()} de pyproject.toml"
    )


def test_sw_cache_name_matches_version():
    # the service worker cache name invalidates the old PWA shell; if it doesn't
    # go up with the version, PWA users start with an old UI
    sw = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")
    m = re.search(r'const CACHE = "linguaminer-([0-9.]+)"', sw)
    assert m, "sw.js debería definir const CACHE = \"linguaminer-<versión>\""
    assert m.group(1) == _project_version(), (
        f"CACHE del sw.js ({m.group(1)}) no coincide con la versión "
        f"{_project_version()} de pyproject.toml"
    )

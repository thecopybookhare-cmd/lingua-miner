"""La extensión en la Chrome Web Store y la app que la acompaña: qué versiones
se entienden, y qué publica GitHub. El diseño:
docs/specs/2026-12-08-chrome-web-store-design.md."""
import json
import re

import pytest

from tests.test_build_extension import ROOT, be

EXT_MIN = re.search(r'const EXT_MIN = "([\d.]+)"',
                    (ROOT / "static" / "embed.js").read_text(encoding="utf-8"))[1]


def _manifest_version() -> str:
    return json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"]


def test_store_constants_go_together():
    assert len({bool(v) for v in be.store_info().values()}) == 1, "las tres se rellenan juntas"


def test_store_url_shape_and_docs():
    url = be.store_info()["url"]
    if not url:
        pytest.skip("aún no hay ficha")
    assert re.fullmatch(r"https://chromewebstore\.google\.com/detail/[\w-]+(/[a-z]{32})?", url)
    for doc in ("README.md", "docs/netflix.md"):
        assert url in (ROOT / doc).read_text(encoding="utf-8")


def test_ext_min_never_passes_the_store():
    """Regla 3: la app no puede pedir una extensión que la tienda aún no tiene."""
    v = be.store_info()["version"]
    if not v:
        pytest.skip("aún no hay versión en la tienda")
    assert (be.version_key(EXT_MIN) <= be.version_key(v)
            <= be.version_key(_manifest_version()))


def test_a_store_number_means_the_same_files():
    """Regla 6."""
    assert be.store_problem(_manifest_version(), be.fingerprint(be.read_files()),
                            be.store_info()) is None


def test_zip_workflow():
    y = (ROOT / ".github/workflows/extension-zip.yml").read_text(encoding="utf-8")
    assert "branches: [main]" in y and "workflow_dispatch" in y
    assert "contents: write" in y and "secrets." not in y
    assert "--latest=false" in y and "extension-v" in y
    assert "build_extension.py --changed" in y
    assert "Extensión" in y and "Chrome Web Store" in y

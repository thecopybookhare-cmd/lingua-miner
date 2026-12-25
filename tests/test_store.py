"""The extension on the Chrome Web Store and the app that goes with it: which
versions understand each other, and what GitHub publishes."""
import json
import re

import pytest

from app.imgsize import dimensions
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
    """Rule 3: the app can't ask for an extension that the store doesn't have yet."""
    v = be.store_info()["version"]
    if not v:
        pytest.skip("aún no hay versión en la tienda")
    assert (be.version_key(EXT_MIN) <= be.version_key(v)
            <= be.version_key(_manifest_version()))


def test_a_store_number_means_the_same_files():
    """Rule 6."""
    assert be.store_problem(_manifest_version(), be.fingerprint(be.read_files()),
                            be.store_info()) is None


def test_zip_workflow():
    y = (ROOT / ".github/workflows/extension-zip.yml").read_text(encoding="utf-8")
    assert "branches: [main]" in y and "workflow_dispatch" in y
    assert "contents: write" in y and "secrets." not in y
    assert "--latest=false" in y and "extension-v" in y
    assert "build_extension.py --changed" in y
    assert "Extension $VER for the Chrome Web Store" in y


# ---------- the store listing images ----------

def _size(path):
    return dimensions((ROOT / path).read_bytes())


def test_store_images_have_the_right_size():
    """The store rejects those that don't measure exactly this."""
    assert _size("extension/icons/128.png") == _size("docs/store/icon-128.png") == (128, 128)
    assert _size("docs/store/promo-440x280.png") == (440, 280)
    shots = sorted((ROOT / "docs/store").glob("screenshot-*.png"))
    by_lang = {lang: [s.name.split("-")[1] for s in shots if s.name.endswith(f"-{lang}.png")]
               for lang in ("es", "en")}
    assert by_lang["es"] == by_lang["en"] and 3 <= len(by_lang["es"]) <= 5
    assert len(shots) == 2 * len(by_lang["es"])
    assert all(_size(s.relative_to(ROOT)) == (1280, 800) for s in shots)


def test_store_folder_stays_off_the_website():
    assert "- store/" in (ROOT / "docs/_config.yml").read_text(encoding="utf-8")


# ---------- the guide for publishing it ----------

def test_store_guide_has_what_the_dashboard_asks():
    txt = (ROOT / "docs/store/README.md").read_text(encoding="utf-8")
    for must in ("https://thecopybookhare-cmd.github.io/lingua-miner/privacy.html",
                 "**«Extension \\<versión\\> for the Chrome Web Store»**", "storage", "M7375", "127.0.0.1",
                 "LinguaMiner no está afiliado a Netflix ni cuenta con su respaldo. "
                 "Netflix es una marca de Netflix, Inc.",
                 "LinguaMiner is not affiliated with or endorsed by Netflix. "
                 "Netflix is a trademark of Netflix, Inc."):
        assert must in txt, must
    images = set(re.findall(r"\]\(([^)/]+\.png)\)", txt))
    assert images == {p.name for p in (ROOT / "docs/store").glob("*.png")}
    blocks = re.findall(r"```text\n(.*?)```", txt, re.S)
    assert len(blocks) >= 10, "cada texto para pegar en su bloque"
    # short, in case the box has a limit: only the two descriptions are long
    assert sorted(len(b) > 1000 for b in blocks) == [False] * (len(blocks) - 2) + [True, True]


def test_store_guide_describes_the_permissions_the_extension_has():
    """If the extension asks for another permission or website, the guide has to
    explain it."""
    m = json.loads(be.read_files()["manifest.json"])        # what goes in the package
    assert m["permissions"] == ["storage", "offscreen"] and "host_permissions" not in m
    assert m["optional_permissions"] == ["tabCapture"]
    txt = (ROOT / "docs/store/README.md").read_text(encoding="utf-8")
    for p in m["permissions"] + m["optional_permissions"]:
        assert f"**Permissions justification: `{p}`**" in txt, p
    assert {u for c in m["content_scripts"] for u in c["matches"]} == {"https://www.netflix.com/*"}


def test_store_guide_lists_every_command():
    """The reviewer compares the list with the code: `record` was missing."""
    code = (ROOT / "extension/content.js").read_text(encoding="utf-8")
    txt = (ROOT / "docs/store/README.md").read_text(encoding="utf-8")
    said = re.search(r"fixed set of commands: ([^.]+)\.", txt)[1]
    assert set(re.split(r", | and ", said)) == set(re.findall(r'\bd\.op === "(\w+)"', code))

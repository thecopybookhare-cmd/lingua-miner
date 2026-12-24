"""La extensión de LinguaMiner (carpeta extension/): lo que Chrome lee del
manifest y lo que la extensión nunca debe hacer.

La Chrome Web Store también la revisa antes de publicarla; estas pruebas van
primero.
"""
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
NETFLIX = ["https://www.netflix.com/*"]
DISNEY = ["https://www.disneyplus.com/*"]


def _manifest() -> dict:
    return json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))


def _version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def test_manifest_version_matches_app():
    m = _manifest()
    assert m["manifest_version"] == 3
    assert m["version"] == _version()


def test_permissions_are_minimal():
    m = _manifest()
    assert m["permissions"] == ["storage"]
    assert "host_permissions" not in m and "optional_permissions" not in m


def test_scripts_only_where_the_series_plays():
    scripts = {tuple(cs["js"]): cs for cs in _manifest()["content_scripts"]}
    assert {js: cs["matches"] for js, cs in scripts.items()} == {
        ("content.js",): NETFLIX + DISNEY, ("page.js",): NETFLIX, ("page-disney.js",): DISNEY}
    for cs in scripts.values():
        assert cs["run_at"] == "document_start"      # las teclas, antes que Netflix
    assert scripts[("page.js",)]["world"] == scripts[("page-disney.js",)]["world"] == "MAIN"
    assert scripts[("content.js",)].get("world", "ISOLATED") == "ISOLATED"


def test_only_the_overlay_page_is_web_accessible():
    (war,) = _manifest()["web_accessible_resources"]
    assert war == {"resources": ["overlay.html"], "matches": NETFLIX + DISNEY}


def test_every_file_the_manifest_names_exists():
    m = _manifest()
    names = {m["background"]["service_worker"], m["options_page"],
             *m["icons"].values(), *m["action"]["default_icon"].values(),
             *(js for cs in m["content_scripts"] for js in cs["js"]),
             *m["web_accessible_resources"][0]["resources"]}
    missing = sorted(n for n in names if not (EXT / n).is_file())
    assert not missing, f"faltan: {missing}"


def test_never_records_or_grabs_netflix_media():
    """Nada de capturar el vídeo o el audio de Netflix: eso lo hace asbplayer,
    de la pestaña, como siempre. Y nunca `video.currentTime =`: Netflix se
    cuelga (M7375) y Disney+ no hace caso; se salta con su propio reproductor
    (page.js y page-disney.js)."""
    code = "\n".join(p.read_text(encoding="utf-8") for p in EXT.glob("*.js"))
    for banned in ("captureStream", "MediaRecorder", "getDisplayMedia", "tabCapture",
                   "drawImage", "chrome.downloads"):
        assert banned not in code, banned
    assert not re.search(r"currentTime\s*=(?!=)", code)


# ---------- el nombre y los idiomas de la ficha ----------

LOCALES = ("en", "es")


def _messages(lang: str) -> dict:
    return json.loads((EXT / "_locales" / lang / "messages.json").read_text(encoding="utf-8"))


def test_manifest_is_translated():
    m = _manifest()
    assert m["default_locale"] == "en"
    assert m["name"] == "__MSG_name__" and m["description"] == "__MSG_description__"
    assert m["short_name"] == "LinguaMiner"
    assert m["action"]["default_title"] == "__MSG_action_title__"


def test_locales_have_the_same_keys_and_fit():
    keys = {lang: set(_messages(lang)) for lang in LOCALES}
    assert keys["en"] == keys["es"] == {"name", "description", "action_title"}
    for lang in LOCALES:
        msg = {k: v["message"] for k, v in _messages(lang).items()}
        assert len(msg["name"]) <= 75 and len(msg["description"]) <= 132


def test_exact_names():
    assert _messages("en")["name"]["message"] == "LinguaMiner: Interactive Subtitles"
    assert _messages("es")["name"]["message"] == "LinguaMiner: subtítulos interactivos"


def test_no_name_carries_netflix():
    for lang in LOCALES:
        for key in ("name", "action_title"):
            assert "netflix" not in _messages(lang)[key]["message"].lower()


def test_no_key_or_update_url():
    m = _manifest()
    assert "key" not in m and "update_url" not in m


def test_old_name_is_gone():
    old = "LinguaMiner " + "for Netflix"
    skip = {ROOT / "docs" / "specs", ROOT / "docs" / "plans"}
    hits = [str(p.relative_to(ROOT)) for d in ("app", "static", "extension", "docs", "scripts")
            for p in (ROOT / d).rglob("*")
            if p.is_file() and p.suffix in {".py", ".js", ".html", ".json", ".md"}
            and not any(s in p.parents for s in skip)
            and old in p.read_text(encoding="utf-8")]
    hits += [n for n in ("README.md", "tests/test_extension.py")
             if old in (ROOT / n).read_text(encoding="utf-8")]
    assert not hits, hits


# ---------- convivir con la copia de la tienda ----------

def test_overlay_says_how_it_was_installed():
    js = (EXT / "overlay.js").read_text(encoding="utf-8")
    assert "chrome.management.getSelf" in js and "install" in js
    # hello sale antes que lo que esperaba en la cola
    assert js.index('type: "hello"') < js.index("toApp.splice(0)")


def test_a_second_copy_stays_quiet():
    for f, mark in (("content.js", '"data-linguaminer"'), ("page.js", '"data-linguaminer-page"'),
                    ("page-disney.js", '"data-linguaminer-page"')):
        js = (EXT / f).read_text(encoding="utf-8")
        body = js[js.index("(() => {"):]
        assert f"hasAttribute({mark}" in body, f
        assert body.index(mark) < body.index("addEventListener"), f"{f}: la marca va antes de escuchar nada"


# ---------- quien la instala sin la app ----------

WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html"


def test_welcome_page_only_on_first_install():
    js = (EXT / "background.js").read_text(encoding="utf-8")
    assert "chrome.runtime.onInstalled.addListener" in js and 'reason === "install"' in js
    assert WELCOME in js and (EXT.parent / "docs" / "extension.md").is_file()


def test_offline_note_is_not_repeated():
    js = (EXT / "content.js").read_text(encoding="utf-8")
    case = js[js.index('case "offline":'):js.index('case "cmd":')]
    assert "offlineShown" in case and "note(S.offline)" in case

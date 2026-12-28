"""The LinguaMiner extension (extension/ folder): what Chrome reads from the
manifest and what the extension must never do.

The Chrome Web Store also reviews it before publishing; these tests go first.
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
    # none of these shows a warning on install: activeTab only opens the tab where the
    # icon is clicked, and scripting is what goes into it
    assert m["permissions"] == ["storage", "offscreen", "activeTab", "scripting"]
    # this one says "read and change all your data on all websites": it is asked for
    # with the first card, not on install
    assert m["optional_permissions"] == ["tabCapture"]
    # and this one, one site at a time: when the player is a frame of another site
    assert m["optional_host_permissions"] == ["http://*/*", "https://*/*"]
    assert "host_permissions" not in m


def test_scripts_only_where_the_series_plays():
    scripts = {tuple(cs["js"]): cs for cs in _manifest()["content_scripts"]}
    assert {js: cs["matches"] for js, cs in scripts.items()} == {
        ("record.js", "content.js"): NETFLIX + DISNEY, ("page.js", "page-subs.js"): NETFLIX,
        ("page-disney.js", "page-disney-subs.js"): DISNEY}
    for cs in scripts.values():
        assert cs["run_at"] == "document_start"      # the keys, before Netflix
    assert scripts[("page.js", "page-subs.js")]["world"] == scripts[("page-disney.js", "page-disney-subs.js")]["world"] == "MAIN"
    assert scripts[("record.js", "content.js")].get("world", "ISOLATED") == "ISOLATED"


def test_only_the_overlay_page_is_web_accessible():
    own, others = _manifest()["web_accessible_resources"]
    assert own == {"resources": ["overlay.html"], "matches": NETFLIX + DISNEY}
    # apart, so that the store package drops it whole (build_extension.py). A page can
    # put it in a frame, and without a pass it does nothing: test_web_page.py
    assert others == {"resources": ["overlay.html"], "matches": ["http://*/*", "https://*/*"]}


def test_every_file_the_manifest_names_exists():
    m = _manifest()
    names = {m["background"]["service_worker"], m["options_page"],
             *m["icons"].values(), *m["action"]["default_icon"].values(),
             *(js for cs in m["content_scripts"] for js in cs["js"]),
             *m["web_accessible_resources"][0]["resources"]}
    missing = sorted(n for n in names if not (EXT / n).is_file())
    assert not missing, f"faltan: {missing}"


def _code(*names) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(EXT.glob("*.js"))
                     if not names or p.name in names)


def test_never_grabs_netflix_media():
    """Only the tab as it looks and sounds is recorded, one line at a time, and only
    in recorder.js: never the site's files or its <video>. And never
    `video.currentTime =`: Netflix hangs (M7375) and Disney+ ignores it; seeking is
    done with their own player (page.js and page-disney.js). On any other page there is
    nothing else to do it with (web-site.js, which never goes to those two)."""
    code = _code()
    web = (EXT / "web-site.js").read_text(encoding="utf-8")
    assert len(re.findall(r"currentTime\s*=(?!=)", web)) == 1
    for banned in ("captureStream", "getDisplayMedia", "chrome.downloads",
                   "requestMediaKeySystemAccess", "new MediaSource"):
        assert banned not in code, banned
    assert not re.search(r"currentTime\s*=(?!=)", code.replace(web, ""))
    in_the_page = _code("web-video.js", "web-site.js", *(js for cs in _manifest()["content_scripts"] for js in cs["js"]))
    for banned in ("MediaRecorder", "getUserMedia", "drawImage", "tabCapture"):
        assert banned not in in_the_page, banned


def test_what_it_records_goes_nowhere_but_the_app():
    """The only request it makes is for the subtitle file, to Netflix itself. And one to the
    app on this computer, with nothing in it: that the extension is installed."""
    assert "fetch(" not in _code("recorder.js", "record.js", "webp.js", "content.js",
                                    "web-video.js", "web-site.js")
    assert re.findall(r"fetch\(.*", _code("background.js")) == [
        'fetch(`http://127.0.0.1:${port}/api/extension/hello`, { method: "POST" });']
    for banned in ("XMLHttpRequest", "WebSocket", "sendBeacon", "eval(", "new Function"):
        assert banned not in _code(), banned


def test_a_recording_stops_by_itself():
    code = _code("recorder.js")
    limit = int(re.search(r"const MAX_MS = (\d+)", code)[1])
    assert limit <= 60000
    assert re.search(r"setTimeout\(\(\) => \{ if \(rec === r\) stop\(\); \}, MAX_MS\)", code)


# ---------- the listing's name and languages ----------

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


# ---------- living alongside the store copy ----------

def test_overlay_says_how_it_was_installed():
    js = (EXT / "overlay.js").read_text(encoding="utf-8")
    assert "chrome.management.getSelf" in js and "install" in js
    # hello goes out before what was waiting in the queue
    assert js.index('type: "hello"') < js.index("toApp.splice(0)")


def test_a_second_copy_stays_quiet():
    for f, mark in (("content.js", '"data-linguaminer"'), ("page.js", '"data-linguaminer-page"'),
                    ("page-disney.js", '"data-linguaminer-page"')):
        js = (EXT / f).read_text(encoding="utf-8")
        body = js[js.index("(() => {"):]
        assert f"hasAttribute({mark}" in body, f
        assert body.index(mark) < body.index("addEventListener"), f"{f}: la marca va antes de escuchar nada"


# ---------- whoever installs it without the app ----------

WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html"


def test_welcome_page_only_on_first_install():
    js = (EXT / "background.js").read_text(encoding="utf-8")
    assert "chrome.runtime.onInstalled.addListener" in js and 'reason === "install"' in js
    assert WELCOME in js and (EXT.parent / "docs" / "extension.md").is_file()


def test_offline_note_is_not_repeated():
    js = (EXT / "content.js").read_text(encoding="utf-8")
    case = js[js.index('case "offline":'):js.index('case "cmd":')]
    assert "offlineShown" in case and "note(S.offline)" in case

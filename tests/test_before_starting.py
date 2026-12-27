"""Before starting: the list of what there is to have (guide.js), the app's notice that it
is closed (app.js) and the extension's folder, for whoever loads it by hand."""
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config
from tests.fakebrowser import ROOT, needs_node, run_page
from tests.test_guide import NEW, NF, READY, status

HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
I18N = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
NONE = {"anki": False, "chrome": False}
BOTH = {"anki": True, "chrome": True}


def page(tmp_path, code, checks=NEW, apps=NONE, sessions=False, nf=NF, **responses):
    out = run_page(tmp_path, [{"eval": 'setUILang("es"); await refreshOnboarding();' + code}],
                   responses={"/api/setup-status": {**status(checks, sessions), "apps": apps},
                              "/api/netflix/guide": nf, **responses})
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


def rows(html):
    """{what: (is it ticked?, its text)}"""
    return {m[1]: ("done" in m[2], re.sub(r"<[^>]+>", " ", m[3])) for m in re.finditer(
        r'<li data-need="(\w+)" class="([^"]*)">(.*?)</li>', html, re.S)}


# ---------- the list ----------

LIST = 'await loadTutorials(); return $("tut-ready").innerHTML;'


@needs_node
def test_the_list_says_what_there_is_to_have_and_where_to_get_it(tmp_path):
    html = page(tmp_path, LIST)
    got = rows(html)
    assert list(got) == ["lang", "anki", "connect", "chrome", "ext", "next"]
    assert not any(done for done, _ in got.values())
    for link in ("https://apps.ankiweb.net", "https://www.google.com/chrome/", "#tutoriales/next"):
        assert f'href="{link}"' in html, link
    assert "Descargar Anki" in got["anki"][1] and "Descargar Chrome" in got["chrome"][1]
    assert "Opcional" in got["next"][1]


@needs_node
def test_what_is_already_there_is_ticked_and_asks_for_nothing(tmp_path):
    html = page(tmp_path, LIST, READY, BOTH, sessions=True, nf={**NF, "ext": True})
    got = rows(html)
    assert {k for k, (done, _) in got.items() if done} == {"lang", "anki", "connect", "chrome", "ext"}
    assert "apps.ankiweb.net" not in html and "google.com/chrome" not in html
    assert html.count("data-need-go") == 0


@needs_node
def test_anki_installed_but_not_connected(tmp_path):
    got = rows(page(tmp_path, LIST, {**READY, "anki": False}, BOTH, sessions=True))
    assert got["anki"][0] and not got["connect"][0]
    assert "AnkiConnect" in got["connect"][1]


@needs_node
def test_connected_means_that_it_is_installed(tmp_path):
    """Anki may be anywhere: if it answers, it is there."""
    assert rows(page(tmp_path, LIST, READY, NONE, sessions=True))["anki"][0]


@needs_node
@pytest.mark.parametrize("to", ["lang", "anki", "ext"])
def test_each_thing_missing_leads_to_its_step(tmp_path, to):
    html, step, steps = page(tmp_path, f"""
        await loadTutorials(); const html = $("tut-ready").innerHTML;
        await needGo("{to}"); return [html, GUIDE.step, guideSteps()];""", sessions=True)
    assert f'data-need-go="{to}"' in html
    assert step == to and to in steps, "the extension's step only exists for the web's videos"


@needs_node
def test_the_guide_starts_with_the_same_list(tmp_path):
    body = page(tmp_path, 'guideGo("how"); return $("gd-body").innerHTML;')
    assert "https://apps.ankiweb.net" in body
    assert list(rows(body)) == ["lang", "anki", "connect", "chrome", "ext"], "the optional comes later"


def test_the_way_back_into_the_guide_is_always_there():
    """It was inside the sample's box, which is hidden in the languages without one."""
    box = HTML[HTML.index('id="sec-tutoriales-ready"'):HTML.index('id="tut-first"')]
    assert 'id="tut-ready"' in box and 'id="tut-setup"' in box


@needs_node
def test_the_anki_chapter_has_a_link_and_there_is_one_for_problems(tmp_path):
    html = page(tmp_path, 'renderChapters(); return $("tut-chapters").innerHTML;')
    assert '<a href="https://apps.ankiweb.net" target="_blank" rel="noopener">' in html
    assert "Si algo no va" in html and "Sincronizar" in html


def test_the_server_says_which_apps_are_there(monkeypatch, tmp_path):
    c = TestClient(main.app)
    assert set(c.get("/api/setup-status").json()["apps"]) == {"anki", "chrome"}
    monkeypatch.setattr(sys, "platform", "win32")
    for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        monkeypatch.setenv(k, str(tmp_path / k))
    assert main._apps_there() == {"anki": False, "chrome": False}
    for exe in ("LOCALAPPDATA/Programs/Anki/anki.exe", "ProgramFiles/Google/Chrome/Application/chrome.exe"):
        (tmp_path / exe).parent.mkdir(parents=True)
        (tmp_path / exe).touch()
    assert main._apps_there() == {"anki": True, "chrome": True}


# ---------- the app is closed ----------

CLOSED = 'fetch = () => Promise.reject(new TypeError("Failed to fetch"));'


@needs_node
def test_with_the_app_closed_no_button_blames_something_else(tmp_path):
    """The page stays in the browser when the app is closed, and «Open the folder» said that
    the folder of the extension wasn't there."""
    said = page(tmp_path, CLOSED + """
        await $("nfg-reveal").onclick(); return $("toast").textContent;""")
    assert "carpeta" not in said
    assert said == "LinguaMiner no responde. Si lo cerraste, ábrelo otra vez."


@needs_node
def test_a_notice_stays_until_the_app_is_back(tmp_path):
    got = page(tmp_path, """
        const real = fetch, seen = [], look = () => seen.push(!$("app-gone").hidden);
        look(); fetch = () => Promise.reject(new TypeError("Failed to fetch"));
        await api("/api/sessions").catch(() => {}); await goneCheck(); look();
        fetch = real; await goneCheck(); look();
        return [...seen, errMsg(null, "otra cosa")];""")
    assert got == [False, True, False, "otra cosa"]


@needs_node
def test_a_request_that_was_cut_on_purpose_is_not_the_app_closed(tmp_path):
    assert page(tmp_path, """
        fetch = () => Promise.reject(Object.assign(new Error("x"), { name: "AbortError" }));
        await api("/api/sessions").catch(() => {}); return APP_GONE;""") is False


def test_the_notice_is_announced_and_starts_hidden():
    tag = re.search(r'<div id="app-gone"[^>]*>', HTML)[0]
    assert 'role="alert"' in tag and " hidden" in tag
    assert len(re.findall(r'"gone\.h":', I18N)) == 3


# ---------- the folder of the extension ----------

def test_the_guide_gives_the_path_only_on_the_same_computer(monkeypatch):
    c = TestClient(main.app)
    assert c.get("/api/netflix/guide").json()["ext_dir"] == str(config.EXTENSION_DIR)
    monkeypatch.setattr(main, "_is_local_client", lambda r: False)
    assert c.get("/api/netflix/guide").json()["ext_dir"] == ""


def test_a_folder_that_does_not_open_is_not_a_folder_that_is_missing(monkeypatch):
    def fails(*a, **k):
        raise OSError("no")
    monkeypatch.setattr(main.subprocess, "Popen", fails)
    r = TestClient(main.app).post("/api/netflix/reveal-extension")
    assert r.status_code == 500 and r.json()["error_key"] == "err.open_folder"
    assert r.json()["error_args"] == [str(config.EXTENSION_DIR)]


@needs_node
@pytest.mark.parametrize("path,how", [
    (r"C:\Users\ana\LinguaMiner\extension", "pégala en la ventana"),
    ("/Users/ana/Library/Application Support/LinguaMinerProgram/extension", "⇧⌘G"),
])
def test_the_path_can_be_copied(tmp_path, path, how):
    """On the Mac the folder is inside Library, which the window for choosing it doesn't show."""
    shown, text, says, step = page(tmp_path, """
        PAGE = "netflix"; await refreshNfGuide();
        GUIDE.where = "netflix"; await refreshOnboarding(); guideGo("ext");
        return [!$("nfg-ext-where").hidden, $("nfg-ext-path").textContent, $("nfg-ext-how").textContent, $("gd-body").innerHTML];""",
                                   nf={**NF, "ext_dir": path})
    assert shown and text == path and how in says
    assert path in step and 'data-gd="copy-path"' in step


@needs_node
def test_from_another_device_there_is_no_path(tmp_path):
    assert page(tmp_path, 'PAGE = "netflix"; await refreshNfGuide(); return $("nfg-ext-where").hidden;',
                nf={**NF, "ext_dir": ""}) is True


# ---------- the browser window, for whoever starts it that way ----------

def test_the_black_window_says_that_it_has_to_stay_open():
    said = (Path(config.__file__).parent / "desktop.py").read_text(encoding="utf-8")
    assert "Keep this window open" in said


# ---------- the guides ----------

def test_the_guides_have_the_same_list():
    for doc, heading in (("docs/install-guide.md", "## Checklist"), ("docs/es/install-guide.md", "## Lista antes de empezar")):
        text = (ROOT / doc).read_text(encoding="utf-8")
        box = text[text.index(heading):text.index("\n---", text.index(heading))]
        for need in ("https://apps.ankiweb.net", "2055492159", "https://www.google.com/chrome/", "next-level.md"):
            assert need in box, (doc, need)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/install-guide.md#checklist" in readme

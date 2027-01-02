"""The language being studied, with its flag, at the top of the sidebar (static/lang-menu.js)."""
import re

import pytest

from app import config, languages, translate
from tests.fakebrowser import ROOT, needs_node, run_page

MENU, HTML = ((ROOT / "static" / f).read_text(encoding="utf-8") for f in ("lang-menu.js", "index.html"))
READY = dict.fromkeys(("ffmpeg", "espeak", "translator", "forms", "dictionary", "tts", "anki", "spacy"), True)


def lang(code, name, ready=True, available=True):
    return {"code": code, "name": name, "available": available, "ready": ready}


LANGS = [lang("ca", "Català"), lang("fr", "Français"), lang("en", "English"), lang("it", "Italiano", ready=False),
         lang("xx", "Otro", available=False)]
SETTINGS = {"language": "fr", "language_chosen": True, "languages": LANGS, "ui_lang": "es", "guide": "done"}
SETTLE = "await refreshOnboarding();"


def status(checks=READY, sessions=True):
    return {"checks": checks, "ready": checks["translator"], "has_sessions": sessions, "has_cards": True, "job": None}


def page(tmp_path, code, settings=SETTINGS, saved=None, checks=READY, **responses):
    answers = {"/api/settings": settings, "/api/setup-status": status(checks), "/api/sessions": [],
               "/api/netflix/guide": {"asb": False, "ext": False}, **responses}
    if saved:
        answers["POST /api/settings"] = {**settings, **saved}
    out = run_page(tmp_path, [{"eval": SETTLE + code}], responses=answers)
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


# ---------- what is seen ----------

def test_every_language_has_its_flag():
    """Windows shows no flag emojis, and Catalan has none: they are drawn."""
    drawn = dict(re.findall(r"^  (\w+): '(<.*>)',$", MENU, re.M))
    assert set(drawn) == set(languages.PROFILES), "a new language needs its flag in static/lang-menu.js"
    for code, svg in drawn.items():
        assert 'd="M0 0h' in svg and "http" not in svg and svg.count("<g") == svg.count("</g>"), code


def test_it_is_at_the_top_of_the_sidebar():
    nav = HTML[HTML.index('<nav id="sidebar"'):HTML.index("</nav>")]
    assert nav.index('id="side-brand"') < nav.index('id="lang-box"') < nav.index('href="#biblioteca"')
    button = re.search(r'<button id="lang-btn"[^>]*>', nav)[0]
    assert 'aria-haspopup="menu"' in button and 'aria-controls="lang-menu"' in button
    assert 'role="menu"' in re.search(r'<div id="lang-menu"[^>]*>', nav)[0]


@needs_node
def test_it_shows_the_flag_and_the_name(tmp_path):
    button, menu, hidden = page(tmp_path, """
        return [$("lang-btn").innerHTML, $("lang-menu").innerHTML, $("lang-box").hidden];""")
    assert 'class="flag"' in button and "<span>Francés</span>" in button and not hidden
    assert re.findall(r'data-lang="(\w+)"', menu) == ["ca", "fr", "en", "it"], "the one that can't be chosen isn't there"
    assert re.findall(r'aria-checked="true" tabindex="-1" data-lang="(\w+)"', menu) == ["fr"]
    assert menu.index('data-lang="en"') < menu.index("Por descargar") < menu.index('data-lang="it"')


@needs_node
def test_until_one_is_chosen_none_is_said_to_be(tmp_path):
    """Catalan is what the app comes with, not what the person has chosen."""
    new = {**SETTINGS, "language": "ca", "language_chosen": False, "guide": "on"}
    button, menu = page(tmp_path, 'return [$("lang-btn").innerHTML, $("lang-menu").innerHTML];', new,
                        checks=dict.fromkeys(READY, False))
    assert "Elige un idioma" in button and 'class="flag"' not in button
    assert 'aria-checked="true"' not in menu
    # somebody from before that question: what is downloaded is the one
    button = page(tmp_path, 'return $("lang-btn").innerHTML;', new)
    assert "Catalán" in button


@needs_node
def test_with_a_single_language_there_is_nothing_to_choose(tmp_path):
    assert page(tmp_path, 'return $("lang-box").hidden;', {**SETTINGS, "languages": LANGS[1:2]}) is True


@needs_node
def test_opening_it_does_not_draw_the_button_again(tmp_path):
    """What was being clicked went from under the mouse, and the list closed by itself."""
    assert page(tmp_path, """$("lang-btn").innerHTML = "igual"; $("lang-btn").onclick();
        const open = [!$("lang-menu").hidden, $("lang-btn").innerHTML];
        $("lang-btn").onclick(); return [...open, $("lang-menu").hidden];""") == [True, "igual", True]


# ---------- choosing ----------

WATCH = """const asked = [], real = fetch, did = [];
  fetch = (u, o) => { if (o?.method === "POST") asked.push([u, JSON.parse(o.body)]); return real(u, o); };
  closeSession = (o) => { did.push(["close", o.fromHistory]); SESSION = null; VIEW = "list"; };
  openGuide = async (s) => { did.push(["guide", s]); GUIDE.open = true; GUIDE.step = s; };
  closeGuide = () => { did.push(["closeGuide"]); GUIDE.open = false; };
  for (const p of Object.keys(PAGE_LOADERS)) PAGE_LOADERS[p] = () => did.push(["load", p]);
"""


@needs_node
def test_choosing_one_saves_it_and_reads_the_page_again(tmp_path):
    asked, did, toast, cache, button = page(tmp_path, WATCH + """
        PAGE = "palabras"; LOOKUP_CACHE.die = 1; await pickLanguage("en");
        return [asked, did, $("toast").textContent, Object.keys(LOOKUP_CACHE), $("lang-btn").innerHTML];""",
                                            saved={"language": "en"})
    assert asked == [["/api/settings", {"language": "en"}]]
    assert did == [["load", "palabras"]], "its words are others"
    assert toast == "Ahora estudias inglés." and cache == [] and "Inglés" in button


@needs_node
@pytest.mark.parametrize("where, back", [("biblioteca", False), ("ajustes", True)])
def test_an_open_video_closes(tmp_path, where, back):
    """Its words would be looked up in the new language. From another page, one stays there."""
    did = page(tmp_path, WATCH + f"""SESSION = {{ id: "a", language: "fr" }}; VIEW = "player"; PAGE = "{where}";
        await pickLanguage("en"); return did;""", saved={"language": "en"})
    assert did[0] == ["close", back]


@needs_node
def test_the_same_one_or_an_error_change_nothing(tmp_path):
    same = page(tmp_path, WATCH + 'SESSION = { id: "a" }; await pickLanguage("fr"); return [asked, did];', saved={})
    assert same == [[], []]
    bad = page(tmp_path, WATCH + """SESSION = { id: "a" }; VIEW = "player"; $("set-language").value = "en";
        await pickLanguage("en"); return [did, $("set-language").value];""",
               **{"POST /api/settings": {"error": "no"}})
    assert bad == [[], "fr"], "the video stays open"


@needs_node
def test_one_to_download_opens_its_step_and_going_back_closes_it(tmp_path):
    did = page(tmp_path, WATCH + """const was = GUIDE.st; $("guide").hidden = true;
        refreshOnboarding = async () => { GUIDE.st = SETTINGS.language === "it" ? { checks: {} } : was; };
        saveSettings = async (s) => { SETTINGS = { ...SETTINGS, ...s }; }; PAGE = "biblioteca";
        await pickLanguage("it"); await pickLanguage("fr"); return did;""")
    assert did == [["guide", "lang"], ["closeGuide"]]


@needs_node
def test_going_back_does_not_bring_a_video_of_the_other_language(tmp_path):
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    pop = app[app.index('addEventListener("popstate"'):]
    assert "e.state?.session && e.state.lang !== SETTINGS?.language" in pop[:500]
    assert page(tmp_path, 'return entryState("biblioteca").lang;') == "fr"


# ---------- the server ----------

def test_the_server_says_which_are_downloaded(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    config.write_settings({"language": "ca", "base_language": "es"})
    there = tmp_path / languages.spec_of(languages.PROFILES["fr"], "es")["dir"]
    assert not translate.there("fr")
    there.mkdir()
    (there / "model.bin").touch()
    assert translate.there("fr") and not translate.there("de")
    assert languages.active_code() == "ca", "asking changes nothing"

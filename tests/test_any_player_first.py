"""Any page with a player comes first: at the start of the library, with the sites where
to find something to watch, and on the Streaming page. A link or a file comes after.
"""
import json
import re
from pathlib import Path

import pytest

from app import languages
from tests.fakebrowser import needs_node, run_page
from tests.test_first_day import c, opened  # noqa: F401  (fixtures)
from tests.test_netflix_page import _state, _texts
from tests.test_shell import HTML, _by_id

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
SOURCES = [{"name": "TED Talks", "kind": "tv", "url": "https://www.ted.com/talks", "note": "Charlas", "note_en": "Talks"},
           {"name": "Un pódcast", "kind": "pod", "url": "https://example.org/pod", "note": "Voz", "note_en": "Voice"}]


# what the page sends, and what the fake browser lacks
SENT = """const posts = []; const f = fetch; window.scrollTo = () => {};
    fetch = (u, o) => { if (o && o.method === "POST") posts.push([String(u), JSON.parse(o.body)]); return f(u, o); };"""


def home(tmp_path, code, state=None, settings="", **responses):
    out = run_page(tmp_path, [{"eval": f'setUILang("es"); SETTINGS = {{ ...SETTINGS, sources: {json.dumps(SOURCES)} {settings} }};'
                                       "renderSources(); await refreshWatch();" + code}],
                   responses={"/api/netflix/guide": {**_state(), "here": True, **(state or {})}, "/api/sessions": [], **responses})
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


# ---------- the order of the library ----------

def test_what_to_watch_goes_above_the_link_and_the_videos():
    ids = ["onboarding", "watch", "ext-notice", "sources-sec", "open-file", "yt-url", "search-results", "session-list"]
    pos = [HTML.index(f'id="{i}"') for i in ids]
    assert pos == sorted(pos), dict(zip(ids, pos, strict=True))
    assert _by_id("home").contains(_by_id("watch")) and _by_id("watch").contains(_by_id("ext-notice"))


def test_it_says_netflix_disney_and_any_other():
    for lang in _texts():
        for key in ("watch.p", "nfp.p"):
            assert "Netflix" in lang[key] and "Disney+" in lang[key], key
        said = lang["watch.h"] + lang["watch.p"] + lang["nfp.h"] + lang["nfp.any"]
        assert re.search(r"cualquier|qualsevol|\bany\b", said, re.I)


@needs_node
def test_searching_leaves_only_what_was_found(tmp_path):
    seen = home(tmp_path, """
        $("lib-search").value = "casa"; await runSearch(); const a = $("app").dataset.search || "";
        $("lib-search").value = ""; await runSearch(); return [a, $("app").dataset.search || ""];""",
                **{"/api/search?q=casa": {"results": []}})
    assert seen == ["on", ""]
    assert re.search(r'#app\[data-search="on"\] #home > :not\(#search-results\)[^{]*\{ display: none; \}', CSS)


# ---------- the notice: install the extension ----------

@needs_node
@pytest.mark.parametrize("state, settings, shown", [
    ({}, "", True),
    ({"ext": True}, "", False),                     # it is open right now over a video
    ({"episodes": 3}, "", False),                   # it has worked before
    ({"here": False}, "", False),                   # from the phone it can't be installed
    ({}, ", ext_notice: false", False),             # "not now" is for good
])
def test_the_notice_only_when_the_extension_is_missing(tmp_path, state, settings, shown):
    assert home(tmp_path, 'return !$("ext-notice").hidden;', state, settings) is shown


@needs_node
def test_the_notice_waits_for_the_settings(tmp_path):
    """The sessions can arrive first: the one who closed it saw it flash at every start."""
    assert home(tmp_path, """SETTINGS = null; $("ext-notice").hidden = true; await refreshWatch();
        return $("ext-notice").hidden;""") is True
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    assert app.count("refreshWatch();") >= 3      # the sessions, the settings and coming back to the window


@needs_node
def test_the_notice_leads_to_the_steps_and_can_be_closed(tmp_path):
    page, opened_, hidden, saved = home(tmp_path, SENT + """
        $("nf-guide").open = false; $("ext-install").onclick(); const a = [PAGE, $("nf-guide").open];
        showPage("biblioteca"); $("ext-notice-close").onclick();
        return [...a, $("ext-notice").hidden, posts.filter(([p]) => p === "/api/settings").map(([, b]) => b)];""",
                                        **{"POST /api/settings": {}})
    assert (page, bool(opened_), hidden) == ("netflix", True, True)
    assert saved == [{"ext_notice": False}]


def test_the_notice_is_a_setting(c):  # noqa: F811
    assert c.get("/api/settings").json()["ext_notice"] is True
    assert c.post("/api/settings", json={"ext_notice": False}).json()["ext_notice"] is False
    assert c.post("/api/settings", json={"ext_notice": "no"}).status_code == 400


def test_the_app_says_if_this_is_the_computer(c):  # noqa: F811
    assert c.get("/api/netflix/guide").json()["here"] is True


@needs_node
def test_only_one_filled_button(tmp_path):
    watch = """const filled = new Set();
        for (const i of ["ext-install", "open-file", "wa-netflix", "wa-disney"])
          $(i).classList.toggle = (k, on) => { if (k === "primary") on ? filled.add(i) : filled.delete(i); };"""
    code = watch + "await refreshOnboarding(); $('sample-cta').hidden = true; syncLibraryPrimary(); return [...filled];"
    ready = {"/api/setup-status": {"checks": {k: True for k in ("ffmpeg", "spacy", "translator", "forms", "dictionary", "anki")},
                                   "ready": True, "has_sessions": True, "has_cards": True, "job": None}}
    assert home(tmp_path, code, **ready) == ["ext-install"]
    # a link or a file is never the filled one
    assert "primary" not in _by_id("open-file").classes


# ---------- where to find something to watch ----------

@needs_node
def test_a_site_opens_in_chrome_where_the_extension_is(tmp_path):
    html, posts = home(tmp_path, SENT + """
        await openInChrome("source", "https://www.ted.com/talks", "TED Talks");
        return [$("sources-list").innerHTML, posts];""", **{"POST /api/chrome/open": {"ok": True}})
    assert html.count('data-chrome="source"') == 2 and 'data-name="TED Talks"' in html
    assert posts == [["/api/chrome/open", {"what": "source", "name": "TED Talks"}]]


def test_the_app_opens_only_the_sites_of_its_list(c, opened):  # noqa: F811
    c.post("/api/settings", json={"language": "en"})
    ted = next(s for s in languages.PROFILES["en"]["sources"] if s["name"] == "TED Talks")
    assert c.post("/api/chrome/open", json={"what": "source", "name": "TED Talks"}).json()["ok"]
    assert opened == [ted["url"]]
    for name in ("https://example.com", "", "RaiPlay"):              # nor those of another language
        assert c.post("/api/chrome/open", json={"what": "source", "name": name}).status_code == 404
    assert opened == [ted["url"]]


@needs_node
def test_podcasts_are_explained_only_where_there_are_any(tmp_path):
    with_pod, without = home(tmp_path, """const a = $("sources-note").textContent;
        SETTINGS.sources = SETTINGS.sources.filter((s) => s.kind !== "pod"); renderSources();
        return [a, $("sources-note").textContent];""")
    assert "pódcast" in with_pod and "pódcast" not in without and with_pod.startswith(without)


def test_every_language_has_where_to_look():
    for code, prof in languages.PROFILES.items():
        src = prof["sources"]
        video = [s for s in src if s["kind"] != "pod"]
        assert len(video) >= 4, code
        assert len({s["name"] for s in src}) == len(src) == len({s["url"] for s in src}), code
        for s in src:
            assert s["url"].startswith("https://") and s["kind"] in ("tv", "pod", "archive", "film", "learn"), s
            assert s["note"] and s["note_en"] and max(len(s["note"]), len(s["note_en"])) <= 90, s


# ---------- the Streaming page ----------

@needs_node
@pytest.mark.parametrize("state, says, how", [
    ({}, "nfp.any_wait", False),
    ({"ext": True, "sites": ["web"]}, "nfp.any_wait", False),
    ({"ext": True, "sites": ["netflix"], "ext_store_url": "https://x"}, "nfp.disney_folder", True),   # the store's asks for Netflix only
    ({"ext": True, "sites": ["web"], "ext_store_url": "https://x"}, "nfp.any_wait", False),
])
def test_any_page_is_the_first_row(tmp_path, state, says, how):
    seen, want, link = home(tmp_path, f'renderNfGuide({json.dumps({**_state(), **state})});'
                                      f'return [$("nfp-any").textContent, t("{says}"), !$("nfp-any-how").hidden];')
    assert seen == want and link is how
    rows = [HTML.index(f'id="nfp-row-{r}"') for r in ("any", "netflix", "disney")]
    assert rows == sorted(rows)


@needs_node
def test_it_leads_to_the_sites(tmp_path):
    assert home(tmp_path, SENT + """let went = 0; $("sources-sec").scrollIntoView = () => { went++; };
        showPage("netflix"); $("nfp-find").onclick(); return [PAGE, went];""") == ["biblioteca", 1]


# ---------- the first-run guide ----------

@needs_node
def test_the_guide_can_end_at_the_sites(tmp_path):
    body, items, hidden, went = home(tmp_path, """let went = 0; $("sources-sec").scrollIntoView = () => { went++; };
        SETTINGS.language_chosen = true; GUIDE.where = "netflix"; guideGo("first");
        const html = $("gd-body").innerHTML; GUIDE_DO.find();
        return [html, html.split("<li>").length - 1, $("onboarding").hidden, went];""")
    assert 'data-gd="netflix"' in body and 'data-gd="disney"' in body and 'data-gd="find"' in body
    # Netflix or another site: one or the other, not one after the other
    assert items == 5 and (hidden, went) == (True, 1)


def test_the_guide_offers_the_internet_first():
    guide = (ROOT / "static" / "guide.js").read_text(encoding="utf-8")
    assert '["netflix", "own"].map((w)' in guide
    for lang in _texts():
        assert "Netflix" in lang["gd.where_netflix"] and re.search(r"cualquier|qualsevol|\bany\b", lang["gd.where_netflix"])
        assert "Netflix" in lang["gd.first_nf"] and "LinguaMiner" in lang["gd.first_web"]

"""The "Streaming" page: Netflix and Disney+, each with its status, its button and
what is needed to turn it on. It was called "Netflix" when it was only that one."""
import json
import re

import pytest

import app.main as main
from tests.fakebrowser import needs_node, run_page
from tests.test_guide import NF, READY, STORE, page
from tests.test_netflix_guide import _anki_closed, _client, _guide, _hub
from tests.test_netflix_page import _runs, _state
from tests.test_shell import I18N_JS, _by_id

DISNEY = "https://www.disneyplus.com/"


# ---------- the server ----------

def test_open_disney_in_chrome(monkeypatch):
    calls = _runs(monkeypatch, installed=("Google Chrome",))
    assert _client().post("/api/netflix/open", json={"site": "disney"}).json()["ok"]
    assert _client().post("/api/netflix/open", json={"site": "netflix"}).json()["ok"]
    assert [c[-1] for c in calls] == [DISNEY, "https://www.netflix.com/browse"]


@pytest.mark.parametrize("site", ["", "prime", "https://malo.example"])
def test_only_the_sites_on_the_list_open(monkeypatch, site):
    calls = _runs(monkeypatch, installed=("Google Chrome",))
    assert _client().post("/api/netflix/open", json={"site": site}).status_code == 404
    assert calls == []


def test_the_guide_says_where_the_extension_has_worked(monkeypatch):
    _anki_closed(monkeypatch)
    _hub(monkeypatch)
    main._nf_reset()
    assert _guide()["sites"] == []
    c = _client()
    c.get("/?embed=disney")
    assert _guide()["sites"] == ["disney"] and _guide()["ext"]
    monkeypatch.setattr(main, "_asb_open", lambda name=None, site=None, title=None: "s1")
    c.post("/api/asbplayer/open", json={"site": "netflix"})
    assert _guide()["sites"] == ["disney", "netflix"]


# ---------- the page ----------

def _rows(tmp_path, *states):
    code = f"const states = {json.dumps(states)};" + """setUILang("es"); showPage("netflix"); const seen = [], marks = new Map();
        nfMark = (li, state) => marks.set(li, state);      // el navegador falso no guarda clases
        for (const st of states) { renderNfGuide(st); seen.push(["netflix", "disney"].map((s) =>
          [$("nfp-" + s).textContent, marks.get($("nfp-row-" + s)) === "done"])
          .concat([$("nfg-ext-store").hidden, $("nfg-s3-disney").textContent])); }
        return seen;"""
    out = run_page(tmp_path, [{"eval": code}],
                   responses={"/api/netflix/guide": _state(sites=[]), "/api/sessions": []})
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
def test_each_site_has_its_row_and_its_state(tmp_path):
    none, disney = _rows(tmp_path, _state(sites=[]), _state(sites=["disney"], ext=True))
    assert none[0] == ["Se marca al abrir un episodio", False]
    assert none[1] == ["Si ya tenías la extensión, recárgala antes: está en la guía", False]
    assert disney[0] == ["Se marca al abrir un episodio", False]
    assert disney[1] == ["Los subtítulos ya salen aquí", True]


@needs_node
def test_the_store_copy_only_covers_netflix_and_it_says_so(tmp_path):
    """The store one asks only for Netflix (STORE_SITES): anyone who wants Disney+
    needs the folder one."""
    folder, store = _rows(tmp_path, _state(sites=[], ext_store_url=""), _state(sites=[], ext_store_url=STORE))
    assert folder[2] and "Netflix y Disney+" in folder[3]
    assert not store[2] and "solo" in store[1][0] and "carpeta" in store[1][0]
    assert "Para Disney+" in store[3] and "Cargar descomprimida" in store[3]


@needs_node
def test_each_button_opens_its_site(tmp_path):
    out = run_page(tmp_path, [{"eval": """
        const sent = [], real = fetch;
        fetch = (u, o) => { if (u === "/api/netflix/open") sent.push(JSON.parse(o.body).site); return real(u, o); };
        await $("nfp-open").onclick(); await $("nfp-open-disney").onclick(); return sent;"""}],
                   responses={"POST /api/netflix/open": {"ok": True}})
    assert out["errors"] == [] and out["results"][0] == ["netflix", "disney"]


def test_the_sites_come_before_what_they_need():
    page_, rows = _by_id("page-netflix"), [_by_id("nfp-row-netflix"), _by_id("nfp-row-disney"), _by_id("nfp-row-ext")]
    nodes = list(page_.walk())
    assert [nodes.index(r) for r in rows] == sorted(nodes.index(r) for r in rows)


# ---------- the texts ----------

def _texts():
    return re.findall(r'"([a-z_.0-9A-Z]+)": "((?:[^"\\]|\\.)*)"', I18N_JS)


def test_the_page_is_called_streaming():
    assert [v for k, v in _texts() if k == "nav.netflix"] == ["Streaming"] * 3
    for k, v in _texts():
        for old in ("LinguaMiner → Netflix", "Netflix → asbplayer", "página Netflix", "pàgina Netflix",
                    "Netflix page", "Netflix en LinguaMiner", "Netflix a LinguaMiner", "Netflix in LinguaMiner"):
            assert old not in v, k


def test_whoever_names_netflix_names_disney_too():
    """A text that only talks about Netflix makes people think it only works there."""
    alone = {"nfp.open"}                         # each one's button
    assert [k for k, v in _texts() if "Netflix" in v and "Disney+" not in v and k not in alone] == []


# ---------- the first-day guide ----------

@needs_node
def test_the_first_day_offers_both(tmp_path):
    code = """GUIDE.where = "netflix"; guideGo("ext"); await refreshOnboarding(); const ext = $("gd-body").innerHTML;
        guideGo("first"); return [ext, $("gd-body").innerHTML, t("gd.where_netflix")];"""
    ext, first, name = page(tmp_path, code, READY)
    assert name == "Netflix o Disney+"
    for body in (ext, first):
        assert 'data-gd="netflix"' in body and 'data-gd="disney"' in body
    ext, first, _ = page(tmp_path, code, READY, **{"/api/netflix/guide": {**NF, "ext_store_url": STORE}})
    for body in (ext, first):                    # with the store one, Disney+ wouldn't show up
        assert 'data-gd="netflix"' in body and 'data-gd="disney"' not in body
    assert "Disney+" in ext and "Streaming" in ext

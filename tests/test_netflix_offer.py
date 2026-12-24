"""«Abrir aquí»: el episodio que asbplayer tiene listo, arriba de la página Netflix.

Con una web que la extensión de LinguaMiner no cubre, asbplayer ya había
mandado los subtítulos y la app no lo decía: la única entrada era un botón al
final de la guía, debajo de seis pasos. El usuario no lo vio y pensó que la app no
funcionaba (24-dic).
"""
import json

import pytest

import app.main as main
from tests.fakebrowser import needs_node, run_page
from tests.test_netflix import NETFLIX, _offline, _online, _open, _session, env  # noqa: F401
from tests.test_netflix_page import _state
from tests.test_shell import APP_JS, HTML, I18N_JS, _by_id

FILM = {"id": "d1", "type": "streaming", "title": "Te Amo, Beth Cooper | Otra web", "active": True,
        "loadedSubtitles": [{"trackNumber": 0, "fileName": "Te Amo, Beth Cooper - fr - Français.vtt"}]}
TUTORIAL = {"id": "t1", "type": "streaming", "title": "asbplayer - Welcome", "active": True,
            "loadedSubtitles": [{"trackNumber": 0,
                                 "fileName": "asbplayer Tutorial - Asbplayer Tutorial.srt"}]}


@pytest.fixture(autouse=True)
def _fresh():
    main._nf_reset()


def _offer(c):
    return c.get("/api/netflix/guide").json()["offer"]


# ---------- lo que ofrece el servidor ----------

def test_a_film_on_an_uncovered_site_is_offered_and_opens(env, monkeypatch):  # noqa: F811
    _online(monkeypatch, media=[FILM])
    offer = _offer(env)
    assert offer == {"name": FILM["loadedSubtitles"][0]["fileName"], "title": "Te Amo, Beth Cooper"}
    r = _open(env, name=offer["name"])          # lo que manda el botón
    assert r.status_code == 200
    s, _ = _session(r.json()["session_id"])
    assert s["title"] == offer["title"]


def test_nothing_ready_nothing_offered(env, monkeypatch):  # noqa: F811
    _offline(monkeypatch)
    assert _offer(env) is None
    _online(monkeypatch, media=[])
    assert _offer(env) is None
    # la pestaña está, sus subtítulos aún no: abrirla fallaría
    hub = _online(monkeypatch, media=[{**FILM, "loadedSubtitles": []}])
    assert _offer(env) is None
    hub.media = [FILM]
    assert _offer(env)
    hub.media = []                              # y si la pestaña se cierra, se va
    assert _offer(env) is None


def test_netflix_without_the_extension_is_offered(env, monkeypatch):  # noqa: F811
    _online(monkeypatch)
    assert _offer(env)["title"] == "Génesis S01E01 Episodio 1"


def test_what_the_layer_shows_is_not_offered(env, monkeypatch):  # noqa: F811
    hub = _online(monkeypatch)
    assert _open(env, site="netflix").status_code == 200
    assert _offer(env) is None
    # la capa solo está en Netflix: lo de otra web, sí
    hub.media = [NETFLIX, {**FILM, "active": False}]
    assert _offer(env)["title"] == "Te Amo, Beth Cooper"


def test_while_the_layer_waits_for_its_subtitles_nothing_flashes(env, monkeypatch):  # noqa: F811
    """La capa pregunta cada 2 s hasta que llegan: entre que llegan y pregunta,
    el aviso no sale para irse enseguida."""
    hub = _online(monkeypatch, media=[{**NETFLIX, "loadedSubtitles": []}])
    assert _open(env, site="netflix").status_code == 404
    hub.media = [NETFLIX]
    assert _offer(env) is None


def test_opening_it_here_does_not_count_as_the_layer(env, monkeypatch):  # noqa: F811
    _online(monkeypatch)
    assert _open(env).status_code == 200
    assert _offer(env)


def test_with_several_tabs_the_active_one(env, monkeypatch):  # noqa: F811
    other = {**FILM, "id": "d2", "active": False,
             "loadedSubtitles": [{"trackNumber": 0, "fileName": "Amélie - fr - Français.vtt"}]}
    hub = _online(monkeypatch, media=[other, FILM])
    assert _offer(env)["title"] == "Te Amo, Beth Cooper"
    # el botón manda el nombre: abre esa pestaña y no otra
    _open(env, name=_offer(env)["name"])
    assert hub.calls[-1] == ("get-subtitles", {"mediaId": "d1", "trackNumbers": [0]})
    hub.media = [{**FILM, "active": False}, {**other, "active": True}]
    assert _offer(env)["title"] == "Amélie"


def test_the_asbplayer_tutorial_is_not_a_film(env, monkeypatch):  # noqa: F811
    """Se abre solo al instalar asbplayer, justo mientras sigues la guía."""
    _online(monkeypatch, media=[TUTORIAL])
    assert _offer(env) is None
    _online(monkeypatch, media=[TUTORIAL, {**FILM, "active": False}])
    assert _offer(env)["title"] == "Te Amo, Beth Cooper"


# ---------- la página ----------

EVIL = "<img src=x onerror=alert(1)> & «Què»"
SEEN = ('[$("nf-offer-title").textContent, $("nf-offer-sub").textContent, $("nf-offer-open").hidden]')


def _page(tmp_path, steps, **kw):
    out = run_page(tmp_path, [{"eval": s} for s in steps], **kw)
    assert out["errors"] == [], out["errors"]
    return out["results"]


@needs_node
def test_it_shows_up_and_goes_away_with_the_tab(tmp_path):
    on = json.dumps(_state(asb=True, offer={"name": "a.vtt", "title": EVIL}))
    off = json.dumps(_state(asb=True, offer=None))
    seen, gone, want = _page(tmp_path, [
        f'setUILang("es"); renderNfGuide({on}); return {SEEN};',
        f'renderNfGuide({off}); return {SEEN};',
        'return t("nfp.offer");'])
    assert seen == [EVIL, want, False] and want != "nfp.offer"
    assert gone == ["", "", True]


def test_the_title_never_goes_in_as_html():
    start = APP_JS.index("function renderNfOffer")
    assert "innerHTML" not in APP_JS[start:APP_JS.index("\n}", start)]


@needs_node
def test_it_is_announced_once_and_again_in_another_language(tmp_path):
    """Escribir lo mismo cada 2 s haría que el lector de pantalla lo repitiera."""
    st = json.dumps(_state(asb=True, offer={"name": "a.vtt", "title": "Amélie"}))
    same, other, ca = _page(tmp_path, [
        f'setUILang("es"); renderNfGuide({st}); $("nf-offer-sub").textContent = "sin tocar";'
        f' renderNfGuide({st}); return $("nf-offer-sub").textContent;',
        f'setUILang("ca"); renderNfGuide({st}); return $("nf-offer-sub").textContent;',
        'return t("nfp.offer");'])
    assert same == "sin tocar"
    assert other == ca


CLICK = """setUILang("es"); showPage("netflix"); renderNfGuide(%s);
    const sent = [], real = fetch;
    fetch = (u, o) => { if (o?.method === "POST") sent.push([u, o.body]); return real(u, o); };
    const first = $("nf-offer-open").onclick(), second = $("nf-offer-open").onclick();
    await first; await second;
    return sent;"""


@needs_node
def test_the_button_opens_that_episode_once(tmp_path):
    """Con el nombre de lo que se ve, sin esperar a que otro sondeo diga que
    asbplayer está conectado, y una sola vez aunque se pulse dos."""
    st = json.dumps(_state(asb=True, offer={"name": "a - fr - x.vtt", "title": "a"}))
    sent = _page(tmp_path, [CLICK % st], responses={
        "/api/netflix/guide": _state(asb=True, offer=None),
        "POST /api/asbplayer/open": {"error": "x", "error_key": "err.asb_no_media"}})[0]
    assert sent == [["/api/asbplayer/open", json.dumps({"name": "a - fr - x.vtt"}, separators=(",", ":"))]]


@needs_node
def test_if_the_tab_closed_meanwhile_the_offer_goes(tmp_path):
    st = json.dumps(_state(asb=True, offer={"name": "a.vtt", "title": "a"}))
    _, seen = _page(tmp_path, [CLICK % st, f"return {SEEN};"], responses={
        "/api/netflix/guide": _state(asb=True, offer=None),
        "POST /api/asbplayer/open": {"error": "x", "error_key": "err.asb_no_media"}})
    assert seen == ["", "", True]


def test_it_is_at_the_top_and_there_is_only_one_way():
    page, offer = _by_id("page-netflix"), _by_id("nf-offer")
    nodes = list(page.walk())
    assert nodes.index(_by_id("nfp-lead")) < nodes.index(offer) < nodes.index(_by_id("nfp-ready"))
    # la zona que se anuncia está siempre en la página (si naciera con el texto,
    # no se leería) y solo lleva el texto: el botón, fuera
    live = next(n for n in offer.walk() if n.attrs.get("role") == "status")
    assert "hidden" not in offer.attrs and "hidden" not in live.attrs
    assert live.contains(_by_id("nf-offer-title")) and live.contains(_by_id("nf-offer-sub"))
    button = _by_id("nf-offer-open")
    assert offer.contains(button) and not live.contains(button)
    assert "hidden" in button.attrs and button.attrs["aria-describedby"] == "nf-offer-title"
    for gone in ("nfg-two-windows", "nfg.two_windows"):
        assert gone not in HTML + APP_JS + I18N_JS, gone

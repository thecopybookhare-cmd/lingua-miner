"""La guía de instalación: un paso por pantalla, que se marca solo.

Sale al abrir la app por primera vez, en lugar de la biblioteca vacía.
"""
import re
from pathlib import Path

import pytest

from tests.fakebrowser import needs_node, run_page

STATIC = Path(__file__).parent.parent / "static"
I18N = (STATIC / "i18n.js").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")

READY = {"ffmpeg": True, "espeak": False, "spacy": True, "translator": True, "forms": True,
         "dictionary": True, "tts": False, "anki": True}
NEW = {k: k == "ffmpeg" for k in READY}
NF = {"asb": False, "subs": False, "ext": False, "notes": False, "image": None, "big_image": False,
      "episodes": 0, "language": {"code": "fr", "name": "Francés"}, "ws_url": "ws://x", "anki_url": "http://x",
      "note_type": "LinguaMiner", "ext_store_url": ""}


def status(checks, sessions=False):
    return {"checks": checks, "ready": checks["translator"], "has_sessions": sessions}


def page(tmp_path, code, checks=NEW, sessions=False, **responses):
    out = run_page(tmp_path, [{"eval": 'setUILang("es"); await refreshOnboarding();' + code}],
                   responses={"/api/setup-status": status(checks, sessions),
                              "/api/netflix/guide": NF, **responses})
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
def test_a_new_person_starts_with_what_each_piece_is_for(tmp_path):
    shown, on, title, pic = page(tmp_path, """
        return [!$("onboarding").hidden, $("app").dataset.guide, $("gd-title").textContent, $("gd-pic").innerHTML];""")
    assert shown and on == "on"
    assert title == "Qué hace cada pieza"
    assert "Anki" in pic and "LinguaMiner" in pic


@needs_node
def test_netflix_adds_its_two_extensions_and_nothing_else_does(tmp_path):
    own, nf = page(tmp_path, 'return [guideSteps("own"), guideSteps("netflix")];')
    assert own == ["how", "lang", "anki", "where", "first"]
    assert nf == ["how", "lang", "anki", "where", "asb", "ext", "first"]


@needs_node
def test_steps_tick_themselves(tmp_path):
    done = page(tmp_path, """
        GUIDE.where = "netflix"; GUIDE.nf = { asb: true, ext: false };
        return Object.fromEntries(guideSteps("netflix").map((s) => [s, guideDone(s)]));""", READY)
    assert done == {"how": True, "lang": True, "anki": True, "where": True, "asb": True,
                    "ext": False, "first": False}


@needs_node
def test_it_opens_at_the_first_thing_missing(tmp_path):
    """Quien cierra la app a medias no vuelve a empezar."""
    assert page(tmp_path, "return GUIDE.step;", {**READY, "anki": False}) == "anki"
    assert page(tmp_path, "return GUIDE.step;", READY) == "where"


@needs_node
def test_next_is_always_available(tmp_path):
    """Sin Anki también se puede seguir: las tarjetas esperan en la cola."""
    before, after, back = page(tmp_path, """
        guideGo("anki"); const a = [$("gd-next").textContent, $("gd-next").disabled];
        $("gd-next").onclick(); const b = GUIDE.step;
        $("gd-back").onclick(); return [a, b, GUIDE.step];""")
    assert before == ["Seguir sin esto", False]
    assert (after, back) == ("where", "anki")


@needs_node
def test_anki_step_shows_the_code_and_where_to_click(tmp_path):
    body, pic, state = page(tmp_path, """
        guideGo("anki"); return [$("gd-body").innerHTML, $("gd-pic").innerHTML, $("gd-state").textContent];""")
    assert "2055492159" in body and "https://apps.ankiweb.net" in body
    assert "2055492159" in pic and "gd-hit" in pic
    assert state == "Esperando a Anki. Este paso se marca solo."


@needs_node
def test_the_extension_step_uses_the_store_once_it_is_published(tmp_path):
    code = 'GUIDE.where = "netflix"; guideGo("ext"); await refreshOnboarding(); return $("gd-body").innerHTML;'
    before = page(tmp_path, code)
    assert 'data-gd="reveal"' in before and "chrome://extensions" in before
    after = page(tmp_path, code, **{"/api/netflix/guide": {**NF, "ext_store_url": "https://chromewebstore.google.com/detail/abc"}})
    assert "https://chromewebstore.google.com/detail/abc" in after
    assert 'data-gd="reveal"' not in after


@needs_node
def test_people_with_videos_keep_the_short_list(tmp_path):
    """Con Anki cerrado, a quien ya usa la app no se le vuelve a enseñar la guía."""
    assert page(tmp_path, 'return [$("guide").hidden, $("app").dataset.guide || ""];',
                {**READY, "anki": False}, sessions=True) == [True, ""]


@needs_node
def test_it_can_be_opened_again_and_closed(tmp_path):
    out = page(tmp_path, """
        await openGuide(); const a = [$("onboarding").hidden, $("guide").hidden, $("app").dataset.guide];
        $("onb-dismiss").onclick(); return [...a, $("onboarding").hidden, $("app").dataset.guide || ""];""",
               READY, sessions=True)
    assert out == [False, False, "on", True, ""]


@needs_node
def test_other_steps_keep_ticking_while_the_language_downloads(tmp_path):
    label, asked = page(tmp_path, """
        GUIDE.busy = true; guideGo("lang"); const label = $("gd-next").textContent;
        VIEW = "list"; PAGE = "biblioteca"; guideGo("anki");
        let n = 0; const real = refreshOnboarding; refreshOnboarding = () => { n++; }; guidePoll();
        refreshOnboarding = real; return [label, n];""")
    assert label == "Siguiente", "la guía dice que puedes seguir mientras baja"
    assert asked == 1


def test_only_the_guide_is_on_screen():
    assert re.search(r'#app\[data-guide="on"\] #home > :not\(#onboarding\) \{ display: none; \}', CSS)


@pytest.mark.parametrize("step", ["how", "lang", "anki", "where", "asb", "ext", "first"])
def test_every_step_says_what_and_why_in_three_languages(step):
    for part in ("n", "t", "p"):          # nombre corto, título y para qué sirve
        assert len(re.findall(rf'"gd\.{step}_{part}": "', I18N)) == 3, (step, part)


@needs_node
def test_a_step_that_has_not_changed_is_not_painted_again(tmp_path):
    """El navegador devuelve <use></use> donde se escribió <use/>: comparando con
    la página, la lista de idiomas abierta se cerraba sola cada 2,5 segundos."""
    real, same, other = page(tmp_path, """
        const ids = ["gd-body", "gd-nav", "gd-pic"], now = () => ids.map((id) => $(id).innerHTML);
        guideGo("lang");
        for (const id of ids) $(id).innerHTML = $(id).innerHTML.replace(/<use ([^>]*)\\/>/g, "<use $1></use>");
        const before = now(); renderGuide(); const after = now(); guideGo("anki");
        return [before.join("").includes("</use>"), before.join("|") === after.join("|"),
                now().join("|") !== after.join("|")];""",
                             {**NEW, "anki": True})
    assert real, "la prueba necesita un icono"
    assert same and other

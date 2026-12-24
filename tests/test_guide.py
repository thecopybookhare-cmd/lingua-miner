"""La guía de instalación: un paso por pantalla, que se marca solo.

Sale al abrir la app por primera vez, en lugar de la biblioteca vacía.
"""
import re
from pathlib import Path

import pytest

from tests.fakebrowser import needs_node, run_page, server

STATIC = Path(__file__).parent.parent / "static"
I18N = (STATIC / "i18n.js").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")

READY = {"ffmpeg": True, "espeak": False, "spacy": True, "translator": True, "forms": True,
         "dictionary": True, "tts": False, "anki": True}
NEW = {k: k == "ffmpeg" for k in READY}
NF = {"asb": False, "subs": False, "ext": False, "notes": False, "image": None, "big_image": False,
      "episodes": 0, "language": {"code": "fr", "name": "Francés"}, "ws_url": "ws://x", "anki_url": "http://x",
      "note_type": "LinguaMiner", "ext_store_url": ""}
STORE = "https://chromewebstore.google.com/detail/abc"


def status(checks, sessions=False, cards=False, job=None):
    return {"checks": checks, "ready": checks["translator"], "has_sessions": sessions,
            "has_cards": cards, "job": job}


def page(tmp_path, code, checks=NEW, sessions=False, cards=False, **responses):
    out = run_page(tmp_path, [{"eval": 'setUILang("es"); await refreshOnboarding();' + code}],
                   responses={"/api/setup-status": status(checks, sessions, cards),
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
    # Anki, al final: son veinte pasos, y la primera tarjeta puede esperar en la cola
    assert own == ["how", "lang", "where", "first", "anki"]
    assert nf == ["how", "lang", "where", "asb", "ext", "first", "anki"]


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
    assert page(tmp_path, "return GUIDE.step;", READY) == "where"
    assert page(tmp_path, 'GUIDE.step = null; GUIDE.where = "own"; renderGuide(); return GUIDE.step;',
                {**READY, "anki": False}) == "first"


@needs_node
def test_next_is_always_available(tmp_path):
    """Sin tarjeta también se puede seguir, y la guía acaba en Anki."""
    before, after, last, back = page(tmp_path, """
        GUIDE.where = "own"; guideGo("first"); const a = [$("gd-next").textContent, $("gd-next").disabled];
        $("gd-next").onclick(); const b = GUIDE.step, c = $("gd-next").textContent;
        $("gd-back").onclick(); return [a, b, c, GUIDE.step];""")
    assert before == ["Seguir sin esto", False]
    assert (after, last, back) == ("anki", "Cerrar la guía", "first")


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
    after = page(tmp_path, code, **{"/api/netflix/guide": {**NF, "ext_store_url": STORE}})
    assert STORE in after and 'data-chrome="extension"' in after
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
        VIEW = "list"; PAGE = "biblioteca"; GUIDE.step = "anki"; renderGuide();
        let n = 0; const real = refreshOnboarding; refreshOnboarding = () => { n++; }; guidePoll();
        refreshOnboarding = real; return [label, n];""")
    assert label == "Siguiente", "la guía dice que puedes seguir mientras baja"
    assert asked == 1


@needs_node
def test_changing_the_app_language_repaints_the_guide(tmp_path):
    """Se quedaba en el idioma de antes hasta pulsar algo, con los menús ya en el nuevo."""
    seen = 'return $("gd-title").textContent;'
    saved = server(tmp_path).get("/api/settings").json()
    out = run_page(tmp_path, [
        {"eval": 'setUILang("en"); await refreshOnboarding();' + seen},
        {"eval": '$("set-ui-lang").value = "es"; $("set-ui-lang").onchange();'},
        {"eval": seen},
    ], responses={"/api/setup-status": status(NEW),
                  "POST /api/settings": {**saved, "ui_lang": "es", "base_language": "es"}})
    assert out["errors"] == [], out["errors"]
    before, _, after = out["results"]
    assert before == "What each piece does"
    assert after == "Qué hace cada pieza"


def test_the_drawings_make_room_for_their_words():
    """Con la ventana pequeña, «LinguaMiner» se salía de su caja: con min-width 0
    las tres miden lo mismo aunque una palabra no quepa."""
    piece = re.search(r"^\.gd-piece \{(.+?)\}", CSS, re.M | re.S)[1]
    assert "min-width: min-content" in piece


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


# ---------- elegir el idioma ----------

LANGS = '''
    SETTINGS = { ...SETTINGS, language_chosen: %s };
    $("set-language").innerHTML = '<option value="ca" selected>Català</option><option value="fr">Français</option>';
    guideGo("lang"); return $("gd-body").innerHTML;'''


@needs_node
def test_nobody_downloads_a_language_they_did_not_choose(tmp_path):
    body = page(tmp_path, LANGS % "false")
    assert '<option value="" selected disabled>Elige un idioma</option>' in body
    assert '<option value="ca">Català</option>' in body, "el de fábrica no sale puesto"
    assert re.search(r'data-gd="download" disabled', body)
    chosen = page(tmp_path, LANGS % "true")
    assert "Elige un idioma" not in chosen and '<option value="ca" selected>' in chosen
    assert not re.search(r'data-gd="download" disabled', chosen)


@needs_node
def test_the_download_says_how_big_it_is(tmp_path):
    assert "MB" in page(tmp_path, LANGS % "true")


@needs_node
def test_choosing_in_the_guide_does_not_talk_about_sessions(tmp_path):
    """«recarga las sesiones de ese idioma» no le dice nada a quien no tiene ninguna."""
    shown = page(tmp_path, """
        saveSettings = async () => {}; $("toast").textContent = "";
        await $("guide").onchange({ target: { dataset: { gd: "lang" }, value: "fr" } });
        return $("toast").textContent;""")
    assert shown == ""


@needs_node
def test_a_download_in_progress_is_picked_up_after_reloading(tmp_path):
    out = run_page(tmp_path, [{"eval": """setUILang("es"); let seen = null; GUIDE.job = null;
        pollJob = async (jid) => { seen = [jid, GUIDE.busy]; return null; };
        await refreshOnboarding(); return seen;"""}],
                   responses={"/api/setup-status": status(NEW, job="j1"), "/api/netflix/guide": NF})
    assert out["errors"] == [] and out["results"][0] == ["j1", True]


# ---------- asbplayer ----------

@needs_node
def test_asbplayer_step_says_where_it_is_and_does_not_look_unfinished(tmp_path):
    """Detrás de la pieza de puzle de Chrome, y no se conecta hasta abrir un
    episodio: a quien lo había hecho bien le decía que siguiera esperando."""
    body, pic, state, label = page(tmp_path, """
        GUIDE.where = "netflix"; guideGo("asb"); await refreshOnboarding();
        return [$("gd-body").innerHTML, $("gd-pic").innerHTML, $("gd-state").textContent, $("gd-next").textContent];""")
    assert "pieza de puzle" in body and 'data-chrome="asbplayer"' in body
    assert "i-puzzle" in pic
    assert "al abrir un episodio" in state and "sigue" in state
    assert label == "Siguiente"


# ---------- la primera tarjeta ----------

FIRST = '''SETTINGS = { ...SETTINGS, has_sample: %s, language_chosen: true }; GUIDE.where = "own";
    GUIDE.busy = %s; guideGo("first"); return $("gd-body").innerHTML;'''


@needs_node
def test_languages_without_a_sample_are_not_a_dead_end(tmp_path):
    """En japonés, coreano, chino o ruso el último paso solo ofrecía cerrar la guía."""
    body = page(tmp_path, FIRST % ("false", "false"), READY)
    assert 'data-gd="sample"' not in body and 'data-gd="link"' in body
    both = page(tmp_path, FIRST % ("true", "false"), READY)
    assert 'data-gd="sample"' in both and 'data-gd="link"' in both


@needs_node
def test_the_sample_waits_for_the_language(tmp_path):
    busy = page(tmp_path, FIRST % ("true", "true"))
    assert "Preparando tu idioma" in busy and " disabled" in busy and 'data-gd="sample"' not in busy
    missing = page(tmp_path, FIRST % ("true", "false"))
    assert 'data-to="lang"' in missing and 'data-gd="sample"' not in missing


@needs_node
def test_going_for_your_own_video_shows_the_library_with_the_cursor_ready(tmp_path):
    hidden, guide, focused, back = page(tmp_path, """
        let f = 0; $("yt-url").focus = () => { f++; };
        GUIDE.where = "own"; guideGo("first"); await GUIDE_DO.link();
        const a = [$("onboarding").hidden, $("app").dataset.guide || "", f];
        await openGuide(); return [...a, $("guide").hidden];""", READY)
    assert (hidden, guide, focused, back) == (True, "", 1, False)


@needs_node
def test_netflix_says_which_language_to_put(tmp_path):
    body = page(tmp_path, """
        SETTINGS = { ...SETTINGS, language: "fr" };
        GUIDE.where = "netflix"; guideGo("first"); await refreshOnboarding(); return $("gd-body").innerHTML;""", READY)
    assert "pon el audio y los subtítulos en francés" in body


# ---------- la guía sigue después del primer vídeo, hasta el final ----------

@needs_node
def test_after_the_first_card_the_guide_goes_on_to_anki(tmp_path):
    """Al volver a la biblioteca salía una lista con spaCy, lemas y «brew install»."""
    out = page(tmp_path, """
        SETTINGS = { ...SETTINGS, guide: "on", guide_where: "own" }; GUIDE.step = null; GUIDE.where = null;
        await refreshOnboarding();
        return [$("guide").hidden, GUIDE.step, $("app").dataset.guide || "", $("onb-list").hidden];""",
               {**READY, "anki": False}, sessions=True, cards=True)
    assert out == [False, "anki", "", True], "con la biblioteca a la vista debajo"


@needs_node
def test_when_everything_is_done_it_leaves_by_itself(tmp_path):
    out = page(tmp_path, """
        SETTINGS = { ...SETTINGS, guide: "on", guide_where: "own" }; GUIDE.step = null;
        await refreshOnboarding(); return [$("onboarding").hidden, SETTINGS.guide];""",
               READY, sessions=True, cards=True, **{"POST /api/settings": {}})
    assert out == [True, "done"]


@needs_node
def test_closing_it_is_for_good_once_there_is_a_video(tmp_path):
    out = page(tmp_path, """
        SETTINGS = { ...SETTINGS, guide: "on", guide_where: "own" }; GUIDE.step = null;
        await refreshOnboarding(); await $("onb-dismiss").onclick(); ONB_DISMISSED = false;
        await refreshOnboarding(); return [$("onboarding").hidden, SETTINGS.guide];""",
               {**READY, "anki": False}, sessions=True, cards=True, **{"POST /api/settings": {}})
    assert out == [True, "done"]


@needs_node
def test_the_netflix_choice_survives_a_restart(tmp_path):
    out = run_page(tmp_path, [{"eval": """setUILang("es"); SETTINGS = { ...SETTINGS, guide_where: "netflix" };
        await refreshOnboarding(); return guideSteps();"""}],
                   responses={"/api/setup-status": status(READY), "/api/netflix/guide": NF})
    assert "asb" in out["results"][0] and out["errors"] == []


@needs_node
def test_only_what_is_missing_and_in_plain_words(tmp_path):
    """Quien ya usa la app: con todo menos Anki no sale nada (ya lo dice la
    barra); si falta el idioma, el botón, con los detalles técnicos plegados."""
    ok = page(tmp_path, 'return $("onboarding").hidden;', {**READY, "anki": False}, sessions=True, cards=True)
    assert ok is True
    shown, dl = page(tmp_path, 'return [$("onboarding").hidden, $("onb-download").hidden];',
                     {**READY, "translator": False}, sessions=True, cards=True)
    assert (shown, dl) == (False, False)


@needs_node
def test_closing_it_half_way_leaves_a_way_back(tmp_path):
    before, after = page(tmp_path, """
        const a = $("onb-resume").hidden; await $("onb-dismiss").onclick(); return [a, $("onb-resume").hidden];""")
    assert (before, after) == (True, False)
    assert page(tmp_path, 'await $("onb-dismiss").onclick(); return $("onb-resume").hidden;', READY) is True


# ---------- Anki, antes de conectarlo ----------

ANKI = {"up": False, "port": None, "reason": "down", "diag": {}, "decks": [], "deck": "LinguaMiner::Mining",
        "model": "LinguaMiner", "pending": 0}


@needs_node
def test_anki_is_not_broken_before_it_is_connected(tmp_path):
    """Un punto rojo y «Anki no responde» desde el primer segundo."""
    code = """let l = {}; $("anki-badge").querySelector = (q) => (l[q] ??= { hidden: false, textContent: "" });
        await refreshAnki(); return [$("anki-badge").dataset.state, l[".anki-label"].textContent];"""
    new = page(tmp_path, code, **{"/api/anki/status": {**ANKI, "used": False}})
    assert new == ["new", "Anki: sin conectar todavía"]
    old = page(tmp_path, code, **{"/api/anki/status": {**ANKI, "used": True}})
    assert old == ["down", "Anki no responde"]
    assert '#anki-badge[data-state="new"]' not in CSS, "el gris de siempre, sin color propio"


# ---------- el ejemplo: qué hacer, y qué ha pasado ----------

@needs_node
def test_the_sample_says_what_to_do_and_then_what_happened(tmp_path):
    first, up, down, other = page(tmp_path, """
        const say = () => $("sample-tip").hidden ? null : $("sample-tip-msg").textContent;
        SESSION = { id: "s", srt_source: "sample" }; sampleTip(); const a = say();
        sampleTip({ sent_now: true }); const b = say(); sampleTip({ sent_now: false }); const c = say();
        SESSION = { id: "s", srt_source: "srt" }; sampleTip(); return [a, b, c, say()];""")
    assert "Pasa el ratón por una palabra" in first and "Q" in first
    assert "Tu primera tarjeta" in up and "LinguaMiner → Mining" in up
    assert "Tu primera tarjeta" in down and "Anki" in down
    assert other is None


@needs_node
def test_the_sample_does_not_say_you_understand_nothing(tmp_path):
    assert page(tmp_path, """
        SESSION = { id: "s", srt_source: "sample" }; $("comp").hidden = false;
        renderComp = () => { $("comp").hidden = false; }; compStats = () => ({ total: 9 }); updateRecs = () => {};
        updateComp(); return $("comp").hidden;""") is True

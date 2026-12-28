"""The reader: turning the page while marking the rest, sentence mode and keyboard.

Silently marking what is left of the page is LingQ's central mechanic and also
its most repeated complaint: the counter grows by itself and stops being credible.
Here it is marked the same way, but never over a status that you set, and
always returning the exact list of what changed. Without that list there is no
undo.
"""
import re
from pathlib import Path

from fastapi.testclient import TestClient

import app.main as main
from app import db

ROOT = Path(__file__).resolve().parent.parent
APP_JS = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "static" / "index.html").read_text(encoding="utf-8")


def client(tmp_path):
    main.CON = db.connect(tmp_path / "t.db")
    return TestClient(main.app)


# ---------- marking on page turn ----------

def test_page_known_marks_only_words_without_a_status(tmp_path):
    c = client(tmp_path)
    db.set_word_status(main.CON, "casa", "learning")
    db.set_word_status(main.CON, "taula", "ignored")
    r = c.post("/api/words/page-known",
               json={"lemmas": ["gos", "casa", "taula", "platja"]}).json()
    assert r["marked"] == 2
    assert sorted(r["lemmas"]) == ["gos", "platja"]
    st = db.word_statuses(main.CON)
    assert st["gos"] == st["platja"] == "known"
    assert st["casa"] == "learning"      # your status isn't touched
    assert st["taula"] == "ignored"


def test_page_known_undo_restores_exactly_what_it_marked(tmp_path):
    c = client(tmp_path)
    db.set_word_status(main.CON, "casa", "learning")
    marcadas = c.post("/api/words/page-known",
                      json={"lemmas": ["gos", "casa"]}).json()["lemmas"]
    r = c.post("/api/words/page-known",
               json={"lemmas": marcadas, "undo": True}).json()
    assert r["marked"] == 1
    st = db.word_statuses(main.CON)
    assert "gos" not in st               # vuelve a ser nueva
    assert st["casa"] == "learning"      # it was never ours


def test_undo_leaves_alone_a_word_you_changed_afterwards(tmp_path):
    """If you mark the word by hand afterwards, undo must not overwrite you."""
    c = client(tmp_path)
    c.post("/api/words/page-known", json={"lemmas": ["gos"]})
    db.set_word_status(main.CON, "gos", "learning")
    r = c.post("/api/words/page-known",
               json={"lemmas": ["gos"], "undo": True}).json()
    assert r["marked"] == 0
    assert db.word_statuses(main.CON)["gos"] == "learning"


def test_page_known_normalises_and_ignores_empties(tmp_path):
    c = client(tmp_path)
    r = c.post("/api/words/page-known",
               json={"lemmas": ["  Gos ", "", "  ", "GOS"]}).json()
    assert r["lemmas"] == ["gos"]        # same word, only once
    assert db.word_statuses(main.CON) == {"gos": "known"}


def test_marking_is_off_by_default_and_the_api_accepts_it(tmp_path):
    c = client(tmp_path)
    assert main.DEFAULT_SETTINGS["reader_mark_known"] is False
    assert c.get("/api/settings").json()["reader_mark_known"] is False
    assert c.post("/api/settings",
                  json={"reader_mark_known": True}).status_code == 200
    assert c.get("/api/settings").json()["reader_mark_known"] is True
    # a non-boolean is rejected, like the other typed settings
    assert c.post("/api/settings",
                  json={"reader_mark_known": "sí"}).status_code == 400


def test_the_checkbox_writes_the_setting_the_api_knows(tmp_path):
    """The setting's name lives in two places; if they drift apart, it doesn't
    persist."""
    assert 'saveSettings({ reader_mark_known:' in APP_JS
    assert "reader_mark_known" in main.DEFAULT_SETTINGS


# ---------- keyboard and sentence mode ----------

def test_reader_has_its_own_keyboard_branch():
    """The reader's buttons have promised A/← and D/→ since it has existed.

    For two releases they did nothing: the global `keydown` returned before
    getting there, because it checked that the player was visible.
    """
    assert "readerKey(e); return;" in APP_JS
    cuerpo = APP_JS[APP_JS.index("function readerKey(e)"):]
    cuerpo = cuerpo[:cuerpo.index("\nfunction ")]
    for accion in ('act === "prev"', 'act === "next"', 'act === "mine"'):
        assert accion in cuerpo, f"readerKey no atiende {accion}"
    assert "ArrowLeft" in cuerpo and "ArrowRight" in cuerpo


def test_sentence_mode_reuses_the_player_word_rendering():
    """The word colours are the player's, not its own."""
    cuerpo = APP_JS[APP_JS.index("function renderSentence()"):]
    cuerpo = cuerpo[:cuerpo.index("\nfunction ")]
    assert "tokenHtml(seg)" in cuerpo
    assert "bindTokenEvents(" in cuerpo


def test_sentence_mode_hides_the_page_turn_switch():
    """In sentence mode there is no "rest of the page" to mark."""
    cuerpo = APP_JS[APP_JS.index("function setReaderMode("):]
    cuerpo = cuerpo[:cuerpo.index("\nasync function ")]
    assert '$("reader-auto").hidden = frase' in cuerpo


def test_page_lemmas_are_read_before_turning():
    """The words marked are those of the page you leave, not of the next one."""
    cuerpo = APP_JS[APP_JS.index("function readerGo(delta)"):]
    assert cuerpo.index("pageUnknownLemmas()") < cuerpo.index("READ_PAGE += delta")


# ---------- interface guards ----------

def test_every_element_the_js_asks_for_exists_in_the_html():
    """`$("x")` on an id that doesn't exist returns null and blows up when used.

    No Python test runs the JS, so a mistyped id would reach the user
    intact, as a screen that doesn't respond.
    """
    ids = set(re.findall(r'id="([^"]+)"', INDEX))
    usados = set(re.findall(r'\$\("([^"]+)"\)', APP_JS))
    faltan = sorted(usados - ids)
    assert not faltan, f"app.js pide ids que no están en index.html: {faltan}"


def test_the_toast_is_not_buried_inside_the_player():
    """The notice lived inside `<main id="player">`.

    In the reader the player is `hidden`, so the notice inherited a hidden
    ancestor and was NEVER seen: not on changing a word's status, nor the
    "undo" of the marking on page turn. It looked perfect in the player,
    which is where it was tried, and so it went unnoticed for two
    releases.
    """
    import re as _re
    # without comments: a `<main>` quoted inside a <!-- --> opens nothing
    limpio = _re.sub(r"<!--.*?-->", "", INDEX, flags=_re.S)
    prof = 0
    dentro = None
    for linea in limpio.split("\n"):
        for tk in _re.findall(r"</?(?:main|div|section|aside|article|dialog)\b[^>]*>",
                              linea):
            if tk.startswith("</"):
                prof -= 1
            else:
                if 'id="toast"' in tk:
                    dentro = prof
                if not tk.endswith("/>"):
                    prof += 1
    assert dentro == 0, ("#toast está anidado dentro de otra capa "
                         f"(profundidad {dentro}); si esa capa se oculta, "
                         "el aviso deja de verse")


def test_the_undo_toast_can_actually_carry_a_button():
    """A count with no way back is exactly what we don't want to copy."""
    cabecera = APP_JS[APP_JS.index("const toast = ("):]
    cabecera = cabecera[:cabecera.index("\n};")]
    assert "accion" in cabecera and "appendChild" in cabecera
    assert 't("rd.undo")' in APP_JS


def test_card_layout_setting(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/settings").json()["card_layout"] == "reading"
    assert c.post("/api/settings",
                  json={"card_layout": "listening"}).status_code == 200
    assert c.get("/api/settings").json()["card_layout"] == "listening"
    assert c.post("/api/settings",
                  json={"card_layout": "otro"}).status_code == 400
    assert 'saveSettings({ card_layout:' in APP_JS


def test_card_saves_the_wiktionary_definition(tmp_path, monkeypatch):
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(main.wikdict, "lookup", lambda term, limit=6: (
        [("clipping of Trabant (East German make of car)", "noun"),
         ("<b>second</b>", "noun"), ("third", "noun")] if term == "trabi" else []))
    d = main._definition("Trabi", "trabi", "PROPN")
    assert d == ("clipping of Trabant (East German make of car)"
                 "<br>&lt;b&gt;second&lt;/b&gt;<br>third")
    assert main._definition("ganzer Satz", "ganzer satz", "") == ""
    cid = main.db.create_card(main.CON, session_id="s", segment_index=0, paraula="Trabi",
                              lema="trabi", pos="PROPN", paraula_es="", frase="f",
                              frase_es="", freq_rank="", audio_file="", image_file="",
                              font="", definicio=d)
    assert main.db.pending_cards(main.CON)[0]["definicio"] == d and cid


def test_dragging_a_phrase_is_not_replaced_by_the_hover_popup():
    """On releasing the drag over the last word, its hover (180 ms) was still
    pending and replaced the sentence popup with that word's."""
    bloque = APP_JS[APP_JS.index("function bindTokenEvents"):APP_JS.index("function scheduleClose")]
    onclick = bloque[bloque.index("container.onclick"):]
    assert "clearTimeout(HOVER_TIMER)" in onclick
    assert "if (!PINNED) openPopup(segIndex, tok.textContent, tok, false, onLine)" in bloque

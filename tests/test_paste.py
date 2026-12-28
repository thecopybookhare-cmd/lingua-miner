"""Reading a text that is pasted: what is cleaned, what isn't, and the box it is pasted in.

From there on it is one more .txt, so its sentences, words and cards are tested in
test_textimport.py. Here goes what only happens when copying from another place: marks
that aren't seen and split a word, footnote numbers, bullets, and paragraphs that come
with a single line break.
"""
import re
import time
from pathlib import Path

import pytest

import app.main as main
from app import textimport as T
from tests.fakebrowser import needs_node, run_page, server

PAGES_JS = (Path(__file__).resolve().parent.parent / "static" / "pages.js").read_text(encoding="utf-8")


def _wait(jid, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = main.jobs.get(jid)
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.05)
    raise TimeoutError(jid)


def _paragraphs(text: str) -> list[str]:
    """What the reader paints as paragraphs, each with its sentences joined."""
    out: dict[int, list[str]] = {}
    for sentence, n in T.split_paragraphs(T.clean_pasted(text)):
        out.setdefault(n, []).append(sentence)
    return [" ".join(x) for x in out.values()]


# ---------- what is cleaned ----------

@pytest.mark.parametrize("copied,read", [
    # where a long word may be cut, and marks that take no room
    ("La biblio\u00adteca del ba\u00adrrio.", "La biblioteca del barrio."),
    ("\ufeffHola,\u200b mundo\u2060.", "Hola, mundo."),
    ("El \u200egat\u200f dorm.", "El gat dorm."),
    ("Auf\u200clage", "Auflage"),
    # an accent that comes apart from its letter: the dictionary has them together
    ("Un cafe\u0301 en Peru\u0301.", "Un café en Perú."),
    # footnotes, as Wikipedia leaves them
    ("Nació en 1920.[12] Vivió allí.", "Nació en 1920. Vivió allí."),
    ("Es alto[1][2] y viejo[3], dicen.", "Es alto y viejo, dicen."),
    ("Une ville[1],[2] ancienne[note 1].", "Une ville ancienne."),
    ("Un poble[nota 3] petit.[4]\u200b És bonic.", "Un poble petit. És bonic."),
    ("山は高い[注 1]です。[2]", "山は高いです。"),
])
def test_what_gets_in_the_way_is_taken_out(copied, read):
    assert _paragraphs(copied) == [read]


@pytest.mark.parametrize("text", [
    "« Tu viens ? » demande Léa. « Non », répond Hugo.",
    "—No vengas —dijo él—. Ya es tarde.",
    "- ¿Vienes? - No.",
    "La pel·lícula és d'en Joan · i de la Marta.",
    "我昨天看了電影。「你呢？」她問。",
    "東京・大阪は大きい。○○さんは「はい」と言った。",
    "Zij zei: 'k weet het niet; het is zo'n dag…",
    # brackets that belong to the text
    "El año [1995] y el caso [3] del informe.",
    "Dijo que «[él] vendría» y lo[s] demás también.",
    "2 * 3 = 6 y 10 €/m² • 3 min",
    "Una familia 👨‍👩‍👧 con un ❤️.",
    "За́мок и замо́к.",
])
def test_the_text_itself_is_left_alone(text):
    assert T.clean_pasted(text) == text


def test_spaces_that_do_not_break_are_read_as_spaces():
    """French pages put them inside « » and before ! and ?."""
    assert _paragraphs("«\u00a0Bonjour\u00a0», dit-il\u202f: «\u00a0entrez\u00a0».") == [
        "« Bonjour », dit-il : « entrez »."]


# ---------- paragraphs ----------

def test_a_blank_line_separates_paragraphs_as_in_a_file():
    text = "El primero.\n\nEl segundo. Con dos.\n \nEl tercero."
    assert _paragraphs(text) == ["El primero.", "El segundo. Con dos.", "El tercero."]


def test_each_line_of_a_word_processor_is_a_paragraph():
    """Copied from Word or Google Docs there is one line break between paragraphs. As in a
    file, the headline was read as the start of the first sentence."""
    long = "La plaza se llenó de gente antes de las nueve, y nadie sabía todavía por qué. " * 3
    assert _paragraphs(f"El mercado cambia de sitio\r\n{long}\r\nPor la tarde llovió.") == [
        "El mercado cambia de sitio", long.strip(), "Por la tarde llovió."]


def test_lines_cut_to_a_width_are_joined():
    """From a PDF or an e-mail: the line ends where the page did, in mid sentence."""
    text = ("El barco salió del puerto con dos horas de retraso porque\n"
            "faltaba un marinero. Nadie protestó y el capitán, que lo\n"
            "conocía bien, prefirió esperar.\n"
            "Al llegar era de noche.")
    assert _paragraphs(text) == [
        "El barco salió del puerto con dos horas de retraso porque faltaba un marinero. "
        "Nadie protestó y el capitán, que lo conocía bien, prefirió esperar.",
        "Al llegar era de noche."]


@pytest.mark.parametrize("lines", [
    ["Suben los precios del pan en toda la comarca", "Cierra la biblioteca por obras hasta mayo",
     "Vuelve el tren de la costa este verano"],
    ["Caminé por la orilla con el perro de mi hermana", "Y la luna, que venía detrás, nos miraba",
     "Nadie más quiso salir con aquel frío"],
])
def test_verses_and_headlines_stay_in_their_line(lines):
    """As long as each other and without a full stop, but each starts with a capital."""
    assert _paragraphs("\n".join(lines)) == lines


def test_a_japanese_line_that_was_cut_is_joined_without_a_space():
    cut = "駅前の小さな店では毎朝六時からパンを焼いていて近所の人たちが列を作って静かに待っている様子が見られ"
    assert _paragraphs(cut + "\nます。とてもいい匂いです。") == [cut + "ます。 とてもいい匂いです。"]


@pytest.mark.parametrize("text", [
    "Hace falta:\n• Harina\n• Dos huevos\n• Sal",
    "Hace falta:\n\n  ●\tHarina\n  ●\tDos huevos\n  ●\tSal",
    "Hace falta:\n•\nHarina\n•\nDos huevos\n•\nSal",
    "Hace falta:\n* Harina\n* Dos huevos\n* Sal",
])
def test_the_bullets_of_a_list_go_and_each_item_stays_apart(text):
    assert _paragraphs(text) == ["Hace falta:", "Harina", "Dos huevos", "Sal"]


def test_asterisks_between_two_scenes_are_not_a_list():
    assert "* * *" in T.clean_pasted("Se fue.\n\n* * *\n\nVolvió.")


# ---------- the title ----------

@pytest.mark.parametrize("text,title", [
    ("El mercado cambia\n\nLa plaza se llenó.", "El mercado cambia"),
    ("Hoy llueve. Mañana no.", "Hoy llueve."),
    ("Bueno", "Bueno"),
])
def test_the_first_sentence_is_the_title(text, title):
    assert T.title_of(text) == title


def test_a_long_title_is_cut_between_words():
    title = T.title_of("La plaza se llenó de gente antes de las nueve, y nadie de los que "
                       "esperaban en la puerta sabía por qué.")
    assert title == "La plaza se llenó de gente antes de las nueve, y nadie de los que esperaban en…"


def test_a_long_title_without_spaces_is_cut_too():
    title = T.title_of("駅" * 300)
    assert title == "駅" * 80 + "…"


# ---------- the route ----------

def _paste(c, text, **more):
    return c.post("/api/sessions/paste", json={"text": text, **more})


def _made(c, r) -> dict:
    job = _wait(r.json()["job_id"])
    assert job["status"] == "done", job
    return c.get("/api/sessions/" + job["result"]["session_id"]).json()


def test_a_pasted_text_becomes_a_session_like_a_book(tmp_path):
    c = server(tmp_path)
    s = _made(c, _paste(c, "El gos corre.[1] Fa fred.\n\nPlou molt.", title="  El\ttemps "))
    assert (s["title"], s["source_type"], s["srt_source"]) == ("El temps", "text", "text")
    assert [x["text"] for x in s["transcript"]] == ["El gos corre.", "Fa fred.", "Plou molt."]
    assert [x["para"] for x in s["transcript"]] == [0, 0, 1]
    assert any(t["is_word"] for t in s["transcript"][0]["tokens"])


def test_one_sentence_is_enough_and_gives_the_title(tmp_path):
    c = server(tmp_path)
    s = _made(c, _paste(c, "Fa fred"))
    assert s["title"] == "Fa fred" and len(s["transcript"]) == 1


@pytest.mark.parametrize("text", ["", "  \n\n\t ", "\u00a0\u200b\ufeff\n", "•\n•"])
def test_nothing_to_read_is_refused_and_leaves_nothing(tmp_path, monkeypatch, text):
    monkeypatch.setattr(main.config, "DL_DIR", tmp_path)
    r = _paste(server(tmp_path), text)
    assert r.status_code == 400 and r.json()["error_key"] == "err.paste_empty"
    assert not list(tmp_path.glob("*.txt"))


def test_a_huge_text_stops_where_a_file_does(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "MAX_CHARS", 30)
    c = server(tmp_path)
    s = _made(c, _paste(c, "Una frase. " * 10))
    assert sum(len(x["text"]) for x in s["transcript"]) <= 30


def test_deleting_it_removes_its_file(tmp_path, monkeypatch):
    monkeypatch.setattr(main.config, "DL_DIR", tmp_path)
    c = server(tmp_path)
    # a title is not a file name: it may have anything
    s = _made(c, _paste(c, "Fa fred. Plou.", title="../24/7: què?"))
    assert s["title"] == "../24/7: què?"
    assert len(list(tmp_path.glob("*.txt"))) == 1
    assert c.delete("/api/sessions/" + s["id"]).json() == {"ok": True}
    assert not list(tmp_path.glob("*.txt"))


def test_guests_cannot_paste():
    assert "/api/sessions/paste" in main._ADMIN_POSTS


# ---------- the box ----------

# The box is a <dialog>: here it only counts how many times it opens and closes.
BOX = """
  setUILang("es"); showPage("lector");
  globalThis.SEEN = [];
  $("paste-dlg").showModal = () => SEEN.push("open");
  $("paste-dlg").close = () => SEEN.push("close");
  globalThis.openSession = (id) => SEEN.push(id);
  globalThis.write = (text) => { $("paste-text").value = text; $("paste-text").oninput(); };
  globalThis.state = () => ({ seen: SEEN, name: $("paste-name").value, text: $("paste-text").value,
    note: $("paste-note").textContent, off: $("paste-read").disabled });
"""


def _box(tmp_path, *steps, **responses):
    out = run_page(tmp_path, responses={k.replace("__", " "): v for k, v in responses.items()} | {
        "POST /api/sessions/paste": responses.get("answer", {"job_id": "j1"}),
        "/api/jobs/j1": {"status": "done", "progress": 1, "result": {"session_id": "s1", "sentences": 1}}},
        steps=[{"eval": BOX}, *({"eval": s} for s in steps)])
    assert out["errors"] == [], out["errors"]
    return out["results"][1:]


@needs_node
def test_the_box_waits_for_some_text(tmp_path):
    empty, spaces, some = _box(
        tmp_path, '$("paste-open").onclick(); return state();',
        r'write(" \n\u00a0 "); return state();', 'write("Fa fred."); return state();')
    assert empty["seen"] == ["open"] and empty["off"] is True
    assert spaces["off"] is True and some["off"] is False


@needs_node
def test_reading_opens_the_session_and_leaves_the_box_empty(tmp_path):
    _, end = _box(tmp_path,
                  '$("paste-open").onclick(); $("paste-name").value = "El temps"; write("Fa fred.");'
                  ' await $("paste-dlg").onsubmit({ preventDefault() {} });', "return [state(), $('toast').textContent];")
    assert end[0] == {"seen": ["open", "close", "s1"], "name": "", "text": "", "note": "", "off": True}
    assert "1 frase lista" in end[1]


@needs_node
def test_what_was_pasted_is_kept_if_it_could_not_be_read(tmp_path):
    [end] = _box(tmp_path,
                 '$("paste-open").onclick(); write("Fa fred."); await $("paste-dlg").onsubmit({ preventDefault() {} });'
                 " return state();",
                 answer={"error": "x", "error_key": "err.host_only"})
    assert end["seen"] == ["open"] and end["text"] == "Fa fred." and end["off"] is False
    assert "anfitri" in end["note"]


@needs_node
def test_a_text_that_does_not_fit_says_so_before_reading(tmp_path):
    long, short = _box(tmp_path, 'write("a ".repeat(PASTE_MAX / 2 + 1)); return state().note;',
                       'write("a"); return state().note;')
    assert "2.000.000" in long and short == ""


def test_the_page_and_the_server_cut_at_the_same_place():
    assert int(re.search(r"PASTE_MAX = (\d+)", PAGES_JS)[1]) == T.MAX_CHARS


PARAGRAPH = "La plaza se llenó de gente antes de las nueve. " * 5


@needs_node
@pytest.mark.parametrize("text,opens", [
    (PARAGRAPH, True),
    ("Título\n\nUna línea.\nY otra.", True),
    ("昨日は雨でした。" * 30, True),
    ("Una frase suelta.", False),
    ("dos\nlíneas\n\n", False),
    ("https://example.org/" + "a" * 300, False),
    ("", False),
])
def test_pasting_on_the_page_opens_the_box_with_a_text_worth_reading(tmp_path, text, opens):
    [end] = _box(tmp_path, f"""
      const e = {{ target: {{ closest: () => null }}, stopped: 0, preventDefault() {{ this.stopped++; }},
        clipboardData: {{ getData: () => {text!r} }} }};
      pasteOnPage(e); return [state(), e.stopped];""")
    assert end[0]["seen"] == (["open"] if opens else [])
    assert end[0]["text"] == (text if opens else "") and end[1] == int(opens)


@needs_node
@pytest.mark.parametrize("before", [
    'showPage("palabras");',
    '$("books").hidden = true;',                                   # a book is open
    'document.querySelector = (q) => q === "dialog[open]" ? {} : null;',
    '$("help-view").hidden = false;',
    'target.closest = () => target;',                              # writing in a field
])
def test_pasting_is_left_alone_anywhere_else(tmp_path, before):
    [end] = _box(tmp_path, f"""
      const target = {{ closest: () => null }}; {before}
      pasteOnPage({{ target, preventDefault() {{}}, clipboardData: {{ getData: () => {PARAGRAPH!r} }} }});
      return state();""")
    assert end["seen"] == [] and end["text"] == ""


@needs_node
def test_a_text_of_one_sentence_is_counted_right_in_the_list(tmp_path):
    [facts] = _box(tmp_path, "return [bookFacts({ duration_secs: 1 }), bookFacts({ duration_secs: 1200 })];")
    assert facts == ["1 frase", "1.200 frases"]

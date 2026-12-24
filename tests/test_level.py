"""Tu nivel por listas de palabras, como Language Reactor.

El usuario (24-dic-2026): «yo no lo haría de esa forma, solamente poniendo el
número; te ponen una lista de palabras y tú eliges hasta qué palabra sientes
que conoces todas». Para enseñar la lista, tiene que estar bien: antes «is»,
«was» y «are» contaban como tres palabras que ningún subtítulo usa (allí son
«be»), y en catalán «molt» marcaba «moldre».
"""
import json

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, forms, languages, nlp, vocab, wikdict
from tests.fakebrowser import needs_node, run_page

# palabra: (lema según spaCy, categorías del diccionario)
WORDS = {
    "the": ("the", "det"), "is": ("be", "verb"), "a": ("a", "det"), "s": ("s", "noun"), "be": ("be", "verb"),
    "5": ("", ""), "was": ("be", "verb"), "don't": ("", ""), "london": ("london", "name"), "dogs": ("dog", ""),
    "him": ("luire", "pron"), "xqz": ("xqz", ""), "dog": ("dog", "noun"), "home": ("home", "noun"),
}
CATS = {w: {p} for w, (_, p) in WORDS.items() if p} | {"luire": {"verb"}}
ZIPF = {"luire": 1.9, "him": 6.0, "is": 7.0}


@pytest.fixture
def words(tmp_path, monkeypatch):
    config.SETTINGS_PATH.write_text(json.dumps({"language": "en", "base_language": "es"}), encoding="utf-8")
    monkeypatch.setattr(config, "APP_DIR", tmp_path)
    monkeypatch.setattr(vocab, "_WORDS", {})
    monkeypatch.setattr("wordfreq.top_n_list", lambda code, n: list(WORDS)[:n])
    monkeypatch.setattr("wordfreq.zipf_frequency", lambda w, code: ZIPF.get(w, 5.0))
    monkeypatch.setattr(nlp, "base_forms", lambda ws: [WORDS[w][0] for w in ws])
    monkeypatch.setattr(wikdict, "categories", lambda ws: {w: CATS[w] for w in ws if w in CATS})
    monkeypatch.setattr(wikdict, "signature", lambda: ["uno"])
    monkeypatch.setattr(forms, "lookup", lambda w: [])
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return monkeypatch


def test_each_word_once_in_its_dictionary_form(words):
    """Los números, las letras sueltas, los nombres propios, lo que spaCy parte en
    dos y lo que no está en el diccionario no son palabras que aprender."""
    assert [w for w, _ in vocab.words()] == ["the", "be", "a", "dog", "luire", "home"]
    assert vocab.ranks() == {"the": 1, "be": 2, "a": 3, "dog": 4, "luire": 5, "home": 6}


def test_a_strange_dictionary_form_is_shown_as_it_is_heard(words):
    """En francés spaCy dice que «lui» es «luire»: así se guarda, pero no se enseña."""
    assert dict(vocab.words()) == {"the": "the", "be": "be", "a": "a", "dog": "dog", "luire": "him", "home": "home"}


FRENCH = {
    # forma: (lema de spaCy, categorías de la forma en el diccionario)
    "père": ("pèr", "noun"), "pense": ("pense", ""), "pensais": ("pensai", ""), "sais": ("sai", ""),
    "vais": ("vai", "verb"), "espère": ("espèr", ""), "aime": ("aime", "verb"), "verte": ("verte", ""),
    "paris": ("pari", "name noun"), "commence": ("commence", ""), "gagne": ("gagne", "noun"),
}


def test_french_forms_go_to_their_verb(words):
    """El modelo del francés, con la palabra suelta, inventa lemas («pèr»,
    «vai»). En los subtítulos esas palabras son «père» y «aller»."""
    verbs = {v: {"verb"} for v in "penser savoir aller espérer aimer commencer gagner".split()}
    cats = {w: set(p.split()) for w, (_, p) in FRENCH.items() if p} | verbs | {"pari": {"noun"}}
    words.setattr(languages, "active_code", lambda: "fr")
    words.setattr("wordfreq.top_n_list", lambda code, n: list(FRENCH))
    words.setattr("wordfreq.zipf_frequency", lambda w, code: {"paris": 5.9, "pari": 4.3}.get(w, 5.0))
    words.setattr(nlp, "base_forms", lambda ws: [FRENCH[w][0] for w in ws])
    words.setattr(wikdict, "categories", lambda ws: {w: cats[w] for w in ws if w in cats})
    # «verte» no está en el diccionario («vert», sí); «París» es un nombre propio
    assert [w for w, _ in vocab.words()] == ["père", "penser", "savoir", "aller", "espérer", "aimer", "commencer", "gagne"]


def test_a_contraction_is_shown_as_it_is_written(words):
    top = {"del": "de+el", "clau": "clau1", "de": "de"}
    words.setattr(languages, "active_code", lambda: "ca")
    words.setattr("wordfreq.top_n_list", lambda code, n: list(top))
    words.setattr(nlp, "base_forms", lambda ws: [top[w] for w in ws])
    words.setattr(wikdict, "categories", lambda ws: {})
    assert vocab.words() == [("de+el", "del"), ("clau1", "clau"), ("de", "de")]


def test_catalan_and_german_forms(words):
    zipf = {"copar": 1.0, "gràcies": 6.0, "gracies": 4.0}
    words.setattr("wordfreq.zipf_frequency", lambda w, code: zipf.get(w, 5.0))
    words.setattr(wikdict, "categories", lambda ws: {w: c for w, c in {
        "tenim": {"verb"}, "gràcies": {"noun"}, "muss": {"noun"}, "müssen": {"verb"}, "weniger": {""}}.items() if w in ws})
    words.setattr(forms, "lookup", lambda w: [("x", "VERB")] if w in ("tenim", "copa", "gracies") else [])

    def listed(code, top):
        vocab._WORDS.clear()
        words.setattr(languages, "active_code", lambda: code)
        words.setattr("wordfreq.top_n_list", lambda c, n: list(top))
        words.setattr(nlp, "base_forms", lambda ws: [top[w] for w in ws])
        return vocab.words()
    # «copa» no es del verbo «copar», y «gracies» es «gràcies» sin su acento
    assert listed("ca", {"tenim": "tenir", "copa": "copar", "gràcies": "gràcies", "gracies": "graciar"}) == [
        ("tenir", "tenir"), ("copa", "copa"), ("gràcies", "gràcies")]
    assert listed("de", {"muss": "muss", "weniger": "weniger"}) == [("müssen", "müssen"), ("weniger", "weniger")]


def test_german_nouns_keep_their_capital(words):
    words.setattr(languages, "active_code", lambda: "de")
    assert dict(vocab.words())["home"] == "Home"


def test_without_a_dictionary_nothing_is_thrown_away(words):
    words.setattr(wikdict, "categories", lambda ws: {})
    assert [w for w, _ in vocab.words()] == ["the", "be", "a", "london", "dog", "luire", "xqz", "home"]


def test_the_list_is_kept_and_made_again_when_a_dictionary_arrives(words):
    calls = []
    words.setattr(nlp, "base_forms", lambda ws: calls.append(1) or [WORDS[w][0] for w in ws])
    vocab.words()
    vocab._WORDS.clear()                  # la app se cerró y se volvió a abrir
    assert vocab.ranks()["be"] == 2 and len(calls) == 1
    words.setattr(wikdict, "signature", lambda: ["uno", "dos"])
    vocab.words()
    assert len(calls) == 2


def test_base_forms_come_from_the_model(monkeypatch):
    class Tok:
        def __init__(self, text, lemma, pos):
            self.text, self.lemma_, self.pos_, self.is_punct = text, lemma, pos, False
    docs = {"is": [Tok("is", "be", "AUX")], "don't": [Tok("do", "do", "AUX"), Tok("n't", "not", "PART")],
            "5": [Tok("5", "5", "NUM")], "la": [Tok("la", "--", "X")], "casa": [Tok("casa", "Casa", "NOUN")]}

    class Model:
        def pipe(self, texts, **kw):
            return [docs[t] for t in texts]
    monkeypatch.setattr(nlp, "_spacy", lambda: Model())
    monkeypatch.setattr(forms, "lookup", lambda w: [])
    assert nlp.base_forms(["is", "don't", "5", "la", "casa"]) == ["be", "", "", "la", "casa"]


def test_base_forms_without_a_model(monkeypatch):
    monkeypatch.setattr(nlp, "_spacy", lambda: None)
    monkeypatch.setattr(forms, "lookup", lambda w: [("ser", "VERB")] if w == "és" else [])
    assert nlp.base_forms(["és", "casa", "5"]) == ["ser", "casa", ""]


# ---------- marcar hasta donde llegas ----------

def _statuses():
    return main.db.word_statuses(main.CON, "en")


def test_it_marks_up_to_there_except_the_ones_you_tapped(words):
    c = TestClient(main.app)
    main.db.set_word_status(main.CON, "dog", "learning", "en")
    main.db.set_word_status(main.CON, "be", "known", "en")
    r = c.post("/api/words/bulk-known", json={"top_n": 5, "skip": ["be", "a", "dog"]}).json()
    # «be» estaba en conocidas y has dicho que no; «dog» la estás aprendiendo
    assert (r["marked"], sorted(r["lemmas"]), r["forgotten"]) == (2, ["luire", "the"], ["be"])
    assert _statuses() == {"the": "known", "luire": "known", "dog": "learning"}


def test_it_can_be_undone_however_long_it_is(words):
    c = TestClient(main.app)
    many = [f"w{n}" for n in range(4800)]
    assert c.post("/api/words/page-known", json={"lemmas": many}).json()["marked"] == 4800
    assert c.post("/api/words/page-known", json={"lemmas": many, "undo": True}).json()["marked"] == 4800
    assert _statuses() == {}


def test_the_page_gets_the_words_in_order(words):
    main.db.set_word_status(main.CON, "be", "learning", "en")
    r = TestClient(main.app).get("/api/vocab/words").json()
    assert r == {"language": "en", "words": [["the", "the", ""], ["be", "be", "learning"], ["a", "a", ""],
                                            ["dog", "dog", ""], ["luire", "him", ""], ["home", "home", ""]]}


# ---------- la ventana ----------

def _list(known=(), learning=(), n=1200):
    return {"language": "en", "words": [
        [f"w{i}", f"W{i}", "known" if i in known else "learning" if i in learning else ""] for i in range(1, n + 1)]}


SEE = ("const see = () => ({ range: $('lv-range').textContent, next: $('lv-next').textContent, sum: $('lv-sum').textContent,"
       " save: $('lv-save').textContent, off: !!$('lv-save').disabled, back: !!$('lv-back').disabled,"
       " words: [...$('lv-words').innerHTML.matchAll(/data-l=\"(\\w+)\"/g)].map((m) => m[1]),"
       " no: [...$('lv-words').innerHTML.matchAll(/aria-pressed=\"true\" data-l=\"(\\w+)\"/g)].map((m) => m[1]) });")


def _window(tmp_path, steps, words, **answers):
    out = run_page(tmp_path, [{"eval": "setUILang('es'); SETTINGS = { language: 'en' };" + SEE + s} for s in steps],
                   responses={"/api/vocab/words": words, **answers})
    assert out["errors"] == [], out["errors"]
    return out["results"]


@needs_node
def test_you_go_list_by_list_until_you_stop_knowing_them(tmp_path):
    first, second, tapped, third = _window(tmp_path, [
        "await openLevel(); return see();",
        "$('lv-next').onclick(); return see();",
        "levelTap('w101'); levelTap('w102'); levelTap('w102'); return see();",
        "$('lv-next').onclick(); return see();"], _list())
    assert (first["range"], first["next"], first["sum"], first["back"]) == ("Palabras 1–100", "Las conozco todas", "", True)
    assert first["words"] == [f"w{i}" for i in range(1, 101)] and first["off"]
    assert (second["range"], second["words"][0]) == ("Palabras 101–200", "w101")
    assert second["sum"] == "Según esto, conoces unas 100 palabras de inglés."
    assert (second["save"], second["off"]) == ("Marcar 100 como conocidas", False)
    assert (tapped["no"], tapped["next"]) == (["w101"], "Conozco las demás")
    # la que has tocado no cuenta
    assert third["sum"] == "Según esto, conoces unas 199 palabras de inglés."


@needs_node
def test_it_opens_where_you_left_it(tmp_path):
    """Las primeras 200 ya las marcaste, menos dos: no se te vuelven a preguntar,
    y esas dos siguen sin conocer."""
    known = set(range(1, 201)) - {7, 150}
    now, saved = _window(tmp_path, [
        "await openLevel(); return see();",
        "$('lv-next').onclick(); return LV.skip.size + ' ' + see().save;"], _list(known, learning={7, 201}))
    assert now["range"] == "Palabras 201–300" and now["off"]
    assert now["sum"] == "Según esto, conoces unas 198 palabras de inglés."
    assert saved == "1 Marcar 99 como conocidas"          # la 201 la estás aprendiendo


@needs_node
def test_you_can_jump_to_a_later_list_and_the_last_one_ends(tmp_path):
    jump, end = _window(tmp_path, [
        "await openLevel(); levelGo(6); return see();",
        "$('lv-next').onclick(); $('lv-next').onclick(); return { ...see(), hidden: $('lv-next').hidden };"], _list())
    assert (jump["range"], jump["sum"]) == ("Palabras 751–1000", "Según esto, conoces unas 750 palabras de inglés.")
    assert end["hidden"] and end["sum"] == "Según esto, conoces unas 1200 palabras de inglés."
    assert end["save"] == "Marcar 1200 como conocidas"


@needs_node
def test_saving_sends_how_far_and_the_ones_you_tapped(tmp_path):
    sent, = _window(tmp_path, [
        "await openLevel(); levelTap('w3'); $('lv-next').onclick(); levelTap('w150');"
        " const real = fetch; let body; globalThis.fetch = (u, o) => { if (String(u).includes('bulk-known')) body = JSON.parse(o.body);"
        "   return real(u, o); };"
        " await levelSave(); return body;"], _list(),
        **{"POST /api/words/bulk-known": {"marked": 99, "lemmas": [], "forgotten": []}})
    assert sent == {"top_n": 100, "skip": ["w3"]}         # la 150 es de la lista que no has pasado


@needs_node
def test_a_list_that_does_not_arrive_says_so(tmp_path):
    seen, = _window(tmp_path, ["await openLevel(); return [$('lv-words').innerHTML, !!$('lv-next').disabled];"],
                    {"error": "x", "error_key": "err.test"})
    assert "No se pudo cargar la lista" in seen[0] and seen[1]

"""Expressions that are understood together, and verbs the parser doesn't see.

Real case (23 Dec 2026, Netflix, «¿Juego limpio o sucio?» S1E5): in «Il dupe
personne» the window said «dupe, adverbio → 1. ingenuo»; it is the verb duper,
to deceive. And «faire semblant» (to pretend) was looked up as «faire» and
«semblant» separately, even though WikDict has the expression.
"""
import json
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, expressions, languages, slang, wikdict
from tests.fakebrowser import needs_node, run_page

WIKDICT = [
    ("verbe", "faire semblant", "fingir | simular"),
    ("verbe", "se rendre compte", "darse cuenta"),
    ("verbe", "rendre compte", "rendir cuentas"),
    ("verbe", "se rendre", "abandonar"),
    ("verbe", "s’appeler", "llamarse"),
    ("verbe", "poser un lapin", "dar un plantón | dejar plantado"),
    ("verbe", "en vouloir", "guardar rencor"),
    ("verbe", "prendre son temps", "tomarse su tiempo"),
    ("contraction", "c’est", "es"),
    ("locution_phrase", "ça va", "qué tal"),
    ("locution_phrase", "d’accord", "de acuerdo"),
    ("adverbe", "à l’heure", "a la hora"),
    ("adverbe", "tout à l’heure", "hace un rato | luego"),
    ("adjectif", "pas possible", "imposible"),
    ("nom", "petit ami", "novio"),
    ("nom_propre", "le Havre", "El Havre"),
    ("nom", "dupe", "engañado"),
    ("verbe", "duper", "engañar | embaucar"),
    ("verbe", "tramer", "tramar"),
    ("nom", "trame", "trama"),
    ("nom", "semblant", "apariencia"),
    ("locution_phrase", "est-ce que", "¿"),
    ("locution_phrase", "il y a", "hace"),
    ("verbe", "aller bien", "convenir"),
    ("locution_phrase", "s'appeler", "llamarse"),
    ("adverbe", "la nuit", "por la noche"),
    ("verbe", "aveugler", "cegar"),
    ("verbe", "laisser tomber", "soltar | olvidar | abandonar | dejar caer | dejar"),
    ("verbe", "avoir hâte", "esperar\u200b/\u200baguardar con entusiasmo\u200b/\u200bemoción (a\u200b/\u200bpor)"
                            " | no ver la hora de"),
]
BIDIX = {"aveugle": [("ciego", "adj")], "dupe": [("ingenuo", "adj")], "possible": [("posible", "adj")], "ami": [("amigo", "n")]}

# What spaCy says (the model is not in the tests), mistakes included.
LEMMAS = {
    "fait": ("faire", "VERB"), "semblant": ("sembler", "VERB"), "toujours": ("toujours", "ADV"),
    "rends": ("rendre", "VERB"), "rendu": ("rendre", "VERB"), "suis": ("être", "AUX"),
    "pas": ("pas", "ADV"), "en": ("en", "PRON"), "compte": ("compte", "NOUN"),
    "posé": ("poser", "VERB"), "veux": ("vouloir", "VERB"), "appelle": ("appeler", "VERB"),
    "petits": ("petit", "ADJ"), "amis": ("ami", "NOUN"), "prends": ("prendre", "VERB"),
    "dupe": ("dupe", "ADV"), "personne": ("personn", "ADJ"), "trame": ("trame", "VERB"),
    "va": ("aller", "VERB"), "aveugle": ("aveugle", "VERB"), "bien": ("bien", "ADV"), "il": ("il", "PRON"), "je": ("je", "PRON"), "dort": ("dormir", "VERB"),
}


# As spaCy cuts: «d'accord» is «d'» and «accord», and «I'm», «I» and «'m»
_PIECES = r"[^\W_]+(?=['’](?:m|s|re|ve|ll)\b)|['’](?:m|s|re|ve|ll)\b|[^\W_]+['’]|[^\W_]+|[^\w\s]"


def _tokenize(text: str) -> list[dict]:
    out = []
    for m in re.finditer(_PIECES, text):
        w = m.group(0)
        word = w[-1].isalpha() or w[0].isalpha()
        lemma, pos = LEMMAS.get(w.lower(), (w.lower(), "NOUN")) if word else ("", "")
        out.append({"t": w, "lemma": lemma, "pos": pos, "is_word": word, "zipf": 4.0,
                    "ws": " " if text[m.end():m.end() + 1] == " " else ""})
    return out


@pytest.fixture(autouse=True)
def _only_the_dictionaries(monkeypatch):
    """The hand-made list (idioms.py) has its own tests, and it goes first. Here, only
    what may be written with hyphens."""
    everything = expressions.idioms.entries
    monkeypatch.setattr(expressions.idioms, "entries",
                        lambda code: [e for e in everything(code) if "-" in e[0] or e[0] == "coming of age"])


@pytest.fixture
def fr(tmp_path, monkeypatch):
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    src, wd = tmp_path / "fr-es.sqlite3", tmp_path / "wikdict-fr-wd.sqlite"
    con = sqlite3.connect(src)
    con.execute("CREATE TABLE translation_grouped (lexentry TEXT, written_rep TEXT,"
                " min_sense_num TEXT, sense_list TEXT, trans_list TEXT, score REAL, importance REAL)")
    con.executemany("INSERT INTO translation_grouped VALUES (?,?,'','',?,0,1)",
                    [(f"fra/{w}__{p}__1", w, t) for p, w, t in WIKDICT])
    con.commit()
    con.close()
    wikdict.build_from_wikdict(src, wd)
    key = (languages.active_code(), languages.base_code())
    w_con = sqlite3.connect(str(wd), check_same_thread=False)
    monkeypatch.setitem(wikdict._CONS, key, [w_con])
    monkeypatch.setitem(wikdict._WD, key, w_con)
    monkeypatch.setattr(slang, "_con", lambda: None)
    monkeypatch.setattr(expressions, "_INDEX", {})
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary(BIDIX))
    monkeypatch.setattr(main.translate, "translate", lambda t: t)
    monkeypatch.setattr(main.ipa, "ipa", lambda w: "")
    monkeypatch.setattr(main.nlp, "tokenize", _tokenize)
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda sel, ctx="": [])
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return monkeypatch


def _look(fr, word, sentence, es=""):
    fr.setattr(main.translate, "sentence", lambda t: es)
    return TestClient(main.app).post("/api/lookup", json={
        "selection": word, "sentence": sentence}).json()


# ---------- finding them ----------

@pytest.mark.parametrize("word, sentence, entry", [
    ("semblant", "Il fait semblant.", "faire semblant"),
    ("fait", "Il fait semblant.", "faire semblant"),
    ("semblant", "Il fait toujours semblant.", "faire semblant"),
    ("compte", "Je m'en suis pas rendu compte.", "se rendre compte"),
    ("lapin", "Il a posé un lapin.", "poser un lapin"),
    ("temps", "Je prends mon temps.", "prendre son temps"),
    ("accord", "D’accord.", "d'accord"),
    ("accord", "D'accord.", "d'accord"),
    ("heure", "Je dort tout à l'heure.", "tout à l'heure"),       # the long one, not «à l'heure»
    ("amis", "Les petits amis.", "petit ami"),
])
def test_the_expression_of_the_word(fr, word, sentence, entry):
    assert _look(fr, word, sentence)["expression"]["entry"] == entry


@pytest.mark.parametrize("word, sentence", [
    ("est", "C'est posé."),                    # a contraction is not an expression
    ("appelle", "Je t'appelle."),              # not llamarse: te llamo
    ("rends", "Je te rends un livre."),
    ("Havre", "Le Havre."),
    ("il", "Il fait semblant."),               # the word is outside the expression
    ("semblant", "Il fait. Un semblant."),     # another sentence in between
    ("semblant", "Un semblant."),
    ("dort", "Il dort."),
    ("est", "C'est ce que je veux."),          # not the question «est-ce que»
    ("a", "Il y a un livre."),
    ("va", "Elle va bien."),                   # «está bien», not «convenir»
    ("la", "Elle dort la nuit."),              # the usual article
])
def test_no_expression(fr, word, sentence):
    assert _look(fr, word, sentence)["expression"] is None


def test_a_doubtful_one_needs_the_translation_to_say_it(fr):
    """«J'en veux» is nearly always "I want some", and «ça va être dur» is no
    greeting."""
    assert _look(fr, "veux", "Je t'en veux.", "Quiero más.")["expression"] is None
    assert _look(fr, "va", "Ça va être long.", "Va a ser largo.")["expression"] is None
    x = _look(fr, "veux", "Je t'en veux.", "Te guardo rencor.")["expression"]
    assert x["entry"] == "en vouloir" and x["first"]


def test_it_goes_first_with_its_translations(fr):
    r = _look(fr, "semblant", "Il fait semblant.", "Está fingiendo.")
    assert r["expression"] == {"entry": "faire semblant", "es": "fingir, simular",
                               "label": "", "en": "", "first": True}


def test_the_word_stays_first_if_the_line_says_the_word(fr):
    x = _look(fr, "possible", "C'est pas possible.", "No es posible.")["expression"]
    assert x["entry"] == "pas possible" and x["first"] is False


def test_without_dictionaries_nothing_breaks(fr):
    fr.setattr(wikdict, "_cons", lambda: [])
    assert _look(fr, "semblant", "Il fait semblant.")["expression"] is None


def test_a_failure_does_not_take_the_popup_down(fr):
    def boom(*a):
        raise sqlite3.DatabaseError("malformed")
    fr.setattr(expressions, "in_sentence", boom)
    r = _look(fr, "semblant", "Il fait semblant.")
    assert r["expression"] is None and r["selection"] == "semblant"


# ---------- the card ----------

def _mine(fr, selection, line, es):
    fr.setattr(main.translate, "sentence", lambda t: es)
    fr.setattr(main.piper_tts, "speak", lambda t: "")
    fr.setattr(main, "_flush", lambda: 0)
    sid = main.db.create_session(
        main.CON, language="fr", title="t", source_type="text", media_path="",
        srt_source="text", model_size="-", duration_secs=1.0, transcript_json=json.dumps(
            [{"start": 0.0, "end": 1.0, "text": line, "words": [], "tokens": []}]))
    r = TestClient(main.app).post("/api/cards/mine", json={
        "session_id": sid, "segment_index": 0, "seg_start": 0.0, "selection": selection})
    assert r.status_code == 200, r.text
    return main.db.pending_cards(main.CON)[-1]


def test_the_card_of_an_expression(fr):
    c = _mine(fr, "faire semblant", "Il fait toujours semblant.", "Siempre finge.")
    assert (c["paraula"], c["lema"]) == ("faire semblant", "faire semblant")
    assert c["paraula_es"] == "fingir, simular"
    assert "fingir" in c["definicio"]


def test_selecting_it_by_hand_gives_the_dictionary_form(fr):
    c = _mine(fr, "fait semblant", "Il fait semblant.", "Finge.")
    assert c["paraula"] == "fait semblant"
    assert c["paraula_es"] == "faire semblant — fingir, simular"


def test_several_words_that_are_no_expression_are_as_before(fr):
    c = _mine(fr, "un livre", "Je te rends un livre.", "Te devuelvo un libro.")
    assert c["paraula"] == "un livre" and c["lema"] == "un livre"


# ---------- «il dupe» is a verb ----------

def test_il_dupe_is_duper(fr):
    r = _look(fr, "dupe", "Je sais ce qui se trame. Il dupe personne.",
              "Sé lo que se está tramando. No engaña a nadie.")
    assert (r["headword"], r["pos"]) == ("duper", "VERB")
    assert [s["es"] for s in r["senses"]] == ["engañar", "embaucar"] and r["active"] == 0


def test_an_adjective_taken_for_a_verb_stays_an_adjective(fr):
    """«Une confiance aveugle»: spaCy says verb; the sentence says «ciega»."""
    r = _look(fr, "aveugle", "Une confiance aveugle.", "Una confianza ciega.")
    assert r["headword"] == "" and r["senses"][0]["es"] == "ciego"
    r = _look(fr, "aveugle", "Il aveugle personne.", "No ciega a nadie.")
    assert r["headword"] == "aveugler"         # with its subject in front, it is a verb


def test_the_card_of_il_dupe(fr):
    c = _mine(fr, "dupe", "Il dupe personne.", "No engaña a nadie.")
    assert c["paraula_es"] == "duper — engañar" and "engañar" in c["definicio"]


def test_a_verb_whose_lemma_is_no_infinitive(fr):
    r = _look(fr, "trame", "Je sais ce qui se trame.", "Sé lo que se trama.")
    assert r["headword"] == "tramer" and r["senses"][0]["es"] == "tramar"


def test_without_a_subject_it_is_not_a_verb(fr):
    r = _look(fr, "dupe", "Je suis pas dupe.", "No me dejo engañar.")
    assert r["headword"] == "" and r["pos"] == "ADV"


def test_the_other_dictionary_goes_first_if_the_line_says_it(fr):
    """The bidix only has «ingenuo»; «engañado» was hidden underneath."""
    r = _look(fr, "dupe", "Je suis pas dupe.", "No me han engañado.")
    assert [s["es"] for s in r["senses"]] == ["engañado", "ingenuo"] and r["active"] == 0
    r = _look(fr, "dupe", "Je suis pas dupe.", "No soy ingenuo.")
    assert [s["es"] for s in r["senses"]] == ["ingenuo", "engañado"] and r["active"] == 0


# ---------- which of its translations ----------

def test_the_translation_the_line_says_goes_first(fr):
    """Los verbos ingleses con partícula tienen muchas («turn off»: cerrar,
    salir, apagar…) y solo se ven tres: la buena podía quedar fuera."""
    x = _look(fr, "tomber", "Laisser tomber.", "Dejar caer.")["expression"]
    assert x["entry"] == "laisser tomber" and x["es"].startswith("dejar caer, ")
    assert len(x["es"].split(", ")) == 3
    x = _look(fr, "tomber", "Laisser tomber.", "")["expression"]
    assert x["es"] == "soltar, olvidar, abandonar"


def test_endless_translations_go_last_and_have_no_invisible_spaces(fr):
    x = _look(fr, "hâte", "Avoir hâte.")["expression"]
    assert x["es"] == ("no ver la hora de, esperar/aguardar con entusiasmo/emoción (a/por)")
    assert "\u200b" not in "".join(g for g, _ in wikdict.lookup("avoir hâte"))


# ---------- other languages, with whatever their dictionary has ----------

@pytest.mark.parametrize("code, rows, lemmas, word, sentence, entry, es", [
    ("en", [("give up", "phrase", "Rendirse.")], {"gave": ("give", "VERB")},
     "up", "He gave up.", "give up", "rendirse"),
    ("en", [("turn off", "verb", "Apagar₂.")], {"it": ("it", "PRON")},
     "Turn", "Turn it off.", "turn off", "apagar"),
    ("de", [("recht haben", "phrase", "tener razón")], {"hat": ("haben", "VERB")},
     "hat", "Er hat recht.", "recht haben", "tener razón"),
    # in German nouns are capitalised, on the card too
    ("de", [("zum Beispiel", "adv", "por ejemplo")], {"zum": ("zu", "ADP")},
     "Beispiel", "Zum Beispiel morgen.", "zum Beispiel", "por ejemplo"),
    ("de", [("zum Beispiel", "adv", "por ejemplo")], {"zum": ("zu", "ADP")},
     "beispiel", "DAS IST ZUM BEISPIEL GUT.", "zum Beispiel", "por ejemplo"),
    ("de", [("Angst haben", "verb", "tener miedo")], {"hast": ("haben", "VERB"), "du": ("du", "PRON")},
     "Hast", "Hast du Angst?", "Angst haben", "tener miedo"),
    ("ca", [("fer servir", "verb", "usar")], {"fa": ("fer", "VERB")},
     "servir", "Fa servir el cotxe.", "fer servir", "usar"),
])
def test_other_languages(monkeypatch, code, rows, lemmas, word, sentence, entry, es):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", [(w.lower(), p, g) for w, p, g in rows])
    monkeypatch.setattr(languages, "active_code", lambda: code)
    monkeypatch.setattr(languages, "base_code", lambda: "es")
    monkeypatch.setattr(wikdict, "_cons", lambda: [con])
    monkeypatch.setattr(slang, "_con", lambda: None)
    monkeypatch.setattr(expressions, "_INDEX", {})

    def tokenize(text):
        toks = _tokenize(text)
        for t in toks:
            low = t["t"].lower()
            t["lemma"], t["pos"] = lemmas.get(low, (low, "NOUN"))
        return toks
    monkeypatch.setattr(expressions.nlp, "tokenize", tokenize)
    x = expressions.find(word, sentence)[0]
    assert (x["entry"], x["es"]) == (entry, es)


def test_the_card_of_a_german_expression_has_its_capitals(monkeypatch):
    monkeypatch.setattr(main, "_book", lambda: None)
    monkeypatch.setattr(expressions, "find", lambda sel, sentence, book=None: [
        {"entry": "zum Beispiel", "pos": "adv", "doubtful": False, "es": "por ejemplo", "label": "", "en": ""}])
    x = main._phrase_info("zum Beispiel", "Das ist zum Beispiel gut.")
    assert (x["headword"], x["lemma"]) == ("", "zum beispiel")      # the word's state, in lowercase
    assert main._phrase_info("zum  beispiele", "")["headword"] == "zum Beispiel"


@pytest.mark.parametrize("base, es", [("es", "por ejemplo"), ("en", None)])
def test_spanish_is_only_for_people_who_translate_to_spanish(fr, base, es):
    """With English base, the bidix expression came out in Spanish, and onto the
    card."""
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": base}), encoding="utf-8")
    fr.setattr(main, "_dict", lambda: main.dictionary.Dictionary({"par exemple": [("por ejemplo", "adv")]}))
    x = _look(fr, "exemple", "Par exemple, demain.", "For example, tomorrow.")["expression"]
    assert (x and x["es"]) == es
    info = main._phrase_info("par exemple", "Par exemple, demain.")
    assert (info and info["word_es"]) == es


def test_an_inflected_separable_verb_is_not_an_expression(monkeypatch):
    """«Ich bringe den Kuchen mit»: Wiktionary has the entry «bringe mit», but it
    only says which form it is. «first/third-person singular subjunctive I»
    came out."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    con.executemany("INSERT INTO glosses VALUES ('bringe mit','verb',?)", [
        ("inflection of mitbringen:",), ("first-person singular present",),
        ("first/third-person singular subjunctive I",), ("singular imperative",)])
    monkeypatch.setattr(languages, "active_code", lambda: "de")
    monkeypatch.setattr(languages, "base_code", lambda: "en")
    monkeypatch.setattr(wikdict, "_cons", lambda: [con])
    monkeypatch.setattr(slang, "_con", lambda: None)
    monkeypatch.setattr(expressions, "_INDEX", {})
    monkeypatch.setattr(expressions.nlp, "tokenize", _tokenize)
    assert expressions.find("bringe", "Ich bringe den Kuchen mit.") == []


# ---------- the window ----------

LOOKUP = {
    "selection": "semblant", "lemma": "semblant", "pos": "NOUN", "headword": "", "zipf": 4.0,
    "freq_rank": "common", "active": 0, "senses": [{"es": "apariencia", "pos": "n"}],
    "glosses": [], "userdefs": [], "word_es": "apariencia", "sentence_es": "Finge.", "ipa": "", "tts": False,
    "expression": {"entry": "faire semblant", "es": "fingir, simular", "label": "", "en": "", "first": True},
}


def _pop(tmp_path, lookup, act):
    """The window with that response; `act` presses something. Returns the rows and
    what was requested."""
    out = run_page(tmp_path, steps=[{"eval": (
        'setUILang("es"); SESSION = {id: "s1"}; const made = [];'
        "mineQuick = (i, w, es) => made.push([i, w, es]); mine = (i, w) => made.push([i, w]);"
        'closePopup = () => {}; POP = {segIndex: 3, selection: "semblant"};'
        f"POP.lookup = {json.dumps(lookup)}; renderPopupLookup(POP.lookup); {act};"
        ' return [$("wp-senses").innerHTML, made];')}])
    assert out["errors"] == [], out["errors"]
    html, made = out["results"][0]
    return re.findall(r'class="(sense[^"]*)"[^>]*data-es="([^"]*)"', html), made


@needs_node
def test_the_popup_shows_the_expression_first_and_makes_its_card(tmp_path):
    rows, made = _pop(tmp_path, LOOKUP, "mineFromPopup(); editFromPopup()")
    assert rows == [("sense expr active", "fingir, simular"), ("sense", "apariencia")]
    assert made == [[3, "faire semblant", "fingir, simular"], [3, "faire semblant"]]


@needs_node
def test_the_word_can_still_be_chosen(tmp_path):
    _, made = _pop(tmp_path, LOOKUP, 'POP.chosen = "apariencia"; POP.word = "semblant"; mineFromPopup()')
    assert made == [[3, "semblant", "apariencia"]]


@needs_node
def test_an_expression_behind_does_not_take_the_card(tmp_path):
    later = dict(LOOKUP, expression=dict(LOOKUP["expression"], first=False))
    rows, made = _pop(tmp_path, later, "mineFromPopup()")
    assert rows == [("sense active", "apariencia"), ("sense expr", "fingir, simular")]
    assert made == [[3, "semblant", ""]]


@needs_node
def test_without_expression_the_popup_is_the_usual_one(tmp_path):
    rows, made = _pop(tmp_path, {k: v for k, v in LOOKUP.items() if k != "expression"}, "mineFromPopup()")
    assert rows == [("sense active", "apariencia")] and made == [[3, "semblant", ""]]


@needs_node
def test_clicking_the_word_under_the_mouse_keeps_its_popup(tmp_path):
    """Hovering opens it by itself; the click that came after closed it. Now it
    pins it, and it takes another click to close it."""
    out = run_page(tmp_path, steps=[{"eval": (
        'SESSION = {id: "s1"}; SEGS = [{text: "Las llaves", start: 0, tokens: []}]; CUR = 0;'
        'LOOKUP_CACHE["0:llaves"] = ' + json.dumps(LOOKUP) + ';'
        'const a = document.createElement("span"), at = () => [!$("word-pop").hidden, PINNED];'
        'const out = []; for (const pin of [false, true, true]) {'
        '  await openPopup(0, "llaves", a, pin); out.push(at()); } return out;')}])
    assert out["errors"] == [], out["errors"]
    assert out["results"][0] == [[True, False], [True, True], [False, False]]


# ---------- hyphenated: «coming-of-age» ----------
#
# Real case (24 Dec 2026, Disney+): in «this whole teenager coming-of-age
# thing» the window for «coming» only said «venir, conllevar, correrse». WikDict
# has the entry, but only those with a space were kept, and on top of that the
# hyphen split the sentence in two.

_HYPHENS = {
    "en": [("come of age", "verb", "madurar"), ("top notch", "adj", "de primera"), ("-in-law", "adj", "político"),
           ("deal breaker", "noun", "motivo de ruptura"), ("go-to", "adj", "de confianza"), ("make-up", "noun", "maquillaje"),
           ("band-aid", "noun", "tirita"), ("stand-by", "noun", "espera"), ("guinea-bissau", "name", "Guinea-Bisáu"),
           ("year-old", "adj", "anual"), ("old boy", "noun", "anciano"), ("let 's", "verb", "ir"), ("i'm fine", "", "estoy bien"),
           ("stick up", "verb", "atracar"), ("stuck up", "adj", "creído")],
    "fr": [("peut-être", "adv", "quizás, tal vez"), ("là-bas", "adv", "allá"), ("c'est-à-dire", "", "es decir"),
           ("allez-y", "intj", "destruir"), ("est-ce que", "phrase", "¿"), ("rendez-vous", "noun", "cita"),
           ("faire taire", "verb", "acallar")],
}


def _hyphens(monkeypatch, code, pieces=None):
    """spaCy splits on hyphens: «coming», «-», «of»; in French, sometimes
    «donne», «-moi», and sometimes not at all. pieces: how it splits this
    sentence."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", _HYPHENS[code])
    monkeypatch.setattr(languages, "active_code", lambda: code)
    monkeypatch.setattr(languages, "base_code", lambda: "es")
    monkeypatch.setattr(wikdict, "_cons", lambda: [con])
    monkeypatch.setitem(wikdict._WD, (code, "es"), con)
    monkeypatch.setattr(slang, "_con", lambda: None)
    monkeypatch.setattr(slang, "infinitives", lambda w: ["taire"] if w == "tu" else [])
    monkeypatch.setattr(expressions, "_INDEX", {})
    lemmas = {"coming": "come", "stuck": "stick", "fais": "faire", "aids": "aid", "breakers": "breaker", "made": "make"}

    def tokenize(text):
        out, at = [], 0
        for w in pieces or re.findall(_PIECES, text):
            at = text.index(w, at) + len(w)
            word = any(c.isalpha() for c in w) and w[0] != "-"          # «-moi» doesn't count as a word
            out.append({"t": w, "lemma": lemmas.get(w.lower(), w.lower()) if word else "", "pos": "NOUN" if word else "",
                        "is_word": word, "zipf": 4.0, "ws": " " if text[at:at + 1] == " " else ""})
        return out
    monkeypatch.setattr(expressions.nlp, "tokenize", tokenize)


@pytest.mark.parametrize("code, word, sentence, entry, es", [
    ("en", "coming", "You know, this whole teenager coming-of-age thing,", "coming-of-age", "paso a la edad adulta"),
    ("en", "age", "You know, this whole teenager coming-of-age thing,", "coming-of-age", "paso a la edad adulta"),
    ("en", "coming-of-age", "A coming-of-age story.", "coming-of-age", "paso a la edad adulta"),
    ("en", "top", "It was top-notch.", "top-notch", "de primera"),       # the dictionary has it without the hyphen
    ("en", "top", "It was top notch.", "top notch", "de primera"),
    ("en", "breakers", "Those are deal-breakers.", "deal-breaker", "motivo de ruptura"),
    ("en", "Aids", "I need Band-Aids.", "Band-Aid", "tirita"),
    ("en", "go", "My go-to place.", "go-to", "de confianza"),            # with no distinguishing word: the hyphen is enough
    ("en", "Stuck", "Stuck-up girls.", "stuck-up", "creído"),            # and not the verb «stick up»
    ("en", "fine", "I-I'm fine.", "I'm fine", "estoy bien"),             # a stutter doesn't join words
    ("fr", "peut", "Il est peut-être là.", "peut-être", "quizás, tal vez"),
    ("fr", "Là", "Là-bas, demain.", "là-bas", "allá"),
    ("fr", "dire", "C'est-à-dire ?", "c'est-à-dire", "es decir"),
    ("fr", "Allez", "Allez-y !", "allez-y", "adelante, vamos"),          # WikDict says «destruir»
])
def test_a_word_with_hyphens_is_one_expression(monkeypatch, code, word, sentence, entry, es):
    _hyphens(monkeypatch, code)
    x = expressions.find(word, sentence)[0]
    assert (x["entry"], x["es"].split(", ")[0]) == (entry, es.split(", ")[0])
    assert x["joined"] is ("-" in entry)


@pytest.mark.parametrize("code, word, sentence, pieces", [
    ("en", "go", "I have to go to work.", None),                 # without the hyphen it's something else
    ("en", "make", "They made up a story.", None),
    ("en", "law", "He is in law school.", None),                 # «-in-law» is a piece, not a word
    ("en", "stand", "I stand by you.", None),
    ("en", "top", "On top - notch it.", None),                   # a dash with spaces joins nothing
    ("en", "Guinea", "Guinea-Bissau.", None),
    ("en", "old", "No 18-year-old boys.", None),                 # half of «year-old»: «anual»
    ("en", "let", "Let's go.", ["Let", "'s", "go", "."]),
    ("fr", "fais", "De quoi fais-tu l'éloge ?", ["De", "quoi", "fais", "-tu", "l'", "éloge", "?"]),    # tu is not taire
    ("fr", "peut", "Il peut être là.", None),                    # «puede ser», and not «quizás»
    ("fr", "Est", "Est-ce lui ?", ["Est", "-ce", "lui", "?"]),
])
def test_hyphens_that_say_nothing(monkeypatch, code, word, sentence, pieces):
    _hyphens(monkeypatch, code, pieces)
    assert expressions.find(word, sentence) == []


@pytest.mark.parametrize("pieces", [["Allez", "-", "y", "!"], ["Allez", "-y", "!"], ["Allez-y", "!"]])
def test_however_the_analyser_splits_it(monkeypatch, pieces):
    _hyphens(monkeypatch, "fr", pieces)
    assert expressions.find("Allez", "Allez-y !")[0]["entry"] == "allez-y"


def test_joined_by_hyphens_it_goes_first_even_if_the_line_says_the_word(monkeypatch):
    """«Peut» inside «peut-être» is never «puede», whatever the line says."""
    _hyphens(monkeypatch, "fr")
    monkeypatch.setattr(main, "_book", lambda: None)
    x = main._expression("peut", "Il est peut-être là.", [("poder", "verb")], "Puede que esté ahí.")
    assert (x["entry"], x["first"]) == ("peut-être", True)

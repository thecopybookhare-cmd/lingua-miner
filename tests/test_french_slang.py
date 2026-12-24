"""Slang and colloquial French, from the English Wiktionary.

Real case (21 Dec 2026, Netflix): «Ça me vénère. Pas toi ?» showed
«1. venera». It is verlan for «énervé» (pissed off) and none of the Spanish
sources has it. The English Wiktionary does, marked as verlan, and with it
«relou», «buter» (to kill), «galère» (difficult)… The definitions are turned
into Spanish with the English → Spanish translator.
"""
import json
import threading
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, failures, languages, slang, sqlshare, wikdict


def _e(word, pos, *senses, **kw):
    return {"word": word, "pos": pos, "senses": [
        {"glosses": g if isinstance(g, list) else [g], "tags": tags, **more}
        for g, tags, more in senses], **kw}


# Real entries (kaikki.org, French extract of the English Wiktionary).
ENTRIES = [
    _e("vénère", "verb", (["inflection of vénérer:", "first-person singular present"],
                          ["form-of", "present"], {"form_of": [{"word": "vénérer"}]})),
    _e("vénère", "adj", ("pissed off", [], {"qualifier": "Verlan",
                                            "categories": [{"name": "Verlan"}]})),
    _e("vénères", "adj", ("plural of vénère", ["form-of", "plural"],
                          {"form_of": [{"word": "vénère"}]})),
    _e("vénères", "verb", ("second-person singular present of vénérer", ["form-of"],
                           {"form_of": [{"word": "vénérer"}]})),
    _e("relou", "adj", ("irritating, frustrating, especially to describe a person",
                        ["slang"], {"categories": ["French slang", "French verlan"]})),
    _e("meuf", "noun", ("woman", ["feminine"], {"qualifier": "Verlan"})),
    _e("mec", "noun", ("guy, fellow, bloke", ["masculine", "slang"], {}),
       ("pimp", ["masculine", "obsolete", "slang"], {})),
    _e("buter", "verb", ("to stop dead", [], {}), ("to kill", ["informal"], {})),
    _e("galère", "noun", ("galley (kind of ship)", ["feminine"], {}),
       ("a terrible task, problem", ["feminine", "informal"], {})),
    _e("galère", "adj", ("difficult; hellish", ["colloquial"], {})),
    _e("casse", "noun", ("robbery", ["masculine", "slang"], {})),
    _e("souler", "verb", ("to get (someone) drunk, to inebriate", ["transitive"], {}),
       ("to exasperate", ["slang", "transitive"], {})),
    _e("soûler", "verb", ("Pre-1990 spelling of souler.", [], {})),
    _e("char", "noun", ("tank", [], {}), ("car", ["Quebec", "slang"], {}),
       ("bluff", ["slang"], {})),
    _e("bouffer", "verb", ("to eat", ["colloquial"], {}),
       ("to eat, to worry", ["colloquial", "figuratively"], {})),
    _e("sur", "prep", ("in, at", ["informal"], {})),
    _e("sur", "adj", ("sour", ["informal"], {})),
    _e("là", "adv", ("used to emphasize a statement or question", ["informal"], {})),
    _e("t", "noun", ("tee", ["informal"], {})),
    _e("merde", "intj", ("shit!", ["vulgar"], {})),
    _e("barrer", "verb", ("to cross out", [], {}),
       ("to go away, to leave, to fuck off", ["colloquial", "pronominal"], {}),
       ("to lock", ["North-America", "slang"], {}),
       forms=[{"form": "barre"}, {"form": "barré"}, {"form": "me suis barré"}]),
    _e("maison", "noun", ("house", ["feminine"], {})),
]

# What the real English → Spanish translator answers to each short phrase.
EN_ES = {
    "He is pissed off.": "Está cabreado.",
    "He is irritating, frustrating.": "Es pesado.",
    "This is a woman.": "Esta es una mujer.",
    "This is a guy, fellow, bloke.": "Este es un tipo, amigo, tipo.",
    "He is sour.": "Es agrio.",
    "They want to lock.": "Quieren cerrar.",
    "shit!": "¡Mierda!",
    "They want to kill.": "Quieren matar.",
    "This is a terrible task, problem.": "Esta es una tarea terrible, un problema.",
    "He is difficult, hellish.": "Él es difícil, infernal.",
    "This is a robbery.": "Esto es un robo.",
    "They want to exasperate.": "Quieren exasperar.",
    "This is a car.": "Este es un coche.",
    "This is a bluff.": "Esto es un farol.",
    "They want to eat.": "Quieren comer.",
    "They want to eat, worry.": "Quieren comer, preocuparse.",
}


@pytest.fixture
def index(tmp_path, monkeypatch):
    dbp = tmp_path / "slang-fr.sqlite"
    slang.build((json.dumps(e) for e in ENTRIES), dbp)
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    monkeypatch.setitem(slang._CONS, ("fr", "es"), sqlshare.connect(dbp))
    monkeypatch.setattr(slang, "_ES", {})
    monkeypatch.setattr(slang.translate, "from_english", lambda t: EN_ES.get(t, ""))
    return dbp


def _es(term):
    return [(s["es"], s["pos"], s["label"]) for s in slang.lookup(term)]


# ---------- the index ----------

def test_only_the_colloquial_senses_are_kept(index):
    assert _es("vénère") == [("cabreado", "adj", "verlan")]
    assert _es("buter") == [("matar", "verb", "colloquial")]      # not «to stop dead»
    assert _es("maison") == []


def test_senses_nobody_uses_any_more_are_left_out(index):
    assert _es("mec") == [("tío, tipo", "noun", "slang")]         # without «pimp»


def test_grammar_words_and_explanations_are_left_out(index):
    # «sur» (on), «là» («used to emphasize…»), «t»: noise, not slang
    assert _es("sur") == [("agrio", "adj", "colloquial")]
    assert _es("là") == [] and _es("t") == []


def test_an_old_spelling_leads_to_the_word(index):
    assert _es("soûler") == [("exasperar", "verb", "slang")]


def test_plurals_lead_to_the_word_too(index):
    assert _es("vénères") == [("cabreado", "adj", "verlan")]


def test_quebec_goes_after_france(index):
    assert [es for es, *_ in _es("char")] == ["farol", "coche"]


def test_the_english_definition_is_kept_too(index):
    assert slang.lookup("relou")[0]["en"] == (
        "irritating, frustrating, especially to describe a person")
    assert _es("relou") == [("pesado", "adj", "verlan")]


def test_everyday_words_have_a_fixed_translation(index):
    # the translator: «cop» → «oficial de policía», «dough» → «masa»
    assert slang._spanish("cop, police officer", "noun") == "poli"
    assert slang._spanish("dough, cash", "noun") == "pasta, dinero"
    assert slang._spanish("bloody, extremely", "adv") == "muy"
    # one known is enough, and it isn't mixed with the doubtful ones
    assert slang._spanish("to go away, to lock", "verb") == "irse"


@pytest.mark.parametrize("word, sentence, yes", [
    ("barre", "Je me barre d'ici.", True),
    ("barre", "J'me barre.", True),
    ("barré", "Il s'est barré hier.", True),
    ("barrer", "Je vais me barrer.", True),
    ("fous", "Je m'en fous !", True),
    ("plantes", "Tu te plantes.", True),
    ("Casse", "Casse-toi !", True),
    ("Barrez", "Barrez-vous !", True),
    ("vénère", "Ça me vénère.", False),
    ("casse", "Il me casse les pieds.", False),
    ("cassé", "Il s'est cassé la jambe.", False),
    ("voulez", "Voulez-vous danser ?", False),
    ("casse", "Il casse un verre.", False),
])
def test_when_a_verb_is_reflexive(word, sentence, yes):
    assert slang.reflexive(word, sentence) is yes


def test_the_infinitive_comes_from_the_conjugation(index):
    assert slang.infinitive("barre") == "barrer" and slang.infinitive("maison") == ""


def test_the_spanish_of_je_m_en_fous_is_there(index):
    assert _es("foutre")[0] == ("no importar, burlarse", "verb", "vulgar")

def test_without_the_translator_the_definition_stays_in_english(index, monkeypatch):
    monkeypatch.setattr(slang.translate, "from_english", lambda t: "")
    assert _es("vénère") == [("pissed off", "adj", "verlan")]
    # and it doesn't stay that way for ever
    monkeypatch.setattr(slang.translate, "from_english", lambda t: EN_ES.get(t, ""))
    assert _es("vénère") == [("cabreado", "adj", "verlan")]


def test_other_languages_have_no_slang_and_download_nothing(index, monkeypatch):
    monkeypatch.setattr(slang, "_CONS", {})
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "ca", "base_language": "es"}), encoding="utf-8")
    monkeypatch.setattr(slang.requests, "get",
                        lambda *a, **k: pytest.fail("no hay nada que bajar"))
    assert slang.lookup("tio") == [] and not slang.pending()


# ---------- the popup ----------

@pytest.fixture
def popup(index, tmp_path, monkeypatch):
    book = {}
    monkeypatch.setattr(main.wikdict, "translations", lambda t, pos="": book.get(t, []))
    monkeypatch.setattr(main.wikdict, "lookup", lambda t, limit=6: [])
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary({}))
    mt = {"soûlée": "borracha", "vénère": "venera"}
    monkeypatch.setattr(main.translate, "translate", lambda t: mt.get(t.lower(), t))
    monkeypatch.setattr(main.ipa, "ipa", lambda w: "")
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda sel, ctx="": [])
    main.CON = main.db.connect(tmp_path / "t.db")

    def look(selection, lemma, pos, sentence, sentence_es, **senses):
        book.clear()
        book.update({lemma: senses["book"]} if senses.get("book") else {})
        with patch("app.main.nlp.selection_info",
                   return_value={"lemma": lemma, "pos": pos, "separable": ""}), \
                patch("app.main.translate.sentence", return_value=sentence_es):
            return TestClient(main.app).post("/api/lookup", json={
                "selection": selection, "sentence": sentence}).json()
    return look


def _rows(r):
    return [(s["es"], s.get("label", "")) for s in r["senses"]]


def test_verlan_wins_over_the_verb_it_looks_like(popup):
    r = popup("vénère", "vénérer", "VERB", "Ça me vénère. Pas toi ?", "Me adora. ¿Tú?",
              book=[("venerar", "verb"), ("adorar", "verb")])
    assert _rows(r) == [("cabreado", "verlan"), ("venerar", ""), ("adorar", "")]
    assert r["active"] == 0 and r["word_es"] == "cabreado"
    # and at the top it doesn't say «forma de vénérer, verbo»
    assert r["own_form"] is True and r["pos"] == "ADJ"


def test_verlan_wins_when_spacy_calls_it_a_noun(popup, monkeypatch):
    # Without «Pas toi ?», spaCy says «vénère», noun; other_lemmas finds the verb
    # and the card said «vénérer — adorar»
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda sel, ctx="": [("vénérer", "VERB")])
    monkeypatch.setattr(main, "_known_word", lambda *w: "vénérer" in w)
    book = [("venerar", "verb"), ("adorar", "verb")]
    monkeypatch.setattr(main.wikdict, "translations", lambda t, pos="": book if t == "vénérer" else [])
    r = popup("vénère", "vénère", "NOUN", "Ça me vénère.", "Me adora.")
    assert _rows(r)[0] == ("cabreado", "verlan") and r["active"] == 0
    assert r["word_es"] == "cabreado" and r["headword"] == "" and r["own_form"]


def test_a_plural_the_dictionary_does_not_list_counts_as_verlan(popup):
    # Wiktionary doesn't have «relous»; «vénères» only as a form of the verb
    r = popup("relous", "relouer", "VERB", "Ils sont relous.", "Son realquilados.",
              book=[("realquilar", "verb")])
    assert _rows(r)[0] == ("pesado", "verlan") and r["pos"] == "ADJ"


def test_a_plain_verb_is_not_taken_for_slang(popup):
    # «casse» is also "robbery" in slang: neither the sentence nor the part of
    # speech says so
    r = popup("casse", "casser", "VERB", "Ça casse.", "Se rompe.",
              book=[("romper", "verb"), ("quebrar", "verb")])
    assert _rows(r) == [("romper", ""), ("quebrar", ""), ("robo", "slang")]
    assert r["active"] == 0 and r["word_es"] == "romper"


def test_the_category_in_the_sentence_decides(popup):
    book = [("galera", "noun")]
    r = popup("galère", "galère", "ADJ", "C'est galère.", "Es una galera.", book=book)
    # the translated sentence says «galera»: it is respected, and the slang stays
    # visible
    assert _rows(r)[0] == ("galera", "") and ("difícil", "colloquial") in _rows(r)
    r = popup("galère", "galère", "ADJ", "C'est galère.", "Es un lío.", book=book)
    assert _rows(r)[0] == ("difícil", "colloquial") and r["active"] == 0


def test_the_translated_sentence_can_choose_the_slang(popup):
    r = popup("buterais", "buter", "VERB", "Je le buterais.", "Lo iba a matar.",
              book=[("chocar", "verb"), ("tropezar", "verb")])
    assert _rows(r)[0] == ("matar", "colloquial") and r["word_es"] == "matar"


def test_je_me_barre_is_leaving_and_not_a_bar(popup):
    # spaCy: «barre», and the dictionary, «barra»
    r = popup("barre", "barre", "NOUN", "Je me barre d'ici.", "Me voy de aquí.",
              book=[("barra", "noun")])
    assert _rows(r)[0] == ("irse, largarse", "colloquial")
    assert r["word_es"] == "irse, largarse" and r["active"] == 0
    assert r["headword"] == "barrer" and r["pos"] == "VERB"
    assert r["lemma"] == "barre"        # the state key doesn't change
    assert "barra" not in str(r["senses"])


def test_the_reflexive_sense_goes_last_when_the_verb_is_not(popup):
    r = popup("barre", "barrer", "VERB", "Il barre le mot.", "Tacha la palabra.",
              book=[("tachar", "verb")])
    assert _rows(r) == [("tachar", ""), ("cerrar", "slang"), ("irse, largarse", "colloquial")]


def test_a_grammar_word_in_the_sentence_gets_no_slang(popup):
    r = popup("sur", "sur", "ADP", "Sur la table.", "En la mesa.", book=[("sobre", "prep")])
    assert _rows(r) == [("sobre", "")]


def test_the_same_word_with_exclamation_marks_is_not_repeated(popup):
    r = popup("merde", "merde", "NOUN", "La merde.", "La mierda.", book=[("mierda", "noun")])
    assert _rows(r) == [("mierda", "")]


def test_slang_is_the_answer_when_nothing_else_has_the_word(popup):
    r = popup("relou", "relou", "ADJ", "T'es relou.", "Eres relou.")
    assert _rows(r) == [("pesado", "verlan")]
    assert r["word_es"] == "pesado"
    assert r["senses"][0]["en"].startswith("irritating")


def test_what_the_sentence_says_beats_slang_when_there_is_no_dictionary(popup):
    r = popup("soûlée", "soûler", "VERB", "Elle est soûlée.", "Está borracha.")
    assert _rows(r) == [("borracha", ""), ("exasperar", "slang")]
    assert r["word_es"] == "borracha"


def test_a_sense_the_dictionary_already_gives_is_not_repeated(popup):
    r = popup("bouffer", "bouffer", "VERB", "On va bouffer.", "Vamos a comer.",
              book=[("comer", "verb"), ("tragar", "verb")])
    assert _rows(r) == [("comer", ""), ("tragar", "")]


# ---------- while it downloads ----------

class _Slow:
    """A download that doesn't finish until told to."""

    def __init__(self, entries):
        self.go, self.entries = threading.Event(), entries

    def get(self, url, **kw):
        slow = self

        class R:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def raise_for_status(self): pass

            def iter_lines(self, chunk_size=0):
                slow.go.wait(10)
                return iter([json.dumps(e).encode() for e in slow.entries])
        return R()


def test_a_lookup_does_not_wait_for_the_slang_download(index, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "m")
    (tmp_path / "m").mkdir()
    monkeypatch.setattr(slang, "_CONS", {})
    monkeypatch.setattr(slang.translate, "prepare_english", lambda: None)
    slow = _Slow(ENTRIES)
    monkeypatch.setattr(slang.requests, "get", slow.get)
    assert slang.lookup("vénère") == [] and slang.pending()
    slow.go.set()
    slang.prepare()
    assert not slang.pending() and _es("vénère") == [("cabreado", "adj", "verlan")]


def test_the_dictionaries_on_disk_work_while_another_one_downloads(tmp_path, monkeypatch):
    """The word looked up while WikDict was downloading was left with no source at
    all: the cache said "there isn't one" until the download ended."""
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setitem(languages.PROFILES, "fr", {
        **languages.PROFILES["fr"], "wikdict_extra": {"es": "https://x.test/fr-es.jsonl"}})
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    wikdict.build_from_lines([json.dumps(_e("sourire", "noun", ("Sonrisa.", [], {})))],
                             tmp_path / "wikdict-fr.sqlite")
    monkeypatch.setattr(wikdict, "_CONS", {})
    slow = _Slow([_e("sournois", "adj", ("astuto, solapado", [], {}))])
    monkeypatch.setattr(wikdict.requests, "get", slow.get)
    assert wikdict.lookup("sourire") == [("Sonrisa.", "noun")]
    assert wikdict.lookup("sournois") == [] and wikdict.pending()
    slow.go.set()
    wikdict.prepare()
    assert not wikdict.pending()
    assert wikdict.translations("sournois") == [("astuto", "adj"), ("solapado", "adj")]
    assert wikdict.lookup("sourire") == [("Sonrisa.", "noun")]


def test_the_popup_says_that_a_dictionary_is_on_its_way(popup, monkeypatch):
    monkeypatch.setattr(slang, "pending", lambda: True)
    r = popup("maison", "maison", "NOUN", "La maison.", "La casa.", book=[("casa", "noun")])
    assert r["pending"] is True


# ---------- the download that fails ----------

class _Net:
    """No network until it comes back."""

    def __init__(self, entries):
        self.up, self.asked, self.ok = False, 0, _Slow(entries)
        self.ok.go.set()

    def get(self, url, **kw):
        self.asked += 1
        if not self.up:
            raise slang.requests.ConnectionError("sin red")
        return self.ok.get(url, **kw)


@pytest.fixture
def net(index, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "m")
    (tmp_path / "m").mkdir()
    monkeypatch.setattr(slang.translate, "prepare_english", lambda: None)
    now = [1000.0]
    monkeypatch.setattr(slang.time, "time", lambda: now[0])

    def start(module, entries):
        monkeypatch.setattr(module, "_CONS", {})
        n = _Net(entries)
        n.now = now
        monkeypatch.setattr(module.requests, "get", n.get)
        return n
    return start


def _wait(module):
    for th in list(module._THREADS.values()):
        th.join(10)


def test_slang_is_asked_for_again_after_a_while(net):
    n = net(slang, ENTRIES)
    assert slang.lookup("vénère") == []
    _wait(slang)
    assert any("argot" in x for x in failures.active())
    n.up = True
    assert slang.lookup("vénère") == [] and n.asked == 1, "ni a cada palabra"
    n.now[0] += failures.RETRY_SECS + 1
    slang.lookup("vénère")
    _wait(slang)
    assert n.asked == 2 and _es("vénère") == [("cabreado", "adj", "verlan")]
    assert not any("argot" in x for x in failures.active())


def test_the_download_button_does_not_wait_to_try_again(net):
    n = net(slang, ENTRIES)
    slang.prepare()
    n.up = True
    slang.prepare()
    assert _es("vénère") == [("cabreado", "adj", "verlan")]


def test_the_other_dictionary_is_asked_for_again_too(net, tmp_path, monkeypatch):
    monkeypatch.setitem(languages.PROFILES, "fr", {
        **languages.PROFILES["fr"], "wikdict_extra": {"es": "https://x.test/fr-es.jsonl"}})
    wikdict.build_from_lines([json.dumps(_e("sourire", "noun", ("Sonrisa.", [], {})))],
                             tmp_path / "m" / "wikdict-fr.sqlite")
    n = net(wikdict, [_e("sournois", "adj", ("astuto", [], {}))])
    assert wikdict.lookup("sourire") == [("Sonrisa.", "noun")]
    _wait(wikdict)
    here = wikdict._cons()[0]
    n.up = True
    assert wikdict.translations("sournois") == [] and n.asked == 1
    n.now[0] += failures.RETRY_SECS + 1
    wikdict.lookup("sourire")
    _wait(wikdict)
    assert wikdict.translations("sournois") == [("astuto", "adj")]
    assert wikdict._cons()[0] is here, "el que ya estaba no se vuelve a abrir"
    n.up = False
    monkeypatch.setattr(wikdict, "_CONS", {})
    wikdict.prepare()                     # everything on disk: nothing to request
    assert n.asked == 2


# ---------- the asbplayer card ----------

def test_the_netflix_card_of_a_verlan_word_has_no_other_verbs_definition(popup, monkeypatch):
    """«vénère» had the definition of vénérer (to venerate) on its card."""
    monkeypatch.setattr(main.wikdict, "lookup", lambda t, limit=6: (
        [("Venerar.", "verb")] if t in ("vénérer", "vénère") else []))
    monkeypatch.setattr(main.translate, "sentence", lambda t: "Me cabrea.")

    def card(**fields):
        note = {"modelName": config.NOTE_TYPE, "tags": [], "fields": {
            "Paraula": "vénère", "Frase": "Ça me vénère.", "ParaulaES": "", "Definicio": "", **fields}}
        with patch("app.main.nlp.selection_info",
                   return_value={"lemma": "vénérer", "pos": "VERB", "separable": ""}):
            return main._enrich_note(note), note["fields"]
    got, f = card()
    assert (f["ParaulaES"], f["Definicio"], got["pos"]) == ("cabreado", "", "ADJ")
    # with the translation already written, neither
    _, f = card(ParaulaES="furioso")
    assert (f["ParaulaES"], f["Definicio"]) == ("furioso", "")

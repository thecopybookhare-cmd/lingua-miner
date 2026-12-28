"""Your level by word lists, like Language Reactor.

The user (24 Dec 2026): "I wouldn't do it that way, just typing in the number;
they give you a list of words and you choose up to which word you feel you know
them all". To show the list, it has to be right: before, «is», «was» and «are»
counted as three words that no subtitle uses (there they are «be»), and in
Catalan «molt» marked «moldre».
"""
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, forms, languages, nlp, spacy_models, vocab, wikdict
from tests.fakebrowser import needs_node, run_page

# word: (lemma according to spaCy, parts of speech in the dictionary)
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
    monkeypatch.setattr(vocab, "_RANK_LISTS", {})
    monkeypatch.setattr("wordfreq.top_n_list", lambda code, n: list(WORDS)[:n])
    monkeypatch.setattr("wordfreq.zipf_frequency", lambda w, code: ZIPF.get(w, 5.0))
    monkeypatch.setattr(nlp, "base_forms", lambda ws: [WORDS[w][0] for w in ws])
    monkeypatch.setattr(wikdict, "categories", lambda ws: {w: CATS[w] for w in ws if w in CATS})
    monkeypatch.setattr(wikdict, "signature", lambda: ["uno"])
    monkeypatch.setattr(forms, "lookup", lambda w: [])
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return monkeypatch


def test_each_word_once_in_its_dictionary_form(words):
    """Numbers, single letters, proper names, what spaCy splits in two and what
    isn't in the dictionary are not words to learn."""
    assert [w for w, _ in vocab.words()] == ["the", "be", "a", "dog", "luire", "home"]
    assert vocab.ranks() == {"the": 1, "be": 2, "a": 3, "dog": 4, "luire": 5, "home": 6}


def test_a_strange_dictionary_form_is_shown_as_it_is_heard(words):
    """In French spaCy says «lui» is «luire»: it is stored that way, but not
    shown."""
    assert dict(vocab.words()) == {"the": "the", "be": "be", "a": "a", "dog": "dog", "luire": "him", "home": "home"}


FRENCH = {
    # form: (spaCy lemma, parts of speech of the form in the dictionary)
    "père": ("pèr", "noun"), "pense": ("pense", ""), "pensais": ("pensai", ""), "sais": ("sai", ""),
    "vais": ("vai", "verb"), "espère": ("espèr", ""), "aime": ("aime", "verb"), "verte": ("verte", ""),
    "paris": ("pari", "name noun"), "commence": ("commence", ""), "gagne": ("gagne", "noun"),
}


def test_french_forms_go_to_their_verb(words):
    """The French model, given the word on its own, invents lemmas («pèr»,
    «vai»). In subtitles those words are «père» and «aller»."""
    verbs = {v: {"verb"} for v in "penser savoir aller espérer aimer commencer gagner".split()}
    cats = {w: set(p.split()) for w, (_, p) in FRENCH.items() if p} | verbs | {"pari": {"noun"}}
    words.setattr(languages, "active_code", lambda: "fr")
    words.setattr("wordfreq.top_n_list", lambda code, n: list(FRENCH))
    words.setattr("wordfreq.zipf_frequency", lambda w, code: {"paris": 5.9, "pari": 4.3}.get(w, 5.0))
    words.setattr(nlp, "base_forms", lambda ws: [FRENCH[w][0] for w in ws])
    words.setattr(wikdict, "categories", lambda ws: {w: cats[w] for w in ws if w in cats})
    # «verte» isn't in the dictionary («vert» is); «París» is a proper name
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
    # «copa» isn't from the verb «copar», and «gracies» is «gràcies» without its
    # accent
    assert listed("ca", {"tenim": "tenir", "copa": "copar", "gràcies": "gràcies", "gracies": "graciar"}) == [
        ("tenir", "tenir"), ("copa", "copa"), ("gràcies", "gràcies")]
    assert listed("de", {"muss": "muss", "weniger": "weniger"}) == [("müssen", "müssen"), ("weniger", "weniger")]


def test_german_nouns_keep_their_capital(words):
    words.setattr(languages, "active_code", lambda: "de")
    assert dict(vocab.words())["home"] == "Home"


def test_without_a_dictionary_nothing_is_thrown_away(words):
    words.setattr(wikdict, "categories", lambda ws: {})
    assert [w for w, _ in vocab.words()] == ["the", "be", "a", "london", "dog", "luire", "xqz", "home"]


def _listed(words, code, top, cats=None):
    """A language's list. top: {form: lemma}; cats: {word: parts of speech}."""
    cats = {w: set(c.split()) for w, c in (cats or {}).items()}
    words.setattr(languages, "active_code", lambda: code)
    words.setattr("wordfreq.top_n_list", lambda c, n: list(top)[:n])
    words.setattr("wordfreq.zipf_frequency", lambda w, c: 5.0)
    words.setattr(nlp, "base_forms", lambda ws: [top[w] for w in ws])
    words.setattr(wikdict, "categories", lambda ws: {w: cats[w] for w in ws if w in cats})
    words.setattr(wikdict, "headwords", lambda: set(cats))
    return vocab._make(code)


def test_a_small_dictionary_does_not_throw_words_away(words):
    """The Italian and Portuguese ones have a few thousand words: one being missing
    doesn't mean it doesn't exist. The proper names they do have, out."""
    top = {w: w for w in "casa gatto roma vedere tavolo forchetta".split()}
    assert [w for w, _ in _listed(words, "it", top, {"casa": "noun", "gatto": "noun", "roma": "name"})] == [
        "casa", "gatto", "vedere", "tavolo", "forchetta"]
    whole = {w: "noun" for w in top if w != "forchetta"} | {"roma": "name"}
    assert [w for w, _ in _listed(words, "it", top, whole)] == ["casa", "gatto", "vedere", "tavolo"]


def test_foreign_words_are_left_out_when_the_dictionary_is_small(words):
    """One in every fifteen words of the Portuguese list was English or Spanish
    («the», «world», «las»): they appear in the texts it is counted from."""
    ranks = {"pt": ["casa", "team", "the", "mano"], "en": ["the", *map(str, range(20)), "team", "casa"],
             "es": ["mano", *map(str, range(30)), "casa"]}
    words.setattr(vocab, "_RATIO", 2)
    small = {"mano": "noun"}
    rows = _listed(words, "pt", {w: w for w in ranks["pt"]}, small)
    assert [w for w, _ in rows] == ["casa", "team", "the", "mano"]          # with the same lists, none is left over
    words.setattr(vocab, "_RANK_LISTS", {c: {w: i for i, w in enumerate(ws, 1)} for c, ws in ranks.items()})
    # «mano» is more common in Spanish, but it is in the dictionary
    assert [w for w, _ in vocab._make("pt")] == ["casa", "team", "mano"]


def test_without_a_dictionary_invented_lemmas_are_left_out(words):
    """The Spanish model says «estado» is from «estadir», which doesn't exist.
    Japanese and Korean always give stems, which wordfreq doesn't have."""
    freq = {"estado": 5.9, "estadir": 0.0, "fue": 6.0, "ser": 6.1, "食べる": 5.0, "食べ": 0.0}
    top = {"estado": "estadir", "fue": "ser"}

    def made(code, top):
        words.setattr(vocab, "_FORMS", len(top))
        rows = _listed(words, code, top)
        words.setattr("wordfreq.zipf_frequency", lambda w, c: freq.get(w, 5.0))
        return [lemma for lemma, _ in vocab._make(code)] or rows
    assert made("es", top) == ["estado", "ser"]
    assert made("ja", {"食べる": "食べ"}) == ["食べ"]


def test_the_list_goes_up_to_c2(words):
    """The user (24 Dec 2026): "it could go up to 10,000 or 15,000, wherever you
    think you can reach as C1, C2 level". It is checked in batches: only the
    forms needed are passed through the model."""
    seen = []
    words.setattr("wordfreq.top_n_list", lambda code, n: [f"w{i}x" for i in range(n)])
    words.setattr(nlp, "base_forms", lambda ws: seen.extend(ws) or list(ws))
    words.setattr(wikdict, "categories", lambda ws: {})
    assert len(vocab.words()) == 15_000 and len(seen) < 30_000


@pytest.mark.parametrize("code, top", [
    ("ko", {"boy": "boy", "사람": "사람", "ㅋ": "ㅋ", "x": "x"}), ("zh", {"now": "now", "的": "的", "问题": "问题"}),
    ("ja", {"dvd": "dvd", "は": "は", "ヮ": "ヮ", "φ": "φ", "人": "人", "カメラ": "カメラ"}),
    ("ru", {"google": "google", "и": "и", "г": "г", "дом": "дом"})])
def test_other_alphabets_keep_only_their_own_words(words, code, top):
    """English words and single letters slip into the Korean, Chinese, Japanese and
    Russian lists."""
    good = {"ko": ["사람"], "zh": ["的", "问题"], "ja": ["は", "人", "カメラ"], "ru": ["и", "дом"]}[code]
    assert [w for w, _ in _listed(words, code, top)] == good


def test_korean_verbs_are_shown_as_in_the_dictionary(words):
    """The model gives the stem («노랗») and it is stored that way; the dictionary
    has «노랗다»."""
    assert _listed(words, "ko", {"노랗": "노랗", "사람": "사람"}, {"노랗다": "adj", "사람": "noun"}) == [
        ("노랗", "노랗다"), ("사람", "사람")]


def test_cantonese_uses_the_characters_of_its_subtitles(words):
    """The frequency list is in simplified and Cantonese subtitles in traditional:
    marking «电梯» was useless. What the dictionary doesn't have («时间») is
    converted character by character, as in the words it does have."""
    top = {w: w for w in ("电梯", "时间", "人")}
    assert _listed(words, "yue", top, {"電梯": "noun", "時候": "noun", "房間": "noun", "人": "noun"}) == [
        ("電梯", "電梯"), ("時間", "時間"), ("人", "人")]
    assert [w for w, _ in _listed(words, "yue", top)] == ["电梯", "时间", "人"]       # no dictionary


def test_the_list_is_kept_and_made_again_when_a_dictionary_arrives(words):
    calls = []
    words.setattr(nlp, "base_forms", lambda ws: calls.append(1) or [WORDS[w][0] for w in ws])
    vocab.words()
    vocab._WORDS.clear()                  # the app was closed and opened again
    assert vocab.ranks()["be"] == 2 and len(calls) == 1
    words.setattr(wikdict, "signature", lambda: ["uno", "dos"])
    vocab.words()
    assert len(calls) == 2


def test_making_the_list_reads_the_settings_once(words):
    """The language was read from disk for every word: 160,000 times."""
    reads = []
    real = config.read_settings
    words.setattr(config, "read_settings", lambda: reads.append(1) or real())
    words.setattr(nlp, "base_forms", lambda ws: [WORDS[w][0] for w in ws if languages.active_code() == "en"])
    vocab.words()
    assert len(reads) < 5
    config.SETTINGS_PATH.write_text(json.dumps({"language": "fr"}), encoding="utf-8")
    assert languages.active_code() == "fr"        # and afterwards looks at it again


def test_the_french_index_is_searched_by_word(monkeypatch):
    """spaCy keeps French's 60,000 words in a list and walks the whole of it for
    every one it analyses."""
    index = {"noun": ["père", "mère"], "verb": ["aller"]}

    class Lemmatizer:
        class lookups:
            has_table = staticmethod(lambda name: name == "lemma_index")
            get_table = staticmethod(lambda name: index)

    class Model:
        pipe_names = ["lemmatizer"]
        get_pipe = staticmethod(lambda name: Lemmatizer)
    monkeypatch.setattr(nlp, "_NLPS", {})
    monkeypatch.setattr(spacy_models, "load", lambda *a, **kw: Model())
    nlp._spacy()
    assert index == {"noun": {"père", "mère"}, "verb": {"aller"}}


def test_a_model_without_that_index_loads_all_the_same(monkeypatch):
    """The Italian, Portuguese, Dutch and German ones learn the lemmas and carry no
    lists: with the French fix they stopped loading."""
    class Model:
        pipe_names = ["lemmatizer"]
        get_pipe = staticmethod(lambda name: object())
    monkeypatch.setattr(nlp, "_NLPS", {})
    monkeypatch.setattr(spacy_models, "load", lambda *a, **kw: Model())
    assert isinstance(nlp._spacy(), Model)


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


class _Parse:
    is_known = True

    def __init__(self, kind, base):
        self.tag, self.normal_form = type("Tag", (), {"POS": kind}), base


# what pymorphy3 says for each word, in order
RUSSIAN = {
    "меня": [("NPRO", "я")], "его": [("ADJF", "его"), ("NPRO", "он")], "были": [("VERB", "быть"), ("NOUN", "быль")],
    "которые": [("ADJF", "который")], "том": [("ADJF", "тот"), ("NOUN", "том")], "стать": [("INFN", "стать")],
    "больше": [("COMP", "большой"), ("ADVB", "больше")], "недостатка": [("NOUN", "недостаток")],
    "неё": [("NPRO", "она")], "всего": [("ADJF", "весь")],
}


@pytest.mark.parametrize("form, pos, lemma", [
    ("Меня", "PRON", "я"), ("его", "PRON", "он"), ("его", "DET", "его"), ("были", "AUX", "быть"),
    ("которые", "PRON", "который"), ("том", "NOUN", "том"), ("том", "PRON", "тот"), ("стать", "VERB", "стать"),
    ("больше", "NUM", "больше"), ("недостатка", "NOUN", "недостаток"), ("неё", "NOUN", "она"),
    ("всего", "ADV", "всего")])
def test_russian_words_the_model_leaves_as_they_are(monkeypatch, form, pos, lemma):
    """spaCy doesn't lemmatise auxiliaries, or pronouns if the case doesn't fit:
    «меня» and «мне» counted as words different from «я»."""
    class Lemmatizer:
        class _morph:
            parse = staticmethod(lambda w: [_Parse(*x) for x in RUSSIAN[w.lower()]])

    class Model:
        pipe_names = ["lemmatizer"]
        get_pipe = staticmethod(lambda name: Lemmatizer)
    monkeypatch.setattr(nlp, "_spacy", lambda: Model())
    monkeypatch.setattr(forms, "lookup", lambda w: [])
    assert nlp._correct(form, form.lower(), pos) == (lemma, pos)
    assert nlp._correct(form, "otro", pos) == ("otro", pos)                 # what it does lemmatise is respected


def test_a_verb_with_its_pronoun_is_the_verb(monkeypatch):
    """The Spanish model says «hablarle» is «hablar él», and the Korean one that
    «있» is «+있»: neither is in the dictionary."""
    monkeypatch.setattr(languages, "profile", lambda: {"wordfreq": "es"})
    assert nlp._head_morpheme("hablar él") == "hablar" and nlp._head_morpheme("ay ") == "ay"
    monkeypatch.setattr(languages, "profile", lambda: {"wordfreq": "ko", "lemma_split": "+"})
    assert nlp._head_morpheme("+있") == "있" and nlp._head_morpheme("영화+를") == "영화"


def test_base_forms_without_a_model(monkeypatch):
    monkeypatch.setattr(nlp, "_spacy", lambda: None)
    monkeypatch.setattr(forms, "lookup", lambda w: [("ser", "VERB")] if w == "és" else [])
    assert nlp.base_forms(["és", "casa", "5"]) == ["ser", "casa", ""]


# ---------- marking how far you get ----------

def _statuses():
    return main.db.word_statuses(main.CON, "en")


def test_it_marks_up_to_there_except_the_ones_you_tapped(words):
    c = TestClient(main.app)
    main.db.set_word_status(main.CON, "dog", "learning", "en")
    main.db.set_word_status(main.CON, "be", "known", "en")
    r = c.post("/api/words/bulk-known", json={"top_n": 5, "skip": ["be", "a", "dog"]}).json()
    # «be» was in known words and you've said no; you are learning «dog»
    assert (r["marked"], sorted(r["lemmas"]), r["forgotten"]) == (2, ["luire", "the"], ["be"])
    assert _statuses() == {"the": "known", "luire": "known", "dog": "learning"}


def test_it_can_be_undone_however_long_it_is(words):
    c = TestClient(main.app)
    many = [f"w{n}" for n in range(15_000)]
    words.setattr(vocab, "words", lambda: [(w, w) for w in many])
    assert c.post("/api/words/bulk-known", json={"top_n": 15_000}).json()["marked"] == 15_000
    assert c.post("/api/words/page-known", json={"lemmas": many, "undo": True}).json()["marked"] == 15_000
    assert _statuses() == {}


def test_the_page_gets_the_words_in_order(words):
    main.db.set_word_status(main.CON, "be", "learning", "en")
    r = TestClient(main.app).get("/api/vocab/words").json()
    assert r == {"language": "en", "words": [["the", "the", ""], ["be", "be", "learning"], ["a", "a", ""],
                                            ["dog", "dog", ""], ["luire", "him", ""], ["home", "home", ""]]}


# ---------- the window ----------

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
    assert second["sum"] == "Según esto, conoces unas 100 palabras de inglés: más o menos un A1."
    assert (second["save"], second["off"]) == ("Marcar 100 como conocidas", False)
    assert (tapped["no"], tapped["next"]) == (["w101"], "Conozco las demás")
    # the one you have tapped doesn't count
    assert third["sum"] == "Según esto, conoces unas 199 palabras de inglés: más o menos un A1."


@needs_node
def test_it_opens_where_you_left_it(tmp_path):
    """You already marked the first 200, except two: you aren't asked about them
    again, and those two remain unknown."""
    known = set(range(1, 201)) - {7, 150}
    now, saved = _window(tmp_path, [
        "await openLevel(); return see();",
        "$('lv-next').onclick(); return LV.skip.size + ' ' + see().save;"], _list(known, learning={7, 201}))
    assert now["range"] == "Palabras 201–300" and now["off"]
    assert now["sum"] == "Según esto, conoces unas 198 palabras de inglés: más o menos un A1."
    assert saved == "1 Marcar 99 como conocidas"          # you are learning number 201


@needs_node
def test_you_can_jump_to_a_later_list_and_the_last_one_ends(tmp_path):
    jump, end = _window(tmp_path, [
        "await openLevel(); levelGo(6); return see();",
        "$('lv-next').onclick(); $('lv-next').onclick(); return { ...see(), hidden: $('lv-next').hidden };"], _list())
    assert (jump["range"], jump["sum"]) == (
        "Palabras 751–1000", "Según esto, conoces unas 750 palabras de inglés: más o menos un A1.")
    assert end["hidden"] and end["sum"] == "Según esto, conoces unas 1200 palabras de inglés: más o menos un A1."
    assert end["save"] == "Marcar 1200 como conocidas"


@needs_node
def test_the_lists_are_grouped_by_level(tmp_path):
    """The user: "wherever you think you can reach as C1, C2 level; research it
    well". The cut-offs come from Milton and Alexiou (2009) up to B2 and from
    Milton (2022) for C1 and C2."""
    groups, b2, c1, c2 = _window(tmp_path, [
        "await openLevel(); return [...$('lv-bands').innerHTML.matchAll(/class=\"lv-name\" data-i=\"(\\d+)\"[^>]*>(\\w+)</g)]"
        ".map((m) => m[2] + ' ' + (lvFrom(+m[1]) + 1));",
        "levelGo(LV.ends.indexOf(5000) + 1); return see();",
        "levelGo(LV.ends.indexOf(8000) + 1); return see();",
        "levelGo(LV.ends.length); return { ...see(), lists: LV.ends.length };"], _list(n=15_000))
    assert groups == ["A1 1", "A2 1501", "B1 2501", "B2 3501", "C1 5001", "C2 8001"]
    assert b2["sum"].endswith("5000 palabras de inglés: más o menos un B2.") and b2["range"] == "Palabras 5001–6000"
    assert c1["sum"].endswith("8000 palabras de inglés: más o menos un C1.")
    assert c2["sum"].endswith("15.000 palabras de inglés: más o menos un C2.") and c2["lists"] == 25


@needs_node
def test_saving_sends_how_far_and_the_ones_you_tapped(tmp_path):
    sent, = _window(tmp_path, [
        "await openLevel(); levelTap('w3'); $('lv-next').onclick(); levelTap('w150');"
        " const real = fetch; let body; globalThis.fetch = (u, o) => { if (String(u).includes('bulk-known')) body = JSON.parse(o.body);"
        "   return real(u, o); };"
        " await levelSave(); return body;"], _list(),
        **{"POST /api/words/bulk-known": {"marked": 99, "lemmas": [], "forgotten": []}})
    assert sent == {"top_n": 100, "skip": ["w3"]}         # number 150 is from the list you haven't gone through


@needs_node
def test_a_list_that_does_not_arrive_says_so(tmp_path):
    seen, = _window(tmp_path, ["await openLevel(); return [$('lv-words').innerHTML, !!$('lv-next').disabled];"],
                    {"error": "x", "error_key": "err.test"})
    assert "No se pudo cargar la lista" in seen[0] and seen[1]


def test_korean_verbs_are_found_by_their_stem(tmp_path, monkeypatch):
    """The model gives the root («모르») and the dictionary has the verb with «다»: the
    popup was left with no definition."""
    db = tmp_path / "ko.sqlite"
    rows = [("모르다", "verb", "to not know"), ("사", "num", "four"), ("사다", "verb", "to buy")]
    wikdict.build_from_lines([json.dumps({"word": w, "pos": p, "senses": [{"glosses": [g]}]}) for w, p, g in rows], db)
    con = sqlite3.connect(db)
    monkeypatch.setattr(wikdict, "_cons", lambda: [con])
    monkeypatch.setattr(languages, "active_code", lambda: "ko")
    assert wikdict.lookup("모르") == [("to not know", "verb")] == wikdict.lookup("모르다")
    assert wikdict.lookup("사") == [("four", "num")]                        # if the word is there, it's that one
    monkeypatch.setattr(languages, "active_code", lambda: "ja")
    assert wikdict.lookup("모르") == []

"""What the app still got wrong in 787 cards already made, in 770 words taken at random
from real videos and in the 320 most used words of four languages (2 January 2027).
The lines here are made up; each one has the same problem as a real one."""
import pytest

import app.main as main
from app import basics, config, counterpart, french_bases, little_words, nlp, spanish, verbforms
from tests.test_idioms import _said
from tests.test_right_sense import look  # noqa: F401

# ---------- the small words ----------

@pytest.mark.parametrize("code, word, lemma, pos, line, mt, senses, want", [
    # the translator, with the word alone, took it for yew trees, and for a venue
    ("ca", "teus", "teu", "PRON", "Estos son los tuyos.", "tejos", ["tuyo"], "tuyos"),
    ("ca", "seu", "seu", "DET", "Su casa es grande.", "sede", ["sede", "suyo"], "su"),
    ("ca", "ens", "jo", "PRON", "Nos conocemos.", "ente", ["yo"], "nos"),
    ("ca", "si", "si", "SCONJ", "Si vienes, llámame.", "sí", ["sí", "si"], "si"),
    ("ca", "vosaltres", "tu", "PRON", "Lo hizo el otro.", "tejos", ["tú"], "vosotros"),
    ("de", "das", "der", "PRON", "Eso es una excepción.", "que", ["que", "el"], "eso"),
    ("de", "dich", "dich", "PRON", "Te quiero.", "a ti", ["a ti"], "te"),
    ("de", "daran", "daran", "ADV", "No creo en eso.", "al lado", ["al lado"], "en eso"),
    ("de", "davor", "davor", "ADV", "Tengo miedo de eso.", "antes", ["antes", "delante"], "de eso"),
])
def test_a_small_word_is_looked_up_by_its_form(look, code, word, lemma, pos, line, mt, senses, want):  # noqa: F811
    assert look(word, pos, line, mt, *senses, lemma=lemma, code=code)[:2] == (want, want)


@pytest.mark.parametrize("code, word, pos, sentence, want", [
    ("fr", "le", "DET", "Le chat dort.", "el"), ("fr", "le", "PRON", "Je le vois.", "lo"),
    ("fr", "en", "PRON", "J'en veux.", "de eso"), ("fr", "en", "ADP", "Il est en France.", ""),
    ("fr", "ton", "NOUN", "Regarde, ton copain arrive.", "tu"), ("fr", "ton", "NOUN", "Baisse d'un ton.", ""),
    ("ca", "els", "DET", "Els nens juguen.", "los"), ("ca", "l’", "PRON", "L’has vist?", "el"),
    ("de", "die", "DET", "Die Katze schläft.", "la"), ("de", "ihr", "PRON", "Ihr seid spät.", "vosotros"),
    ("en", "her", "DET", "That is her car.", "su"), ("en", "her", "PRON", "I saw her.", "la"),
    ("en", "table", "NOUN", "The table.", ""),
])
def test_a_small_word_depends_on_what_it_does(code, word, pos, sentence, want):
    assert (little_words.senses(code, word, pos, sentence) or [""])[0] == want


def test_a_letter_is_not_a_meaning():
    """«compte» said «v»."""
    assert [es for es, _ in main._entries([("v", "n"), ("cuenta", "n"), ("y", "cnjcoo")])] == ["cuenta", "y"]


def test_nobody_believes_the_translator_about_a_small_word_alone(look):  # noqa: F811
    assert look("aucunes", "PRON", "No hay nada.", "tejos", "ninguno", lemma="aucun")[:2] == ("ninguno", "ninguno")


def test_but_if_the_line_says_it_the_popup_marks_what_the_card_has(look):  # noqa: F811
    """The card said «ellos», and the popup highlighted «él»."""
    assert look("zzz", "PRON", "Habla con ellos.", "ellos", "él")[:2] == ("ellos", "ellos")


def test_a_german_der_after_a_comma_is_que(look):  # noqa: F811
    that = look("der", "PRON", "Ese no viene.", "que", "que", "el", code="de", sentence="Der kommt nicht.")
    which = look("der", "PRON", "El hombre que vino.", "que", "que", "el", code="de", sentence="Der Mann, der kam.")
    assert (that[0], which[0]) == ("ese", "que")


@pytest.mark.parametrize("code, word, lemma, sentence, line, want", [
    ("ca", "Va", "anar", "Va. Ja n'hi ha prou.", "Basta ya.", "venga"),
    ("ca", "Val", "valer", "Val, doncs quedem així.", "Vale, pues quedamos así.", "vale"),
    ("fr", "Tiens", "tenir", "Tiens, voilà Paul.", "Aquí está Paul.", "mira"),
    ("fr", "Allez", "aller", "Allez, on y va.", "Vamos.", "vamos"),
    ("de", "Komm", "kommen", "Komm.", "Vamos.", "vamos"),
])
def test_said_on_its_own_it_is_something_else(look, code, word, lemma, sentence, line, want):  # noqa: F811
    assert look(word, "VERB", line, "xyz", "disparate", lemma=lemma, code=code, sentence=sentence)[:2] == (want, want)


def test_in_a_sentence_it_is_the_verb(look):  # noqa: F811
    assert look("va", "VERB", "No va a la escuela.", "ir", "ir", lemma="anar", code="ca", sentence="No va a l'escola.")[0] == "ir"


def test_the_list_of_small_words_is_well_written():
    for (code, section), text in little_words.TEXTS.items():
        lines = text.strip().splitlines()
        words = [line.split(" = ")[0] for line in lines]
        assert all(line.count(" = ") == 1 and line == line.strip() and line.split(" = ")[0].islower() for line in lines), (code, section)
        assert len(set(words)) == len(words), (code, section, sorted(w for w in words if words.count(w) > 1))


# ---------- names ----------

@pytest.mark.parametrize("word, pos, line, mt, senses, sentence, want", [
    ("Carter", "PROPN", "El señor Carter se durmió.", "carretero", ["carretero"], "Mr. Carter fell asleep.", "Carter"),
    ("Gomes", "NOUN", "Yo soy el Gomes.", "goma", ["goma"], "Jo sóc el Gomes.", "Gomes"),
    ("Marc", "PROPN", "El Marco tiene razón.", "marco", [("Marc", "np"), ("marco", "n")], "En Marc té raó.", "Marc"),
    # the line translates it: it is not just a name
    ("Bad", "PROPN", "Es un chico malo.", "baño", ["baño"], "Er ist ein Bad Boy.", "baño"),
    # written the same in both languages, and at the start any word has a capital
    ("Hospital", "NOUN", "Hospital y cárcel.", "hospital", ["hospital"], "Hospital i presó.", "hospital"),
])
def test_somebody_is_not_a_carter(look, word, pos, line, mt, senses, sentence, want):  # noqa: F811
    assert look(word, pos, line, mt, *senses, code="en", sentence=sentence)[:2] == (want, want)


# ---------- as in a dictionary ----------

@pytest.mark.parametrize("word, lemma, pos, line, mt, senses, want", [
    ("sucks", "suck", "VERB", "Esta película apesta.", "Apesta", ["chupar"], "apestar"),
    ("stumbled", "stumble", "VERB", "Ella tropezó.", "tropezó", ["titubear"], "tropezar"),
    ("debts", "debt", "NOUN", "Tengo muchas deudas.", "deudas", ["adeudo"], "deuda"),
    ("Thanks", "thank", "NOUN", "Gracias, hombre.", "Gracias", ["agradecer"], "gracias"),
    ("glasses", "glass", "NOUN", "No veo sin gafas.", "gafas", ["vidrio"], "gafas"),
    ("magnifiques", "magnifique", "ADJ", "Mira lo hermosos que son.", "hermosos", ["magnífico"], "hermoso"),
    ("sotmeses", "sotmetre", "VERB", "Están sometidas a él.", "sometidas", ["someter"], "sometido"),
    ("embarassada", "embarassar", "VERB", "Estoy embarazada.", "embarazada", ["embarazar"], "embarazada"),
])
def test_a_card_says_it_as_a_dictionary_would(look, word, lemma, pos, line, mt, senses, want):  # noqa: F811
    assert look(word, pos, line, mt, *senses, lemma=lemma, code="en")[:2] == (want, want)


@pytest.mark.parametrize("senses, kept", [
    (["pida", "pedir", "preguntar"], ["pedir", "preguntar"]),
    (["agradecidos", "agradecido"], ["agradecido"]),
    (["•", "este"], ["este"]),
    (["vacaciones", "vacación"], ["vacaciones", "vacación"]),      # this plural is the word
    (["ser", "estar"], ["ser", "estar"]),
])
def test_a_sense_that_is_a_form_of_another_is_not_shown(senses, kept):
    config.write_settings({"base_language": "es"})
    assert [es for es, _ in main._entries([(es, "") for es in senses])] == kept


# ---------- what the line can't prove ----------

@pytest.mark.parametrize("word, pos, line, mt, senses, want", [
    ("pudor", "NOUN", "Qué pudor hace aquí.", "pudor", ["mal olor", "pudor"], "mal olor"),      # the line left it as it was
    ("Ai", "INTJ", "Ai, qué pena.", "AI", ["ay", "AI"], "ay"),
    ("truita", "NOUN", "Quiero trucha de patatas.", "trucha", ["tortilla", "trucha"], "tortilla"),
    ("esmorzar", "VERB", "¿Vamos a almorzar?", "almorzar", ["almorzar"], "desayunar"),
    ("Quasi", "ADV", "Cuasi no es.", "cuasi", ["cuasi"], "casi"),
    ("quasi", "ADV", "Cuasi no llego.", "cuasi", ["cuasi"], "casi"),
])
def test_the_usual_slips_of_the_translator_are_not_believed(look, word, pos, line, mt, senses, want):  # noqa: F811
    card, marked, rows = look(word, pos, line, mt, *senses, code="ca")
    assert (card, marked) == (want, want) and {s.lower() for s in senses} <= {r.lower() for r in rows}


@pytest.mark.parametrize("code, sentence, line, said, against", [
    ("fr", "Rassurez-vous, tout va bien.", "No te preocupes, todo está bien.", "preocupes", True),
    ("fr", "Ne t'inquiète pas.", "No te preocupes.", "preocupes", False),
    ("ca", "No pateixis.", "No sufras.", "sufras", False),
    ("en", "Cheer up!", "¡No estés triste!", "triste", True),
    ("en", "Stay. I need you.", "Quédate. No, te necesito.", "necesito", False),      # the «no» is of something else
])
def test_calm_down_is_not_to_worry(code, sentence, line, said, against):
    """«Rassurez-vous» came out as «preocuparse», the opposite."""
    config.write_settings({"language": code, "base_language": "es"})
    assert counterpart.turned_round(sentence, line, said) == against


def test_a_verb_gets_the_verb_of_the_line_and_not_its_noun(look, monkeypatch):  # noqa: F811
    monkeypatch.setattr(counterpart, "find", lambda *a: counterpart.Said([("disminuyen", 3.0)], 0))
    monkeypatch.setattr(counterpart, "readings", lambda *a: [])
    monkeypatch.setattr(counterpart, "_vocabulary", lambda book: {"disminuir": counterpart._VERB, "disminución": counterpart._NOUN})
    got = look("decrease", "VERB", "Las opciones disminuyen.", "xyz", ("disminución", "n"), ("merma", "n"), code="en",
               sentence="The odds decrease.")
    assert got[:2] == ("disminuir", "disminuir")


# ---------- the words themselves ----------

@pytest.mark.parametrize("text, apart", [
    ("Tot bé?Sí, gràcies.", "Tot bé? Sí, gràcies."), ("Què fas?-Res.", "Què fas? - Res."), ("Mira!Ja ve.", "Mira! Ja ve."),
    ("Què ?!", "Què ?!"), ("Eh?", "Eh?"), ("A.B.C.", "A.B.C."),
])
def test_two_lines_in_one_are_two_sentences(text, apart):
    """«bé?Sí» was a single word, and its card said «bien?Sí»."""
    config.write_settings({"language": "ca", "base_language": "es"})
    assert nlp.loosen(text)[0] == apart


@pytest.mark.parametrize("word, sentence, lemma, pos, want", [
    ("Komm", "Komm.", "komm", "NOUN", "kommen"), ("Bleib", "Bleib.", "bleib", "PROPN", "bleiben"),
    ("warst", "Du warst sehr offen.", "warst", "ADV", "sein"), ("wurdet", "Ihr wurdet belohnt.", "wurden", "VERB", "werden"),
    ("klarzukommen", "Ich versuche, allein klarzukommen.", "klarzukommen", "VERB", "klarkommen"),
])
def test_german_verbs_it_did_not_know(word, sentence, lemma, pos, want):
    config.write_settings({"language": "de", "base_language": "es"})
    assert want in verbforms.misread(word, sentence, lemma, pos)


@pytest.mark.parametrize("word, want", [("deudas", "deuda"), ("límites", "límite"), ("luces", "luz"), ("gafas", "gafas"),
                                        ("gracias", "gracias"), ("lunes", "lunes"), ("canciones", "canción")])
def test_one_of_them(word, want):
    assert spanish.one(word) == want


# ---------- the idioms ----------

@pytest.mark.parametrize("line, lemmas, heard", [
    ("No em deixava veure la casa", {"deixava": ("deixar", "VERB"), "veure": ("veure", "VERB")}, False),
    ("Es deixa veure poc", {"deixa": ("deixar", "VERB"), "veure": ("veure", "VERB")}, True),
    ("Em deixo portar per tu", {"deixo": ("deixar", "VERB"), "portar": ("portar", "VERB")}, True),
    ("Et deixes portar massa", {"deixes": ("deixar", "VERB"), "portar": ("portar", "VERB")}, True),
    ("Et deixo portar la maleta", {"deixo": ("deixar", "VERB"), "portar": ("portar", "VERB")}, False),
    ("La paret té un forat", {"té": ("tenir", "VERB"), "forat": ("forat", "NOUN")}, None),
])
def test_to_let_see_is_not_to_let_oneself_be_seen(monkeypatch, line, lemmas, heard):
    found = _said(monkeypatch, "ca", line, **lemmas)
    assert bool({"deixar veure", "deixar portar", "deixar-se veure", "deixar-se portar"} & set(found)) == bool(heard)
    assert "tenir un forat" not in found             # a wall with a hole has no free time


def test_to_shout_a_lot_is_not_to_call(monkeypatch):
    assert "cridar tant" in _said(monkeypatch, "ca", "No cal cridar tant", cridar=("cridar", "VERB"))


def test_a_form_of_the_list_goes_before_its_base(look):  # noqa: F811
    """«La iaia» was «yayo», and «els deures», «deber»."""
    assert look("iaia", "NOUN", "Es ella.", "xyz", "abuelo", lemma="iaio", code="ca")[:2] == ("abuela", "abuela")
    assert look("ganze", "ADJ", "Toda la noche.", "xyz", "muy", lemma="ganz", code="de")[:2] == ("todo", "todo")


# ---------- what was still wrong in the second round ----------

@pytest.mark.parametrize("form", ["vit", "vis"])
def test_on_vit_is_to_live_and_not_to_see(form):
    assert french_bases.correct(form, "voir", "VERB", f"Je {form} ici.", None) == ("vivre", "VERB")


@pytest.mark.parametrize("line, at, want", [
    ("va a atacarnos", 0, "atacar"), ("va a atacarnos", 2, "atacar"), ("tenemos que cerrar", 0, "cerrar"), ("tenemos que cerrar", 2, "cerrar"),
    ("volví a cerrar", 0, "volver a cerrar"),            # «recommencer»
])
def test_going_to_attack_us_is_to_attack(line, at, want):
    """«foncer» was «ir a atacarnos», and «barrer», «tener que cerrar»."""
    config.write_settings({"base_language": "es"})
    known = dict.fromkeys(("atacar", "cerrar"), counterpart._VERB)
    counterpart_vocabulary, counterpart._vocabulary = counterpart._vocabulary, lambda book: known
    try:
        said = counterpart.Said([(w, 3.0 if i == at or w[-1] not in "ae" else .1) for i, w in enumerate(line.split())], at)
        assert counterpart.sense(said, "verb", None) == want
    finally:
        counterpart._vocabulary = counterpart_vocabulary


def test_a_name_no_dictionary_has_stays_too(look):  # noqa: F811
    config.write_settings({"language": "de", "base_language": "es"})
    info = {"lemma": "calvin", "gloss_key": "calvin", "headword": "", "pos": "PROPN", "word_es": "Calvino", "mt": True,
            "sentence": "Zwischen dir und Calvin."}
    assert main._word_senses("Calvin", info, "Entre Calvin y tú.")[1] == "Calvin"


def test_the_same_meaning_is_not_there_twice(look):  # noqa: F811
    """«agraïts»: agradecido, agradecido."""
    assert look("agraïts", "ADJ", "Estamos muy agradecidos.", "agradecidos", "reconocido", "agradecido", lemma="agraït", code="ca")[2].count("agradecido") == 1


def test_slang_does_not_hide_a_word_of_the_list(look, monkeypatch):  # noqa: F811
    config.write_settings({"language": "fr", "base_language": "es"})
    monkeypatch.setattr(main, "_all_senses", lambda sel, info, line: (info.update(slang_first=True, book_first=False), ([("rayarse", "verb")], "rayarse", False))[1])
    assert look("flippant", "VERB", "Este lugar es raro.", "xyz", "rayarse", lemma="flipper")[0] == "espeluznante"


def test_a_doubt_counts_for_the_german_adverbs_too():
    assert basics.doubted("de", "innerlich", "adv") == {"interno"}


# ---------- seen when looking the old cards up again ----------

@pytest.mark.parametrize("code, word, sentence, want", [
    ("ca", "hem", "Hem de conviure tots junts.", "tener que"),
    ("ca", "haurem", "Ens haurem d’espavilar sense ella.", "tener que"),
    ("ca", "has", "Has de no fer-ne cas.", "tener que"),
    ("ca", "hem", "Ja hem sopat.", ""), ("ca", "hem", "Ja n'hem fet de grosses.", ""),
    ("en", "have", "I have to go now.", "tener que"), ("en", "had", "It had to do with you.", "tener que"),
    ("en", "have", "I have two dogs.", ""),
    ("en", "got", "I've got to go.", "tener que"), ("en", "got", "He’s got a car.", "tener"),
    ("en", "got", "She got a letter.", ""), ("en", "got", "I've got used to it.", ""),
])
def test_to_have_to_is_not_to_have(code, word, sentence, want):
    """«Hem de conviure» came out as «tener»."""
    assert (little_words.senses(code, word, "AUX", sentence) or [""])[0] == want


@pytest.mark.parametrize("code, word, lemma, pos, line, senses, want", [
    ("ca", "assembleu", "assemblar", "VERB", "Os parecéis mucho.", ["asemejar"], "parecerse"),
    ("fr", "braquage", "braquage", "NOUN", "Hubo un atraco.", ["robo", "deflexión"], "atraco"),
    ("fr", "braqueurs", "braqueur", "NOUN", "Los atracadores se han ido.", ["alunicero"], "atracador"),
    ("fr", "râle", "râler", "VERB", "Se queja mucho.", ["quejar"], "quejarse"),
])
def test_words_that_were_better_before(look, code, word, lemma, pos, line, senses, want):  # noqa: F811
    assert look(word, pos, line, "xyz", *senses, lemma=lemma, code=code)[0] == want


def test_it_is_necessary_is_one_of_the_senses_of_cal():
    assert ("ser necesario", "verb") in basics.senses("ca", "caldre", "verb")


# ---------- and when looking the random words up again ----------

@pytest.mark.parametrize("word, verb, want", [
    ("dispuestas", True, "dispuesto"), ("abiertos", True, "abierto"), ("cuesta", True, "costar"), ("sometidas", True, "sometido"),
])
def test_a_participle_without_ado(word, verb, want):
    assert spanish.entry(word, verb) == want


def test_a_noun_keeps_its_gender(look):  # noqa: F811
    """«la mamada» came out as «mamado»."""
    assert look("Zzz", "NOUN", "Le dio una llamada.", "llamadas", "timbre", code="de")[0] == "llamada"


@pytest.mark.parametrize("word", ["Laurenz", "Perfect"])
def test_what_was_left_untranslated_keeps_its_capital(look, word):  # noqa: F811
    info = {"lemma": word.lower(), "gloss_key": word.lower(), "pos": "NOUN", "word_es": word, "sentence": f"Mit {word}."}
    look("x", "NOUN", "", "", "gato")             # without dictionaries
    config.write_settings({"language": "de", "base_language": "es"})
    assert main._word_senses(word, info, "Brenda y Laurenz.")[1] == word


def test_to_do_it_again_is_not_what_is_done(look):  # noqa: F811
    """«J'ai recommencé à…», «volví a tener…»: it took «tener»."""
    assert look("recommencé", "VERB", "Volví a tener fe.", "volver", lemma="recommencer", code="fr")[0].startswith("volver a")


@pytest.mark.parametrize("code, word, lemma, pos, line, want", [
    ("de", "klarzukommen", "klarkommen", "VERB", "Para estar sola.", "arreglárselas"),
    ("en", "Boo", "boo", "INTJ", "¡Bu! Aquí estoy.", "bu"),
])
def test_more_words_of_the_list(look, code, word, lemma, pos, line, want):  # noqa: F811
    assert look(word, pos, line, "xyz", "disparate", lemma=lemma, code=code)[0] == want


def test_the_jig_is_up_without_the(monkeypatch):
    assert "jig is up" in _said(monkeypatch, "en", "Jig 's up", jig=("jig", "PROPN"), s=("be", "AUX"))


def test_hem_de_does_not_say_haber_twice(look):  # noqa: F811
    both = [("haber", "vbhaver"), ("haber", "vblex"), "caber"]
    assert look("hem", "AUX", "Tenemos que ir.", "haber", *both, lemma="haver", code="ca", sentence="Hem d'anar-hi.")[2] == ["tener que", "haber de", "haber", "caber"]


def test_percatar_does_not_exist_without_se(look):  # noqa: F811
    assert [es for es, _ in main._entries([("percatar", "vblex"), ("quejar", "vblex"), ("lavar", "vblex"), ("percatarse", "vblex")])] == [
        "percatarse", "quejarse", "lavar"]
    assert look("zzz", "VERB", "No te percatas.", "percatas", "notar", code="fr")[0] == "percatarse"

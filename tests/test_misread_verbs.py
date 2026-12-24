"""Imperatives and irregular verbs that the analyser takes for something else.

«Ferme ta gueule» came out as «firme»; «Mets ton manteau», «plato»; «Halt die
Klappe», «la parada». The parts of speech and lemmas are the ones spaCy gave.
"""
import pytest

from app import config, forms, verbforms

FR = [("Ferme", "Ferme la porte, il y a du vent.", "ferme", "VERB", "fermer"),
      ("Ferme", "Ferme ta gueule !", "ferme", "PROPN", "fermer"),
      ("mets", "Il fait froid, mets ton manteau.", "mets", "NOUN", "mettre"),
      ("Arrête", "Arrête de me casser les pieds.", "arrête", "NOUN", "arrêter"),
      ("Fous", "Fous-moi la paix.", "fou", "NOUN", "foutre"),
      ("Dépêche", "Dépêche-toi, on va rater le bus.", "dépêche", "PROPN", "dépêcher"),
      ("Viens", "Viens ici tout de suite !", "vien", "NOUN", "venir"),
      ("Revenons", "Revenons à nos moutons.", "revenon", "NOUN", "revenir"),
      ("fais", "T'en fais pas, ça va aller.", "fai", "NOUN", "faire"),
      ("fais", "Qu'est-ce que tu fais ce week-end ?", "fai", "NOUN", "faire"),
      ("avais", "J'te l'avais dit.", "avai", "NOUN", "avoir"),
      ("prends", "Tu me prends la tête.", "prend", "NOUN", "prendre"),
      ("cherche", "Attends, je cherche mon téléphone.", "cherche", "VERB", "chercher"),
      ("Attends", "Attends, je cherche mon téléphone.", "attend", "NOUN", "attendre")]
FR_NOT = [("Merde", "Merde, j'ai oublié !", "merde", "NOUN"), ("Place", "Place de la République.", "place", "NOUN"),
          ("ferme", "Il vit dans une ferme.", "ferme", "NOUN"), ("porte", "Ouvre la porte.", "porte", "NOUN"),
          ("part", "Une part de gâteau.", "part", "NOUN"), ("cours", "J'ai un cours ce soir.", "cours", "NOUN"),
          ("Marche", "Marche ou crève.", "marche", "NOUN"), ("manger", "Je veux manger.", "manger", "VERB"),
          ("Bon", "Bon, on y va.", "bon", "ADJ")]
DE = [("Mach", "Mach bitte das Licht aus.", "mach", "PROPN", "ausmachen"), ("Steh", "Steh endlich auf!", "steh", "PROPN", "aufstehen"),
      ("auf", "Steh endlich auf!", "auf", "ADP", "aufstehen"), ("Hör", "Hör auf zu weinen.", "hör", "NOUN", "aufhören"),
      ("Gib", "Gib dem Kind den Ball.", "gib", "NOUN", "geben"), ("Magst", "Magst du Schokoladeneis?", "magst", "ADV", "mögen"),
      ("Weißt", "Weißt du, wie spät es ist?", "weißen", "VERB", "wissen"), ("Lass", "Lass mich in Ruhe!", "lass", "PROPN", "lassen"),
      ("Halt", "Halt die Klappe!", "halt", "NOUN", "halten"), ("Zieh", "Zieh deine Schuhe aus.", "zieh", "NOUN", "ausziehen"),
      ("darfst", "Das darfst du nicht anfassen.", "darfst", "VERB", "dürfen")]
DE_NOT = [("Tag", "Tag der Arbeit.", "tag", "NOUN"), ("Halt", "Der nächste Halt ist hier.", "halt", "NOUN"),
          ("auf", "Das Buch liegt auf dem Tisch.", "auf", "ADP"), ("weiß", "Das Haus ist weiß.", "weiß", "ADJ"),
          ("Ende", "Ende gut, alles gut.", "ende", "NOUN"), ("kommt", "Er kommt morgen.", "kommen", "VERB")]
CA_FORMS = {"posa": [("posar", "VERB")], "truca": [("truca", "NOUN"), ("trucar", "VERB")], "estimo": [("estimar", "VERB")],
            "tens": [("tens", "ADJ"), ("tenir", "VERB")], "vols": [("vol", "NOUN"), ("voler", "VERB")],
            "compra": [("compra", "NOUN"), ("comprar", "VERB")], "fes": [("fer", "VERB")]}
CA = [("Posa", "Posa't la jaqueta, que fa fred.", "posa", "PROPN", "posar"), ("Truca", "Truca'm quan arribis.", "truca", "PROPN", "trucar"),
      ("estimo", "T'estimo molt.", "estimar", "PROPN", "estimar"), ("tens", "Potser tens raó.", "tens", "ADJ", "tenir"),
      ("vols", "Què vols per sopar?", "vol", "NOUN", "voler"), ("Fes", "Fes el favor de callar.", "fes", "PROPN", "fer")]
CA_NOT = [("vols", "Els vols surten tard.", "vol", "NOUN"), ("compra", "Fem la compra.", "compra", "NOUN"),
          ("Posa", "He vist la Posa.", "posa", "PROPN")]


@pytest.fixture
def lang(monkeypatch):
    monkeypatch.setattr(forms, "lookup", lambda w: CA_FORMS.get(w.lower(), []))
    return lambda code: config.write_settings({"language": code, "base_language": "es"})


@pytest.mark.parametrize("code, word, line, lemma, pos, verb",
                         [("fr", *x) for x in FR] + [("de", *x) for x in DE] + [("ca", *x) for x in CA])
def test_it_is_a_verb(lang, code, word, line, lemma, pos, verb):
    lang(code)
    found = [v for v in verbforms.misread(word, line, lemma, pos) if v.endswith(("r", "re", "n"))]
    assert verb in found and found.index(verb) < 3


@pytest.mark.parametrize("code, word, line, lemma, pos",
                         [("fr", *x) for x in FR_NOT] + [("de", *x) for x in DE_NOT] + [("ca", *x) for x in CA_NOT])
def test_it_is_not(lang, code, word, line, lemma, pos):
    lang(code)
    assert verbforms.misread(word, line, lemma, pos) == []


def test_other_languages_are_left_alone(lang):
    lang("en")
    assert verbforms.misread("Run", "Run!", "run", "NOUN") == []


def test_some_forms_are_nothing_else(lang):
    """"Què vols per sopar?" came out as «¿Qué vuelos…?»: the line can't decide."""
    lang("ca")
    assert verbforms.sure("vols") and not verbforms.sure("compra")
    lang("fr")
    assert verbforms.sure("mets") and not verbforms.sure("cours") and not verbforms.sure("ferme")

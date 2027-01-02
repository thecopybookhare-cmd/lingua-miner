"""The base of each Catalan word, when the dictionary of forms has several.

It took the first one in the dictionary: «cas» was the plural of «ca» (dog), «penses» the
noun «pensa» and «voleu», «volar»."""
import pytest

from app import catalan_bases, forms, nlp

DICTIONARY = """
cas ca2 NCFP000
cas cas1 NCMS000
cas casar VMIP1S0B
cas cassar VMIP1S0B
ca ca2 NCFS000
nit nit1 NCFS000
nit nit2 NCMS000
nits nit1 NCFP000
seus seu DP3MP0
seus seu NCFP000
seus seure VMIP2S00
penses pensa NCFP000
penses pensar VMIP2S00
pensa pensa NCFS000
pensa pensar VMIP3S00
voleu volar VMIP2P00
voleu voler VMIP2P00
venen vendre VMIP3P00
venen venir VMIP3P00
venguis vendre VMSP2S0Y
venguis venir VMSP2S0B
obre obrar VMIP1S0V
obre obrir VMIP3S00
haig hajar VMIP1S0B
haig haver VAIP1S00
pots poder VMIP2S00
pots pot NCMP000
pot poder VMIP3S00
pot pot NCMS000
pintada pintada NCFS000
pintada pintar VMP00SF0
fot fot I
fot fot NCMS000
fot fotre VMIP3S00
bandera bander NCFS000
banderes bander NCFP000
bander bander NCMS000
nena nen NCFS000
nen nen NCMS000
fotre fotre VMN00000
moure moure VMN00000
rotllo rotllo NCMS000
soc ser VMIP1S00
soc soc1 NCMS000
mentida mentida NCFS000
mentida mentir VMP00SF0
diferents diferent AQ0CP0
diferents diferents DI0CP0
estat estat NCMS000
estat estar VMP00SM0
merda merda NCFS000
estic estar VMIP1S00
estic estic NCMS000
dit dir VMP00SM0
dit dit NCMS000
pesat pesar VMP00SM0
pesat pesat AQ0MS0
vestit vestir VMP00SM0
vestit vestit NCMS000
que que CS
que que PR0CN000
vols voler VMIP2S00
vols vol NCMP000
vol vol NCMS000
vol voler VMIP3S00
saps saber VMIP2S00
saps sap NCMP000
sap saber VMIP3S00
tens tenir VMIP2S00
tens tens AQ0MS0
dones donar VMIP2S00
dones dona NCFP000
dona dona NCFS000
dona donar VMIP3S00
passes passar VMIP2S00
passes passa NCFP000
passa passa NCFS000
passa passar VMIP3S00
portes portar VMIP2S00
portes porta NCFP000
porta porta NCFS000
porta portar VMIP3S00
notes nota NCFP000
notes notar VMIP2S00
nota nota NCFS000
nota notar VMIP3S00
fons fondre VMIP2S00
fons fons NCMN000
persones persona NCFP000
persones personar VMIP2S00
vas anar VMIP2S00
estimo estimar VMIP1S00
mola molar VMIP3S00
mola mola NCFS000
boja boja NCFS000
boja boig AQ0FS0
fotre fotre NCMS000
faig fer VMIP1S00
faig faig NCMS000
escolta escoltar VMM02S00
escolta escolta1 NCCS000
vas vas NCMS000
"""
COMMON = {"cas": 5.7, "ca": 4.9, "nit": 5.6, "seu": 6.4, "seure": 4.1, "pensar": 5.0, "pensa": 4.9, "voler": 5.2, "volar": 4.3, "venir": 5.2, "vendre": 4.6,
          "obrir": 4.8, "obrar": 3.6, "haver": 5.7, "hajar": 0.0, "poder": 5.9, "pot": 6.1, "pintar": 4.0, "pintada": 3.9,
          "fotre": 4.2, "fot": 4.0, "bandera": 4.9, "bander": 1.1, "nen": 4.9, "nena": 4.7, "pijo": 2.9, "pijos": 2.6, "raro": 2.9,
          "vol": 5.7, "saber": 5.4, "sap": 5.2, "tenir": 5.8, "tens": 4.8, "donar": 5.7, "dona": 5.6, "passar": 5.5,
          "passa": 5.4, "portar": 5.2, "porta": 5.4, "nota": 4.9, "notar": 4.0, "fondre": 3.3, "fons": 4.7, "persona": 5.4,
          "personar": 1.9, "anar": 5.7, "fer": 6.4, "faig": 5.0, "escoltar": 5.0, "escolta": 4.5, "estimar": 4.4, "vas": 4.9,
          "ser": 6.5, "estar": 5.9, "estic": 5.2, "dir": 6.0, "dit": 5.4, "vestir": 4.3, "pesar": 4.9, "pesat": 4.2, "vestit": 4.6, "soc": 5.2, "mentida": 4.5, "mentir": 4.3, "diferent": 5.3, "diferents": 5.2}


@pytest.fixture
def ca(monkeypatch, tmp_path):
    db = tmp_path / "forms.sqlite"
    forms.build(DICTIONARY.strip(), db)
    import sqlite3
    con = sqlite3.connect(str(db))
    monkeypatch.setattr(forms, "_con", lambda: con)
    monkeypatch.setattr(nlp, "zipf", lambda w: COMMON.get(w, 0.0))
    yield monkeypatch
    con.close()


@pytest.mark.parametrize("form, lemma, pos, base", [
    ("cas", "cas", "NOUN", "cas"),                # and not «ca»: a dog
    ("nit", "nit", "NOUN", "nit"),
    ("penses", "pens", "ADJ", "pensar"),          # the analyser had no idea
    ("Voleu", "voleu", "PROPN", "voler"),
    ("venen", "venar", "VERB", "venir"),          # both are verbs: the common one
    ("venen", "vendre", "VERB", "vendre"),        # the analyser does know
    ("venguis", "venguar", "VERB", "vendre"),     # «vengui» is «venir» only in the Balearics
    ("obre", "obre", "PROPN", "obrir"), ("haig", "haigar", "VERB", "haver"),
    ("pots", "pots", "PROPN", "poder"),           # «pot» is so common because of «poder»
    ("fot", "fot", "VERB", "fotre"),
    ("estic", "estic", "ADJ", "estar"), ("dit", "dit", "ADJ", "dir"), ("dit", "dit", "NOUN", "dit"),
    ("Soc", "soc", "PROPN", "ser"),               # not the clog
    ("mentida", "mentit", "ADJ", "mentida"), ("diferents", "diferent", "DET", "diferent"),
])
def test_the_base_of_a_form_with_several(ca, form, lemma, pos, base):
    assert catalan_bases.plain(nlp._correct(form, lemma, pos)[0]) == base


@pytest.mark.parametrize("form, pos, now", [
    ("que", "SCONJ", "SCONJ"), ("Estat", "PROPN", "PROPN"),      # the dictionary has no such categories
    ("vestit", "ADJ", "ADJ"),                                    # «dressed»: the dictionary has the verb
    ("pesat", "NOUN", "ADJ"),                                    # «és un pesat» is not «pesar»
    ("merda", "ADJ", "NOUN"),                                    # it can only be a noun
])
def test_the_category_of_a_word_that_is_its_own_base(ca, form, pos, now):
    assert nlp._correct(form, form.lower(), pos) == (form.lower(), now)


def test_after_an_article_it_is_the_noun(ca):
    assert nlp._correct("pintada", "pintat", "ADJ", before="la") == ("pintada", "NOUN")
    assert nlp._correct("pintada", "pintat", "ADJ", before="està") == ("pintar", "VERB")
    assert nlp._correct("pots", "pots", "PROPN", before="els") == ("poder", "VERB")       # «els pots agafar»
    assert nlp._correct("pots", "pots", "PROPN", before="uns") == ("pot", "NOUN")


@pytest.mark.parametrize("form, base", [("bandera", "bandera"), ("banderes", "bandera"), ("nena", "nen"), ("bander", "bander")])
def test_a_flag_is_not_the_feminine_of_anything(ca, form, base):
    """The dictionary has «bandera» under «bander», which nobody says."""
    assert nlp._correct(form, "x", "NOUN")[0] == base


@pytest.mark.parametrize("form, lemma, pos, base", [
    ("raro", "rarar", "VERB", "raro"), ("pijos", "piig", "NOUN", "pijo"), ("zombis", "zombi", "NOUN", "zombi"),
    ("moure'", "moure'", "VERB", "moure"), ("digue'", "digue", "VERB", "dir"), ("coneixe'", "coneixe'", "VERB", "conèixer"),
])
def test_a_word_the_dictionary_does_not_have(ca, form, lemma, pos, base):
    """spaCy makes up an infinitive: «rarar». Better the word as it is."""
    assert nlp._correct(form, lemma, pos)[0] == base


def test_the_dictionary_gives_no_regional_homograph(ca):
    assert [lemma for lemma, _ in forms.lookup("obre")] == ["obrir"]
    assert ("casar", "VERB") not in forms.lookup("cas")


@pytest.mark.parametrize("before, form, after, base", [
    ("què", "vols", "fer", "voler"), ("", "Vols", "venir", "voler"), ("ho", "saps", "?", "saber"), ("la", "saps", "?", "saber"),
    ("que", "tens", "?", "tenir"), ("et", "passes", "el", "passar"), ("hi", "portes", "?", "portar"), ("ho", "notes", "?", "notar"),
    ("les", "passes", "de", "passa"), ("les", "dones", "i", "dona"), ("", "dones", "i", "dona"), ("dues", "portes", "", "porta"),
    ("bones", "notes", "", "nota"), ("el", "fons", "del", "fons"), ("no", "persones", "", "persona"),
])
def test_what_is_said_to_you_is_a_verb(ca, before, form, after, base):
    """The analyser, trained with the news, hadn't seen anybody say «tu»: every «vols» of
    the subtitles was a noun, the flights."""
    assert nlp._correct(form, form.lower(), "NOUN", before=before, after=after)[0] == base


@pytest.mark.parametrize("before, after, expected", [
    ("em", "dir", ("anar", "AUX")), ("el", "veure", ("anar", "AUX")), ("el", "veure'l", ("anar", "AUX")),
    ("on", "?", ("anar", "VERB")), ("un", "d'", ("vas", "NOUN")), ("el", "d'", ("vas", "NOUN")),
])
def test_the_glass_and_the_past(ca, before, after, expected):
    assert nlp._correct("vas", "vas", "NOUN", before=before, after=after) == expected


def test_a_name_in_the_middle_of_a_line_is_left_alone(ca):
    assert nlp._correct("Portes", "portes", "PROPN", before="senyor")[1] == "PROPN"
    assert nlp._correct("Voleu", "voleu", "PROPN", before="senyor") == ("voleu", "PROPN")
    assert nlp._correct("Nits", "nits", "PROPN", before="les") == ("nit1", "NOUN")


@pytest.mark.parametrize("before, form, pos, expected", [
    ("t'", "estimo", "PROPN", ("estimar", "VERB")),              # it knew the base, and called it a name
    ("com", "soc", "NOUN", ("ser", "VERB")), ("un", "soc", "NOUN", ("soc1", "NOUN")),
    ("la", "faig", "NOUN", ("fer", "VERB")), ("el", "faig", "NOUN", ("fer", "VERB")), ("un", "faig", "NOUN", ("faig", "NOUN")),
    ("com", "mola", "PROPN", ("molar", "VERB")), ("vas", "fotre", "PROPN", ("fotre", "VERB")),
    ("està", "boja", "PROPN", ("boig", "ADJ")), ("el seu", "soc", "NOUN", ("ser", "VERB")), ("seu", "soc", "NOUN", ("soc1", "NOUN")),
    ("tu", "escolta", "NOUN", ("escoltar", "VERB")), ("l'", "escolta", "NOUN", ("escolta1", "NOUN")),
])
def test_verbs_it_took_for_something_else(ca, before, form, pos, expected):
    lemma = "estimar" if form == "estimo" else form
    assert nlp._correct(form, lemma, pos, before=before) == expected


def test_els_seus_is_not_to_sit_down(ca):
    assert nlp._correct("seus", "seu", "DET", before="els") == ("seu", "DET")

"""Cards already made, looked up again (app/old_cards.py): which ones say something else
today, and which of those are safe to change."""
import pytest

from app import old_cards

NOUN, ADJ, VERB = 1, 2, 4
SPANISH = {**dict.fromkeys("vaso vuelo pelea puerta golpe vez moneda lema desayuno chico barra niño gemelo libra puerto "
                           "hambre miedo perra pereza agujero hueco llamada".split(), NOUN),
           **dict.fromkeys("bueno loco vacío lleno brusco rápido libre caliente".split(), ADJ),
           **dict.fromkeys("ir saber querer hacer volar pelear convenir caer llamar sacar decir almorzar encontrar librar "
                           "detener parar poner barrer tener estar encender echar dar darse morir cansar".split(), VERB)}


@pytest.mark.parametrize("old, new", [
    ("sabe", "saber"), ("haga", "hacer"), ("convenga", "convenir"), ("cansado", "cansar"),       # conjugated
    ("gemelas", "gemelo"), ("veces", "vez"), ("vacías", "vacío"), ("buen", "bueno"),             # plural, feminine
    ("Volar", "volar"), ("la pelea", "pelea"), ("pelea.", "pelea"), ("dar cuenta", "darse cuenta"),
    ("loco", "loco, chalado"), ("chalado, loco", "loco"), ("rápidamente", "rápido"),             # one more synonym
    ("el vaso", "das Glas — el vaso"), ("das Glas — el vaso", "vaso"),                           # the dictionary form
    ("Peleas", "pelear"), ("llamada", "llamar"), ("hambre", "morirse de hambre"),
    ("lleno", "llenó"), ("vaso (de agua)", "vaso"),
])
def test_only_another_form_of_the_same(old, new):
    assert old_cards.same(old, new, SPANISH) and old_cards.same(new, old, SPANISH)


@pytest.mark.parametrize("old, new", [
    ("vaso", "ir"), ("vuelos", "querer"), ("moneda", "lema"), ("perra", "pereza"),
    ("libras", "libre"), ("dar", "dar cuenta"), ("hacer", "hacer falta"), ("niño", "niñera"), ("", "ir"), ("ir", ""),
    ("puerta", "puerto"), ("de", "de golpe"),
])
def test_another_meaning(old, new):
    assert not old_cards.same(old, new, SPANISH) and not old_cards.same(new, old, SPANISH)


def _card(old, **more):
    return {"paraula": "vas", "lema": "anar", "paraula_es": old, "kind": "word", "definicio": "", "pos": "VERB", **more}


def _today(says, line="", senses=(), **more):
    return {"says": says, "word": says, "expression": False, "senses": list(senses), "line": line, **more}


def _found(old, today, **more):
    return old_cards.compare(_card(old, **more), today, SPANISH)


def test_a_false_meaning_is_ticked():
    row = _found("vaso", _today("ir", "Te vas mañana.", ["ir", "andar"]))
    assert row == {"what": "paraula_es", "old": "vaso", "new": "ir", "sure": True}


def test_a_change_of_form_is_not_shown():
    assert _found("vas", _today("ir", "Te vas mañana.", ["ir"])) is None
    assert _found("ir, marcharse", _today("ir", "", ["ir"])) is None


def test_it_is_not_ticked_if_the_word_can_mean_that():
    """«golpe» and «vez»: both of «cop»."""
    assert _found("golpe", _today("vez", "Cada vez más.", ["vez", "golpe"]))["sure"] is False


def test_it_is_not_ticked_if_nothing_backs_the_new_one():
    """«esmorzar»: the dictionary says «almorzar», the card «desayuno», and the line neither."""
    assert _found("desayuno", _today("almorzar", "A las nueve, amorzas.", ["almorzar"]))["sure"] is False


def test_what_is_not_even_spanish_is_ticked():
    for line in ("", "Me estás xafando."):        # the line repeats what couldn't be translated
        assert _found("xafar", _today("parar", line, ["parar"]))["sure"] is True


def test_a_rare_word_is_still_spanish():
    """«retractar» isn't in these dictionaries, nor «retractada» in any list."""
    assert _found("retractada", _today("cantar la palinodia", "", ["cantar la palinodia"]))["sure"] is False


def test_what_the_line_says_is_left_alone():
    """The card agrees with its own sentence: today's word isn't any better."""
    assert _found("vosotros", _today("tú", "Vosotros sois así, y tú no.", ["tú"])) is None


def test_an_expression_goes_in_with_its_name():
    row = _found("encontraremos", _today("trobar a faltar — echar de menos", "Te echaremos de menos.", ["encontrar"],
                                         word="encontrar", expression=True))
    assert row["new"] == "trobar a faltar — echar de menos" and row["sure"] is False
    # the word, as it is in it, was already right
    assert _found("tenga", _today("tenir clar — tener claro", "Cuando tenga claro el tema.", ["tener"],
                                  word="tener", expression=True)) is None


def test_nothing_to_say_today():
    assert _found("vaso", _today("", "", [])) is None
    assert _found("", _today("ir", "", ["ir"])) is None


def test_it_never_puts_back_the_word_itself():
    """The translator returned it untranslated, and no dictionary has it."""
    assert _found("vaso", _today("vas", "", [])) is None
    assert _found("vaso", _today("Anar", "", [])) is None


def test_a_card_made_in_english_is_another_matter():
    """Whoever changed the base language has cards that say «waves»: they aren't wrong."""
    assert old_cards.in_spanish({"paraula_es": "olas", "frase_es": "Miedo a las olas."})
    assert old_cards.in_spanish({"paraula_es": "xafar", "frase_es": "No me agobies, hombre."})
    assert not old_cards.in_spanish({"paraula_es": "waves", "frase_es": "Afraid of the waves."})
    assert not old_cards.in_spanish({"paraula_es": "waves", "frase_es": ""})


# ---------- cards with a definition instead of translations ----------

def test_which_cards_have_a_definition():
    card = _card("", definicio="Recipient petit.", frase_es="")
    assert old_cards.is_definition(card)
    assert old_cards.is_definition({**card, "lema": "Handschuh", "paraula_es": "der Handschuh"})
    assert not old_cards.is_definition({**card, "paraula_es": "vaso"})
    assert not old_cards.is_definition({**card, "paraula_es": "ir", "frase_es": "Te vas."})
    assert not old_cards.is_definition({**card, "definicio": ""})


def _defined(old, new, key="anar", pos="VERB", **card):
    return old_cards.compare_definition(
        {**_card("", definicio=old, frase_es="", lema="vas", pos="NOUN"), **card}, {"definition": new, "key": key, "pos": pos})


def test_a_definition_of_another_word_is_shown_but_never_ticked():
    row = _defined("Recipient petit.<br>Conducte d&#x27;una planta.", "Moure's d'un lloc a un altre.")
    assert row == {"what": "definicio", "old": "Recipient petit.<br>Conducte d&#x27;una planta.",
                   "was": "Recipient petit.\nConducte d'una planta.", "new": "Moure's d'un lloc a un altre.", "sure": False}


def test_a_definition_that_only_changed_its_words_is_not_shown():
    assert _defined("Recipient petit.", "Recipient de vidre.", key="vas", pos="NOUN") is None      # the same word
    assert _defined("Recipient petit.<br>Moure's.", "Moure's.\nFer via.") is None                  # one is still there
    assert _defined("Recipient petit.", "") is None


# ---------- in Anki ----------

def _put(value, old, new, others=(), what="paraula_es"):
    return old_cards.put(value, old, new, what, list(others))


def test_the_old_meaning_makes_way_for_the_new():
    assert _put("vaso", "vaso", "ir") == "ir"
    assert _put(" vaso ", "vaso", "ir") == "ir"
    assert _put("sal &amp; pimienta", "sal & pimienta", "a < b") == "a &lt; b"
    assert _put("sal & pimienta", "sal & pimienta", "ir") == "ir"                   # before, it went in as it was
    assert _put("cami\u0301", "cam\u00ed", "ir") == "ir"                            # Anki keeps the accents joined


@pytest.mark.parametrize("value", ["", "vaso, copa", "<b>vaso</b>", "vaso<br>mi nota", "Vaso", "ir"])
def test_what_was_edited_stays(value):
    assert _put(value, "vaso", "ir") is None


def test_in_a_shared_field_only_the_meaning_changes():
    value = 'Te vas.<br>vaso<br>mi nota: el vaso<br><img src="x.jpg">'
    assert _put(value, "vaso", "ir", ["Te vas."]) == 'Te vas.<br>ir<br>mi nota: el vaso<br><img src="x.jpg">'
    assert _put("vaso<br/>Te vas.", "vaso", "ir", [""]) == "ir<br/>Te vas."
    # nobody knows which of the two it is
    assert _put("vaso<br>vaso", "vaso", "ir", ["Te vas."]) is None
    assert _put("Te vas.<br>vaso", "vaso", "ir", ["vaso"]) is None
    assert _put("Te vas.<br>el vaso", "vaso", "ir", ["Te vas."]) is None


def test_a_definition_of_several_lines():
    old, new = "Recipient.<br>Conducte d&#x27;aigua.", "Anar.<br>Fer via."
    assert _put(old, old, new, what="definicio") == new
    assert _put("Recipient.<br>Conducte d'aigua.", old, new, what="definicio") == new      # Anki's editor writes it like that
    assert _put(f"vas<br>{old}<br>nota", old, new, ["vas"], what="definicio") == f"vas<br>{new}<br>nota"
    assert _put("vas<br>Recipient.<br>nota", old, new, ["vas"], what="definicio") is None


@pytest.mark.parametrize("a, b", [("cada uno", "cada cual"), ("todavía", "aún"), ("comenzar", "empezar")])
def test_two_ways_of_saying_it_are_not_a_change(a, b):
    assert old_cards.same(a, b, {}) and old_cards.same(b, a, {})

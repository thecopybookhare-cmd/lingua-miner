"""The design of the cards in Anki: the app only replaces what it wrote itself.

Whoever changed the front, the back or the styling of the note type (Cards…, in
Anki) lost it with the next card, or just by opening a video with Anki running.
"""
import importlib.util
import itertools
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import anki, anki_designs, config, failures, main
from tests import fakebrowser

ROOT = Path(__file__).resolve().parent.parent

# What two earlier versions left in Anki, as they wrote it: July 2026 (the first
# one, when the app was CatalàMiner) and November 2026 (listening, no examples).
FIRST_CSS = """.card { font-family: -apple-system, sans-serif; font-size: 22px;
text-align: center; color: #222; background: #fdfdfd; }
.front { font-size: 34px; font-weight: 700; }
.frase { margin-top: 12px; } .es { color: #666; font-size: 18px; }
.font { color: #999; font-size: 13px; margin-top: 10px; }
img { max-width: 90%; border-radius: 8px; margin-top: 10px; }"""
FIRST = ('<div class="front">{{Paraula}}</div>', """{{FrontSide}}<hr id=answer>
<div class="es">{{ParaulaES}}</div>
<div class="frase">{{Frase}}</div>
<div class="es">{{FraseES}}</div>
{{Imatge}}<br>{{Audio}}
<div class="font">{{Font}} · {{Freq}}</div>""")
NOVEMBER = ("{{Imatge}}<br>{{Audio}}", """{{FrontSide}}<hr id=answer>
<div class="front">{{Paraula}}</div>
<div class="frase">{{Frase}}</div>
<div class="es">{{ParaulaES}}</div>
<div class="es">{{FraseES}}</div>
{{#Definicio}}<div class="def">{{Definicio}}</div>{{/Definicio}}
<div class="font">{{Font}} · {{Freq}}</div>""")

MINE = ("<h1>{{Paraula}}</h1>{{Audio}}", "{{FrontSide}}<p>{{FraseES}}</p>")
MY_CSS = ".card { background: black; color: gold; }"


class FakeAnki:
    """A note type that keeps what is written to it."""

    def __init__(self, cards=None, css=None, *, model="LinguaMiner", fields=None, card="Card 1"):
        self.model, self.card = model, card
        self.fields = list(config.NOTE_FIELDS if fields is None else fields)
        self.front, self.back = cards or anki.templates()
        self.css = anki.CARD_CSS if css is None else css
        self.editing = False          # an edit window open: Anki rejects the writes
        self.writes, self.notes = [], []

    def invoke(self, action, **p):
        if action.startswith("updateModel") or action in ("createModel", "modelFieldAdd"):
            if self.editing:
                raise anki.AnkiError("Close the affected editor windows")
            self.writes.append(action)
        if action == "modelNames":
            return [self.model] if self.model else ["Basic"]
        if action == "createModel":
            self.model, self.css, self.fields = p["modelName"], p["css"], p["inOrderFields"]
            self.front, self.back = p["cardTemplates"][0]["Front"], p["cardTemplates"][0]["Back"]
        if action == "modelFieldNames":
            return list(self.fields)
        if action == "modelFieldAdd":
            self.fields.append(p["fieldName"])
        if action == "modelTemplates":
            return {self.card: {"Front": self.front, "Back": self.back}}
        if action == "updateModelTemplates":
            new = p["model"]["templates"].get(self.card)      # any other name is ignored
            if new:
                self.front, self.back = new["Front"], new["Back"]
        if action == "modelStyling":
            return {"css": self.css}
        if action == "updateModelStyling":
            self.css = p["model"]["css"]
        if action == "deckNames":
            return ["D"]
        if action == "addNote":
            self.notes.append(p["note"])
            return 1000 + len(self.notes)

    @property
    def cards(self):
        return self.front, self.back


@pytest.fixture
def note_type(monkeypatch):
    failures.reset()
    monkeypatch.setattr(anki, "is_up", lambda *a: True)

    def make(*a, **k):
        fake = FakeAnki(*a, **k)
        monkeypatch.setattr(anki, "invoke", fake.invoke)
        return fake
    yield make
    failures.reset()


CARD = {"paraula": "gos", "paraula_es": "perro", "frase": "El gos", "frase_es": "El perro"}


# ---------- theirs stays ----------

def test_a_design_changed_in_anki_stays_and_the_cards_keep_arriving(note_type):
    a = note_type(MINE, MY_CSS)
    assert anki.send_card(CARD, "D") == 1001
    assert anki.send_card(CARD, "D", "listening") == 1002
    assert (a.cards, a.css) == (MINE, MY_CSS)
    assert a.writes == [] and len(a.notes) == 2
    assert not failures.active(), "it isn't a failure"


@pytest.mark.parametrize("side", [0, 1])
def test_changing_one_side_is_enough(note_type, side):
    cards = list(anki.templates())
    cards[side] = cards[side].replace("Paraula", "Lema") + "<p>mine</p>"
    a = note_type(tuple(cards))
    anki.ensure_note_type()
    assert a.cards == tuple(cards)


def test_own_styling_does_not_stop_the_new_front_and_back(note_type):
    a = note_type(FIRST, MY_CSS)
    anki.ensure_note_type("listening")
    assert a.cards == anki.templates("listening")
    assert a.css == MY_CSS


def test_own_front_and_back_do_not_stop_the_new_styling(note_type):
    a = note_type(MINE, FIRST_CSS)
    anki.ensure_note_type()
    assert a.cards == MINE
    assert a.css == anki.CARD_CSS


def test_a_missing_field_is_added_to_an_own_design_too(note_type):
    a = note_type(MINE, MY_CSS, fields=config.NOTE_FIELDS[:8])
    anki.ensure_note_type()
    assert a.fields == config.NOTE_FIELDS
    assert (a.cards, a.css) == (MINE, MY_CSS)


# ---------- ours is updated ----------

@pytest.mark.parametrize("cards", [FIRST, NOVEMBER])
@pytest.mark.parametrize("model", ["LinguaMiner", "CatalaMiner"])
def test_the_design_of_an_earlier_version_is_updated(note_type, cards, model):
    a = note_type(cards, FIRST_CSS, model=model, fields=config.NOTE_FIELDS[:8])
    assert anki.ensure_note_type() == model
    assert (a.cards, a.css) == (anki.templates(), anki.CARD_CSS)


def test_spaces_and_line_endings_changed_on_the_way_do_not_make_it_theirs(note_type):
    def touched(text):
        return text.replace("\n", "  \r\n") + "\r\n"
    a = note_type(tuple(map(touched, FIRST)), touched(FIRST_CSS))
    anki.ensure_note_type()
    assert (a.cards, a.css) == (anki.templates(), anki.CARD_CSS)


def test_the_current_design_with_other_line_endings_is_not_written_again(note_type):
    """This runs before every card, and with an edit window open Anki rejects it."""
    a = note_type(tuple(t.replace("\n", "\r\n") for t in anki.templates()),
                  anki.CARD_CSS.replace("\n", "\r\n"))
    anki.ensure_note_type()
    assert a.writes == []


def test_what_the_app_wrote_is_remembered(note_type, monkeypatch):
    """A design that isn't in the table (a newer version wrote it and the person went
    back to this one) is known by what was written down when sending it."""
    a = note_type(FIRST, FIRST_CSS)
    with monkeypatch.context() as newer:
        newer.setattr(anki, "CARD_CSS", ".card { color: teal; }")
        newer.setattr(anki, "LISTEN_FRONT", "{{Audio}}")
        anki.ensure_note_type("listening")
    assert (a.front, a.css) == ("{{Audio}}", ".card { color: teal; }")
    anki.ensure_note_type()
    assert (a.cards, a.css) == (anki.templates(), anki.CARD_CSS)


def test_a_new_note_type_is_remembered_too(note_type, monkeypatch):
    a = note_type(model=None)
    with monkeypatch.context() as newer:
        newer.setattr(anki, "CARD_CSS", ".card { color: teal; }")
        newer.setattr(anki, "FRONT", "{{Audio}}")
        anki.ensure_note_type()
    assert a.writes == ["createModel"] and a.front == "{{Audio}}"
    anki.ensure_note_type()
    assert (a.cards, a.css) == (anki.templates(), anki.CARD_CSS)


def test_without_a_place_to_remember_the_cards_still_arrive(note_type, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ANKI_DESIGN_PATH", tmp_path / "missing" / "anki-design.json")
    a = note_type(FIRST, FIRST_CSS)
    assert anki.send_card(CARD, "D")
    assert a.cards == anki.templates()


@pytest.mark.parametrize("broken", ["", "[]", '{"LinguaMiner"'])
def test_a_broken_memory_does_not_stop_the_cards(note_type, broken):
    config.ANKI_DESIGN_PATH.write_text(broken, encoding="utf-8")
    a = note_type(MINE, FIRST_CSS)
    assert anki.send_card(CARD, "D")
    assert (a.cards, a.css) == (MINE, anki.CARD_CSS)


# ---------- the table of designs ----------

def _designs_the_app_writes():
    """Every one `templates` can give: by layout and by the fields the note type has."""
    for layout in anki.CARD_LAYOUTS:
        for n in range(len(anki.OPTIONAL) + 1):
            for fields in itertools.combinations(anki.OPTIONAL, n):
                yield anki.templates(layout, fields)


def test_the_design_of_this_version_is_in_the_table():
    """Without its fingerprint, whoever updates later without having touched the cards
    would be taken for somebody with their own design, and would stay with this one."""
    new = {anki_designs.fingerprint(*c) for c in _designs_the_app_writes()} - set(anki_designs.CARDS)
    new |= {anki_designs.fingerprint(anki.CARD_CSS)} - set(anki_designs.CSS)
    assert not new, ("the design of the cards changed: run `python scripts/anki_designs.py` "
                     "and commit app/anki_designs.py with it")


@pytest.mark.parametrize("cards", [FIRST, NOVEMBER])
def test_the_designs_of_earlier_versions_are_in_the_table(cards):
    assert anki_designs.fingerprint(*cards) in anki_designs.CARDS
    assert anki_designs.fingerprint(FIRST_CSS) in anki_designs.CSS


def _script():
    spec = importlib.util.spec_from_file_location("anki_designs_script", ROOT / "scripts/anki_designs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_script_finds_every_design_of_a_version():
    cards, css = _script().designs((ROOT / "app/anki.py").read_text(encoding="utf-8"))
    assert set(cards) == {anki_designs.fingerprint(*c) for c in _designs_the_app_writes()}
    assert css == anki_designs.fingerprint(anki.CARD_CSS)


def test_the_script_keeps_the_designs_it_no_longer_finds():
    """A copy of the repository without its history must not empty the table."""
    text = (ROOT / "app/anki_designs.py").read_text(encoding="utf-8")
    assert _script().written(text, dict(anki_designs.CARDS), dict(anki_designs.CSS)) == text


# ---------- Settings: say so, and offer ours back ----------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return TestClient(main.app)


def test_changing_the_front_in_settings_keeps_theirs_and_says_so(client, note_type):
    a = note_type(MINE)
    assert client.post("/api/settings", json={"card_layout": "listening"}).status_code == 200
    assert a.cards == MINE
    assert client.get("/api/anki/design").json() == {"cards": True, "css": False}


def test_changing_the_front_in_settings_still_works_with_ours(client, note_type):
    a = note_type()
    client.post("/api/settings", json={"card_layout": "listening"})
    assert a.cards == anki.templates("listening")
    assert client.get("/api/anki/design").json() == {"cards": False, "css": False}


@pytest.mark.parametrize("cards,css", [(MINE, MY_CSS), (MINE, None), (None, MY_CSS)])
def test_the_button_puts_ours_back(client, note_type, cards, css):
    a = note_type(cards, css)
    client.post("/api/settings", json={"card_layout": "listening"})
    r = client.post("/api/anki/design")
    assert r.status_code == 200 and r.json() == {"cards": False, "css": False}
    assert (a.cards, a.css) == (anki.templates("listening"), anki.CARD_CSS)


def test_the_button_works_if_the_card_was_renamed_in_anki(client, note_type):
    a = note_type(MINE, card="Tarjeta 1")
    assert client.post("/api/anki/design").json() == {"cards": False, "css": False}
    assert a.cards == anki.templates()


def test_the_button_says_so_if_anki_does_not_let_it(client, note_type):
    a = note_type(MINE, MY_CSS)
    a.editing = True
    r = client.post("/api/anki/design")
    assert r.status_code == 502 and r.json()["error_key"] == "err.anki_design"
    assert (a.cards, a.css) == (MINE, MY_CSS)


def test_with_anki_closed_nothing_is_said_and_the_button_explains(client, note_type, monkeypatch):
    note_type(MINE)
    monkeypatch.setattr(anki, "is_up", lambda *a: False)
    assert client.get("/api/anki/design").json() == {"cards": False, "css": False}
    r = client.post("/api/anki/design")
    assert r.status_code == 409 and r.json()["error_key"] == "err.anki_closed"


def test_without_our_note_type_there_is_nothing_of_theirs(client, note_type):
    a = note_type(MINE, MY_CSS, model=None)
    assert client.get("/api/anki/design").json() == {"cards": False, "css": False}
    assert a.writes == [], "looking doesn't create it"


def test_a_guest_is_not_offered_the_button_and_cannot_press_it(client, note_type):
    a = note_type(MINE, MY_CSS)
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert guest.get("/api/anki/design").json() == {"cards": False, "css": False}
    r = guest.post("/api/anki/design")
    assert r.status_code == 403 and r.json()["error_key"] == "err.host_only"
    assert (a.cards, a.css) == (MINE, MY_CSS)


@fakebrowser.needs_node
def test_settings_shows_the_notice_only_with_a_design_of_theirs(tmp_path):
    seen = """await openSettings();
      return [$("set-design").hidden, $("set-design-msg").textContent, $("set-layout-note").hidden];"""

    def shown(cards, css):
        r = fakebrowser.run_page(tmp_path, [{"eval": seen}], responses={
            "/api/anki/design": {"cards": cards, "css": css}})
        assert not r["errors"], r["errors"]
        return r["results"][0]
    assert shown(False, False)[0] is True and shown(False, False)[2] is False
    hidden, cards_text, note_hidden = shown(True, True)
    # the note below says that the setting changes the cards already in Anki: not these
    assert not hidden and note_hidden and "este ajuste no lo cambia" in cards_text
    # with only the styling changed, the setting does change the front
    hidden, css_text, note_hidden = shown(False, True)
    assert not hidden and not note_hidden and "ajuste" not in css_text
    for text in (cards_text, css_text):
        assert "sustituye" in text, "pressing the button is the consent: it has to say what it does"


@fakebrowser.needs_node
def test_changing_the_front_asks_whose_design_it_is_and_the_button_puts_ours(tmp_path):
    settings = fakebrowser.server(tmp_path).get("/api/settings").json() | {"base_language": "es"}
    r = fakebrowser.run_page(tmp_path, [
        {"eval": """$("set-card-layout").value = "listening"; await $("set-card-layout").onchange();
           return [$("set-design").hidden, $("set-design-ours").disabled];"""},
        {"eval": """await $("set-design-ours").onclick();
           return [$("set-design").hidden, $("set-layout-note").hidden, $("toast").textContent, $("set-design-ours").disabled];"""},
    ], responses={"POST /api/settings": {**settings, "card_layout": "listening"},
                  "/api/anki/design": {"cards": True, "css": False},
                  "POST /api/anki/design": {"cards": False, "css": False}})
    assert not r["errors"], r["errors"]
    assert r["results"][0] == [False, False]
    assert r["results"][1] == [True, False, "Tus tarjetas ya llevan el diseño de LinguaMiner", False]


@fakebrowser.needs_node
def test_if_anki_does_not_let_the_button_the_notice_stays(tmp_path):
    r = fakebrowser.run_page(tmp_path, [{"eval": """await openSettings(); await $("set-design-ours").onclick();
        return [$("set-design").hidden, $("toast").textContent, $("set-design-ours").disabled];"""}], responses={
            "/api/anki/design": {"cards": True, "css": False},
            "POST /api/anki/design": {"error": "x", "error_key": "err.anki_design", "error_args": []}})
    assert not r["errors"], r["errors"]
    hidden, toast, disabled = r["results"][0]
    assert not hidden and not disabled and "ventanas de edición" in toast

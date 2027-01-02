"""Looking up again the cards already in Anki and changing them, from the page's side
(/api/old-cards)."""
import threading
import time

import pytest
import requests
from fastapi.testclient import TestClient

from app import config, failures, jobs, main
from tests.test_card_kinds import Anki
from tests.test_old_cards_anki import OURS, _card, _fields

SAYS = {"vas": ("ir", ["ir", "andar"]), "cop": ("vez", ["vez", "golpe"]), "vol": ("querer", ["querer"])}
LINE = {"vas": "¿Te vas mañana?", "cop": "Cada vez más.", "vol": "¿Quiere venir?"}


@pytest.fixture
def their(monkeypatch):
    a = Anki(**{config.NOTE_TYPE: OURS, config.NOTE_TYPE_SENTENCE: OURS})
    a.up = True
    plain = a.invoke

    def invoke(action, **p):
        if not a.up:
            raise requests.ConnectionError("closed")
        return plain(action, **p)
    a.invoke = invoke
    monkeypatch.setattr(main.anki, "invoke", invoke)
    monkeypatch.setattr(main.anki, "find_port", lambda p=None: (8765, {}) if a.up else (None, {}))
    return a


@pytest.fixture
def c(tmp_path, monkeypatch, their):
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(jobs, "JOBS", {})
    failures.reset()
    client = TestClient(main.app)
    client.post("/api/settings", json={"language": "ca", "base_language": "es"})
    monkeypatch.setattr(main, "_setup_checks", lambda: dict.fromkeys(("spacy", "translator", "forms", "dictionary"), True))
    monkeypatch.setattr(main.wikdict, "prepare", lambda: None)
    monkeypatch.setattr(main.wikdict, "translations", lambda *a: [])
    monkeypatch.setattr(main.wikdict, "all_translations", lambda: [
        (w, "NOUN") for w in ("vaso", "vuelo", "golpe", "vez")] + [(w, "VERB") for w in ("ir", "querer")])
    monkeypatch.setattr(main.translate, "sentence", lambda t: LINE[t.split()[0].lower()])
    monkeypatch.setattr(main.deepl, "translate", lambda *a: pytest.fail("their DeepL is not for this"))
    monkeypatch.setattr(main, "_word_info", lambda sel, text: {
        "lemma": "anar" if sel == "vas" else sel, "pos": "VERB", "headword": "", "gloss_key": "anar" if sel == "vas" else sel,
        "word_es": SAYS[sel][0], "mt": False, "as_verb": False, "other": None, "reflexive": False})

    def senses(sel, info, es):
        info["own_form"] = False                       # as the real one: the definition needs it
        return [(s, "") for s in SAYS[sel][1]], SAYS[sel][0], False
    monkeypatch.setattr(main, "_word_senses", senses)
    monkeypatch.setattr(main, "_active", lambda senses, *a: 0 if senses else -1)
    monkeypatch.setattr(main, "_expression", lambda *a, **k: None)
    yield client
    failures.reset()


def _made(their, word="vas", es="vaso", **more):
    return _card(main.CON, their, **{"paraula": word, "lema": "anar" if word == "vas" else word, "paraula_es": es,
                                     "frase": f"{word} {len(their.notes)}", "frase_es": LINE[word], **more})


def _wait(c, r, secs=20):
    assert r.status_code == 200, r.text
    for _ in range(int(secs / 0.02)):
        j = c.get(f"/api/jobs/{r.json()['job_id']}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("the job doesn't end")


def _look(c):
    j = _wait(c, c.post("/api/old-cards/look"))
    assert j["status"] == "done", j["message"]
    return j["result"]


def _change(c, rows):
    return c.post("/api/old-cards/change", json={"cards": [{k: r[k] for k in ("id", "what", "old", "new")} for r in rows]})


def test_only_the_ones_that_say_something_else_are_shown(c, their):
    bad, doubt = _made(their), _made(their, "cop", "golpe")
    _made(their, es="va"), _made(their, es="Andar, ir"), _made(their, "vol", "quiere")
    _made(their, lema="", es="")                                                     # of asbplayer: only the sentence
    _made(their, es="glass", frase_es="Are you leaving tomorrow?")                   # made in English
    main.db.create_card(main.CON, session_id="s", segment_index=0, paraula="vas", lema="anar", pos="", paraula_es="vaso",
                        frase="vas", frase_es="Te vas.", freq_rank="", audio_file="", image_file="", font="", language="ca")
    _made(their, language="fr")
    out = _look(c)
    assert {k: out[k] for k in ("total", "seen", "missed", "stopped")} == {
        "total": 5, "seen": 5, "missed": 0, "stopped": False}
    assert sorted(out["cards"], key=lambda r: r["new"]) == [
        {"id": bad["id"], "word": "vas", "sentence": bad["frase"], "what": "paraula_es", "old": "vaso", "was": "vaso",
         "new": "ir", "sure": True},
        {"id": doubt["id"], "word": "cop", "sentence": doubt["frase"], "what": "paraula_es", "old": "golpe",
         "was": "golpe", "new": "vez", "sure": False}]
    assert _fields(their, bad)["ParaulaES"] == "vaso" and not their.writes        # looking changes nothing


def test_changing_them_and_taking_it_back(c, their):
    a, b = _made(their), _made(their, "cop", "golpe")
    rows = _look(c)["cards"]
    assert c.get("/api/old-cards").json() == {"available": True, "cards": 2, "undo": 0, "job_id": None, "doing": ""}
    _fields(their, b)["ParaulaES"] = "cop de puny"
    out = _wait(c, _change(c, rows))["result"]
    assert out == {"total": 2, "changed": [a["id"]], "edited": [b["id"]], "gone": [], "shared": [], "failed": [],
                   "closed": False, "stopped": False}
    assert _fields(their, a)["ParaulaES"] == "ir" and _look(c)["cards"][0]["id"] == b["id"]
    assert c.get("/api/old-cards").json()["undo"] == 1
    out = _wait(c, c.post("/api/old-cards/undo"))["result"]
    assert out["changed"] == [a["id"]] and _fields(their, a)["ParaulaES"] == "vaso"
    assert main.db.get_card(main.CON, a["id"])["paraula_es"] == "vaso"
    assert c.get("/api/old-cards").json()["undo"] == 0


def test_an_expression_is_offered_with_its_name(c, their, monkeypatch):
    monkeypatch.setattr(main, "_expression", lambda *a, **k: {"entry": "cop de mà", "es": "ayuda", "first": True})
    _made(their, "cop", "golpe")
    row = _look(c)["cards"][0]
    assert row["new"] == "cop de mà — ayuda" and not row["sure"]


def test_a_card_with_a_definition(c, their, monkeypatch):
    monkeypatch.setattr(main, "_only_definition", lambda sel, info: info["own_form"] or "Moure's.\nA & B.")
    card = _made(their, es="", frase_es="", definicio="Recipient.", pos="NOUN", lema="vas")
    row = _look(c)["cards"][0]
    assert (row["what"], row["was"], row["new"], row["sure"]) == ("definicio", "Recipient.", "Moure's.\nA & B.", False)
    assert _wait(c, _change(c, [row]))["result"]["changed"] == [card["id"]]
    assert _fields(their, card)["Definicio"] == "Moure&#x27;s.<br>A &amp; B."
    assert main.db.get_card(main.CON, card["id"])["definicio"] == "Moure&#x27;s.<br>A &amp; B."


def test_with_anki_closed_nothing_changes(c, their):
    card = _made(their)
    rows = _look(c)["cards"]
    their.up = False
    for r in (_change(c, rows), c.post("/api/old-cards/undo")):
        assert r.status_code == 409 and r.json()["error_key"] == "err.anki_closed"
    assert main.db.get_card(main.CON, card["id"])["paraula_es"] == "vaso"
    assert c.get("/api/old-cards").json()["undo"] == 0


def test_anki_closes_halfway(c, their, monkeypatch):
    cards = [_made(their) for _ in range(3)]
    rows = _look(c)["cards"]
    answer, done = their.invoke, []

    def closes(action, **p):
        if action == "updateNoteFields":
            done.append(1)
            their.up = len(done) < 2
        return answer(action, **p)
    monkeypatch.setattr(main.anki, "invoke", closes)
    out = _wait(c, _change(c, rows))["result"]
    assert len(out["changed"]) == 1 and out["closed"] and not out["failed"]
    their.up = True
    assert sorted(main.db.get_card(main.CON, x["id"])["paraula_es"] for x in cards) == ["ir", "vaso", "vaso"]
    monkeypatch.setattr(main.anki, "invoke", answer)
    _wait(c, c.post("/api/old-cards/undo"))
    assert {_fields(their, x)["ParaulaES"] for x in cards} == {"vaso"} and c.get("/api/old-cards").json()["undo"] == 0


@pytest.fixture
def held(monkeypatch):
    """The lookup stops at the second card until it is let go."""
    there, go, plain = threading.Event(), threading.Event(), main._word_info

    def info(sel, text):
        if sel == "vas" and text.endswith(" 1"):
            there.set()
            go.wait(10)
        return plain(sel, text)
    return there, go, lambda: monkeypatch.setattr(main, "_word_info", info)


def test_stopping_halfway_keeps_what_was_found(c, their, held):
    there, go, hold = held
    hold()
    for _ in range(4):
        _made(their)
    r = c.post("/api/old-cards/look")
    assert there.wait(10)
    now = c.get("/api/old-cards").json()
    assert now["job_id"] == r.json()["job_id"] and now["doing"] == "look"
    job = c.get(f"/api/jobs/{now['job_id']}").json()
    assert job["key"] == "job.old_cards" and job["args"] == [2, 4]
    # a second press is the same job, and nothing is written meanwhile
    assert c.post("/api/old-cards/look").json() == {"job_id": now["job_id"], "doing": "look", "already_running": True}
    assert c.post("/api/old-cards/undo").json()["already_running"]
    assert c.post("/api/old-cards/stop").json() == {"ok": True}
    go.set()
    out = _wait(c, r)["result"]
    assert out["stopped"] and out["seen"] == 2 and len(out["cards"]) == 2


def test_in_another_language_it_stops(c, their, held):
    there, go, hold = held
    hold()
    for _ in range(3):
        _made(their)
    r = c.post("/api/old-cards/look")
    assert there.wait(10)
    c.post("/api/settings", json={"language": "fr"})
    go.set()
    out = _wait(c, r)["result"]
    assert out["stopped"] and len(out["cards"]) == 2


def test_one_that_cannot_be_looked_up_does_not_stop_the_rest(c, their, monkeypatch):
    _made(their), _made(their, "cop", "golpe")
    plain = main._word_info
    monkeypatch.setattr(main, "_word_info", lambda sel, text: plain(sel, text) if sel == "cop" else 1 / 0)
    out = _look(c)
    assert out["missed"] == 1 and [r["word"] for r in out["cards"]] == ["cop"]


def test_without_the_dictionaries_it_would_propose_anything(c, their, monkeypatch):
    _made(their)
    monkeypatch.setattr(main, "_setup_checks", lambda: {"spacy": True, "translator": False, "forms": True, "dictionary": True})
    r = c.post("/api/old-cards/look")
    assert r.status_code == 409 and r.json()["error_key"] == "onb.lang_missing"
    monkeypatch.setattr(main, "_setup_checks", lambda: dict.fromkeys(("spacy", "translator", "forms", "dictionary"), True))
    failures.warn_once("wikdict-x", "falta", say=["deg.dict_some", "ca"])
    j = _wait(c, c.post("/api/old-cards/look"))
    assert j["status"] == "error" and j["key"] == "deg.dict_some" and j["args"] == ["ca"]


def test_only_when_translating_into_spanish(c, their):
    _made(their)
    c.post("/api/settings", json={"base_language": "en"})
    assert c.get("/api/old-cards").json()["available"] is False
    assert c.post("/api/old-cards/look").status_code == 409


def test_it_is_not_for_guests(c, their):
    _made(their)
    guest = TestClient(main.app, client=("192.168.1.77", 5000), headers={"host": "192.168.1.5"})
    for what in ("look", "change", "undo", "stop"):
        assert guest.post(f"/api/old-cards/{what}", json={"cards": []}).status_code == 403
    assert guest.get("/api/old-cards").json() == {"available": False, "cards": 0, "undo": 0, "job_id": None, "doing": ""}


def test_it_only_writes_the_meaning(c, their):
    card = _made(their)
    r = c.post("/api/old-cards/change", json={"cards": [{"id": card["id"], "what": "frase", "old": card["frase"], "new": "x"}]})
    assert r.status_code == 422
    r = c.post("/api/old-cards/change", json={"cards": [{"id": card["id"], "what": "paraula_es", "old": "vaso", "new": " "}]})
    assert r.status_code == 422


def test_the_cards_made_meanwhile_go_to_anki(c, their, monkeypatch):
    _made(their)
    flushed = []
    monkeypatch.setattr(main, "_flush", lambda: flushed.append(1))
    _wait(c, _change(c, _look(c)["cards"]))
    assert flushed

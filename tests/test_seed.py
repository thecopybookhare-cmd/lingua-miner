"""Sembrar vocabulario desde un mazo de Anki que ya estudias."""
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main
from app import db, vocab


def _con(tmp_path):
    main.CON = db.connect(tmp_path / "t.db")
    return main.CON


def _fake_invoke(cards, notes, calls=None):
    """AnkiConnect falso: findCards → ids, cardsInfo → tarjetas, notesInfo → notas."""
    def invoke(action, **kw):
        if calls is not None:
            calls.append((action, kw))
        if action == "findCards":
            return [c["cardId"] for c in cards]
        if action == "cardsInfo":
            want = set(kw["cards"])
            return [c for c in cards if c["cardId"] in want]
        if action == "notesInfo":
            want = set(kw["notes"])
            return [n for n in notes if n["noteId"] in want]
        raise AssertionError(f"acción inesperada: {action}")
    return invoke


def test_studied_notes_reads_only_studied_cards():
    """Las tarjetas nuevas no cuentan: un mazo real de 5.000 tiene 18.000
    notas y 64 estudiadas. De cada nota manda su tarjeta de intervalo mayor."""
    from app import anki
    cards = [{"cardId": 10, "note": 1, "interval": 30},
             {"cardId": 11, "note": 1, "interval": 5},
             {"cardId": 12, "note": 2, "interval": -600}]   # en aprendizaje: segundos
    notes = [{"noteId": 1, "modelName": "FR1Kv1",
              "fields": {"Index": {"value": "1", "order": 0},
                         "Target": {"value": "être", "order": 1}}},
             {"noteId": 2, "modelName": "FR1Kv1",
              "fields": {"Index": {"value": "2", "order": 0},
                         "Target": {"value": "une mère", "order": 1}}}]
    calls = []
    with patch.object(anki, "invoke", side_effect=_fake_invoke(cards, notes, calls)):
        got = {n["fields"]["Index"][1]: n for n in anki.studied_notes("Mazo")}
    query = calls[0][1]["query"]
    assert '"deck:Mazo"' in query and "-is:new" in query
    assert got["1"]["interval"] == 30 and got["1"]["model"] == "FR1Kv1"
    assert got["1"]["fields"]["Target"] == (1, "être")
    assert got["2"]["interval"] == 0


def test_studied_notes_batches_large_decks():
    from app import anki
    cards = [{"cardId": i, "note": i, "interval": 30} for i in range(1200)]
    notes = [{"noteId": i, "modelName": "Basic",
              "fields": {"Front": {"value": "mot", "order": 0}}} for i in range(1200)]
    calls = []
    with patch.object(anki, "invoke", side_effect=_fake_invoke(cards, notes, calls)):
        assert len(anki.studied_notes("Mazo")) == 1200
    assert [len(kw["cards"]) for a, kw in calls if a == "cardsInfo"] == [500, 500, 200]
    assert all(len(kw["notes"]) <= 200 for a, kw in calls if a == "notesInfo")


def _note(model, pairs, interval=30):
    """Una nota como la devuelve anki.studied_notes; los campos van en orden."""
    return {"model": model, "interval": interval,
            "fields": {name: (i, value) for i, (name, value) in enumerate(pairs)}}


def _fr1k(interval=30):
    """Con la forma de Refold FR1K: el primer campo es el número de la tarjeta."""
    rows = [("1", "être", "1. (v) to be 2. (n.m) being, creature", "Elle est ici."),
            ("2", "une mère", "1. (n.f) mother", "Ma mère parle."),
            ("3", "avoir", "1. (v) to have, to own", "Nous avons un chat."),
            ("4", "un père", "1. (n.m) father", "Mon père lit."),
            ("5", "faire", "1. (v) to do, to make", "Il fait beau.")]
    return [_note("FR1Kv1", [("Index", i), ("Target", t), ("Definition", d),
                             ("Example Sentence", s), ("target_audio", "[sound:t.mp3]")],
                  interval) for i, t, d, s in rows]


def _es_fr(interval=30):
    """Como «Frances 500 palabras mas usadas»: el anverso es la traducción."""
    rows = [("Saludos y cortesía", "Salutations et courtoisie [sound:a.mp3]"),
            ("buenos días", "bonjour [sound:b.mp3]"), ("señor", "monsieur"),
            ("señora", "madame"), ("gracias", "<div>merci</div>")]
    return [_note("Basic+", [("Front", f), ("Back", b)], interval) for f, b in rows]


def test_picks_the_word_field_not_the_index():
    assert vocab.pick_fields(_fr1k(), "fr") == {"FR1Kv1": "Target"}


def test_picks_the_target_side_not_the_translation():
    assert vocab.pick_fields(_es_fr(), "fr") == {"Basic+": "Back"}


def test_no_field_when_the_deck_is_in_another_language():
    notes = [_note("Basic", [("Front", f), ("Back", b)]) for f, b in
             [("perro", "dog"), ("comer", "to eat"), ("agua", "water"), ("casa", "house")]]
    assert vocab.pick_fields(notes, "fr") == {}


def test_each_note_type_gets_its_own_field():
    notes = _fr1k() + _es_fr() + [_note("Otro", [("Front", "12"), ("Back", "34")])]
    assert vocab.pick_fields(notes, "fr") == {"FR1Kv1": "Target", "Basic+": "Back"}


def test_catalan_field_wins_over_spanish_translation():
    """Idiomas cercanos: «casa» cuenta para los dos, pero el catalán gana."""
    notes = [_note("Basic", [("Front", c), ("Back", e)]) for c, e in
             [("gos", "perro"), ("noi", "chico"), ("menjar", "comer"),
              ("petit", "pequeño"), ("casa", "casa")]]
    assert vocab.pick_fields(notes, "ca") == {"Basic": "Front"}


def test_japanese_word_field_wins_over_english_meaning():
    """Sin espacios entre palabras: la entrada entera es una sola."""
    notes = [_note("Kaishi", [("Word", w), ("Meaning", m)]) for w, m in
             [("学校", "school"), ("先生", "teacher"), ("水", "water"), ("電車", "train")]]
    assert vocab.pick_fields(notes, "ja") == {"Kaishi": "Word"}


def test_traditional_chinese_counts_as_chinese():
    """La lista de wordfreq es de chino simplificado: un mazo de cantonés en
    caracteres tradicionales (學校, no 学校) también tiene su campo."""
    notes = [_note("Cantonés", [("Meaning", m), ("Word", w)]) for w, m in
             [("學校", "school"), ("老師", "teacher"), ("電話", "telephone"),
              ("時間", "time"), ("醫生", "doctor")]]
    assert vocab.pick_fields(notes, "yue") == {"Cantonés": "Word"}


def test_elided_words_count_as_french():
    """wordfreq parte «l'eau» en l + eau (y deja «aujourd'hui» entera): una
    entrada con elisión o guion vota por sus partes."""
    notes = [_note("Basic", [("Front", f), ("Back", b)]) for f, b in
             [("water", "l'eau"), ("it is", "c'est"), ("the man", "l'homme"),
              ("perhaps", "peut-être"), ("today", "aujourd'hui")]]
    assert vocab.pick_fields(notes, "fr") == {"Basic": "Back"}


def test_a_gender_or_lesson_field_does_not_beat_the_word():
    """«masculin» o «Leçon 3» son francés y salen en todas las notas, pero
    repiten unos pocos valores: gana el campo con más entradas distintas."""
    rows = [("Leçon 1", "masculin", "un chat", "cat"),
            ("Leçon 1", "féminin", "une maison", "house"),
            ("Leçon 2", "masculin", "un chien", "dog"),
            ("Leçon 2", "féminin", "la porte", "door"),
            ("Leçon 3", "masculin", "le pain", "bread"),
            ("Leçon 3", "féminin", "la ville", "city")]
    notes = [_note("Vocab", [("Lesson", le), ("Gender", g), ("Word", w), ("English", e)])
             for le, g, w, e in rows]
    assert vocab.pick_fields(notes, "fr") == {"Vocab": "Word"}


def test_the_bare_word_beats_the_word_with_article():
    """Como en un mazo real de 5.000: «but» no cuenta como francés (en inglés
    es mucho más frecuente), pero «le but» pasaba gracias al «le», y el campo
    con artículo le ganaba al de la palabra sola: se sembraban «le» y «la»."""
    rows = [("camp", "le camp"), ("mission", "la mission"), ("soleil", "le soleil"),
            ("arrière", "l'arrière"), ("but", "le but"), ("joli", "joli")]
    notes = [_note("5000", [("Word with article", a), ("Word", w)]) for w, a in rows]
    assert vocab.pick_fields(notes, "fr") == {"5000": "Word"}


def test_clean_field_drops_stress_marks_but_keeps_accents():
    """Los mazos de ruso marcan el acento (соба́ка, con U+0301) y los subtítulos
    no. En NFC la é del francés es una sola letra y se queda."""
    assert vocab.clean_field("соба́ка") == "собака"
    assert vocab.clean_field("café") == "café"


def _seed(con, notes, lang="fr"):
    from app import anki
    with patch.object(anki, "studied_notes", return_value=notes):
        return vocab.seed_from_anki(con, "Mazo", lang)


def test_seed_marks_known_and_learning_by_interval(tmp_path):
    con = _con(tmp_path)
    notes = [_note("FR1Kv1", [("Index", "1"), ("Target", "mère")], interval=30),
             _note("FR1Kv1", [("Index", "2"), ("Target", "père")], interval=3)]
    r = _seed(con, notes)
    assert r == {"known": 1, "learning": 1, "skipped": 0, "read": 2, "fields": ["Target"]}
    st = db.word_statuses(con, "fr")
    assert st["mère"] == "known"             # 30 días
    assert st["père"] == "learning"          # 3 días: aún no es conocida


def test_reimporting_only_promotes_learning_to_known(tmp_path):
    """Se eligió (3-dic) que volver a importar suba a conocida la palabra en
    aprendiendo cuya tarjeta ya maduró. Lo demás que ya tiene estado no se
    toca: una conocida no baja, y lo ignorado o seguido se queda como está."""
    con = _con(tmp_path)
    for lemma, status in [("mère", "learning"), ("père", "learning"), ("faire", "known"),
                          ("avoir", "ignored"), ("être", "tracking")]:
        db.set_word_status(con, lemma, status, "fr")
    notes = [_note("FR1Kv1", [("Index", str(i)), ("Target", w)], interval=iv)
             for i, (w, iv) in enumerate([("mère", 30), ("père", 3), ("faire", 3),
                                          ("avoir", 40), ("être", 40)])]
    r = _seed(con, notes)
    assert (r["known"], r["learning"], r["skipped"]) == (1, 0, 4)
    assert db.word_statuses(con, "fr") == {"mère": "known", "père": "learning",
                                           "faire": "known", "avoir": "ignored",
                                           "être": "tracking"}


def test_two_word_entries_count_each_word(tmp_path):
    con = _con(tmp_path)
    _seed(con, [_note("FR1Kv1", [("Index", "2"), ("Target", "une mère")], interval=30)])
    st = db.word_statuses(con, "fr")
    assert st.get("une") == "known" and st.get("mère") == "known"


def test_the_longest_interval_wins_for_a_repeated_word(tmp_path):
    con = _con(tmp_path)
    _seed(con, [_note("M", [("Word", "camp")], interval=3),
                _note("M", [("Word", "le camp")], interval=40)])
    assert db.word_statuses(con, "fr")["camp"] == "known"


def test_russian_deck_with_stress_marks_seeds_whole_words(tmp_path):
    """Sin quitar el acento, «соба́ка» se partía en «соба» y «ка»."""
    con = _con(tmp_path)
    notes = [_note("RU", [("Word", w), ("Meaning", m)]) for w, m in
             [("соба́ка", "dog"), ("го́род", "city"),
              ("рабо́тать", "to work"), ("кни́га", "book")]]
    _seed(con, notes, lang="ru")
    assert set(db.word_statuses(con, "ru")) == {"собака", "город", "работать", "книга"}


def test_nothing_studied_reads_zero(tmp_path):
    con = _con(tmp_path)
    assert _seed(con, []) == {"known": 0, "learning": 0, "skipped": 0,
                              "read": 0, "fields": []}


def test_no_field_marks_nothing(tmp_path):
    con = _con(tmp_path)
    notes = [_note("Basic", [("Front", f), ("Back", b)]) for f, b in
             [("perro", "dog"), ("comer", "to eat"), ("agua", "water")]]
    r = _seed(con, notes)
    assert r["fields"] == [] and r["read"] == 3
    assert r["known"] == r["learning"] == 0
    assert db.word_statuses(con, "fr") == {}


def test_seed_endpoint_rejects_unknown_deck(tmp_path):
    _con(tmp_path)
    c = TestClient(main.app)
    with patch.object(main.anki, "deck_names", return_value=["Mio"]):
        assert c.post("/api/words/seed-anki", json={"deck": "Otro"}).status_code == 400


def test_decks_endpoint_survives_anki_closed(tmp_path):
    _con(tmp_path)
    c = TestClient(main.app)
    with patch.object(main.anki, "deck_names", side_effect=Exception("down")):
        r = c.get("/api/anki/decks").json()
    assert r["decks"] == [] and "error" in r


def test_seed_job_reports_friendly_error_when_anki_drops(tmp_path):
    """Si Anki se cierra a mitad, el usuario ve un mensaje claro, no un stack."""
    import time
    _con(tmp_path)
    c = TestClient(main.app)
    with patch.object(main.anki, "deck_names", return_value=["Mio"]), \
         patch.object(main.vocab, "seed_from_anki",
                      side_effect=ConnectionError("HTTPConnectionPool(...)")):
        r = c.post("/api/words/seed-anki", json={"deck": "Mio"}).json()
        t0 = time.time()
        while time.time() - t0 < 10:
            j = main.jobs.get(r["job_id"])
            if j["status"] in ("done", "error"):
                break
            time.sleep(0.05)
    assert j["status"] == "error"
    assert "Anki dejó de responder" in j["message"]
    assert "HTTPConnectionPool" not in j["message"]


def test_settings_level_and_seed_layout():
    """El nivel por frecuencia y la lista de palabras no necesitan Anki: la
    sección se ve siempre, y solo la parte del mazo depende de que haya mazos."""
    import re
    from pathlib import Path
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(
        encoding="utf-8")
    sec = re.search(r'<section id="seed-section"([^>]*)>(.*?)</section>', html, re.S)
    assert sec and "hidden" not in sec.group(1)
    body = sec.group(2)
    assert re.search(r'id="seed-anki"[^>]*\bhidden\b', body)
    assert 'id="set-level-btn"' in body and 'id="set-level-status"' in body

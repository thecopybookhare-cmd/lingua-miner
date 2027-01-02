from app.translate import _find_sp, detok


def test_detok_joins_sentencepiece_pieces():
    assert detok(["▁Los", "▁per", "ros"]) == "Los perros"
    assert detok([]) == ""
    assert detok(["<unk>", "▁Te", "▁quiero"]) == "Te quiero"


def test_find_sp_prefers_source_spm(tmp_path):
    # OPUS-MT ships source.spm + target.spm: encoding uses the source one
    (tmp_path / "source.spm").write_bytes(b"")
    (tmp_path / "target.spm").write_bytes(b"")
    assert _find_sp(tmp_path).name == "source.spm"


def test_find_sp_falls_back_to_shared_model(tmp_path):
    # Softcatalà ships a single shared sp_m.model
    (tmp_path / "sp_m.model").write_bytes(b"")
    assert _find_sp(tmp_path).name == "sp_m.model"


FAKE = {"Ets molt intel·ligent, tu.": "Ets muy inteligente, tú.",
        "ets molt intel·ligent, tu.": "eres muy inteligente, tú.",
        "Barcelona és gran.": "Barcelona es grande.",
        "barcelona és gran.": "barcelona es grande."}


def _fake_translate(text):
    return FAKE.get(text, "X:" + text)


def test_sentence_decapitalizes_untranslated_leading_verb(monkeypatch):
    from app import forms, translate
    monkeypatch.setattr(translate, "translate", _fake_translate)
    monkeypatch.setattr(forms, "known_exact", lambda w: w == "Barcelona")
    monkeypatch.setattr(forms, "knows_lower", lambda w: w.lower() == "ets")
    assert translate.sentence("Ets molt intel·ligent, tu.") == \
        "Eres muy inteligente, tú."


def test_sentence_keeps_proper_nouns(monkeypatch):
    from app import forms, translate
    monkeypatch.setattr(translate, "translate", _fake_translate)
    monkeypatch.setattr(forms, "known_exact", lambda w: w == "Barcelona")
    monkeypatch.setattr(forms, "knows_lower", lambda w: False)
    assert translate.sentence("Barcelona és gran.") == "Barcelona es grande."


def test_every_sentence_of_a_line_is_translated(monkeypatch):
    """With two sentences on one line the French model returned only one: it
    happened in one of every seven lines with several sentences."""
    from app import translate
    asked = []
    monkeypatch.setattr(translate, "translate",
                        lambda t: asked.append(t) or f"<{t}>")
    assert translate.sentence("Elle sent bon. Y a tout ce qu'il faut.") == \
        "<Elle sent bon.> <Y a tout ce qu'il faut.>"
    assert translate.sentence("- Pourquoi ? - C'est fini ! Je te jure !") == \
        "- <Pourquoi ?> - <C'est fini !> <Je te jure !>"
    assert asked[-1] == "Je te jure !"


def test_a_dot_that_ends_no_sentence_does_not_split(monkeypatch):
    from app import translate
    monkeypatch.setattr(translate, "translate", lambda t: f"<{t}>")
    for line in ("M. Dupont est là.", "Le Dr. Martin arrive.", "J. K. Rowling",
                 "Am 3. Oktober ist frei.", "Euh... je sais pas.",
                 "Il est 10.30 h.", "¿Qué? pues nada"):
        assert translate.sentence(line) == f"<{line}>", line


def test_one_sentence_that_fails_leaves_the_whole_line_to_the_model(monkeypatch):
    """Half a translation is not a translation."""
    from app import translate
    monkeypatch.setattr(translate, "translate",
                        lambda t: "" if t == "Hein ?" else f"<{t}>")
    assert translate.sentence("Hein ? Je sais pas.") == "<Hein ? Je sais pas.>"


def test_a_lowercase_letter_of_any_alphabet_does_not_start_a_sentence(monkeypatch):
    """"Но... я не знаю." was split in two: only Latin lowercase letters were
    checked."""
    from app import translate
    monkeypatch.setattr(translate, "translate", lambda t: f"<{t}>")
    for line in ("Но... я не знаю.", "Bon... œuvre d'art.", "Tak... żaden."):
        assert translate.sentence(line) == f"<{line}>", line
    assert translate.sentence("Но... Я не знаю.") == "<Но...> <Я не знаю.>"
    # with no capitals in the language, each mark still ends its sentence
    assert translate.sentence("真的! 我不知道.") == "<真的!> <我不知道.>"


def test_a_translator_that_gets_stuck(monkeypatch):
    """Alone, «quién» gave back «quién» 255 times, in the popup and after a second."""
    from app import translate
    assert translate.unstuck(" ".join(["quién"] * 255), "quién") == "quién"
    assert translate.unstuck("No sé, sé, sé, sé, sé, sé quién es.", "No ho sé qui és.") == "No sé quién es."
    assert translate.unstuck("Ya ya ya ya ya.", "Ja ja ja ja ja.") == "Ya ya ya ya ya."
    assert translate.unstuck("No, no, no.", "No, no, no, no.") == "No, no, no."


def test_it_writes_no_more_than_needed():
    from app import translate

    class Spm:
        def encode(self, text, out_type):
            return ["▁" + w for w in text.split()]

    class Model:
        def translate_batch(self, batch, **how):
            self.how = how
            return [type("R", (), {"hypotheses": [["▁quién"] * 255]})]

    eng = translate._Engine.__new__(translate._Engine)
    eng.sp, eng.tr, eng.nllb, eng.target_token, eng.eos = Spm(), Model(), None, "", False
    assert eng.translate("quién") == "quién"
    assert eng.tr.how["max_decoding_length"] < 30

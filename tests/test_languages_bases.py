"""A language may have no translator into Spanish.

Until Italian and Russian, `bases()` assumed Spanish was always there: it
returned `["es", ...]` without checking anything, and `available()` required
`translate_repo`/`translate_zip`, which are precisely the →es translator. With
that, a language that only translates into English (Russian: there is no CT2
ru→es or Marian zip on Tatoeba) didn't show up as one you could activate, and if
it did it offered a Spanish base that doesn't exist.
"""
import pytest

from app import languages as L


def test_russian_offers_english_only():
    assert L.bases("ru") == ["en"]
    assert L.has_spanish_base("ru") is False
    assert "ru" in L.activable(), "el ruso debe ser activable aunque no tenga →es"


def test_italian_offers_both_bases():
    assert L.bases("it") == ["es", "en"]
    assert L.has_spanish_base("it") is True


@pytest.mark.parametrize("code", ["ca", "fr", "en", "de", "pt", "it"])
def test_spanish_stays_first_for_everyone_else(code):
    """No language that already had Spanish loses it with the change."""
    assert L.bases(code)[0] == "es"


def test_every_activable_language_has_at_least_one_base():
    for code in L.activable():
        b = L.bases(code)
        assert b, f"{code} activable sin ninguna base"
        assert all(x in L.BASE_NAMES for x in b), f"{code} declara una base sin nombre: {b}"


def test_base_code_falls_back_to_an_available_base(tmp_path, monkeypatch):
    """With Russian active and 'es' saved, it cannot return 'es'."""
    from app import config
    p = tmp_path / "settings.json"
    p.write_text('{"language": "ru", "base_language": "es"}', encoding="utf-8")
    monkeypatch.setattr(config, "SETTINGS_PATH", p)
    assert L.active_code() == "ru"
    assert L.base_code() == "en", "debería caer a la única base que existe"


def test_translate_spec_resolves_for_russian(tmp_path, monkeypatch):
    from app import config
    p = tmp_path / "settings.json"
    p.write_text('{"language": "ru", "base_language": "en"}', encoding="utf-8")
    monkeypatch.setattr(config, "SETTINGS_PATH", p)
    spec = L.translate_spec()
    assert spec["repo"] == "gaudi/opus-mt-ru-en-ctranslate2"
    assert spec["dir"] == "translate-rus-eng"


def test_new_profiles_are_complete():
    """A half-made profile breaks at runtime, not on import."""
    need = ["name", "wordfreq", "espeak", "spacy", "whisper_models",
            "default_whisper", "translate_dir", "piper_voice"]
    for code in ("it", "ru"):
        p = L.PROFILES[code]
        missing = [k for k in need if not p.get(k)]
        assert not missing, f"al perfil {code} le falta {missing}"


def test_italian_reuses_the_romance_model_with_the_spanish_token():
    """it→es comes from the multilingual itc-itc model, like pt→es: without the
    >>spa<< token it would translate into some random Romance language."""
    it = L.PROFILES["it"]
    assert it["translate_token"] == ">>spa<<"
    assert it["translate_zip"] == L.PROFILES["pt"]["translate_zip"]
    assert it["translate_dir"] != L.PROFILES["pt"]["translate_dir"]


# ---------- Chinese: the case most likely to break silently ----------

def test_chinese_needs_spacy_and_says_so():
    """Without zh_core_web_sm the fallback tokeniser returns the whole sentence as
    ONE token, because Chinese doesn't separate words with spaces. The profile
    marks it so that it isn't treated as optional."""
    zh = L.PROFILES["zh"]
    assert zh["spacy"] == "zh_core_web_sm"
    assert zh.get("spacy_required") is True
    assert zh["wordfreq"] == "zh"


def test_chinese_offers_english_only():
    assert L.bases("zh") == ["en"]
    assert L.has_spanish_base("zh") is False
    assert "zh" in L.activable()


def test_chinese_frequencies_need_jieba():
    """wordfreq doesn't tokenise Chinese without jieba, and without frequencies the
    i+1 recommendation switches off entirely without any error."""
    import wordfreq
    assert wordfreq.zipf_frequency("电影", "zh") > 4.0, (
        "wordfreq devuelve 0 para el chino: falta el extra [jieba]")


def test_jieba_is_declared_as_a_dependency():
    import tomllib
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    deps = " ".join(data["project"]["dependencies"])
    assert "wordfreq[cjk]" in deps, (
        "wordfreq necesita el extra [cjk]: jieba para el chino y MeCab para el "
        "japonés y el coreano")


# ---------- Wiktionary glosses by base ----------

def test_every_language_has_english_glosses():
    """With English base there used to be NO definition: the Apertium senses and
    the Wiktionary glosses were Spanish→X sources and were hidden, leaving only
    the neural translation of the sentence."""
    faltan = [c for c, p in L.PROFILES.items()
              if "en" in L.bases(c) and not p.get("wikdict_url_en")]
    assert not faltan, f"sin glosas inglesas: {faltan}"


def test_english_gloss_urls_point_at_english_wiktionary():
    """kaikki /dictionary/ is the English Wiktionary; WikDict's X-en sqlite has
    translations into English (Spanish uses it: its JSONL weighs ~1 GB)."""
    for code, p in L.PROFILES.items():
        u = p.get("wikdict_url_en")
        if not u or code in ("zh", "yue"):         # CC-CEDICT and CC-Canto: test_cedict.py
            continue
        assert (u.startswith("https://kaikki.org/dictionary/")
                or (u.startswith("https://download.wikdict.com/")
                    and u.endswith("-en.sqlite3"))), (code, u)
        assert "eswiktionary" not in u, f"{code} apunta al Wikcionario español"


def test_wikdict_picks_the_file_that_matches_the_base(tmp_path, monkeypatch):
    from app import config, wikdict
    p = tmp_path / "settings.json"
    monkeypatch.setattr(config, "SETTINGS_PATH", p)
    for base, esperado in [("es", "eswiktionary"), ("en", "/dictionary/")]:
        p.write_text(f'{{"language": "ca", "base_language": "{base}"}}', encoding="utf-8")
        url = wikdict._url_for(L.active_code(), L.base_code())
        assert url and esperado in url, (base, url)


# ---------- Dutch and Cantonese ----------

def test_dutch_is_complete_except_for_the_spanish_base():
    nl = L.PROFILES["nl"]
    assert L.bases("nl") == ["en"]        # there is no CT2 nl→es or Tatoeba zip
    assert nl["spacy"] == "nl_core_news_sm"
    assert nl["wordfreq"] == "nl"
    assert nl["piper_voice"]
    assert nl["wikdict_url_en"]


def test_cantonese_translates_through_nllb_not_opus():
    """There is no OPUS-MT for Cantonese (yue-eng/ gives 404 on Tatoeba). NLLB-200
    does cover it, and needs a different way of being called: SOURCE token at the
    start and the target one forced as the decoder prefix."""
    spec = L.PROFILES["yue"]["translate_bases"]["en"]
    assert "nllb" in spec, "el cantonés debe declarar el par NLLB"
    assert spec["nllb"] == {"src": "yue_Hant", "tgt": "eng_Latn"}
    assert L.bases("yue") == ["en"]


def test_cantonese_uses_a_cantonese_whisper_model():
    """Generic Whisper transcribes Cantonese as if it were Mandarin."""
    wm = L.PROFILES["yue"]["whisper_models"]
    assert L.PROFILES["yue"]["default_whisper"] == "yue-small"
    assert "cantonese" in wm["yue-small"].lower()
    assert "cantonese" in wm["yue-large"].lower()


def test_cantonese_borrows_chinese_frequencies_on_purpose():
    """There is no Cantonese list; the Chinese one is used, which covers
    traditional and part of the Cantonese vocabulary. It is approximate and
    documented."""
    yue = L.PROFILES["yue"]
    assert yue["wordfreq"] == "zh"
    assert yue.get("spacy_required") is True
    import wordfreq
    assert wordfreq.zipf_frequency("睇", "zh") > 0, (
        "sin frecuencia para vocabulario cantonés la recomendación no prioriza")


def test_profiles_without_piper_voice_are_explicit():
    """piper_voice None is a decision (there is no yue voice), not an oversight:
    piper_tts.speak() returns '' and the app doesn't break."""
    for code, p in L.PROFILES.items():
        assert "piper_voice" in p, f"{code} no declara piper_voice"


# ---------- Japanese and Korean ----------

def test_japanese_and_korean_need_mecab_not_just_jieba():
    """wordfreq tokenises Chinese with jieba but Japanese and Korean with MeCab.
    Without the right extra it returns 0 for everything and switches off the
    recommendation without warning, just as happened with Chinese."""
    import wordfreq
    assert wordfreq.zipf_frequency("映画", "ja") > 4.0, "falta MeCab para el japonés"
    assert wordfreq.zipf_frequency("영화", "ko") > 4.0, "falta MeCab-ko para el coreano"


def test_japanese_requires_spacy_like_chinese():
    ja = L.PROFILES["ja"]
    assert ja.get("spacy_required") is True   # doesn't separate with spaces either
    assert L.bases("ja") == ["en"]


def test_korean_splits_morpheme_lemmas():
    """ko_core_news_sm returns 영화+를; the state is stored by lemma, so the same
    word with two particles would count as two words."""
    assert L.PROFILES["ko"]["lemma_split"] == "+"
    assert L.bases("ko") == ["en"]


def test_head_morpheme_only_applies_where_declared(tmp_path, monkeypatch):
    from app import config, nlp
    p = tmp_path / "settings.json"
    monkeypatch.setattr(config, "SETTINGS_PATH", p)
    p.write_text('{"language": "ko", "base_language": "en"}', encoding="utf-8")
    assert nlp._head_morpheme("영화+를") == "영화"
    p.write_text('{"language": "ca", "base_language": "es"}', encoding="utf-8")
    assert nlp._head_morpheme("a+b") == "a+b", "el catalán no declara lemma_split"


def test_zipf_falls_back_to_the_lemma(monkeypatch):
    """In agglutinative languages the conjugated form isn't in the list and came
    out as 0, that is, discarded as rare despite being everyday."""
    from app import nlp
    monkeypatch.setattr(nlp, "zipf", lambda w: 5.0 if w == "lema" else 0.0)
    assert nlp._zipf_of("formarara", "lema") == 5.0
    assert nlp._zipf_of("lema", "lema") == 5.0

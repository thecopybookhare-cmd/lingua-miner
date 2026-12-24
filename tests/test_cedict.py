"""Los diccionarios del chino y del cantonés: CC-CEDICT y CC-Canto.

El cantonés bajaba del Wikcionario un archivo que solo trae pronunciaciones
(«Jyutping transcription of 凳») y caracteres raros: el popup no tenía ni una
definición. El del chino pesaba 1,16 GB; CC-CEDICT, 4 MB.
"""
import io
import json
import zipfile

import pytest

from app import config, languages, vocab, wikdict

CEDICT = """\ufeff# CC-CEDICT
#! version=1
問題 问题 [wen4 ti2] /question/problem/issue/CL:個|个[ge4]/
王 王 [Wang2] /surname Wang/
王 王 [wang2] /king or monarch/best or strongest of its type/
臺 台 [tai2] /old variant of 颱|台[tai2]/classical name for 颱/platform/
電梯 电梯 [dian4 ti1] /elevator (see also 升降機|升降机[sheng1 jiang4 ji1])/Taiwan pr. [dian4 ti2]/
香港 香港 [Xiang1 gang3] /Hong Kong/
廣州 广州 [Guang3 zhou1] /Guangzhou, city and capital of Guangdong/formerly Canton/
看 看 [kan1] /to look after/
看 看 [kan4] /to look at; to see/to read (CL:本[ben3])/to look after/
了 了 [le5] /(completed action marker)/
了 了 [liao3] /to finish/to settle/
"""
CANTO = """# CC-Canto
睇 睇 [di4] {tai2} /(verb) to catch/
陳慧琳 陈慧琳 [chen2 hui4 lin2] {can4 wai6} lam4} /Kelly Chen/
睇 睇 [di4] {tai2} /to look down upon (classical)/to look at (Cantonese)/to see/ # adapted from cc-cedict
睇 睇 [di4] {dai6} /to look down upon (classical)/to look at (Cantonese)/to see/ # adapted from cc-cedict
問題 问题 [wen4 ti2] {man6 tai4} /question/
佢 佢 [qu2] {keoi5} /he / she / it (Cantonese)/ # adapted from cc-cedict
"""


def _zip(text):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("dict.u8", text)
    return out.getvalue()


@pytest.fixture
def lang(tmp_path, monkeypatch):
    """Elige el idioma, con unos diccionarios que «se bajan» de mentira."""
    class Resp:
        def __init__(self, url):
            self.content = _zip(CANTO if "canto" in url else CEDICT)

        def raise_for_status(self): ...
        def __enter__(self): return self
        def __exit__(self, *a): ...
    asked = []
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    for name in ("_CONS", "_FOUND", "_WD", "_THREADS", "_FAILED_AT"):
        monkeypatch.setattr(wikdict, name, {})
    monkeypatch.setattr(wikdict.requests, "get", lambda url, **kw: asked.append(url) or Resp(url))

    def choose(code):
        config.SETTINGS_PATH.write_text(json.dumps({"language": code, "base_language": "en"}), encoding="utf-8")
        wikdict.prepare()
        return asked
    return choose


def test_chinese_words_are_found_in_both_scripts(lang):
    assert lang("zh") == ["https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip"]
    want = [("question", ""), ("problem", ""), ("issue", "")]       # sin el clasificador («CL:個|个[ge4]»)
    assert wikdict.lookup("问题") == want == wikdict.lookup("問題")
    # las referencias, en los caracteres del idioma y sin el pinyin con números
    assert wikdict.lookup("电梯") == [("elevator (see also 升降机)", "")]


def test_surnames_and_variants_go_last(lang):
    """«王» es antes un rey que un apellido, y «台», una plataforma."""
    lang("zh")
    assert [g for g, _ in wikdict.lookup("王")] == ["king or monarch", "best or strongest of its type", "surname Wang"]
    # «variante de 台» no dice nada de «台»
    assert [g for g, _ in wikdict.lookup("台")] == ["classical name for 颱", "platform"]
    assert [g for g, _ in wikdict.lookup("臺")][-1] == "old variant of 台"


def test_the_usual_reading_goes_first(lang):
    """«看» es «mirar» antes que «cuidar», que es la lectura con menos sentidos.
    Las partículas, al revés: «了» casi nunca es «terminar»."""
    lang("zh")
    assert [g for g, _ in wikdict.lookup("看")] == ["to look at; to see", "to read", "to look after"]  # la repetida, en su sitio
    assert [g for g, _ in wikdict.lookup("了")] == ["(completed action marker)", "to finish", "to settle"]


def test_people_and_cities_are_names(lang):
    """Para la lista de nivel. Los países se quedan: con ellos van los idiomas,
    los meses y los días de la semana, que en chino también son palabras."""
    lang("zh")
    assert wikdict.categories(["广州", "香港", "王"]) == {"广州": {"name"}, "香港": {""}, "王": {"", "name"}}


def test_cantonese_has_its_own_words_and_the_common_ones(lang):
    assert [u.split("/")[2] for u in lang("yue")] == ["cantonese.org", "www.mdbg.net"]
    # lo propio del cantonés, primero; y cada definición, una vez
    assert [g for g, _ in wikdict.lookup("睇")] == [
        "to look at (Cantonese)", "to look down upon (classical)", "to see", "(verb) to catch"]
    assert [g for g, _ in wikdict.lookup("問題")] == ["question", "problem", "issue"]
    assert wikdict.lookup("電梯") == [("elevator (see also 升降機)", "")]
    assert wikdict.lookup("佢") == [("he / she / it (Cantonese)", "")]      # una sola definición
    assert "电梯" not in wikdict.headwords()       # de ahí salen los caracteres de la lista de nivel


def test_the_old_files_make_way(lang, tmp_path):
    """Quien ya tenía el del Wikcionario se habría quedado con él."""
    for name in ("wikdict-yue-en.sqlite", "wikdict-zh-en.sqlite", "wikdict-de-en.sqlite"):
        (tmp_path / name).write_bytes(b"")
    lang("yue")
    assert sorted(p.name for p in tmp_path.glob("*.sqlite")) == [
        "wikdict-de-en.sqlite", "wikdict-yue-en-cccanto.sqlite", "wikdict-yue-en-cedict.sqlite"]


def test_a_letter_with_several_traditional_forms_takes_the_usual_one(monkeypatch):
    """Pesan más las palabras que más se usan: «里» es «裡» (dentro) por «這裡», y
    «只» se queda en «只» (solo) por «只是», aunque haya más palabras con «隻».
    Antes ganaba la última por orden de código."""
    monkeypatch.setattr(vocab, "_RANK_LISTS", {"zh": {w: i for i, w in enumerate(
        "只 里 这里 只是 怎么 公里 电梯".split(), 1)}})
    monkeypatch.setattr(wikdict, "headwords", lambda: {
        "里", "裡", "這裡", "公里", "只", "隻", "只是", "船隻", "隻身", "形單影隻", "電梯", "怎麼", "怎麽"})
    to = vocab._traditional()
    assert [to(w) for w in "里 只 电梯 公里 哪里 怎么 船只".split()] == "裡 只 電梯 公里 哪裡 怎麼 船隻".split()


def test_the_cantonese_dictionaries_belong_to_their_profile():
    for code in ("zh", "yue"):
        p = languages.PROFILES[code]
        urls = [p["wikdict_url_en"], *(p.get("wikdict_extra") or {}).values()]
        assert all(u.startswith("https://") and u.endswith(".zip") for u in urls), (code, urls)

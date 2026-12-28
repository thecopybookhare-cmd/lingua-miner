"""compare.js: what was written in the dictation against what is said, word by word."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

COMPARE = Path(__file__).resolve().parent.parent / "static" / "compare.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

SIGN = {"right": "", "near": "~", "wrong": "!", "missing": "-", "extra": "+"}


def compare(line, wrote, lang):
    js = f"console.log(JSON.stringify(require({json.dumps(str(COMPARE))}).compare(...{json.dumps([line, wrote, lang])})));"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def seen(line, wrote, lang):
    """The words of the line with a sign for each: "" right, ~ almost, ! wrong, - missing."""
    # the places come as JavaScript counts them: in UTF-16
    raw = line.encode("utf-16-le")
    return " ".join(SIGN[w["state"]] + raw[2 * w["from"]:2 * w["to"]].decode("utf-16-le") for w in compare(line, wrote, lang)["words"])


def score(line, wrote, lang):
    r = compare(line, wrote, lang)
    return [r["right"], len(r["words"])]


@pytest.mark.parametrize(("lang", "line", "wrote"), [
    ("fr", "Bonjour, je cherche une chambre pour ce soir.", "bonjour je cherche une chambre pour ce soir"),
    ("fr", "- Il n’aboie que pour les fantômes !", "IL N'ABOIE QUE POUR LES FANTÔMES"),
    ("fr", "Qu'est-ce que c'est ?", "qu est ce que cest"),
    ("fr", "L'homme, jusqu’à l'aube… d'accord", "lhomme jusqu'à l aube daccord"),
    ("fr", "Ma sœur, aujourd'hui", "ma soeur aujourd hui"),
    ("ca", "Porta-me'l, l'home d'en Pere és al col·legi.", "portamel l'home den pere és al collegi"),
    ("es", "¿Qué? ¡No me digas!", "qué no me digas"),
    ("en", "I don't know — it's Mary’s.", "i dont know its marys"),
    ("de", "Die Straße ist groß.", "die strasse ist gross"),
    ("it", "Dov'è l'amico dell'altro?", "dov è lamico dell' altro"),
    ("pt", "Um copo d'água, por favor.", "um copo dágua por favor"),
    ("nl", "Zo'n mooie dag, 's avonds.", "zon mooie dag s avonds"),
    ("ru", "Ещё раз: всё хорошо.", "еще раз все хорошо"),
    ("ko", "안녕하세요, 저는 학생입니다.", "안녕 하세요 저는학생입니다"),
    ("zh", "你好,我是学生。", "你好 我是学生"),
    ("yue", "佢哋喺邊度呀？", "佢哋喺邊度呀"),
    ("ja", "「コーヒーを飲みます。」", "コーヒーを 飲みます"),
])
def test_what_does_not_count(lang, line, wrote):
    """Capitals, punctuation, the kind of apostrophe, and where the spaces go."""
    r = compare(line, wrote, lang)
    assert {w["state"] for w in r["words"]} == {"right"}, seen(line, wrote, lang)
    assert r["right"] == len(r["words"]) and r["near"] == 0


def test_one_word_missing_does_not_fail_the_rest():
    line = "Il ne reste plus rien, mais essayez la maison du boulanger."
    assert seen(line, "il reste plus rien mais essayez maison du boulanger", "fr") == \
        "Il -ne reste plus rien mais essayez -la maison du boulanger"
    assert score(line, "il reste plus rien mais essayez maison du boulanger", "fr") == [9, 11]


def test_a_wrong_word_goes_with_the_one_that_looks_like_it():
    r = compare("Alors dormez dans la grange", "alors dormait la grande", "fr")
    assert [w["state"] for w in r["words"]] == ["right", "wrong", "missing", "right", "wrong"]
    assert r["right"] == 2


def test_an_accent_is_almost_right():
    r = compare("Les fantômes, déjà", "les fantomes deja", "fr")
    assert [w["state"] for w in r["words"]] == ["right", "near", "near"]
    assert (r["right"], r["near"]) == (3, 2), "it is shown, and it isn't failed"
    assert seen("Mañana será", "manana sera", "es") == "~Mañana ~será"
    assert seen("Schöne Grüße", "schone grusse", "de") == "~Schöne ~Grüße"
    assert seen("Мой чай", "мои чаи", "ru") == "~Мой ~чай"
    # in Japanese it isn't an accent: ga and ka are two sounds
    assert seen("がっこう", "かっこう", "ja") == "!が っ こ う"


def test_what_was_written_is_marked_too():
    """Its own words, as they were written, with the ones that aren't there."""
    wrote = "Je lui ai  bien demende"
    r = compare("Je lui ai déjà demandé", wrote, "fr")
    parts = [(wrote[w["from"]:w["to"]], w["state"]) for w in r["wrote"]]
    assert parts == [("Je", "right"), ("lui", "right"), ("ai", "right"), ("bien", "wrong"), ("demende", "wrong")]
    r = compare("Je sais", "je ne sais pas", "fr")
    assert [w["state"] for w in r["wrote"]] == ["right", "extra", "right", "extra"]
    assert (r["right"], len(r["words"])) == (2, 2)


def test_contractions_are_words_of_their_own():
    """In French, Catalan, Italian and Portuguese; in English the apostrophe is inside one."""
    assert seen("Je l'ai vu", "je ai vu", "fr") == "Je -l' ai vu"
    assert seen("L'home", "home", "ca") == "-L' home"
    assert seen("I don't", "I do", "en") == "I !don't"


@pytest.mark.parametrize(("lang", "figures", "letters"), [
    ("es", "Tengo 3 gatos", "tengo tres gatos"), ("es", "Son 45", "son cuarenta y cinco"), ("es", "Hay 22", "hay veintidós"),
    ("ca", "Són 25 anys", "són vint-i-cinc anys"), ("ca", "Són 2 noies i 38 nois", "són dues noies i trenta-vuit nois"),
    ("fr", "J'ai 1 sœur", "j'ai une sœur"), ("fr", "J'ai 21 ans", "j'ai vingt et un ans"),
    ("fr", "Le 71 et le 80", "le soixante et onze et le quatre-vingts"), ("fr", "Il a 97 ans", "il a quatre-vingt-dix-sept ans"),
    ("en", "He is 42", "he is forty-two"), ("en", "100 men", "a hundred men"),
    ("de", "Er ist 34", "er ist vierunddreißig"), ("it", "Sono 28 e 33", "sono ventotto e trentatré"),
    ("pt", "Tem 56 anos", "tem cinquenta e seis anos"), ("nl", "Hij is 62", "hij is tweeënzestig"),
    ("ru", "Ему 35 лет", "ему тридцать пять лет"),
    ("zh", "我23岁", "我二十三岁"), ("ja", "10時です", "十時です"),
])
def test_a_number_in_figures_or_in_letters(lang, figures, letters):
    for line, wrote in ((figures, letters), (letters, figures)):
        r = compare(line, wrote, lang)
        assert {w["state"] for w in r["words"]} == {"right"}, seen(line, wrote, lang)
    # one number isn't another
    assert "wrong" in {w["state"] for w in compare(figures, "".join("7" if c.isdigit() else c for c in figures), lang)["words"]}


def test_a_number_nobody_spells_is_only_itself():
    assert score("En 1984", "en 1984", "fr") == [2, 2]
    assert score("En 1984", "en mille", "fr") == [1, 2]
    assert score("Hay 3", "hay 3", "xx") == [2, 2], "nor in a language without a table"


def test_without_spaces_it_goes_by_characters():
    assert seen("我是学生。", "我是先生", "zh") == "我 是 !学 生"
    assert seen("今日は寒い", "今日寒い", "ja") == "今 日 -は 寒 い"
    assert seen("去KTV吧", "去ktv吧", "zh") == "去 KTV 吧"
    # a character outside the first plane: the places are the browser's
    assert seen("𠮷野家へ", "野家へ", "ja") == "-𠮷 野 家 へ"


@pytest.mark.parametrize("line", ["♪", "♪ ♪", "[música]", "(risas)", "[Musique douce] ♪", "（笑い声）", "【音楽】", "- …", ""])
def test_lines_nobody_says(line):
    assert compare(line, "algo", "es")["words"] == []


def test_what_is_not_said_does_not_count():
    """The notes for the deaf, and who speaks."""
    assert seen("[Porte] Entrez (soupir) donc", "entrez donc", "fr") == "Entrez donc"
    assert seen("MARIE : Entrez ! - JEAN-PAUL: Merci.", "entrez merci", "fr") == "Entrez Merci"
    assert seen("（太郎）はい", "はい", "ja") == "は い"
    assert seen("♪ Allons enfants ♪", "allons enfants", "fr") == "Allons enfants", "a song is said too"
    assert seen("NON ! Il dit : oui", "non il dit oui", "fr") == "NON Il dit oui"


def test_nothing_written():
    assert seen("Il est tard", "", "fr") == "-Il -est -tard"
    assert score("Il est tard", " … ", "fr") == [0, 3]


def test_very_long_lines():
    line = " ".join(f"mot{i}" for i in range(300))
    wrote = " ".join(f"mot{i}" for i in range(300) if i % 10)
    r = compare(line, wrote, "fr")
    assert (r["right"], len(r["words"])) == (270, 300)
    han = "天地玄黃宇宙洪荒日月盈昃辰宿列張" * 15
    assert score(han, han, "zh") == [240, 240]

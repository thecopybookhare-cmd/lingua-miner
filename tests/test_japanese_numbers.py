"""How numbers are read in Japanese with what they count (app/japanese_numbers.py)."""
import pytest

from app import japanese_numbers, languages, nlp, readings


@pytest.mark.parametrize("said, read", [(k, v) for k, v in (pair.split("=") for pair in """
一人=ひとり 二人=ふたり 三人=さんにん 四人=よにん 十一人=じゅういちにん 十四人=じゅうよにん 何人=なんにん 二人目=ふたりめ
一時=いちじ 四時=よじ 七時=しちじ 九時=くじ 九時半=くじはん 十九時=じゅうくじ 何時=なんじ 四時間=よじかん
一分=いっぷん 二分=にふん 三分=さんぷん 四分=よんぷん 五分=ごふん 六分=ろっぷん 八分=はっぷん 二十分=にじゅっぷん 三十五分=さんじゅうごふん
何分=なんぷん 十分前=じゅっぷんまえ 五分間=ごふんかん 四月=しがつ 七月=しちがつ 九月=くがつ 十二月=じゅうにがつ 何月=なんがつ
二日=ふつか 三日=みっか 四日=よっか 五日=いつか 六日=むいか 七日=なのか 八日=ようか 九日=ここのか 十日=とおか 二十日=はつか
十一日=じゅういちにち 十四日=じゅうよっか 二十四日=にじゅうよっか 二日間=ふつかかん 一日間=いちにちかん 三日前=みっかまえ
一歳=いっさい 三歳=さんさい 八歳=はっさい 十歳=じゅっさい 十八歳=じゅうはっさい 二十歳=はたち 二十一歳=にじゅういっさい 何歳=なんさい
一回=いっかい 三回=さんかい 六回=ろっかい 三階=さんがい 何階=なんがい 一個=いっこ 六ヶ月=ろっかげつ 一か月=いっかげつ 三ヶ月=さんかげつ
一本=いっぽん 二本=にほん 三本=さんぼん 六本=ろっぽん 何本=なんぼん 三匹=さんびき 一杯=いっぱい 百本=ひゃっぽん 千本=せんぼん
一冊=いっさつ 一週間=いっしゅうかん 二週間=にしゅうかん 八週間=はっしゅうかん 四年=よねん 四年生=よねんせい 九年=きゅうねん 四年間=よねんかん
三百=さんびゃく 六百=ろっぴゃく 八百=はっぴゃく 三千=さんぜん 八千=はっせん 二十三=にじゅうさん 一万=いちまん 三百六十五日=さんびゃくろくじゅうごにち
千九百九十九年=せんきゅうひゃくきゅうじゅうきゅうねん
""".split())])
def test_in_kanji(said, read):
    assert japanese_numbers.read(said) == [(said, read)]


@pytest.mark.parametrize("said, read", [
    ("1人", [("1人", "ひとり")]), ("２人", [("２人", "ふたり")]), ("3人", [("3", ""), ("人", "にん")]),
    ("4人", [("4", ""), ("人", "にん")]), ("3分", [("3", ""), ("分", "ぷん")]), ("15分", [("15", ""), ("分", "ふん")]),
    ("20歳", [("20歳", "はたち")]), ("2日", [("2日", "ふつか")]), ("24日", [("24日", "にじゅうよっか")]), ("25日", [("25", ""), ("日", "にち")]),
    ("3本", [("3", ""), ("本", "ぼん")]), ("10時半", [("10", ""), ("時半", "じはん")]), ("2027年", [("2027", ""), ("年", "ねん")]),
])
def test_in_figures_only_what_they_count(said, read):
    """A figure is understood; what changes is what comes after."""
    assert japanese_numbers.read(said) == read


def test_both_where_it_can_be_either():
    assert japanese_numbers.read("十分") == [("十分", "じゅうぶん, じゅっぷん")]
    assert japanese_numbers.read("一日") == [("一日", "いちにち, ついたち")]
    assert japanese_numbers.read("一日中") == [("一日中", "いちにちじゅう")], "but not here"


@pytest.mark.parametrize("said", ["何", "人", "二〇二七年", "三日月", "百科", "行く", "", "一一", "一人前", "三々五々", "九九九万億"])
def test_what_it_does_not_know_it_leaves(said):
    assert japanese_numbers.read(said) is None


@pytest.mark.parametrize("line, want", [
    ("二十歳の人が三人", ["はたち", "ひと", "さんにん"]), ("今、何時何分？", ["いま", "なんじ", "なんぷん"]),
    ("六時半に一人で行く", ["ろくじはん", "ひとり", "い"]), ("3ヶ月前に", ["かげつまえ"]), ("一番好きだ", ["いちばん", "す"]),
    ("十月一日だ", ["じゅうがつ", "ついたち"]), ("二人一組で", ["ふたり", "ひとくみ"]),
])
def test_in_a_line(monkeypatch, line, want):
    pytest.importorskip("MeCab"), pytest.importorskip("ipadic")
    monkeypatch.setattr(nlp, "_spacy", lambda: None)
    with languages.held("ja"):
        assert [k for _, k in readings._line(line) if k] == want
        assert readings.kana("九時半", "") == "くじはん" and readings.kana("三本", "三本の木") == "さんぼん"

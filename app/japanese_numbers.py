"""How a Japanese number is read together with what it counts.

The splitters read it piece by piece: 一人 «ichi nin», 三本 «san hon». It is «hitori» and
«sanbon»: some have a word of their own, and in many others the sounds change. Which ones
is a matter of rule, so here are the rules, for the counters that are heard every day.
"""
import re

_UNITS = dict(zip("一二三四五六七八九", "いち に さん よん ご ろく なな はち きゅう".split(), strict=True))
_TENS = {"十": 10, "百": 100, "千": 1000}
# It takes the place of the end of the number before some counters: いち, いっ
_SHORT = {1: ("いち", "いっ"), 6: ("ろく", "ろっ"), 8: ("はち", "はっ"), 10: ("じゅう", "じゅっ"), 100: ("ひゃく", "ひゃっ")}
_K, _S, _H = (1, 6, 8, 10, 100), (1, 8, 10), (1, 6, 8, 10, 100)
WHAT = 3                                 # 何本 is «nanbon», like 三本: it changes what three does

# {counter: (how it is read, before which numbers they are shortened, {last figure: how it is read then})}
_COUNTED = {
    "分": ("ふん", _H, dict.fromkeys((*_H, 3, 4, 1000), "ぷん")),
    "本": ("ほん", _H, {**dict.fromkeys(_H, "ぽん"), 3: "ぼん", 1000: "ぼん"}),
    "匹": ("ひき", _H, {**dict.fromkeys(_H, "ぴき"), 3: "びき", 1000: "びき"}),
    "杯": ("はい", _H, {**dict.fromkeys(_H, "ぱい"), 3: "ばい", 1000: "ばい"}),
    "回": ("かい", _K, {}), "階": ("かい", _K, {3: "がい"}), "個": ("こ", _K, {}),
    **dict.fromkeys(("ヶ月", "ケ月", "か月", "カ月", "ヵ月"), ("かげつ", _K, {})),
    **dict.fromkeys(("ヶ国", "か国", "カ国"), ("かこく", _K, {})), **dict.fromkeys(("ヶ所", "か所", "カ所", "箇所"), ("かしょ", _K, {})),
    "歳": ("さい", _S, {}), "才": ("さい", _S, {}), "冊": ("さつ", _S, {}), "週間": ("しゅうかん", _S, {}),
    "頭": ("とう", _S, {}), "着": ("ちゃく", _S, {}), "足": ("そく", _S, {3: "ぞく"}),
    "人": ("にん", (), {}), "時": ("じ", (), {}), "月": ("がつ", (), {}), "年": ("ねん", (), {}), "日": ("にち", (), {}), "組": ("くみ", (), {}),
}
# The other way some figures have, before these
_OTHER = {"人": {4: "よ"}, "年": {4: "よ"}, "時": {4: "よ", 7: "しち", 9: "く"}, "月": {4: "し", 7: "しち", 9: "く"}}
_WHOLE = {("組", 1): "ひとくみ", ("組", 2): "ふたくみ", ("人", 1): "ひとり", ("人", 2): "ふたり", ("歳", 20): "はたち", ("才", 20): "はたち",
          **{("日", n): read for n, read in zip((1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 14, 20, 24), (
              "いちにち", "ふつか", "みっか", "よっか", "いつか", "むいか", "なのか", "ようか", "ここのか", "とおか",
              "じゅうよっか", "はつか", "にじゅうよっか"), strict=True)}}
# Two words written the same: 十分 is also «enough», and 一日 the first of the month
_EITHER = {"十分": "じゅうぶん, じゅっぷん", "一日": "いちにち, ついたち", "1日": "いちにち, ついたち",
           "一日中": "いちにちじゅう", "1日中": "いちにちじゅう"}
_AFTER = {"間": "かん", "半": "はん", "前": "まえ", "目": "め", "生": "せい"}
_NUMBER = re.compile(r"(?P<number>何|[一二三四五六七八九十百千万]+|[0-9０-９]+)"
                     rf"(?:(?P<counter>{'|'.join(_COUNTED)})(?P<after>(?<=[分日時年])間|(?<=時)半|(?<!人)前|目|(?<=年)生)?)?")


def _value(said: str) -> int | None:
    """二十三 is 23. None if it isn't written so (二〇二七)."""
    if said.isdecimal():
        return int(said)
    above, _, below = said.rpartition("万")
    if above:
        over, rest = _value(above), _value(below) if below else 0
        return None if over is None or rest is None or "万" in above else over * 10000 + rest
    total, digit, last = 0, 0, 10000
    for c in below:
        if c in _TENS:
            if _TENS[c] >= last:
                return None
            last = _TENS[c]
            total, digit = total + (digit or 1) * last, 0
        elif digit:
            return None
        else:
            digit = list(_UNITS).index(c) + 1
    return total + digit or None


def _kana(n: int) -> str:
    if n >= 10000:
        return _kana(n // 10000) + "まん" + (_kana(n % 10000) if n % 10000 else "")
    out = ""
    for size, name, odd in ((1000, "せん", {3: "さんぜん", 8: "はっせん"}),
                            (100, "ひゃく", {3: "さんびゃく", 6: "ろっぴゃく", 8: "はっぴゃく"}), (10, "じゅう", {})):
        many, n = divmod(n, size)
        out += "" if not many else odd.get(many) or ("" if many == 1 else list(_UNITS.values())[many - 1]) + name
    return out + (list(_UNITS.values())[n - 1] if n else "")


def read(said: str) -> list[tuple[str, str]] | None:
    """[(what is written, how it is read or "")] of a number, with what it counts. None if it isn't one."""
    if said in _EITHER:
        return [(said, _EITHER[said])]
    m = _NUMBER.fullmatch(said)
    if not m or said == "何":
        return None
    number, counter, after = m["number"], m["counter"] or "", _AFTER.get(m["after"] or "", "")
    n = WHAT if number == "何" else _value(number)
    if n is None or not 0 < n < 10 ** 8:
        return None
    figures = number.isdecimal()
    if not counter:
        return None if figures else [(said, _kana(n))]
    whole = _WHOLE.get((counter, n)) if number != "何" else None
    if whole:
        return [(said, whole + after)]
    last = next(n % size // (size // 10) * (size // 10) if size > 10 else n % 10
                for size in (10, 100, 1000, 10000, 10 ** 9) if n % size)
    last = last if last < 10 else 10 ** (len(str(last)) - 1)        # 30 does what 10 does
    plain, short, changed = _COUNTED[counter]
    counted = changed.get(last, plain) + after
    if figures:
        return [(number, ""), (said[len(number):], counted)]
    if number == "何":
        return [(said, "なん" + counted)]
    kana = _kana(n)
    if last in short:
        kana = kana.removesuffix(_SHORT[last][0]) + _SHORT[last][1]
    elif last in _OTHER.get(counter, {}):
        kana = kana.removesuffix(list(_UNITS.values())[last - 1]) + _OTHER[counter][last]
    return [(said, kana + counted)]

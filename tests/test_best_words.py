"""«Mejores palabras»: which words of a film are worth a card, and in which line."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BEST = ROOT / "static" / "best.js"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

KNOWN = {w: "known" for w in ("je", "le", "être", "dans", "avec", "et", "la", "maison", "grand")}


def _line(text, start=0.0, end=None, **pos):
    """A line, a word per token. `pos`: the ones that aren't nouns; "word_5_2" sets how
    common it is."""
    tokens = []
    for raw in text.split():
        word = raw.strip(".,…?!")
        kind, _, zipf = str(pos.get(word, "NOUN")).partition(":")
        tokens.append({"t": word, "lemma": word.lower(), "pos": kind, "is_word": True,
                       "zipf": float(zipf or 5), "ws": "" if raw != word else " "})
        if raw != word:
            tokens.append({"t": raw[len(word):], "lemma": "", "pos": "", "is_word": False, "zipf": 0, "ws": " "})
    return {"start": start, "end": start + 2 if end is None else end, "text": text, "tokens": tokens}


def _rank(segs, status=None, carded=(), floor=3.5, limit=30):
    js = (f"const {{ bestWords }} = require({json.dumps(str(BEST))});"
          f"const st = {json.dumps(KNOWN | (status or {}))};"
          f"console.log(JSON.stringify(bestWords({json.dumps(segs)}, {{ stateOf: (l) => st[l] || 'unknown',"
          f" floor: {floor}, carded: new Set({json.dumps(list(carded))}), limit: {limit} }})));")
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _names(rows):
    return [r["lemma"] for r in rows]


@needs_node
def test_a_new_and_frequent_word_with_its_line():
    rows = _rank([_line("Je le grenier et la maison."), _line("Je et la grand maison.", 5)])
    assert rows == [{"lemma": "grenier", "word": "grenier", "at": 0, "times": 1, "news": 1}]


@needs_node
@pytest.mark.parametrize("state", ["known", "learning", "ignored", "tracking"])
def test_a_word_with_a_state_is_not_offered(state):
    assert _rank([_line("Je le grenier et la maison.")], {"grenier": state}) == []


@needs_node
def test_nor_names_numbers_rare_words_or_the_ones_with_a_card():
    assert _rank([_line("Je et la maison avec Marie.", Marie="PROPN")]) == []
    assert _rank([_line("Je et la maison avec douze.", douze="NUM")]) == []
    assert _rank([_line("Je et la maison avec 1998.")]) == []
    assert _rank([_line("Je et la maison avec grenier.", grenier="NOUN:2.1")]) == []
    assert _rank([_line("Je et la maison avec grenier.")], carded=["grenier"]) == []


@needs_node
def test_a_name_taken_for_a_noun_now_and_then_is_still_a_name():
    named, noun = _line("Je et la maison avec Marie.", Marie="PROPN"), _line("Marie et la grand maison.", 5)
    assert _rank([named, noun]) == []
    # and a word taken for a name once, at the start of a line, isn't lost
    first = _line("Grenier et la grand maison.", 9, Grenier="PROPN")
    rows = _rank([first, _line("Je le grenier et la maison.", 12), _line("Le grand grenier et la maison.", 15)])
    assert _names(rows) == ["grenier"] and rows[0]["at"] == 1, "not in the line where it's read as a name"


@needs_node
def test_each_word_once_in_the_line_where_it_is_the_only_new_one():
    two = _line("Je le grenier et la lampe.")
    rows = _rank([two, _line("Je et la maison avec grenier.", 5)])
    assert [(r["lemma"], r["at"], r["times"], r["news"]) for r in rows] == [
        ("grenier", 1, 2, 1), ("lampe", 0, 1, 2)]


def _hard(n, start=0.0, **zipf):
    """A line with that many new words, all of its own."""
    words = [f"{'abcdefghij'[int(start) % 10]}{'abcdefghij'[k]}x" for k in range(n)]
    return _line("Le " + " ".join(words) + ".", start, **{w: f"NOUN:{zipf.get('zipf', 5)}" for w in words})


@needs_node
def test_a_beginner_gets_words_from_harder_lines():
    """Whoever is starting has three new words or more in nearly every line."""
    rows = _rank([_hard(4, 0), _hard(3, 1), _hard(6, 2), _line("Je et la maison avec grenier.", 30, grenier="NOUN:3.6")])
    assert (rows[0]["lemma"], rows[0]["news"]) == ("grenier", 1), "however rare, the good lines go before"
    assert len(rows) == 10 and {r["news"] for r in rows[1:]} == {3, 4, 6}
    # the most useful, as in the others
    rows = _rank([_hard(6, 0, zipf=4), _hard(6, 1, zipf=6)])
    assert [r["at"] for r in rows] == [1] * 6 + [0] * 4


@needs_node
def test_the_harder_lines_only_fill_up_to_ten():
    good = [_line(f"Je et la maison avec w{c}x.", 10 + i) for i, c in enumerate("abcdefghijkl")]
    count = [[r["news"] for r in _rank([_hard(5), *good[:n]])] for n in (12, 10, 8)]
    assert count == [[1] * 12, [1] * 10, [1] * 8 + [5] * 2]


@needs_node
def test_of_the_harder_lines_the_one_with_fewest_new_words():
    five, three = _line("Le grenier avec lampe et tapis porte table.", 0), _line("grenier avec lampe tapis", 10)
    assert {r["at"] for r in _rank([five, three]) if r["lemma"] in ("grenier", "lampe", "tapis")} == {1}
    cut, whole = _line("Le grenier avec lampe et tapis", 0), _line("Le grenier avec lampe et tapis.", 10)
    assert {r["at"] for r in _rank([cut, whole])} == {1}, "and with as many, the whole one"
    assert _names(_rank([_line("Le grenier avec Marie et rare.", Marie="PROPN", rare="NOUN:2")])) == ["grenier"]


@needs_node
def test_a_whole_line_neither_short_nor_long():
    whole = _line("Je et la maison avec grenier.", 60)
    short, half = _line("Grenier.", 5), _line("Je et la grenier avec", 20)
    long = _line(" ".join(["Je et la maison avec"] * 4) + " grenier.", 40)
    assert [_rank([x, whole])[0]["at"] for x in (short, half, long)] == [1, 1, 1]
    # the end of a sentence that began in the line before
    assert _rank([_line("Je et la maison", 2), _line("dans le grand grenier.", 4), whole])[0]["at"] == 2
    # there is nothing better: it is offered all the same
    assert _rank([short])[0]["at"] == 0


@needs_node
def test_the_only_new_one_comes_before_a_better_cut_line():
    alone, better = _line("Je et la grenier avec", 5), _line("Je le grenier et la lampe.", 20)
    assert _rank([better, alone])[0]["at"] == 1


@needs_node
def test_in_order_of_use_frequent_and_said_again():
    segs = [_line("Je et la maison avec rare.", 0, rare="NOUN:3.6"),
            _line("Je et la maison avec souvent.", 5, souvent="ADV:5.6"),
            *[_line("Je et la maison avec grenier.", 10 + i, grenier="NOUN:5.0") for i in range(5)]]
    assert _names(_rank(segs)) == ["grenier", "souvent", "rare"], "said five times counts as more frequent"
    assert _names(_rank(segs[:3])) == ["souvent", "grenier", "rare"]


@needs_node
def test_the_words_of_the_grammar_go_last():
    """They are the most frequent of all: for somebody just starting, the list was «de», «que», «pour»."""
    segs = [_line("Je et la maison pour.", 0, pour="ADP:6.9"), _line("Je et la maison avec grenier.", 5)]
    assert _names(_rank(segs)) == ["grenier", "pour"]


@needs_node
def test_no_more_than_asked_for():
    segs = [_line(f"Je et la maison avec w{c}x.", i) for i, c in enumerate("abcdefghijklmnopqrstuvwxyz")]
    assert len(_rank(segs, limit=10)) == 10
    assert _rank([]) == [] and _rank([{"start": 0, "end": 1, "text": "x"}]) == []


@needs_node
def test_nor_one_whose_card_goes_by_the_form_it_was_said_in():
    """The card of a verb has its own dictionary form, not always the one of the line."""
    line = _line("Je et la maison Débordait.", Débordait="VERB")
    line["tokens"][4]["lemma"] = "débord"
    assert _names(_rank([line])) == ["débord"]
    assert _rank([line], carded=["déborder", "débordait"]) == []

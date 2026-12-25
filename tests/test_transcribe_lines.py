"""The lines that are saved from what Whisper hears."""
from types import SimpleNamespace as N

import pytest

from app import transcribe as T


def seg(*words, logprob=-0.2):
    """words: (text, start, end)"""
    ws = [N(word=w, start=a, end=b) for w, a, b in words]
    return N(start=ws[0].start, end=ws[-1].end, text="".join(w.word for w in ws), words=ws, avg_logprob=logprob)


def lines(*segs, offset=0.0):
    return [(round(x["start"], 2), round(x["end"], 2), x["text"]) for x in T._build(segs, offset)]


def test_sentences_with_a_silence_between_them_are_lines_of_their_own():
    """Whisper sometimes gives half a minute as a single line."""
    s = seg((" Hello.", 1, 1.5), (" Who", 9, 9.2), (" is", 9.2, 9.3), (" it?", 9.3, 9.6), (" Me.", 20, 20.4))
    assert lines(s, offset=100) == [(101, 101.5, "Hello."), (109, 109.6, "Who is it?"), (120, 120.4, "Me.")]
    out = T._build([s], 100)
    assert [[w["w"] for w in x["words"]] for x in out] == [["Hello."], ["Who", "is", "it?"], ["Me."]]
    assert out[1]["words"][0]["start"] == 109 and out[1]["tokens"]


def test_a_normal_line_stays_as_it_is():
    s = seg((" No.", 1, 1.3), (" I", 1.4, 1.5), (" won't.", 1.5, 2))
    assert lines(s) == [(1, 2, "No. I won't.")]
    # Mr. isn't the end of a sentence: without a pause it goes on
    s = seg((" Mr.", 1, 1.3), (" Smith", 1.35, 1.8), (" came", 1.8, 2.2))
    assert lines(s) == [(1, 2.2, "Mr. Smith came")]


def test_a_long_line_is_cut_at_the_end_of_a_sentence_without_a_pause():
    words = [(f" w{i}{'.' if i % 10 == 9 else ''}", i * 0.5, i * 0.5 + 0.5) for i in range(40)]
    assert [(a, b) for a, b, _ in lines(seg(*words))] == [(0, 10), (10, 20)]


def test_a_long_silence_cuts_even_without_a_full_stop():
    assert lines(seg((" and", 1, 1.4), (" then", 6, 6.4))) == [(1, 1.4, "and"), (6, 6.4, "then")]


def test_languages_without_spaces():
    assert [x[2] for x in lines(seg(("你", 1, 1.2), ("好", 1.2, 1.5), ("。", 1.5, 1.6), ("谁", 4, 4.2), ("？", 4.2, 4.3)))] == ["你好。", "谁？"]


def test_a_line_without_the_times_of_its_words():
    s = N(start=1.0, end=3.0, text=" Hi there. ", words=None, avg_logprob=-0.1)
    assert lines(s) == [(1, 3, "Hi there.")]


@pytest.mark.parametrize("n", [1, 7, 60])
def test_no_word_is_lost(n):
    words = [(f" w{i}{'.' if i % 3 == 0 else ''}", i * 1.1, i * 1.1 + 0.4) for i in range(n)]
    out = T._build([seg(*words)], 0)
    assert " ".join(x["text"] for x in out) == "".join(w for w, _, _ in words).strip()
    assert sum(len(x["words"]) for x in out) == n

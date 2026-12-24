"""The subtitle files Netflix's own player reads: TTML (dfxp, imsc, simplesdh)."""
import pytest

from app import subs

HEAD = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<tt xmlns="http://www.w3.org/ns/ttml" xmlns:tts="http://www.w3.org/ns/ttml#styling" '
        'xmlns:ttp="http://www.w3.org/ns/ttml#parameter" {attrs} xml:lang="ca">'
        '<head><styling>{styles}</styling></head><body><div>{body}</div></body></tt>')


def tt(body, attrs='ttp:tickRate="10000000"', styles=""):
    return HEAD.format(attrs=attrs, styles=styles, body=body)


def test_ticks_breaks_and_spans():
    text = tt('<p begin="10010000t" end="34200000t" xml:id="s1">Bon dia,<br/>'
              '<span tts:fontStyle="italic">Maria</span>.</p>')
    assert subs.parse_ttml(text) == [{"start": 1.001, "end": 3.42, "text": "Bon dia, Maria."}]


@pytest.mark.parametrize("begin,end,start,stop", [
    ("00:00:10.500", "00:00:12.000", 10.5, 12.0),
    ("00:01:00", "00:01:02", 60.0, 62.0),
    ("10.5s", "12s", 10.5, 12.0),
    ("1500ms", "2500ms", 1.5, 2.5),
    ("00:00:10:12", "00:00:11:00", 10.5, 11.0),          # hh:mm:ss:frames at 24
    ("48f", "72f", 2.0, 3.0),
])
def test_time_formats(begin, end, start, stop):
    text = tt(f'<p begin="{begin}" end="{end}">Hola</p>', 'ttp:frameRate="24"')
    (seg,) = subs.parse_ttml(text)
    assert (seg["start"], seg["end"]) == (pytest.approx(start), pytest.approx(stop))


def test_dur_instead_of_end():
    (seg,) = subs.parse_ttml(tt('<p begin="1s" dur="2s">Hola</p>'))
    assert seg["end"] == pytest.approx(3.0)


def test_two_speakers_at_once_are_one_line():
    text = tt('<p begin="1s" end="3s">- Vens?</p><p begin="1s" end="3s">- Ara vinc.</p>'
              '<p begin="4s" end="5s">Bé.</p>')
    assert [s["text"] for s in subs.parse_ttml(text)] == ["Vens? - Ara vinc.", "Bé."]


def test_annotations_go_and_order_is_by_time():
    text = tt('<p begin="9s" end="10s">Adeu</p><p begin="1s" end="2s">[música]</p>'
              '<p begin="3s" end="4s">(Lola) Hola</p>')
    assert [s["text"] for s in subs.parse_ttml(text)] == ["Hola", "Adeu"]


def test_furigana_is_not_read_twice():
    styles = '<style xml:id="rt" tts:ruby="text"/><style xml:id="rb" tts:ruby="base"/>'
    text = tt('<p begin="1s" end="2s"><span style="rb">漢字</span><span style="rt">かんじ</span>です'
              '<span tts:ruby="text">x</span></p>', styles=styles)
    assert subs.parse_ttml(text)[0]["text"] == "漢字です"


@pytest.mark.parametrize("text", [
    "", "not xml", "<tt", "<html><p begin='1s' end='2s'>x</p>",
    '<!DOCTYPE tt [<!ENTITY a "aaaa">]><tt xmlns="http://www.w3.org/ns/ttml"><body/></tt>',
])
def test_what_is_not_a_subtitle_file_gives_nothing(text):
    assert subs.parse_ttml(text) == []


def test_a_line_with_no_times_is_skipped():
    assert subs.parse_ttml(tt('<p>Hola</p><p begin="x" end="2s">Hola</p>')) == []

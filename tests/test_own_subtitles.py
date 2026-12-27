"""The subtitles of the files a person opens: an .srt in an old encoding."""
import json

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, db, subs


@pytest.fixture
def c(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", db.connect(tmp_path / "t.db"))
    return TestClient(main.app)


def study(lang):
    config.write_settings({"language": lang, "language_chosen": True})


def cue(text):
    return f"1\r\n00:00:01,000 --> 00:00:02,500\r\n{text}\r\n\r\n"


# ---------- the encoding of a file ----------

@pytest.mark.parametrize("lang,encoding,said", [
    ("fr", "utf-8", "Où est la sœur du garçon ?"),
    ("fr", "utf-8-sig", "Où est la sœur du garçon ?"),
    ("fr", "utf-16", "Où est la sœur du garçon ?"),             # with its mark, little endian
    ("fr", "cp1252", "Où est la sœur du garçon ?"),
    ("ca", "cp1252", "Això és l'última cançó, Núria."),
    ("es", "latin-1", "¿Mañana vendrá el pingüino?"),
    ("de", "cp1252", "Schöne Grüße, großer Bär."),
    ("ru", "cp1251", "Привет, как твои дела сегодня?"),
    ("ja", "cp932", "今日はとても寒いですね。"),
    ("ko", "cp949", "오늘은 날씨가 정말 춥네요."),
    ("zh", "gb18030", "你知道他今天为什么没有来吗？"),
    ("zh", "big5", "你知道他今天為什麼沒有來嗎？"),
    ("yue", "big5hkscs", "佢今日點解冇嚟呀？我唔知道。"),
    ("yue", "gb18030", "你知道他今天为什么没有来吗？"),
])
def test_a_file_is_read_in_its_encoding(lang, encoding, said):
    assert said in subs.read_text(cue(said).encode(encoding), lang)


def test_utf16_the_other_way_round():
    raw = b"\xfe\xff" + cue("Où est-elle ?").encode("utf-16-be")
    assert [x["text"] for x in subs.parse_subtitles(subs.read_text(raw, "fr"))] == ["Où est-elle ?"]


@pytest.mark.parametrize("lang", ["fr", "ru", "zh", "ja", "ko"])
def test_a_damaged_byte_does_not_spoil_a_good_file(lang):
    """Read whole as if it were an old one, every accent would come out wrong. Before,
    only the damaged letter did."""
    said = {"fr": "Où étais-tu, ma chère sœur ?", "ru": "Где ты был вчера?", "zh": "你昨天在哪里？",
            "ja": "昨日どこにいたの？", "ko": "어제 어디 있었어?"}[lang]
    raw = cue(said).encode() + b"2\r\n00:00:03,000 --> 00:00:04,000\r\n\xff.\r\n"
    text = subs.read_text(raw, lang)
    assert said in text and text.count("\ufffd") == 1


def test_what_fits_nowhere_is_read_as_before():
    raw = cue("abc").encode() + b"\xff\xff\xff"
    assert "abc" in subs.read_text(raw, "ja")


def test_an_attached_file_keeps_its_accents(c):
    study("fr")
    sid = db.create_session(main.CON, title="x", source_type="local", media_path="/x.mp4", srt_source="none",
                            model_size="-", duration_secs=60, transcript_json="[]", language="fr")
    r = c.post(f"/api/sessions/{sid}/subtitles", files={"file": ("a.srt", cue("Déjà vu, garçon.").encode("cp1252"))})
    assert r.json() == {"segments": 1}
    assert json.loads(db.get_session(main.CON, sid)["transcript_json"])[0]["text"] == "Déjà vu, garçon."

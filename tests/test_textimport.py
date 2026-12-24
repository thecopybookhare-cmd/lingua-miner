"""Importing text: splitting into sentences and creating the reading session.

A book comes in the same way as a subtitle, so the only new thing that can break
is the sentence splitting. And there what shows most is splitting where one
shouldn't: if a whole chapter comes out as a single "sentence", the card carries
three paragraphs and is no use.
"""
import io
import zipfile

from fastapi.testclient import TestClient

import app.main as main
from app import textimport as T


def client(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def _wait(jid, timeout=30):
    import time
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = main.jobs.get(jid)
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.05)
    raise TimeoutError(jid)


# ---------- sentence splitting ----------

def test_splits_on_normal_punctuation():
    assert T.split_sentences("Una cosa. Otra cosa! ¿Y esta?") == [
        "Una cosa.", "Otra cosa!", "¿Y esta?"]


def test_dialogue_dashes_start_a_sentence():
    """In a novel in Spanish and Catalan what follows the full stop is a dash, not a
    capital. Without allowing for it, the chapter came out in one piece."""
    fs = T.split_sentences("—No vinc —va dir ell. —Per què no?")
    assert len(fs) == 2 and fs[1].startswith("—Per")


def test_initials_do_not_end_a_sentence():
    assert T.split_sentences("És de J. R. R. Tolkien. És llarg.") == [
        "És de J. R. R. Tolkien.", "És llarg."]


def test_common_abbreviations_survive():
    assert T.split_sentences("Vive en EE. UU. desde 2020.") == [
        "Vive en EE. UU. desde 2020."]


def test_short_sentences_still_split():
    """The abbreviation guard must not swallow a real sentence."""
    assert T.split_sentences("¿Vienes? Sí. Vamos.") == ["¿Vienes?", "Sí.", "Vamos."]


def test_cjk_punctuation():
    assert T.split_sentences("我昨天看了電影。你想做什麼？") == [
        "我昨天看了電影。", "你想做什麼？"]


def test_paragraphs_are_not_glued_together():
    """A line break inside a paragraph joins; between paragraphs, it doesn't."""
    fs = T.split_sentences("Primera línia.\n\nSegon paràgraf que\nsegueix.")
    assert fs == ["Primera línia.", "Segon paràgraf que segueix."]


def test_segments_carry_the_index_as_time():
    """There are no timings, but start/end keep the order and the indexing that all
    the code already uses: that way there is no second path to maintain."""
    segs = T.to_segments("Una. Dos. Tres.")
    assert [s["start"] for s in segs] == [0.0, 1.0, 2.0]
    assert all(s["end"] == s["start"] + 1 for s in segs)


# ---------- epub ----------

def _epub(tmp_path, capitulos, titulo="Un libro"):
    p = tmp_path / "libro.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        items = "".join(f'<item id="c{i}" href="c{i}.xhtml" '
                        'media-type="application/xhtml+xml"/>'
                        for i in range(len(capitulos)))
        refs = "".join(f'<itemref idref="c{i}"/>' for i in range(len(capitulos)))
        z.writestr("content.opf",
                   f'<package><metadata><dc:title>{titulo}</dc:title></metadata>'
                   f"<manifest>{items}</manifest><spine>{refs}</spine></package>")
        for i, c in enumerate(capitulos):
            z.writestr(f"c{i}.xhtml", f"<html><body><p>{c}</p></body></html>")
    return p


def test_epub_text_and_title(tmp_path):
    p = _epub(tmp_path, ["Primer capítulo.", "Segundo capítulo."], "Mi novela")
    assert T.title_from(p, "") == "Mi novela"
    txt = T.read_text(p)
    assert "Primer capítulo." in txt and "Segundo capítulo." in txt


def test_epub_follows_the_spine_order(tmp_path):
    """Inside the zip the chapters can be in any order; reading them as they come
    mixes up the book."""
    p = tmp_path / "desordenado.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("content.opf",
                   '<package><manifest>'
                   '<item id="b" href="b.xhtml"/><item id="a" href="a.xhtml"/>'
                   '</manifest><spine>'
                   '<itemref idref="a"/><itemref idref="b"/>'
                   "</spine></package>")
        z.writestr("b.xhtml", "<html><body><p>SEGUNDO</p></body></html>")
        z.writestr("a.xhtml", "<html><body><p>PRIMERO</p></body></html>")
    txt = T.read_text(p)
    assert txt.index("PRIMERO") < txt.index("SEGUNDO")


def test_epub_ignores_script_and_style(tmp_path):
    p = tmp_path / "css.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("c.xhtml", "<html><head><style>p{color:red}</style></head>"
                              "<body><p>Texto bueno.</p>"
                              "<script>var x=1;</script></body></html>")
    txt = T.read_text(p)
    assert "Texto bueno." in txt
    assert "color:red" not in txt and "var x" not in txt


def test_epub_title_is_read_as_text(tmp_path):
    p = _epub(tmp_path, ["Hola."], "Tom &amp; Jerry")
    assert T.title_from(p, "") == "Tom & Jerry"


def test_a_tiny_epub_cannot_unpack_into_gigabytes(tmp_path, monkeypatch):
    """A zip of a few MB can hold a chapter of many GB: only the start is read."""
    monkeypatch.setattr(T, "MAX_FILE", 1000)
    p = tmp_path / "big.epub"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("c.xhtml", "<html><body><p>" + "a" * 100_000)
    assert 0 < len(T.read_text(p)) < 1100


def test_an_epub_stops_at_the_length_the_reader_shows(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "MAX_CHARS", 50)
    p = _epub(tmp_path, [f"Capítulo {i} con su texto." for i in range(40)])
    txt = T.read_text(p)
    assert "Capítulo 1 " in txt and "Capítulo 20 " not in txt


# ---------- endpoint ----------

def test_importing_a_txt_creates_a_readable_session(tmp_path):
    c = client(tmp_path)
    data = "Ahir vaig veure una pel·lícula. Era molt bona.".encode()
    r = c.post("/api/sessions/text",
               files={"file": ("prova.txt", io.BytesIO(data), "text/plain")}).json()
    j = _wait(r["job_id"])
    assert j["status"] == "done", j.get("message")
    assert j["result"]["sentences"] == 2

    d = c.get("/api/sessions/" + j["result"]["session_id"]).json()
    assert d["source_type"] == "text"
    assert d["srt_source"] == "text"
    # the important part: it arrives tokenized, which is what makes words clickable
    segs = d["transcript"]
    assert len(segs) == 2
    assert segs[0]["tokens"] and any(t["is_word"] for t in segs[0]["tokens"])
    # and the word statuses travel the same as with a video
    assert "word_statuses" in d


def test_other_extensions_are_rejected(tmp_path):
    c = client(tmp_path)
    r = c.post("/api/sessions/text",
               files={"file": ("peli.mp4", io.BytesIO(b"x"), "video/mp4")})
    assert r.status_code == 400


def test_an_empty_file_fails_with_a_message(tmp_path):
    c = client(tmp_path)
    r = c.post("/api/sessions/text",
               files={"file": ("vacio.txt", io.BytesIO(b"   \n\n  "), "text/plain")}).json()
    j = _wait(r["job_id"])
    assert j["status"] == "error"
    assert "legible" in (j.get("message") or "")


def test_text_import_is_admin_only():
    """A guest in share mode studies, they don't put files in."""
    assert "/api/sessions/text" in main._ADMIN_POSTS


def test_title_drops_the_random_prefix(tmp_path):
    """The file on disk carries a random prefix so as not to overwrite others; that
    prefix showed up in the library ("969f93-libro")."""
    p = tmp_path / "969f93-El nom de la rosa.txt"
    p.write_text("Text.", encoding="utf-8")
    assert T.title_from(p, "", "El nom de la rosa.txt") == "El nom de la rosa"


# ---------- cards from a book ----------

def test_card_from_a_book_has_no_video_and_does_not_call_ffmpeg(tmp_path, monkeypatch):
    """Without the text branch three ffmpeg runs were launched against a .txt: all
    three failed and the card came out silent."""
    c = client(tmp_path)
    llamadas = []
    for fn in ("cut_audio", "snapshot", "animated_clip"):
        monkeypatch.setattr(main.media, fn,
                            lambda *a, _f=fn, **k: llamadas.append(_f))
    monkeypatch.setattr(main.piper_tts, "speak", lambda txt: "piper-x.wav")
    monkeypatch.setattr(main.translate, "sentence", lambda t: "EN:" + t)
    monkeypatch.setattr(main.translate, "translate", lambda t: "EN:" + t)

    data = b"El gos corre. Fa fred avui."
    r = c.post("/api/sessions/text",
               files={"file": ("l.txt", io.BytesIO(data), "text/plain")}).json()
    sid = _wait(r["job_id"])["result"]["session_id"]

    p = c.post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 0, "selection": "gos"}).json()
    assert llamadas == [], f"no debería tocar ffmpeg: {llamadas}"
    assert p["audio_file"] == "piper-x.wav", "la voz la pone Piper"
    assert p["image_file"] == "" and p["clip_file"] == ""
    assert p["frase"] == "El gos corre."
    # the "@ 07:16" of a video means nothing in a book
    assert "1/2" in p["font"]


def test_padding_extends_the_sentence_in_a_book(tmp_path, monkeypatch):
    """⏪+ / +⏩ extend the audio on video; on text, the sentence."""
    c = client(tmp_path)
    monkeypatch.setattr(main.piper_tts, "speak", lambda txt: "a.wav")
    monkeypatch.setattr(main.translate, "sentence", lambda t: "")
    monkeypatch.setattr(main.translate, "translate", lambda t: "")
    data = b"Una. Dos. Tres."
    r = c.post("/api/sessions/text",
               files={"file": ("l.txt", io.BytesIO(data), "text/plain")}).json()
    sid = _wait(r["job_id"])["result"]["session_id"]
    p = c.post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 1, "selection": "Dos",
        "pad_before": 1, "pad_after": 1}).json()
    assert p["frase"] == "Una. Dos. Tres."


def test_a_book_card_survives_a_missing_voice(tmp_path, monkeypatch):
    """Cantonese and Japanese have no Piper voice: the card still comes out, without
    audio, instead of breaking."""
    c = client(tmp_path)
    monkeypatch.setattr(main.piper_tts, "speak", lambda txt: "")
    monkeypatch.setattr(main.translate, "sentence", lambda t: "")
    monkeypatch.setattr(main.translate, "translate", lambda t: "")
    data = b"Una frase."
    r = c.post("/api/sessions/text",
               files={"file": ("l.txt", io.BytesIO(data), "text/plain")}).json()
    sid = _wait(r["job_id"])["result"]["session_id"]
    p = c.post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 0, "selection": "frase"}).json()
    assert p["audio_file"] == ""
    assert p["frase"] == "Una frase."

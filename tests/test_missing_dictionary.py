"""A dictionary that couldn't be downloaded: it is asked for again before giving up, it is
said in plain words, and the notice can be closed. On a Windows PC the notice stayed over
a YouTube video, with a button that couldn't be pressed (27 Dec 2026)."""
import re
import sqlite3

import pytest
import requests

from app import config, failures, languages, wikdict
from tests.fakebrowser import ROOT, needs_node, run_page

KEY = ("en", "es")


@pytest.fixture
def english(tmp_path, monkeypatch):
    """English from Spanish, which has two dictionaries, with nothing on disk."""
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(languages, "active_code", lambda: "en")
    monkeypatch.setattr(languages, "base_code", lambda: "es")
    for name in ("_CONS", "_WD", "_FOLDS", "_THREADS", "_FOUND", "_FAILED_AT"):
        monkeypatch.setattr(wikdict, name, {})
    monkeypatch.setattr(wikdict, "_FIRST_WAIT", 0.0)
    monkeypatch.setattr(failures, "PAUSES", (0, 0))
    failures.reset()
    yield tmp_path
    failures.reset()


def a_dictionary(path):
    wikdict.build_from_lines(['{"word": "dog", "pos": "noun", "senses": [{"glosses": ["perro"]}]}'], path)
    return sqlite3.connect(path, check_same_thread=False)


def opening(monkeypatch, fails):
    """fails: {what its file is called: how many times it fails}"""
    asked = []

    def _open(url, dbp, code=""):
        asked.append(dbp.stem)
        if fails.get(dbp.stem, 0) > 0:
            fails[dbp.stem] -= 1
            raise requests.ConnectionError("cut")
        return a_dictionary(dbp)
    monkeypatch.setattr(wikdict, "_open", _open)
    return asked


# ---------- downloading it ----------

def test_a_cut_is_not_the_end(english, monkeypatch):
    asked = opening(monkeypatch, {"wikdict-en": 2})
    wikdict.prepare()
    assert asked == ["wikdict-en"] * 3 + ["wikdict-en-wd"]
    assert wikdict.lookup("dog") == [("perro", "noun")]
    assert failures.active() == [] and wikdict._FAILED_AT == {}


def test_without_any_of_them_there_are_no_definitions(english, monkeypatch):
    opening(monkeypatch, {"wikdict-en": 99, "wikdict-en-wd": 99})
    wikdict.prepare()
    (msg,) = failures.active()                      # one thing, not one for each file
    assert "diccionario" in msg and "sin definición" in msg
    assert not re.search(r"glosas|Wikcionario|popup|\(base|\ben\b \(", msg)
    assert failures.keys() == [["deg.dict_none", "en"]]
    assert "ConnectionError" in failures.details()[0]


def test_with_one_of_the_two_only_some_words_lack_it(english, monkeypatch):
    opening(monkeypatch, {"wikdict-en": 99})
    wikdict.prepare()
    assert failures.keys() == [["deg.dict_some", "en"]]
    assert wikdict.lookup("dog") == [("perro", "noun")]


def test_when_it_arrives_it_stops_saying_so(english, monkeypatch):
    opening(monkeypatch, {"wikdict-en": 3, "wikdict-en-wd": 3})
    wikdict.prepare()
    assert failures.keys() == [["deg.dict_none", "en"]]
    wikdict.prepare()
    assert failures.active() == []


def test_a_file_the_antivirus_is_looking_at(tmp_path, monkeypatch):
    """Windows: what has just been written is locked for a moment."""
    part, dest, tries = tmp_path / "a.part", tmp_path / "a", []
    part.write_text("x", encoding="utf-8")
    real = type(part).replace

    def replace(self, to):
        tries.append(to)
        if len(tries) < 4:
            raise PermissionError(13, "in use")
        return real(self, to)
    monkeypatch.setattr(type(part), "replace", replace)
    monkeypatch.setattr(config, "LOCKED_WAITS", (0,) * 5)
    config.put_in_place(part, dest)
    assert dest.read_text(encoding="utf-8") == "x" and len(tries) == 4
    tries.clear()
    monkeypatch.setattr(config, "LOCKED_WAITS", ())
    part.write_text("y", encoding="utf-8")
    with pytest.raises(PermissionError):            # it isn't hidden if it goes on
        config.put_in_place(part, dest)


def test_everything_that_is_downloaded_is_put_in_place_like_that():
    for path in (ROOT / "app").glob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert not re.search(r"\b(?:tmp|part)\.replace\(", line) or path.name in ("config.py", "db.py"), (path.name, line)


# ---------- the notice ----------

HEALTH = {"degraded": ["El diccionario de en no se ha podido descargar"], "degraded_keys": [["deg.dict_none", "en"]]}
SEEN = 'return [$("degraded").hidden, $("degraded-msg").textContent];'


def page(tmp_path, code, health=HEALTH, **kw):
    out = run_page(tmp_path, [{"eval": 'setUILang("es"); localStorage.removeItem("lm-notice-closed");' + code}],
                   responses={"/api/health": health}, **kw)
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
def test_it_is_said_in_the_language_of_the_app(tmp_path):
    hidden, said = page(tmp_path, "await refreshDegraded();" + SEEN)
    assert not hidden and "diccionario de inglés" in said
    assert "English dictionary" in page(tmp_path, 'setUILang("en"); await refreshDegraded();' + SEEN)[1]


@needs_node
def test_once_closed_it_stays_closed(tmp_path):
    """Also in the next window; not if something else breaks."""
    close = 'await refreshDegraded(); $("degraded-hide").onclick(); await refreshDegraded();'
    assert page(tmp_path, close + SEEN)[0]
    other = 'const was = window.api; await refreshDegraded(); $("degraded-hide").onclick();' \
            'showNotices({degraded: ["otra cosa"], degraded_keys: [null]});'
    assert page(tmp_path, other.replace("const was = window.api; ", "") + SEEN) == [False, "otra cosa"]


@needs_node
def test_it_does_not_cover_a_video_of_another_page(tmp_path):
    assert page(tmp_path, "await refreshDegraded();" + SEEN, search="?embed=web")[0]


def test_only_one_of_its_drawings_is_a_cross():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    box = html[html.index('id="degraded"'):]
    box = box[:box.index("</div>")]
    assert box.count("#i-x") == 1 and "#i-alert" in box

"""The page: the «Word | Sentence» buttons, and the note types of Settings → Anki."""
import re

import pytest

from app import notetypes
from tests import fakebrowser

pytestmark = fakebrowser.needs_node

# what is posted, in `sent`, each one answered with `answer`; and the last notice
POSTS = """
  const sent = [], net = fetch, told = () => $("toast").textContent;
  let answer = {};
  $("toast").textContent = "";
  fetch = (u, o) => {
    if (o?.method !== "POST") return net(u, o);
    sent.push([String(u), JSON.parse(o.body)]);
    return Promise.resolve({ ok: true, status: 200, json: async () => answer });
  };
"""
MIGAKU = {"name": "Migaku", "fields": ["Expr", "Sent", "Pic"],
          "places": {"word": "Expr", "sentence": "Sent", "picture": "Pic"}}


def _page(tmp_path, code, responses=None):
    r = fakebrowser.run_page(tmp_path, [{"eval": code}], responses=responses or {})
    assert not r["errors"], r["errors"]
    return r["results"][-1]


def test_the_kind_goes_with_the_card_and_is_saved(tmp_path):
    got = _page(tmp_path, POSTS + """
      const before = cardKind();
      await setCardKind("sentence");
      await setCardKind("sentence");
      return { before, after: cardKind(), sent };
    """)
    assert (got["before"], got["after"]) == ("word", "sentence")
    assert got["sent"] == [["/api/settings", {"card_kind": "sentence"}]], "una sola vez"


@pytest.mark.parametrize("key,kept", [("err.host_only", 0), ("err.net", 1)])
def test_a_guest_changes_it_only_for_themselves(tmp_path, key, kept):
    got = _page(tmp_path, POSTS + f"""
      answer = {{ error: "x", error_key: "{key}" }};
      await setCardKind("sentence");
      return {{ kind: cardKind(), said: +!!told() }};
    """)
    assert got == {"kind": "sentence", "said": kept}


def test_every_place_that_makes_a_card_says_the_kind():
    for name, times in (("app.js", 2), ("best.js", 1)):
        code = (fakebrowser.ROOT / "static" / name).read_text(encoding="utf-8")
        assert len(re.findall(r"kind: cardKind\(\)", code)) == times, name


def _note_types(tmp_path, code, types=None, one=None, extra=None):
    return _page(tmp_path, """
      SETTINGS.note_types = { use: { word: "Migaku", sentence: "" }, fields: {} };
      await refreshNoteTypes();
    """ + code, {"/api/anki/note-types": types or {"up": True, "types": ["Basic", "Migaku"]},
                 "/api/anki/note-type": one or MIGAKU, **(extra or {})})


SEEN = """
  return { options: $("set-note-type").innerHTML, fields: $("set-nt-fields").innerHTML,
           ours: $("set-ours").hidden, msg: $("set-nt-msg").textContent, no_msg: $("set-nt-msg").hidden,
           off: $("set-note-type").disabled };
"""


def test_a_note_type_of_theirs_shows_where_each_thing_goes(tmp_path):
    got = _note_types(tmp_path, SEEN)
    assert '<option value="Migaku" selected>' in got["options"] and "Basic" in got["options"]
    assert got["fields"].count("<select") == 11
    word = re.search(r'<select id="nt-word".*?</select>', got["fields"])[0]
    assert '<option value="Expr" selected>' in word and '<option value="">' in word
    assert "class=\"dim\"" not in got["fields"], "el primer campo ya lleva algo"
    assert got["ours"] is True and got["no_msg"] is False


def test_it_says_when_the_first_field_would_be_empty(tmp_path):
    one = {**MIGAKU, "fields": ["Id", *MIGAKU["fields"]]}
    assert "«Id»" in _note_types(tmp_path, SEEN, one=one)["fields"]


def test_with_anki_closed_the_chosen_one_is_still_there(tmp_path):
    got = _note_types(tmp_path, SEEN, types={"up": False, "types": []})
    assert "Migaku" in got["options"] and got["off"] is True and got["fields"] == ""
    assert "Anki" in got["msg"]


def test_a_note_type_that_is_gone_says_so(tmp_path):
    one = {"error": "x", "error_key": "err.note_type_gone", "error_args": ["Migaku"]}
    got = _note_types(tmp_path, SEEN, one=one)
    assert "«Migaku»" in got["msg"] and got["fields"] == ""


def test_the_name_of_a_note_type_is_not_html(tmp_path):
    bad = '<img src=x onerror="alert(1)">'
    got = _note_types(tmp_path, SEEN, types={"up": True, "types": [bad]})
    assert "<img" not in got["options"] and "&lt;img" in got["options"]


def test_choosing_one_saves_it_and_an_error_goes_back(tmp_path):
    got = _note_types(tmp_path, POSTS + """
      answer = { ...NOTE_TYPE, note_types: { use: { word: "Basic", sentence: "" }, fields: {} } };
      $("set-note-type").value = "Basic"; await pickNoteType();
      const first = [chosenNoteType(), told()];
      answer = { error: "x", error_key: "err.note_type_cloze", error_args: ["Cloze"] };
      $("set-note-type").value = "Cloze"; await pickNoteType();
      return { sent, first, last: told(), now: $("set-note-type").value };
    """)
    assert got["sent"][0] == ["/api/anki/note-type", {"kind": "word", "name": "Basic"}]
    assert got["first"][0] == "Basic" and "«Basic»" in got["first"][1]
    assert got["now"] == "Basic" and "«Cloze»" in got["last"]


def test_the_places_for_the_readings_are_only_for_japanese(tmp_path):
    got = _note_types(tmp_path, """
      const rows = () => ["nt-word_reading", "nt-sentence_reading"].map((id) => $("set-nt-fields").innerHTML.includes(id));
      const before = rows();
      SETTINGS.language = "ja";
      paintNoteType();
      return { before, after: rows() };
    """)
    assert got == {"before": [False, False], "after": [True, True]}


def test_the_page_asks_for_every_place_there_is():
    code = (fakebrowser.ROOT / "static" / "cards.js").read_text(encoding="utf-8")
    assert set(re.findall(r'"(\w+)"', re.search(r"const PLACES = \[(.*?)\]", code, re.S)[1])) == set(notetypes.CONTENT)

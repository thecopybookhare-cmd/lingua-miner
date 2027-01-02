"""DeepL's and Gemini's keys, put in with three drawn steps (static/keys.js): from Tutorials,
from Settings and from the setup guide. The server's part is in test_deepl.py and
test_explain.py."""
import re
from html import unescape

import pytest

from tests.fakebrowser import ROOT, needs_node, run_page

HTML, I18N, KEYS = ((ROOT / "static" / f).read_text(encoding="utf-8") for f in ("index.html", "i18n.js", "keys.js"))
GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI = {"set": True, "provider": "server", "model": "gemini-3.5-flash-lite", "url": GOOGLE, "key": True,
          "who": "Gemini", "label": "gemini-3.5-flash-lite", "problem": ""}
DEEPL = {"set": True, "used": 0, "limit": 1_000_000}
OFF = {"/api/deepl": {"set": False}, "/api/explain": {"set": False}}

START = """
  setUILang('es');
  const asked = [], real = fetch;
  fetch = (url, o) => { if (o?.method === 'POST') asked.push([url, JSON.parse(o.body)]); return real(url, o); };
  const text = (s) => s.replace(/<[^>]*>/g, ' ').replace(/\\s+/g, ' ');
  const paste = async (key) => { $('keys-in').value = key; $('keys-save').disabled = false; await saveKey(); };
  const seen = () => ({ steps: !$('keys-steps').hidden, done: !$('keys-done').hidden, open: !$('keys-view').hidden,
    says: $('keys-state').textContent });
"""


def page(tmp_path, code, **responses):
    out = run_page(tmp_path, [{"eval": START + code}], responses={**OFF, **responses})
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


# ---------- the window ----------

@needs_node
@pytest.mark.parametrize("who, links, pressed", [
    ("deepl", ["https://www.deepl.com/en/developers", "https://www.deepl.com/your-account/keys"],
     ["Get a free API key", "API Keys & Limits"]),
    ("gemini", ["https://aistudio.google.com/apikey"], ["API keys"])])
def test_the_three_steps_are_drawn_and_in_view(tmp_path, who, links, pressed):
    html, now = page(tmp_path, f"openKeys('{who}'); return [$('keys-steps').innerHTML, seen()];")
    assert now == {"steps": True, "done": False, "open": True, "says": ""}
    assert html.count("<li>") == html.count('class="key-pic"') == 3
    assert re.findall(r'<a [^>]*href="([^"]+)" target="_blank" rel="noopener">', html) == links
    for seen_there in pressed:
        assert seen_there in unescape(html), seen_there
    for title in ("Abre su página", "Copia tu clave", "Pégala aquí"):
        assert title in html
    field = re.search(r'<input id="keys-in"[^>]*>', html)[0]
    assert 'type="password"' in field and 'autocomplete="off"' in field
    assert '<label for="keys-in">' in html


@needs_node
def test_it_says_what_is_sent_and_what_it_costs_before_the_key(tmp_path):
    deepl, gemini = page(tmp_path, """const all = () => text([$('keys-lead'), $('keys-steps'), $('keys-sent')]
        .map((x) => x.textContent + x.innerHTML).join(' '));
      openKeys('deepl'); const a = all(); openKeys('gemini'); return [a, all()];""")
    assert "no se renuevan" in deepl, "the free million of DeepL is given once"
    assert "Se envían a DeepL la línea de cada palabra" in deepl and "la de la API es otra" in deepl
    assert "18 años" in gemini and "mejorar sus productos" in gemini, "what Google asks for in exchange"
    assert all("no la compartas" in x for x in (deepl, gemini))


@needs_node
def test_deepl_is_checked_and_then_there(tmp_path):
    asked, now, done, cards = page(tmp_path, """LOOKUP_CACHE.x = 1; openKeys('deepl'); await paste('  k:fx ');
      return [asked, { ...seen(), cache: Object.keys(LOOKUP_CACHE).length }, $('keys-done').innerHTML, $('tut-next-cards').innerHTML];""",
                                   **{"POST /api/deepl": DEEPL})
    assert asked == [["/api/deepl", {"key": "k:fx"}]]
    assert (now["steps"], now["done"], now["cache"]) == (False, True, 0), "what was looked up came from the other one"
    assert "DeepL está activo" in done and 'data-keys="gemini"' in done, "the other one is offered"
    assert 'data-keys="deepl"' not in cards and "Activo" in cards and 'data-keys="gemini"' in cards


@needs_node
def test_gemini_needs_nothing_but_the_key(tmp_path):
    """Which model it is gets chosen by itself: nobody has to know the names."""
    models = {"models": ["gemini-2.5-pro", "gemini-3.5-flash-lite", "gemini-3.5-flash"]}
    asked, now, done = page(tmp_path, "openKeys('gemini'); await paste(' AQ.1 '); return [asked, seen(), $('keys-done').innerHTML];",
                            **{"POST /api/explain/models": models, "POST /api/explain": GEMINI})
    assert asked == [["/api/explain/models", {"url": GOOGLE, "key": "AQ.1"}],
                     ["/api/explain", {"provider": "server", "key": "AQ.1", "model": "gemini-3.5-flash-lite", "url": GOOGLE}]]
    assert now["done"] and "«Explícamelo» está activo" in done


@needs_node
@pytest.mark.parametrize("who, path", [("deepl", "POST /api/deepl"), ("gemini", "POST /api/explain/models")])
def test_a_key_that_is_wrong_is_said_next_to_it(tmp_path, who, path):
    key = {"deepl": "err.deepl_key", "gemini": "err.explain_key"}[who]
    now, off, said = page(tmp_path, f"""openKeys('{who}'); await paste('mal');
      return [seen(), $('keys-save').disabled, t('{key}', 'Gemini')];""",
                          **{path: {"error": "no", "error_key": key, "error_args": ["Gemini"]}})
    assert now == {"steps": True, "done": False, "open": True, "says": said} and not off


@needs_node
def test_without_a_key_nothing_is_asked(tmp_path):
    assert page(tmp_path, "openKeys('deepl'); await paste('  '); return [asked.length, seen().says];") == [0, ""]


@needs_node
def test_closing_forgets_what_was_pasted(tmp_path):
    now = page(tmp_path, "openKeys('deepl'); closeKeys(); return [KEY_OPEN, seen().open, $('keys-steps').innerHTML];")
    assert now == [None, False, ""]


@needs_node
def test_closing_while_it_is_checked_does_not_open_it_again(tmp_path):
    out = run_page(tmp_path, [
        {"eval": START + "globalThis.seen = seen; openKeys('deepl'); paste('k'); return 1;"},
        {"eval": "closeKeys(); return 1;"}, {"reply": "POST /api/deepl"},
        {"eval": "return [seen().open, DEEPL.set];"}],
        responses={**OFF, "POST /api/deepl": DEEPL}, hold=["POST /api/deepl"])
    assert out["errors"] == [], out["errors"]
    assert out["results"][-1] == [False, True], "the key is there all the same"


def test_escape_closes_it_from_the_field_and_the_dialog_has_a_name():
    view = re.search(r'<div id="keys-view"[^>]*>', HTML)[0]
    assert 'role="dialog"' in view and 'aria-modal="true"' in view and 'aria-labelledby="keys-title"' in view
    assert re.search(r'\$\("keys-view"\)\.addEventListener\("keydown", \(e\) => \{ if \(e\.key === "Escape"\)', KEYS)


# ---------- where it opens from ----------

@needs_node
def test_the_list_of_tutorials_does_not_wait_for_deepl(tmp_path):
    """Its answer comes from the internet: the rest of the page is there before."""
    out = run_page(tmp_path, [
        {"eval": "setUILang('es'); loadTutorials(); return 1;"}, {"eval": "return 1;"},
        {"eval": "return [$('tut-ready').innerHTML, $('tut-next-cards').innerHTML];"}, {"reply": "/api/deepl"},
        {"eval": "return [$('tut-ready').innerHTML, $('tut-next-cards').innerHTML];"}],
        responses={**OFF, "/api/deepl": DEEPL, "/api/setup-status": {"checks": {}, "ready": False}},
        hold=["/api/deepl"])
    assert out["errors"] == [], out["errors"]
    (list1, cards1), (list2, cards2) = out["results"][2], out["results"][-1]
    nxt = re.compile(r'<li data-need="next" class="(\w*)"')
    assert nxt.search(list1)[1] == "" and nxt.search(list2)[1] == "done", "and it is ticked when it comes"
    assert cards1.count("data-keys") == 2 and cards2.count("data-keys") == 1

@needs_node
def test_tutorials_shows_what_each_one_gives(tmp_path):
    cards, on = page(tmp_path, """renderChapters(); const a = $('tut-next-cards').innerHTML;
      DEEPL = { set: true }; EXPLAINER = { set: true }; paintKeyCards(); return [a, $('tut-next-cards').innerHTML];""")
    assert cards.count('class="key-card"') == 2 and "Explícamelo" in cards and "Ejemplo" in cards
    assert re.findall(r'data-keys="(\w+)"', cards) == ["deepl", "gemini"]
    assert "data-keys" not in on and on.count("Activo") == 2
    assert re.findall(r'href="#([^"]+)"><', on + "<") == [] and 'href="#ajustes/deepl"' in on and 'href="#ajustes/explain"' in on


@needs_node
def test_removing_deepls_key_says_so_or_why_not(tmp_path):
    see = """renderDeepl({ set: true, used: 1, limit: 2 }); await $('set-deepl-remove').onclick();
      return [$('toast').className, $('toast').textContent + $('toast').innerHTML, DEEPL.set, $('set-deepl-new').hidden];"""
    look, said, there, hidden = page(tmp_path, see, **{"POST /api/deepl/remove": {"set": False}})
    assert "err" not in look and "Clave quitada." in said and (there, hidden) == (False, False)
    look, said, there, _ = page(tmp_path, see, **{"POST /api/deepl/remove": {"error": "no", "error_key": "err.host_only"}})
    assert "err" in look and "Clave quitada." not in said and there


def test_settings_has_one_button_for_each_and_the_other_ais():
    boxes = {n: re.search(rf'<section id="sec-ajustes-{n}">(.*?)</section>', HTML, re.S)[1] for n in ("deepl", "explain")}
    assert re.findall(r'data-keys="(\w+)"', boxes["deepl"]) == ["deepl"] and "<input" not in boxes["deepl"]
    assert re.findall(r'data-keys="(\w+)"', boxes["explain"]) == ["gemini"]
    assert 'id="set-explain-other"' in boxes["explain"] and '<div id="set-explain-form" hidden>' in boxes["explain"]


@needs_node
def test_the_form_of_the_other_ais_waits_to_be_asked_for(tmp_path):
    see = """const see = () => ['pick', 'form', 'change', 'save'].filter((x) => !$('set-explain-' + x).hidden);
      await refreshExplain(); const a = see();"""
    off = page(tmp_path, see + "$('set-explain-other').onclick(); return [a, see(), $('set-explain-by').value];")
    assert off == [["pick"], ["form", "save"], "claude"]
    on = page(tmp_path, see + "$('set-explain-change').onclick(); return [a, see(), $('set-explain-by').value];",
              **{"/api/explain": GEMINI})
    assert on == [["change"], ["form", "save"], "gemini"], "what is there isn't touched"


@needs_node
def test_the_guide_ends_with_them_and_can_end_without(tmp_path):
    body, label, done = page(tmp_path, """guideGo('next'); const a = [$('gd-body').innerHTML, $('gd-next').textContent, guideDone('next')];
      EXPLAINER = { set: true }; return [...a.slice(0, 2), [a[2], guideDone('next')]];""")
    assert re.findall(r'data-keys="(\w+)"', body) == ["deepl", "gemini"]
    assert label == "Cerrar la guía" and done == [False, True]


def test_its_texts_are_in_the_three_languages():
    used = set(re.findall(r'"(keys\.\w+)"', KEYS)) | {f"keys.{w}_{x}" for w in ("deepl", "gemini")
                                                       for x in ("t", "d", "lead", "open", "1", "2", "sent", "ok", "ok_p")}
    used |= {"keys.s1", "keys.s2", "keys.s3", "keys.also_deepl", "keys.also_gemini", "gd.next_n", "gd.next_t", "gd.next_p"}
    for k in used:
        assert len(re.findall(rf'"{re.escape(k)}": "[^"]+"', I18N)) == 3, k
    assert set(re.findall(r'"(keys\.\w+)":', I18N)) == {k for k in used if k.startswith("keys.")} | {
        "keys.press", "keys.space"}, "none is left over (those two are the keyboard's)"

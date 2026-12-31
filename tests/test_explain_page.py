"""«Explícamelo» on the page (static/explain.js): its box in Settings and its button in the
word popup. The server's part is in test_explain.py."""
import re

import pytest

from tests.fakebrowser import ROOT, needs_node, run_page

pytestmark = needs_node

HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
CLAUDE = {"set": True, "provider": "claude", "model": "claude-haiku-5-5", "url": "", "key": True,
          "who": "Claude", "label": "Haiku 5.5", "problem": ""}
OLLAMA = {"set": True, "provider": "server", "model": "qwen3:8b", "url": "http://localhost:11434/v1",
          "key": False, "who": "localhost:11434", "label": "qwen3:8b", "problem": ""}
GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI = {"set": True, "provider": "server", "model": "gemini-3.5-flash-lite", "url": GOOGLE, "key": True,
          "who": "Gemini", "label": "gemini-3.5-flash-lite", "problem": ""}
SAYS = "Aquí es pensar algo con calma. <b>Coloquial</b>."

# what was asked of the server, with its body
START = """
  const asked = [], real = fetch;
  fetch = (url, o) => { asked.push([url, o?.body && JSON.parse(o.body)]); return real(url, o); };
  const at = (path) => asked.filter((a) => a[0] === path).map((a) => a[1]);
"""


def page(tmp_path, code, **responses):
    r = run_page(tmp_path, [{"eval": START + code}], responses=responses)
    assert not r["errors"], r["errors"]
    return r["results"][0]


# ---------- Settings ----------

FORM = """
  const form = () => ({ by: $('set-explain-by').value, status: $('set-explain-status').textContent,
    url: !$('set-explain-url-row').hidden, model: !$('set-explain-model-row').hidden,
    claude: !$('set-explain-claude-row').hidden, remove: !$('set-explain-remove').hidden,
    key: $('set-explain-key').placeholder });
  $('set-explain-by').value = 'claude'; $('set-explain-url').value = 'http://localhost:11434/v1';
  const by = async (who) => { $('set-explain-by').value = who; await $('set-explain-by').onchange(); };
"""


def test_its_box_is_closed_and_comes_after_deepl():
    box = re.search(r'<section id="sec-ajustes-explain">(.*?)</section>', HTML, re.S)[1]
    assert re.match(r'\s*<details id="set-explain">\s*<summary>', box)
    assert HTML.index('id="sec-ajustes-deepl"') < HTML.index('id="sec-ajustes-explain"')
    assert re.search(r'id="set-explain-key" type="password" autocomplete="off"', box)


def test_what_is_saved_is_seen_but_not_the_key(tmp_path):
    a = page(tmp_path, FORM + "await refreshExplain(); return [form(), $('set-explain-claude').value];",
             **{"/api/explain": CLAUDE})
    assert a[0] == {"by": "claude", "status": "Activo: Claude, Haiku 5.5.", "url": False, "model": False,
                    "claude": True, "remove": True, "key": "Guardada. Escribe otra para cambiarla"}
    assert a[1] == "claude-haiku-5-5"
    b = page(tmp_path, FORM + "await refreshExplain(); return [form(), $('set-explain-url').value, $('set-explain-model').value];",
             **{"/api/explain": OLLAMA})
    assert (b[0]["url"], b[0]["model"], b[0]["claude"], b[0]["key"]) == (True, True, False, "Solo si la pide")
    assert b[1:] == ["http://localhost:11434/v1", "qwen3:8b"]


def test_off_nothing_is_asked_until_one_chooses(tmp_path):
    got = page(tmp_path, FORM + "await refreshExplain(); return [form().status, form().remove, asked.map((a) => a[0])];",
               **{"/api/explain": {"set": False}})
    assert got == ["Apagado.", False, ["/api/explain"]]


def test_the_problem_of_a_saved_key_is_said(tmp_path):
    got = page(tmp_path, FORM + "await refreshExplain(); return form().status;",
               **{"/api/explain": {**CLAUDE, "problem": "credit"}})
    assert got.startswith("Tu cuenta de Claude se ha quedado sin saldo.")


def test_saving_a_claude_key(tmp_path):
    got = page(tmp_path, FORM + """await refreshExplain(); LOOKUP_CACHE['0:a'] = {};
      $('set-explain-key').value = ' sk-ant-1 '; $('set-explain-claude').value = 'claude-haiku-5-5';
      await $('set-explain-save').onclick();
      return [at('/api/explain')[1], $('set-explain-key').value, form().status, Object.keys(LOOKUP_CACHE)];""",
               **{"/api/explain": {"set": False}, "POST /api/explain": CLAUDE})
    assert got == [{"provider": "claude", "key": "sk-ant-1", "model": "claude-haiku-5-5", "url": ""}, "",
                   "Activo: Claude, Haiku 5.5.", []]


def test_without_a_key_nothing_is_saved(tmp_path):
    got = page(tmp_path, FORM + "await refreshExplain(); await $('set-explain-save').onclick(); return at('/api/explain').length;",
               **{"/api/explain": {"set": False}})
    assert got == 1


def test_a_failure_is_said_there_and_what_was_typed_stays(tmp_path):
    got = page(tmp_path, FORM + """await refreshExplain(); $('set-explain-key').value = 'sk-ant-1';
      await $('set-explain-save').onclick();
      return [form().status, $('set-explain-key').value, $('set-explain-save').disabled];""",
               **{"/api/explain": {"set": False},
                  "POST /api/explain": {"error": "x", "error_key": "err.explain_net", "error_args": ["Claude", "Opus 5.6"]}})
    assert got == ["No se pudo hablar con Claude. Comprueba tu conexión y prueba otra vez.", "sk-ant-1", False]


def test_the_models_of_the_address_are_offered(tmp_path):
    """Choosing it is enough: they are looked for there. With several, none is put: the first
    of Google's list was one that only speaks, and nothing it was asked was answered."""
    got = page(tmp_path, FORM + """await refreshExplain(); $('set-explain-key').value = 'sk-ant-of-claude'; await by('server');
      return [form(), at('/api/explain/models'), $('set-explain-model').value, $('set-explain-models').innerHTML];""",
               **{"/api/explain": {"set": False}, "POST /api/explain/models": {"models": ["llama3.2:latest", "a\"<b"]}})
    assert got[0]["url"] and got[0]["model"] and not got[0]["claude"]
    assert got[0]["status"] == 'Elige un modelo. En localhost:11434 hay: llama3.2:latest, a"<b'
    assert got[1] == [{"url": "http://localhost:11434/v1", "key": ""}], "a Claude key isn't sent there"
    assert got[2] == ""
    assert got[3] == '<option value="llama3.2:latest"></option><option value="a&quot;&lt;b"></option>'


@pytest.mark.parametrize("reply, says", [
    ({"models": []}, "En localhost:11434 todavía no hay ningún modelo. Si usas Ollama, descarga uno y vuelve."),
    ({"error": "x", "error_key": "err.explain_off", "error_args": ["localhost:11434", ""]},
     "En localhost:11434 no responde nadie. Si usas Ollama, ábrelo y prueba otra vez."),
    ({"error": "x", "error_key": "err.explain_key", "error_args": ["localhost:11434", ""]},
     "localhost:11434 pide una clave."),
])
def test_an_address_without_models(tmp_path, reply, says):
    got = page(tmp_path, FORM + "await refreshExplain(); await by('server'); return [form().status, $('set-explain-model').value];",
               **{"/api/explain": {"set": False}, "POST /api/explain/models": reply})
    assert got == [says, ""]


def test_gemini_has_its_own_name(tmp_path):
    """It is one more address, but nobody has to know it. And it says what Google may do with it."""
    got = page(tmp_path, FORM + """await refreshExplain(); const a = form(); await by('server');
      return [a, form(), $('set-explain-url').value, $('set-explain-model').value];""",
               **{"/api/explain": GEMINI, "POST /api/explain/models": {"models": ["a", "b"]}})
    assert (got[0]["by"], got[0]["url"], got[0]["model"], got[0]["claude"]) == ("gemini", False, True, False)
    assert got[0]["status"] == "Activo: Gemini, gemini-3.5-flash-lite."
    assert got[0]["key"] == "Guardada. Escribe otra para cambiarla"
    assert got[1]["url"] and got[1]["key"] == "Solo si la pide"
    assert got[2:] == ["http://localhost:11434/v1", ""], "Google's model isn't one of Ollama's"
    says = page(tmp_path, FORM + "await refreshExplain(); await by('gemini'); const m = $('set-explain-model'); m.onfocus(); m.onblur(); return [$('set-explain-to').textContent, asked.length, form().key, m.placeholder];",
                **{"/api/explain": {"set": False}})
    assert "Google" in says[0] and "mejorar sus productos" in says[0]
    assert says[1:] == [1, "Tu clave de Google AI Studio", "Se pone solo"], "without a key there is nothing to ask"


def test_with_a_google_key_one_press_is_enough(tmp_path):
    """The model is put by itself: the newest of the light ones, which have a free plan."""
    models = ["gemini-2.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.10-flash-lite", "gemini-4-carbon",
              "gemini-9-flash-lite-preview", "gemini-3.8-flash"]
    got = page(tmp_path, FORM + """await refreshExplain(); await by('gemini'); $('set-explain-key').value = ' AQ.1 ';
      await $('set-explain-save').onclick(); return [at('/api/explain/models'), at('/api/explain').at(-1), form().status];""",
               **{"/api/explain": {"set": False}, "POST /api/explain/models": {"models": models}, "POST /api/explain": GEMINI})
    assert got == [[{"url": GOOGLE, "key": "AQ.1"}],
                   {"provider": "server", "key": "AQ.1", "model": "gemini-3.10-flash-lite", "url": GOOGLE},
                   "Activo: Gemini, gemini-3.5-flash-lite."]


@pytest.mark.parametrize("reply, says", [
    ({"error": "x", "error_key": "err.explain_key", "error_args": ["Gemini", ""]},
     "Gemini no acepta la clave. Cópiala entera y ponla otra vez en Ajustes."),
    ({"models": ["gemini-4-carbon", "gemini-3.8-flash"]}, "Elige un modelo. En Gemini hay: gemini-4-carbon, gemini-3.8-flash"),
])
def test_a_google_key_that_does_not_work_is_not_saved(tmp_path, reply, says):
    got = page(tmp_path, FORM + """await refreshExplain(); await by('gemini'); await $('set-explain-save').onclick();
      const none = asked.length; $('set-explain-key').value = 'AQ.1'; await $('set-explain-save').onclick();
      return [none, at('/api/explain').length, form().status];""",
               **{"/api/explain": {"set": False}, "POST /api/explain/models": reply})
    assert got == [1, 1, says]


def test_removing_it(tmp_path):
    got = page(tmp_path, FORM + """await refreshExplain(); await $('set-explain-remove').onclick();
      return [form().status, form().remove, form().key];""",
               **{"/api/explain": CLAUDE, "POST /api/explain/remove": {"set": False}})
    assert got == ["Quitado. Ya no se envía nada.", False, "Tu clave de la API de Claude"]


def test_saving_without_a_model_shows_the_ones_there_are(tmp_path):
    got = page(tmp_path, FORM + """await refreshExplain(); $('set-explain-by').value = 'server';
      await $('set-explain-save').onclick();
      return [$('set-explain-model').value, at('/api/explain').length, form().status];""",
               **{"/api/explain": {"set": False}, "POST /api/explain/models": {"models": ["qwen3:8b"]}})
    assert got == ["qwen3:8b", 1, "Modelos en localhost:11434: qwen3:8b"]


def test_with_several_nothing_is_saved_until_one_is_chosen(tmp_path):
    got = page(tmp_path, FORM + """await refreshExplain(); $('set-explain-by').value = 'server';
      await $('set-explain-save').onclick(); return [$('set-explain-model').value, at('/api/explain').length, form().status];""",
               **{"/api/explain": {"set": False}, "POST /api/explain/models": {"models": ["a", "b"]}})
    assert got == ["", 1, "Elige un modelo. En localhost:11434 hay: a, b"]


def test_the_list_opens_whole_and_what_was_there_is_kept(tmp_path):
    """A list of suggestions only shows those like what is written: with a model already
    put, there was no other to be seen."""
    own = {"set": True, "provider": "server", "model": "old", "url": "http://localhost:11434/v1", "key": False,
           "who": "localhost:11434", "label": "old", "problem": ""}
    got = page(tmp_path, FORM + """await refreshExplain(); const m = $('set-explain-model'), n = [], see = () => n.push([m.value, m.placeholder]);
      m.onfocus(); see(); m.onblur(); see(); m.onfocus(); m.value = 'new'; m.onblur(); see();
      m.onfocus(); m.onkeydown({ key: 'Enter' }); await Promise.resolve(); return [n, at('/api/explain').at(-1).model];""",
               **{"/api/explain": own, "POST /api/explain": own})
    assert got == [[["", "old"], ["old", ""], ["new", ""]], "new"], "Enter saves the one that was there"


# ---------- the word popup ----------

WORD = {"selection": "semblant", "lemma": "semblant", "pos": "NOUN", "headword": "", "zipf": 4, "freq_rank": "", "grammar": {},
        "senses": [], "active": -1, "expression": None, "glosses": [], "userdefs": [], "word_es": "", "sentence_es": "",
        "sentence_by": "", "ipa": "", "tts": False, "own_form": False, "pending": False, "explain": True}
ASK = "/api/explain/word"
POPUP = """
  SESSION = { id: 'S' }; setCur = markPopWord = positionPopup = () => {};
  SEGS = [{ start: 3, end: 4, text: 'Il fait toujours semblant.' }, { start: 5, end: 6, text: 'Et alors ?' }];
  const span = { dataset: {}, closest: () => null };
  const open = (i = 0, word = 'semblant', pin = true) => openPopup(i, word, span, pin);
  const press = () => $('wp-why').onclick();
  const seen = () => $('wp-why-text').hidden ? null : [$('wp-why-text').dataset.st, $('wp-why-text').textContent];
"""


def popup(tmp_path, code, reply=None, word=None, hold=(), steps=None):
    answers = {"POST /api/lookup": {**WORD, **(word or {})}, "/api/examples": {"examples": []},
               f"POST {ASK}": reply or {"text": SAYS}}
    r = run_page(tmp_path, steps or [{"eval": START + POPUP + code}], responses=answers, hold=hold)
    assert not r["errors"], r["errors"]
    return r["results"] if steps else r["results"][0]


def test_the_button_is_only_there_when_it_is_set_up(tmp_path):
    code = "await open(); return [$('wp-why-bar').hidden, seen(), at('" + ASK + "').length];"
    assert popup(tmp_path, code) == [False, None, 0], "and nothing is asked by itself"
    assert popup(tmp_path, code, word={"explain": False}) == [True, None, 0]
    # an app that hasn't been restarted since it was updated doesn't say
    assert popup(tmp_path, "await open(); return $('wp-why-bar').hidden;", word={"explain": None}) is True


def test_one_press_one_question_and_another_puts_it_away(tmp_path):
    got = popup(tmp_path, """await open(); await press(); const a = seen(); await press(); const b = seen(); await press(); const c = seen();
      closePopup(); await open(); const d = seen(); await press();
      return [a, b, c, d, seen(), at('ASK')];""".replace("ASK", ASK))
    assert got[:5] == [["ok", SAYS], None, ["ok", SAYS], None, ["ok", SAYS]]
    assert got[5] == [{"selection": "semblant", "session_id": "S", "segment_index": 0, "seg_start": 3}]


def test_what_it_says_is_text_and_never_html():
    js = (ROOT / "static" / "explain.js").read_text(encoding="utf-8")
    popup_part = js[js.index("the word popup ----"):]
    assert "innerHTML" not in popup_part and "insertAdjacentHTML" not in popup_part


def test_of_an_expression_up_front_the_whole_is_explained(tmp_path):
    x = {"entry": "faire semblant", "es": "fingir", "first": True}
    got = popup(tmp_path, f"await open(); await press(); return at('{ASK}')[0].selection;", word={"expression": x})
    assert got == "faire semblant"


def test_pressing_it_keeps_the_window_open(tmp_path):
    """It opened by hovering: without this, leaving with the mouse lost what was paid for."""
    assert popup(tmp_path, "await open(0, 'semblant', false); RESUME = true; const was = PINNED; await press(); return [was, PINNED, RESUME];") \
        == [False, True, False]


def test_while_it_thinks(tmp_path):
    first = START + POPUP + "globalThis.kit = { open, press, seen, at }; await open(); press(); return seen();"
    got = popup(tmp_path, "", hold=[f"POST {ASK}"], steps=[
        {"eval": first},
        # put away and brought back: it is the same question
        {"eval": "kit.press(); const a = kit.seen(); kit.press(); return [a, kit.seen()];"},
        {"reply": f"POST {ASK}"},
        {"eval": f"return [kit.seen(), kit.at('{ASK}').length];"}])
    assert got == [["wait", "Pensando…"], [None, ["wait", "Pensando…"]], [["ok", SAYS], 1]]


def test_an_answer_that_comes_late_is_not_put_on_another_word(tmp_path):
    first = START + POPUP + "globalThis.kit = { open, press, seen, at }; await open(); press();"
    got = popup(tmp_path, "", hold=[f"POST {ASK}"], steps=[
        {"eval": first + "await open(1, 'alors');"}, {"reply": f"POST {ASK}"}, {"eval": "return kit.seen();"},
        # back to it, it is there
        {"eval": f"await kit.open(); await kit.press(); return [kit.seen(), kit.at('{ASK}').length];"}])
    assert got[1:] == [None, [["ok", SAYS], 1]]


def test_a_failure_says_what_to_do_and_can_be_tried_again(tmp_path):
    got = popup(tmp_path, f"await open(); await press(); const a = seen(); await press(); return [a, at('{ASK}').length, $('wp-why-note').hidden];",
                reply={"error": "x", "error_key": "err.explain_off", "error_args": ["localhost:11434", "qwen3:8b"]})
    assert got == [["err", "En localhost:11434 no responde nadie. Si usas Ollama, ábrelo y prueba otra vez."], 2, True]


def test_with_the_editor_open_it_goes_to_the_notes(tmp_path):
    """By itself when it comes. Taken out of them, it can be put back."""
    got = popup(tmp_path, """$('card-panel').hidden = false; $('c-notes').value = 'mío '; await open(); const n = [];
      const see = () => n.push([$('c-notes').value, $('wp-why-note').hidden, $('wp-why-kept').hidden]);
      see(); await press(); see(); $('c-notes').value = ''; await press(); await press(); see(); $('wp-why-note').onclick(); see(); return n;""")
    assert got == [["mío ", True, True], ["mío\n" + SAYS, True, True], ["", False, True], [SAYS, True, True]]


def test_it_says_that_it_is_kept_in_the_card(tmp_path):
    got = popup(tmp_path, """await open(); const n = [$('wp-why-kept').hidden]; const p = press(); n.push($('wp-why-kept').hidden);
      await p; n.push($('wp-why-kept').hidden); await press(); n.push($('wp-why-kept').hidden); return n;""")
    assert got == [True, True, False, True]


def test_the_button_says_what_it_will_do(tmp_path):
    got = popup(tmp_path, "await open(); const b = () => $('wp-why-label').textContent, n = [b()]; await press(); n.push(b()); await press(); return [...n, b()];")
    assert got == ["Explícamelo", "Ocultar la explicación", "Explícamelo"]


def test_the_button_is_always_in_view_and_the_text_opens_over_it():
    """In a low window the meaning scrolls and only «Make card» stays: the button was
    behind it, and a click there made a card."""
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert re.search(r"#wp-why-bar \{\s*position: sticky; bottom: 54px;", css)
    order = ["wp-userdefs", "wp-why-text", "wp-why-kept", "wp-why-note", "wp-why-bar", "wp-why", "wp-card"]
    places = [HTML.index(f'id="{i}"') for i in order]
    assert places == sorted(places)


@pytest.mark.parametrize("top, bottom, moves", [
    (300, 420, 120),        # it is behind the button: up, until its end is seen
    (300, 700, 200),        # it doesn't fit: its beginning is what is seen
    (150, 280, 0),          # all in view
    (40, 160, -60),         # one had gone down past it
])
def test_the_text_is_brought_into_view(tmp_path, top, bottom, moves):
    got = popup(tmp_path, f"""await open();
      const box = (top, bottom) => () => ({{ top, bottom, left: 0, right: 0, width: 0, height: bottom - top }});
      $('wp-body').getBoundingClientRect = box(100, 400); $('wp-why-text').getBoundingClientRect = box({top}, {bottom});
      $('wp-why-bar').getBoundingClientRect = box(300, 400);
      $('wp-body').scrollTop = 500; seeWhy(); return $('wp-body').scrollTop - 500;""")
    assert got == moves


def test_putting_it_away_leaves_the_window_as_it_was(tmp_path):
    got = popup(tmp_path, """await open(); const b = $('wp-body'); b.scrollTop = 30; await press();
      b.scrollTop = 200; await press(); return b.scrollTop;""")
    assert got == 30


# ---------- an explanation in every card ----------

MAKE = """
  const asked = [], told = () => $('toast').textContent, gate = {};
  let made = { card_id: 'c', sent_now: true, paraula: 'semblant', lema: 'semblant', explain: true }, reply = { text: SAYS };
  const says = { '/api/cards/mine': () => made, '/api/cards': () => made, '/api/explain/word': () => reply,
    '/api/cards/preview': () => ({ paraula: 'semblant', paraula_es: '', lema: 'semblant', pos: 'NOUN', frase: '', frase_es: '',
      senses: [], freq_rank: '', freq_zipf: 4, font: '', notes: '', audio_file: '', explain: true }) };
  const net = fetch;
  fetch = async (u, o) => { u = String(u); if (!says[u]) return net(u, o);
    asked.push([u, JSON.parse(o.body)]); if (gate[u]) await gate[u];
    return { ok: true, status: 200, json: async () => says[u]() }; };
  const asks = () => asked.filter((a) => a[0] === '/api/explain/word').map((a) => a[1]);
  const later = async () => { for (let i = 0; i < 60; i++) await null; };
  renderSegs = renderOverlay = updateComp = refreshAnki = sampleTip = nfCardToast = () => {}; V.pause = () => {};
  SESSION = { id: 'S' }; SEGS = [{ start: 3, end: 4, text: 'Il fait toujours semblant.' }];
  $('card-panel').hidden = true; $('toast').textContent = '';
""".replace("SAYS", repr(SAYS))
ASKED = {"selection": "semblant", "session_id": "S", "segment_index": 0, "seg_start": 3}


def made(tmp_path, code):
    r = run_page(tmp_path, [{"eval": MAKE + code}])
    assert not r["errors"], r["errors"]
    return r["results"][0]


def test_a_card_just_made_is_explained_if_the_server_says_so(tmp_path):
    got = made(tmp_path, """await mineQuick(0, 'semblant'); await later(); const first = [asks(), told()];
      made = { ...made, explain: false }; await mineQuick(0, 'semblant'); await later(); return [...first, asks().length];""")
    assert got == [[ASKED], "«semblant» → Anki", 1]


def test_a_card_left_without_it_is_said(tmp_path):
    got = made(tmp_path, """const n = []; reply = { error: 'x', error_key: 'err.explain_limit', error_args: ['Gemini', 'flash'] };
      await mineQuick(0, 'semblant'); await later(); n.push(told());
      reply = { text: 'x', kept: false }; await mineQuick(0, 'semblant'); await later(); n.push(told()); return n;""")
    assert got[0].startswith("«semblant» va sin explicación. ") and "Gemini" in got[0]
    assert got[1] == "«semblant» va sin explicación. No se pudo añadir en Anki."


def test_the_editor_gets_it_in_its_notes(tmp_path):
    got = made(tmp_path, """await mine(0, 'semblant'); $('c-notes').value = 'mío'; await later(); const notes = $('c-notes').value;
      await sendCard(); await later(); return [asks(), notes, asked.at(-1)[1].notes];""")
    assert got == [[ASKED], "mío\n" + SAYS, "mío\n" + SAYS]


def test_taken_out_of_the_editor_it_does_not_come_back(tmp_path):
    got = made(tmp_path, """await mine(0, 'semblant'); await later(); $('c-notes').value = '';
      await sendCard(); await later(); return [asks().length, asked.at(-1)[0]];""")
    assert got == [1, "/api/cards"]


def test_an_editor_sent_before_the_answer_gets_it_too(tmp_path):
    """The answer finds no editor, and it may have come before the card was in the queue:
    it is asked for again once it is. What was said is kept, so it isn't another question."""
    got = made(tmp_path, """let open; gate['/api/explain/word'] = new Promise((r) => { open = r; });
      await mine(0, 'semblant'); await sendCard(); const before = asks().length; open(); await later();
      return [before, asks().length, asked.at(-1)[0], $('c-notes').value];""")
    assert got == [1, 2, ASK, ""]


def test_the_button_does_not_write_it_twice(tmp_path):
    got = popup(tmp_path, f"$('card-panel').hidden = false; $('c-notes').value = {SAYS!r}; await open(); await press(); return $('c-notes').value;")
    assert got == SAYS


def test_its_box_is_there_once_somebody_explains(tmp_path):
    got = page(tmp_path, FORM + """const row = () => $('set-explain-cards-row').hidden, n = [];
      fillExplain({ set: false }); n.push(row()); SETTINGS.explain_cards = true; await refreshExplain(); n.push(row(), $('set-explain-cards').checked);
      $('set-explain-cards').checked = false; await $('set-explain-cards').onchange(); return [...n, at('/api/settings')];""",
               **{"/api/explain": GEMINI})
    assert got == [True, False, True, [{"explain_cards": False}]]

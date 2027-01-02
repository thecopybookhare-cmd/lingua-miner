"""«Revisar mis tarjetas antiguas»: its row in Settings and its box (static/old-cards.js)."""
import json
import re
import shutil

import pytest

from tests.fakebrowser import ROOT, run_page
from tests.test_embed_web import SETTINGS

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _row(i, old, new, sure=True, **more):
    return {"id": f"c{i}", "word": f"mot{i}", "sentence": f"Frase <{i}>.", "what": "paraula_es", "old": old, "was": old,
            "new": new, "sure": sure, **more}


ROWS = [_row(1, "golpe", "vez", False), _row(2, "vaso", "ir"), _row(3, "vuelos", "querer")]
LOOKED = {"total": 564, "seen": 564, "missed": 0, "stopped": False, "cards": ROWS}
WROTE = {"total": 2, "changed": ["c2"], "edited": ["c3"], "gone": [], "shared": [], "failed": [], "closed": False,
         "stopped": False}

# The server, with a job for each thing that is asked of it: JOBS[what] is what it says, one
# answer after another
START = """
  const posts = [];
  const wait = async () => { for (let i = 0; i < 300; i++) await null; };
  const POLL = 500;                      // between two looks at the job; the page's other timers don't go off
  setTimeout = (f, ms) => { if (ms === POLL) f(); return 1; };
  const shown = () => $('toast').textContent;
  let HAVE = { available: true, cards: 564, undo: 0, job_id: null, doing: '' };
  const done = (result) => ({ status: 'done', key: '', args: [], result });
  const going = (key, n, of) => ({ status: 'running', key, args: [n, of], result: null });
  const JOBS = { look: [done(LOOKED)], change: [done(WROTE)], undo: [done({ ...WROTE, changed: ['c2'], edited: [] })] };
  const answer = (path, o) => {
    if (path === '/api/old-cards') return { ...HAVE };
    const what = path.split('/').pop().replace('old-', ''), said = JOBS[what];
    if (path.startsWith('/api/jobs/')) return said.length > 1 ? said.shift() : said[0];
    posts.push([what, o.body ? JSON.parse(o.body) : null]);
    return said?.error ? said : what === 'stop' ? { ok: true } : { job_id: 'old-' + what, doing: what };
  };
  const plain = fetch;
  fetch = async (url, o) => (/old-/.test(url) || url === '/api/old-cards'
    ? { ok: true, status: 200, json: async () => answer(url, o) } : plain(url, o));
  const box = $('old-dlg');
  box.open = false; box.showModal = () => { box.open = true; }; box.close = () => { box.open = false; };
  const ids = () => [...$('old-list').innerHTML.matchAll(/data-id="([^"]+)"( checked)?/g)].map((m) => m[1] + (m[2] ? '*' : ''));
  const says = () => $('old-says').textContent;
  await oldRefresh();
"""


def page(tmp_path, code):
    js = START.replace("LOOKED", json.dumps(LOOKED)).replace("WROTE", json.dumps(WROTE))
    r = run_page(tmp_path, [{"eval": js + code}], responses={"/api/settings": {**SETTINGS, "ui_lang": "es"}})
    assert not r["errors"], r["errors"]
    return r["results"][0]


LOOK = "await oldOpen(); await wait();\n"


def test_the_row_is_only_there_if_it_has_a_use(tmp_path):
    got = page(tmp_path, """const one = [$('set-old').hidden, $('set-old-undo').hidden];
      HAVE = { ...HAVE, undo: 3 }; await oldRefresh(); const two = [$('set-old').hidden, $('set-old-undo').hidden];
      HAVE = { ...HAVE, cards: 0, undo: 0 }; await oldRefresh(); const three = $('set-old').hidden;
      HAVE = { available: false, cards: 0, undo: 0, job_id: null, doing: '' }; await oldRefresh();
      return [one, two, three, $('set-old').hidden, $('set-old-note').hidden];""")
    assert got == [[False, True], [False, False], True, True, True]


def test_it_shows_what_changes_the_sure_ones_first_and_ticked(tmp_path):
    got = page(tmp_path, LOOK + "return [box.open, posts, ids(), $('old-list').innerHTML, $('old-change').textContent, says()];")
    assert got[:3] == [True, [["look", None]], ["c2*", "c3*", "c1"]]
    html = got[3]
    assert re.search(r"<del>vaso</del>.*<ins>ir</ins>", html) and "Frase &lt;2&gt;." in html
    assert html.index("vuelos") < html.index("las dos pueden valer") < html.index("golpe")
    assert got[4] == "Cambiar 2 en Anki"


def test_all_none_and_one_by_one(tmp_path):
    got = page(tmp_path, LOOK + """const text = () => [$('old-change').textContent, $('old-change').disabled];
      oldTick('c2', false); const a = text(); oldAll(true); const b = [ids(), ...text()]; oldAll(false);
      return [a, b, ids(), text()];""")
    assert got == [["Cambiar 1 en Anki", False], [["c2*", "c3*", "c1*"], "Cambiar 3 en Anki", False], ["c2", "c3", "c1"],
                   ["Cambiar en Anki", True]]


def test_changing_the_ticked_ones_says_what_happened(tmp_path):
    got = page(tmp_path, LOOK + """HAVE.undo = 1; await oldChange(); await wait();
      return [posts[1], says(), ids(), $('old-list').innerHTML, $('old-undo').hidden, $('old-change').disabled];""")
    assert got[0] == ["change", {"cards": [{"id": "c2", "what": "paraula_es", "old": "vaso", "new": "ir"},
                                           {"id": "c3", "what": "paraula_es", "old": "vuelos", "new": "querer"}]}]
    assert got[1] == "Cambiada 1 tarjeta. 1 no: la habías editado en Anki."
    assert got[2] == ["c3", "c1"] and "La habías editado en Anki" in got[3]
    assert got[4:] == [False, True]


def test_taking_it_back_puts_them_on_the_list_again(tmp_path):
    got = page(tmp_path, LOOK + """HAVE.undo = 1; await oldChange(); await wait(); HAVE.undo = 0; await oldUndo(); await wait();
      return [posts[2], says(), ids(), $('old-undo').hidden];""")
    assert got == [["undo", None], "1 tarjeta vuelve a decir lo de antes.", ["c2", "c3", "c1"], True]


def test_what_it_found_is_kept_and_is_of_one_language(tmp_path):
    got = page(tmp_path, LOOK + """oldTick('c2', false); oldClose(); await oldRefresh(); await oldOpen(); await wait();
      const kept = [posts.length, ids()]; oldClose(); SETTINGS.language = 'fr'; await oldRefresh(); await oldOpen(); await wait();
      return [kept, posts.length];""")
    assert got == [[1, ["c2", "c3*", "c1"]], 2]


def test_the_progress_and_the_stop(tmp_path):
    got = page(tmp_path, """
      let go; JOBS.look = [going('job.old_cards', 12, 564), going('job.old_cards', 13, 564)];
      let n = 0; setTimeout = (f, ms) => { if (ms === POLL) { if (++n < 2) f(); else go = f; } return 1; };
      oldOpen(); await wait();
      const one = [$('old-now').textContent, $('old-bar').value > 0, $('old-job').hidden, $('old-change').hidden, ids()];
      oldOpen(); await wait(); const again = posts.length;
      await oldStop(); await oldStop(); const two = [posts[1], posts.length, $('old-stop').textContent, $('old-stop').disabled];
      JOBS.look = [done({ ...JOBS.x, total: 564, seen: 13, missed: 0, stopped: true, cards: [LAST] })];
      go(); await wait(); return [one, again, two, ids(), says(), $('old-job').hidden, $('old-look').hidden];"""
               .replace("LAST", json.dumps(ROWS[1])))
    assert got == [["Revisando: 13 de 564", True, False, True, []], 1, [["stop", None], 2, "Parando…", True], ["c2*"],
                   "Parado: 13 de 564 revisadas.", True, False]


def test_nothing_to_change(tmp_path):
    got = page(tmp_path, f"JOBS.look = [done({json.dumps({**LOOKED, 'cards': []})})];" + LOOK + "return [says(), $('old-head').hidden, $('old-change').hidden];")
    assert got == ["Todas dicen lo mismo que hoy: no hay nada que cambiar.", True, True]


def test_anki_closed_changes_nothing(tmp_path):
    got = page(tmp_path, LOOK + """JOBS.change = { error: 'x', error_key: 'err.anki_closed', error_args: [] };
      await oldChange(); await wait(); return [says() === t('err.anki_closed'), ids(), $('old-change').disabled];""")
    assert got == [True, ["c2*", "c3*", "c1"], False]
    # halfway: what isn't done is still ticked
    got = page(tmp_path, LOOK + f"JOBS.change = [done({json.dumps({**WROTE, 'edited': [], 'closed': True})})];"
               "await oldChange(); await wait(); return [says(), ids()];")
    assert got == ["Cambiada 1 tarjeta. Anki se ha cerrado: las demás siguen igual.", ["c3*", "c1"]]


def test_two_presses_are_one(tmp_path):
    assert page(tmp_path, LOOK + "oldChange(); oldChange(); oldUndo(); await wait(); return posts.length;") == 2


def test_it_goes_on_with_the_box_closed(tmp_path):
    """The job is the server's: with the box closed a notice says it ended, and a page opened
    meanwhile finds it."""
    got = page(tmp_path, """HAVE = { ...HAVE, job_id: 'old-look', doing: 'look' }; await oldRefresh(); await wait();
      const open = box.open; HAVE.job_id = null; await oldOpen(); await wait(); return [posts.length, open, shown(), ids()];""")
    assert got == [0, False, "Hay 3 tarjetas que hoy dirían otra cosa.", ["c2*", "c3*", "c1"]]


def test_undoing_from_settings_does_not_look_them_up(tmp_path):
    got = page(tmp_path, "HAVE.undo = 1; await oldRefresh(); await $('set-old-undo').onclick(); await wait(); return [posts, box.open, says()];")
    assert got == [[["undo", None]], True, "1 tarjeta vuelve a decir lo de antes."]


def test_a_definition_shows_its_lines(tmp_path):
    row = {**_row(9, "Recipient.<br>Gerro d&#x27;aigua.", "Anar.\nFer via.", False), "what": "definicio", "was": "Recipient.\nGerro d'aigua."}
    got = page(tmp_path, f"JOBS.look = [done({json.dumps({**LOOKED, 'cards': [row]})})];" + LOOK + """
      const html = $('old-list').innerHTML; oldAll(true); await oldChange(); await wait(); return [html, posts[1][1].cards[0]];""")
    assert "<del>Recipient.\nGerro d&#39;aigua.</del>" in got[0].replace("&#x27;", "&#39;").replace("d'aigua", "d&#39;aigua")
    assert got[1] == {"id": "c9", "what": "definicio", "old": row["old"], "new": row["new"]}


def test_it_says_that_the_reviews_are_not_lost():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    box = html.split('<dialog id="old-dlg"')[1].split("</dialog>")[0]
    assert "tus repasos, el audio y la imagen se quedan igual" in box

"""Translation parity and consistency with the HTML.

Each new string is added by hand to the three dictionaries in `i18n.js`; it's
easy to forget one and have an English user get half the interface in Spanish.
It's also easy to put a `data-i18n` in the HTML with a key that doesn't exist:
`t()` returns the key itself and "onb.s1" shows on screen.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
I18N_JS = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
INDEX = (ROOT / "static" / "index.html").read_text(encoding="utf-8")


def _dicts() -> dict[str, set[str]]:
    """Keys per language, read from the `const I18N = {…}` literal."""
    out: dict[str, set[str]] = {}
    # each language opens with a two-space indent: `  es: {`
    for m in re.finditer(r"^  ([a-z]{2}): \{$", I18N_JS, re.M):
        lang, start = m.group(1), m.end()
        end = I18N_JS.index("\n  },", start)
        out[lang] = set(re.findall(r'"([^"]+)":\s', I18N_JS[start:end]))
    return out


def test_all_languages_have_the_same_keys():
    d = _dicts()
    assert set(d) == {"es", "ca", "en"}, f"idiomas inesperados: {sorted(d)}"
    for lang, keys in d.items():
        if lang == "es":
            continue
        missing = d["es"] - keys
        extra = keys - d["es"]
        assert not missing, f"a '{lang}' le faltan claves: {sorted(missing)}"
        assert not extra, f"'{lang}' tiene claves que no están en es: {sorted(extra)}"


def test_html_i18n_keys_exist():
    es = _dicts()["es"]
    attrs = ("data-i18n", "data-i18n-ph", "data-i18n-title", "data-i18n-dph")
    used = set()
    for a in attrs:
        used |= set(re.findall(rf'{a}="([^"]+)"', INDEX))
    unknown = sorted(k for k in used if k not in es)
    assert not unknown, f"claves usadas en index.html sin traducción: {unknown}"


def test_ui_lang_options_are_accepted_by_the_api():
    """The <select> must not offer a language that POST /api/settings rejects."""
    from app.main import DEFAULT_SETTINGS

    block = INDEX[INDEX.index('<select id="set-ui-lang">'):]
    block = block[:block.index("</select>")]
    offered = set(re.findall(r'<option value="([^"]+)"', block))
    assert DEFAULT_SETTINGS["ui_lang"] in offered
    allowed = {"auto", "es", "ca", "en"}
    assert offered <= allowed, f"opciones no soportadas: {sorted(offered - allowed)}"


def test_auto_resolves_against_navigator_language():
    """`detectUILang` must exist and fall back to English (the README's language)."""
    assert "function detectUILang()" in I18N_JS
    assert "navigator.languages" in I18N_JS
    # the final fallback can't be Spanish: someone from outside reads the README in
    # English and wouldn't know there is a language selector
    tail = I18N_JS[I18N_JS.index("function detectUILang()"):]
    assert re.search(r'return "en";', tail[:tail.index("}\n")+400])


def test_translations_keep_their_placeholders():
    """{0}, {1}… must survive translation or the text comes out broken."""
    d_raw: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"^  ([a-z]{2}): \{$", I18N_JS, re.M):
        lang, start = m.group(1), m.end()
        end = I18N_JS.index("\n  },", start)
        body = I18N_JS[start:end]
        d_raw[lang] = {k: v for k, v in re.findall(r'"([^"]+)":\s*"((?:[^"\\]|\\.)*)"', body)}
    for lang, items in d_raw.items():
        if lang == "es":
            continue
        for key, val in items.items():
            want = set(re.findall(r"\{\d\}", d_raw["es"].get(key, "")))
            got = set(re.findall(r"\{\d\}", val))
            assert want == got, f"{lang}.{key}: placeholders {got} ≠ {want}"


def test_i18n_js_is_valid_json_shaped():
    """Sanity: the block must have all three openings and closings paired."""
    assert I18N_JS.count("\n  },") == 3
    # and the strings must not contain unescaped quotes (they break parsing)
    for m in re.finditer(r'"([^"]+)":\s*"((?:[^"\\]|\\.)*)"', I18N_JS):
        json.loads(f'"{m.group(2)}"')


# ---------- guard against untranslated strings ----------

# Spanish text that CAN stay in the HTML, with the reason. Anything else that
# sounds Spanish and lacks data-i18n makes the test fail.
_ALLOWED = {
    # the models <select> is filled by JS with t("wh.*"); this is only the fallback
    "Whisper large-v3 catalán (AINA) — máxima calidad",
    "Whisper large-v3 genérico",
    "Whisper small — rápido",
    # language names: they are in their own language on purpose
    "Español", "Català", "English",
    # card labels and dual tooltip: applySettings() rewrites them with the name of
    # the active base language
    "Palabra ES", "Frase ES", "Subtítulo dual en español (E)",
}

_SPANISH = re.compile(
    r"[áéíóúñü¿¡]|\b(el|la|los|las|del|para|con|sin|una|que|más|está|son|hay|"
    r"tus|tu|por|como|desde|cuando|todos|clic|palabra|frase|vídeo|video)\b", re.I)


def test_no_untranslated_text_in_html():
    """A <button>/<p>/<label> with Spanish text and no data-i18n stays in Spanish
    for ever: nothing rewrites it."""
    bad = []
    for m in re.finditer(r"<(button|h1|h2|h3|h4|p|label|span|small|option|summary|li|b)"
                         r"\b([^>]*)>([^<]{3,160})</\1>", INDEX):
        tag, attrs, txt = m.groups()
        if "data-i18n" in attrs:
            continue
        t = txt.strip()
        if not t or "${" in t or t in _ALLOWED:
            continue
        if _SPANISH.search(t):
            bad.append(f"<{tag}> {t[:70]}")
    assert not bad, "texto sin traducir en index.html:\n  " + "\n  ".join(bad)


def test_no_untranslated_tooltips():
    """title= is what the user sees on hover: without data-i18n-title, the English
    interface shows them in Spanish."""
    bad = []
    for m in re.finditer(r'<[a-z]+\b([^>]*\btitle="([^"]{4,200})"[^>]*)>', INDEX):
        attrs, t = m.groups()
        if "data-i18n-title" in attrs or t in _ALLOWED:
            continue
        if _SPANISH.search(t):
            idm = re.search(r'id="([^"]+)"', attrs)
            bad.append(f"{idm.group(1) if idm else '?'}: {t[:60]}")
    assert not bad, "tooltips sin traducir:\n  " + "\n  ".join(bad)


def test_no_untranslated_strings_reaching_the_dom_from_js():
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    bad = []
    for m in re.finditer(r"(innerHTML|textContent|placeholder)\s*=\s*([`\"'])(.*?)\2", js, re.S):
        t = m.group(3)
        if "${t(" in t or "t(" == t[:2] or t.strip() in _ALLOWED:
            continue
        if _SPANISH.search(t) and len(t.strip()) > 4:
            bad.append(t.strip()[:70])
    for m in re.finditer(r"\b(?:toast|lineToast)\(\s*([`\"'])((?:[^\\]|\\.)*?)\1", js):
        t = m.group(2)
        if "${t(" not in t and _SPANISH.search(t):
            bad.append("toast: " + t[:60])
    assert not bad, "cadenas en español que van al DOM desde app.js:\n  " + "\n  ".join(bad)


def test_no_function_shadows_the_translator():
    """`const t = …` inside a function that calls t("key") blows up.

    `t` is the global translation function. If a function declares a local
    variable with that name, any t("…") before the declaration throws
    ReferenceError from the temporal dead zone, and the whole function stops
    working. It really happened: when the "Cargando el video…" notice was
    translated inside loadStreamUrl, which had `const t = V.currentTime`,
    streaming broke completely for three versions. The translation tests didn't
    see it because they only look at text, they don't run JS.
    """
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    lines = js.split("\n")
    starts = [i for i, ln in enumerate(lines)
              if re.match(r"^(async )?function \w+|^\s*\$\(.*\)\.on\w+ = (async )?\(", ln)]
    starts.append(len(lines))
    bad = []
    for a, b in zip(starts, starts[1:], strict=False):
        body = "\n".join(lines[a:b])
        if re.search(r"\b(const|let)\s+t\s*=", body) and re.search(r'[^.\w]t\("', body):
            bad.append(f"línea {a + 1}: {lines[a].strip()[:60]}")
    assert not bad, ("funciones que declaran `t` local y llaman al traductor:\n  "
                     + "\n  ".join(bad))


def test_no_bare_literal_is_passed_to_a_function_that_paints():
    """The test above only looks at assignments and toast(), and on top of that
    guesses whether the text is Spanish.

    Guessing isn't enough: «Descargando de YouTube…» has no accents and no word
    from the list, so it passed the filter. The good rule doesn't look at the
    language: if a function that paints receives a hand-written phrase, it is a
    bug, whatever language it is in. Strings passed as arguments slipped through
    (`pollJob(id, "Procesando el video…")`), and someone using the app in
    English saw the bar in Spanish for a whole download.

    Literals without spaces are ignored: they are classes and flags («ok»,
    «err»), not text.
    """
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    pinta = re.compile(r"\b(pollJob|showProgress|toast|lineToast|setLabel)\s*\(")
    malas = []
    for n, linea in enumerate(js.split("\n"), 1):
        if linea.strip().startswith("//") or not pinta.search(linea):
            continue
        for m in re.finditer(r'(["`])((?:[^"`\\\n]|\\.){4,120})\1', linea):
            texto = m.group(2)
            if "${" in texto or " " not in texto.strip():
                continue          # classes and flags, not text
            if texto.strip() in _ALLOWED:
                continue
            malas.append(f"línea {n}: {texto[:70]}")
    assert not malas, ("texto escrito a mano en funciones que pintan "
                       "(debe pasar por t()):\n  " + "\n  ".join(malas))


def test_every_error_key_the_backend_sends_has_a_translation():
    """`_err("err.x", …)` and `jobs.JobError("err.x", …)` send the key to the
    browser. If it doesn't exist in i18n.js, `t()` returns the key itself and
    the user literally reads «err.no_words» where the notice should be.
    """
    import ast

    traducidas = set(re.findall(r'"([\w.]+)":\s*"', I18N_JS))
    faltan = []
    for py in sorted((ROOT / "app").rglob("*.py")):
        arbol = ast.parse(py.read_text(encoding="utf-8"))
        for n in ast.walk(arbol):
            if not isinstance(n, ast.Call) or not n.args:
                continue
            nombre = (n.func.id if isinstance(n.func, ast.Name)
                      else getattr(n.func, "attr", ""))
            if nombre not in ("_err", "JobError"):
                continue
            clave = n.args[0]
            if isinstance(clave, ast.Constant) and clave.value not in traducidas:
                faltan.append(f"{py.name}:{n.lineno} -> {clave.value}")
    assert not faltan, "claves de error sin traducir:\n  " + "\n  ".join(faltan)


def test_live_texts():
    """The texts of transcription while watching, in all three languages."""
    d = _dicts()
    for lang in ("es", "ca", "en"):
        for key in ("job.asking", "job.asking_slow", "job.first_sound", "job.first_listen", "job.live", "job.live_end", "job.live_before",
                    "job.behind", "job.live_done", "pl.live_wait"):
            assert key in d[lang], f"{lang} no tiene {key}"


def test_job_errors_send_translatable_keys(tmp_path, monkeypatch):
    """url_session, stream_session and words_seed_anki send error_key for i18n."""
    import time

    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "test.db"))
    c = TestClient(main.app)

    def wait_job(jid: str) -> dict:
        for _ in range(100):
            j = c.get(f"/api/jobs/{jid}").json()
            if j["status"] != "running":
                return j
            time.sleep(0.02)
        raise AssertionError(f"job {jid} did not finish")

    monkeypatch.setattr(main.media, "duration", lambda _url: 0)
    jid = c.post("/api/sessions/url", json={"url": "https://example.com/page"}).json()["job_id"]
    j = wait_job(jid)
    assert j["status"] == "error"
    assert j["key"] == "err.not_direct_video"

    monkeypatch.setattr(main.stream, "is_direct", lambda _url: False)
    monkeypatch.setattr(main.stream, "resolve", lambda _url: {})
    jid = c.post("/api/sessions/stream", json={"url": "https://example.com/page"}).json()["job_id"]
    j = wait_job(jid)
    assert j["status"] == "error"
    assert j["key"] == "err.no_video_in_page"

    monkeypatch.setattr(main.anki, "deck_names", lambda: ["Default"])
    monkeypatch.setattr(main.vocab, "seed_from_anki", lambda *_a, **_kw: (_ for _ in ()).throw(OSError("closed")))
    jid = c.post("/api/words/seed-anki", json={"deck": "Default"}).json()["job_id"]
    j = wait_job(jid)
    assert j["status"] == "error"
    assert j["key"] == "err.anki_stopped"

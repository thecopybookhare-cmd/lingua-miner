# La extensión en la Chrome Web Store — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dejar la extensión lista para que el usuario la publique en la Chrome Web Store. Hace falta:

- un nombre sin la marca de Netflix;
- un .zip revisado, que GitHub publica solo;
- una app que convive con la extensión de la tienda;
- la política de privacidad, las imágenes y una lista paso a paso.

**Architecture:**
- `scripts/build_extension.py` es la única fuente del paquete: la lista cerrada de archivos, las comprobaciones, el zip y la huella. pytest y el workflow `extension-zip.yml` lo usan.
- `app/config.py` guarda la dirección, la versión y la huella de la tienda. Los tests hacen cumplir con ellas la regla de compatibilidad.
- En la extensión los cambios son pequeños: idiomas, `installType` en el `hello`, una marca contra las copias dobles, y la bienvenida al instalar.
- Lo demás son documentos e imágenes.

**Tech Stack:** Chrome MV3, JS sin build, FastAPI, Python 3.12 (solo la biblioteca estándar en el script), GitHub Actions con `gh`, pytest, ffmpeg y Playwright MCP para las imágenes.

**Spec:** `docs/specs/2026-12-08-chrome-web-store-design.md`

## Global Constraints

- **Rama.** `feat/chrome-web-store`, apilada sobre `fix/anki-seed` (PR #32), que está sobre `feat/netflix-feedback` (PR #31).
  - Sale con la versión que tenga al unirse, sin subirla aquí.
  - Si la 1.44.0 llega a `main` sin esta rama, quien la una sube el número, como pide la regla 6.
- **Permisos.** `storage` y los content scripts en `https://www.netflix.com/*`. Ni uno más: `management.getSelf`, `runtime.onInstalled` y `tabs.create` no piden permiso.
- **Sin DRM.** La extensión no graba, no descarga y no descifra nada. `test_never_records_or_grabs_netflix_media` sigue en verde.
- **Sin `key` ni `update_url`** en el manifiesto.
- **Límites.** `name` ≤ 75, `short_name` ≤ 12 y `description` ≤ 132 caracteres, en cada idioma.
- **Sin dependencias nuevas.** El script usa solo la biblioteca estándar.
- **`EXT_MIN` sigue en `"1.44.0"`.**
- **Textos de la app.** En es, ca y en, con las mismas claves (`tests/test_i18n.py`).
- **Direcciones públicas, exactas:**
  - web `https://thecopybookhare-cmd.github.io/lingua-miner/`;
  - bienvenida `…/extension.html`;
  - política `…/privacy.html`;
  - soporte `https://github.com/thecopybookhare-cmd/lingua-miner/issues`.
- **Nada del usuario.** Ni su nombre ni su correo en el código, los commits ni los documentos. Ninguna ruta absoluta con su carpeta personal.
- **Commits en inglés y comentarios en español**, como el resto del repo.
  - Identidad: la del repo (`thecopybookhare`).
  - Cada commit termina con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Tests.** Desde la raíz de esta worktree:
  - `PY=../../../.worktrees/anki-seed/.venv/bin/python`;
  - `$PY -m pytest …` y `$PY -m ruff check app/ tests/`.
- **Pruebas de punta a punta.**
  - Usan un `LINGUAMINER_DIR` aislado, con `settings.json` (con un `anki_port` falso) escrito **antes** de arrancar.
  - Nunca tocan la app real (8977) ni el AnkiConnect real (8767).
  - Nunca la checkout principal ni las otras worktrees.
- **Lo público, solo con el OK del usuario:** push, PR, unir la rama, publicar. Chrome real, solo con su permiso.

## Review Focus

1. **Windows.** El CI corre pytest en Windows, y su git convierte los finales de línea a CRLF. Con eso, la huella de `extension/` cambiaría y la regla 6 fallaría allí. `.gitattributes` fija LF para `extension/**`, y un test lo vigila (Tarea 2).
2. **`chrome.management.getSelf()` falla o no existe** (en el arnés, o en un Chrome raro). El `hello` sale igual, con `install: ""`, y nada de lo que esperaba en cola se pierde. Se prueba en el arnés con `&store=err` (Tarea 5).
3. **Una extensión anterior a este cambio,** sin `install`:
   - con la 1.44.0, no hay aviso;
   - sin versión, sale el aviso de la carpeta.

   Se prueba en el arnés con y sin `&oldext=1` (Tarea 5).
4. **La app cerrada mucho rato.** El aviso «Abre LinguaMiner…» sale una vez. Si la app vuelve y se cierra otra vez, vuelve a salir (Tarea 7, arnés).
5. **Dos copias instaladas** (la carpeta y la tienda): una sola capa, y cada salto llega una sola vez (Tarea 6, `?dup=1`).

---

### Task 1: El nombre nuevo y los idiomas

**Files:**
- Create: `extension/_locales/en/messages.json`, `extension/_locales/es/messages.json`
- Modify:
  - `extension/manifest.json`;
  - `extension/options.html`;
  - el comentario de la línea 1 de `extension/{background,content,overlay,page}.js`;
  - `app/config.py:58`;
  - `static/embed.js:3`;
  - `static/index.html:17,424`;
  - `static/i18n.js` (`set.asb_desc` en los tres idiomas);
  - `README.md:47`;
  - `docs/netflix.md:10,40`;
  - `extension/README.md:1`.
- Test: `tests/test_extension.py`

**Interfaces:**
- Produces: `_locales/{en,es}/messages.json` with keys `name`, `description`, `action_title`, which Task 2 lists and checks.

- [ ] **Step 1: Write the failing tests in `tests/test_extension.py`**

  Change the module docstring too: drop "nada de esto pasa por la revisión de la Chrome Web Store". Say that the store reviews it as well, and that these tests come first.

```python
LOCALES = ("en", "es")

def _messages(lang): return json.loads((EXT / "_locales" / lang / "messages.json").read_text(encoding="utf-8"))

def test_manifest_is_translated():
    m = _manifest()
    assert m["default_locale"] == "en"
    assert m["name"] == "__MSG_name__" and m["description"] == "__MSG_description__"
    assert m["short_name"] == "LinguaMiner"
    assert m["action"]["default_title"] == "__MSG_action_title__"

def test_locales_have_the_same_keys_and_fit():
    keys = {lang: set(_messages(lang)) for lang in LOCALES}
    assert keys["en"] == keys["es"] == {"name", "description", "action_title"}
    for lang in LOCALES:
        msg = {k: v["message"] for k, v in _messages(lang).items()}
        assert len(msg["name"]) <= 75 and len(msg["description"]) <= 132

def test_exact_names():
    assert _messages("en")["name"]["message"] == "LinguaMiner: Interactive Subtitles"
    assert _messages("es")["name"]["message"] == "LinguaMiner: subtítulos interactivos"

def test_no_name_carries_netflix():
    for lang in LOCALES:
        for key in ("name", "action_title"):
            assert "netflix" not in _messages(lang)[key]["message"].lower()

def test_no_key_or_update_url():
    m = _manifest()
    assert "key" not in m and "update_url" not in m

def test_old_name_is_gone():
    old = "LinguaMiner " + "for Netflix"
    skip = {ROOT / "docs" / "specs", ROOT / "docs" / "plans"}
    hits = [str(p.relative_to(ROOT)) for d in ("app", "static", "extension", "docs", "scripts")
            for p in (ROOT / d).rglob("*") if p.is_file() and p.suffix in {".py", ".js", ".html", ".json", ".md"}
            and not any(s in p.parents for s in skip) and old in p.read_text(encoding="utf-8")]
    hits += [n for n in ("README.md", "tests/test_extension.py") if old in (ROOT / n).read_text(encoding="utf-8")]
    assert not hits, hits
```

- [ ] **Step 2: Run them and see them fail**

  Run: `$PY -m pytest tests/test_extension.py -q`

  Expected: FAIL with `KeyError: 'default_locale'` and `FileNotFoundError` for `_locales`.

- [ ] **Step 3: Write the locales and the manifest**

  Each message is `{"message": …, "description": …}`. The `description` field is a short note for translators.

| key | en | es |
|---|---|---|
| `name` | LinguaMiner: Interactive Subtitles | LinguaMiner: subtítulos interactivos |
| `description` | Subtitles from the free LinguaMiner app on Netflix: hover a word for its meaning and make Anki cards. | Los subtítulos de la app gratuita LinguaMiner en Netflix: pasa el ratón por una palabra y crea tarjetas de Anki. |
| `action_title` | LinguaMiner: show or hide its subtitles | LinguaMiner: mostrar u ocultar sus subtítulos |

  Manifest changes:
  - `"name": "__MSG_name__"`, `"short_name": "LinguaMiner"`;
  - `"description": "__MSG_description__"`;
  - `"default_locale": "en"`;
  - `action.default_title: "__MSG_action_title__"`.

  Everything else in the manifest stays as it is.

- [ ] **Step 4: Rename it everywhere else**
  - `options.html`: `<title>` and `<h1>` become «LinguaMiner».
  - JS comments, `config.py`, `embed.js` and the comment in `index.html`: «la extensión de LinguaMiner».
  - `set.asb_desc` and its fallback in `index.html`:
    - es: «la extensión de LinguaMiner»;
    - ca: «l'extensió de LinguaMiner»;
    - en: "the LinguaMiner extension".

    The extension has no `ca` locale, so its own name isn't quoted.
  - `README.md` and `docs/netflix.md` say **LinguaMiner: Interactive Subtitles**.
  - `extension/README.md` title: `# LinguaMiner: Interactive Subtitles (browser extension)`.

- [ ] **Step 5: Run the tests**

  Run: `$PY -m pytest tests/test_extension.py tests/test_i18n.py tests/test_docs.py tests/test_netflix.py -q`

  Expected: PASS.

- [ ] **Step 6: Commit**

  `feat(extension): a name without Netflix, in English and Spanish`

---

### Task 2: El paquete, la huella y las constantes de la tienda

**Files:**
- Create: `scripts/build_extension.py`, `tests/test_build_extension.py`
- Modify:
  - `app/config.py`: the three constants, after `EXTENSION_DIR`;
  - `.gitignore`: add `dist/`;
  - `.gitattributes`: add `extension/** text=auto eol=lf`.

**Interfaces:**
- Consumes: the Task 1 locales.
- Produces (module `scripts/build_extension.py`, loaded in tests with `importlib.util.spec_from_file_location`):
  - `FILES: tuple[str, ...]`, in this order:
    1. `manifest.json`;
    2. `_locales/en/messages.json`, `_locales/es/messages.json`;
    3. `background.js`, `content.js`, `page.js`;
    4. `overlay.html`, `overlay.js`, `options.html`, `options.js`;
    5. `icons/16.png`, `icons/48.png`, `icons/128.png`.
  - `LIMITS = {"name": 75, "short_name": 12, "description": 132}`.
  - `app_version(root: Path = ROOT) -> str`: the version in `pyproject.toml`.
  - `read_files(ext: Path = EXT) -> dict[str, bytes]`: only `FILES`.
  - `problems(ext: Path = EXT, version: str | None = None) -> list[str]`: empty means OK. `version` defaults to `app_version()`.
  - `fingerprint(files: dict[str, bytes]) -> str`.
  - `zip_bytes(files: dict[str, bytes]) -> bytes`.
  - `store_info(config_py: Path = ROOT / "app" / "config.py") -> dict[str, str]`: keys `url`, `version`, `fingerprint`, read with `ast`.
  - `version_key(v: str) -> tuple[int, ...]`.
  - `needs_upload(fp: str, store: dict[str, str]) -> bool`: True if the store is empty or the fingerprint differs.
  - `store_problem(manifest_version: str, fp: str, store: dict[str, str]) -> str | None`: rule 6.
  - `main(argv: list[str] | None = None) -> int`.
  - `app/config.py`: `EXTENSION_STORE_URL = ""`, `EXTENSION_STORE_VERSION = ""`, `EXTENSION_STORE_FINGERPRINT = ""`, with the comment from spec §7.

- [ ] **Step 1: Write the failing tests** (`tests/test_build_extension.py`; `tmp_path` copies of `extension/` for the bad cases)

```python
def test_the_real_extension_has_no_problems(): assert be.problems() == []

# _edit_manifest(d, **kv) / _edit_locale(d, lang, **messages): small helpers that rewrite the JSON in place
CASES = [
    (lambda d: _edit_manifest(d, version="0.0.1"), "0.0.1"),
    (lambda d: _edit_manifest(d, key="abc"), "key"),
    (lambda d: _edit_manifest(d, manifest_version=2), "MV3"),
    (lambda d: ((d / "extra.js").write_text(""), (d / "options.html").write_text(
        (d / "options.html").read_text().replace("</body>", '<script src="extra.js"></script></body>'))), "extra.js"),
    (lambda d: _edit_manifest(d, name="__MSG_nope__"), "nope"),
    (lambda d: _edit_locale(d, "es", description="x" * 133), "description"),
    (lambda d: (d / "page.js").unlink(), "page.js"),
]

@pytest.mark.parametrize("mutate,needle", CASES)
def test_problems_name_what_is_wrong(tmp_path, mutate, needle):
    d = tmp_path / "ext"; shutil.copytree(be.EXT, d); mutate(d)
    probs = be.problems(d, be.app_version())
    assert probs and any(needle in p for p in probs), probs

def test_zip_holds_exactly_the_list():
    z = zipfile.ZipFile(io.BytesIO(be.zip_bytes(be.read_files())))
    assert sorted(z.namelist()) == sorted(be.FILES) and "manifest.json" in z.namelist()
    assert all(i.date_time == (1980, 1, 1, 0, 0, 0) and i.external_attr >> 16 == 0o100644 for i in z.infolist())

def test_two_builds_give_the_same_bytes():
    assert be.zip_bytes(be.read_files()) == be.zip_bytes(be.read_files())

def test_fingerprint_ignores_only_the_version():
    f = be.read_files(); fp = be.fingerprint(f)
    m = json.loads(f["manifest.json"]); m["version"] = "9.9.9"
    assert be.fingerprint({**f, "manifest.json": json.dumps(m).encode()}) == fp
    assert be.fingerprint({**f, "page.js": f["page.js"] + b"\n"}) != fp
    assert be.fingerprint({**{k: v for k, v in f.items() if k != "page.js"}, "page2.js": f["page.js"]}) != fp

def test_store_rule_6():
    store = {"url": "u", "version": "1.45.0", "fingerprint": "aaa"}
    assert be.store_problem("1.45.0", "aaa", store) is None
    assert be.store_problem("1.46.0", "bbb", store) is None
    assert "1.45.0" in be.store_problem("1.45.0", "bbb", store)
    assert be.store_problem("1.45.0", "bbb", {"url": "", "version": "", "fingerprint": ""}) is None
    assert be.version_key("1.10.0") > be.version_key("1.9.3")

def test_needs_upload():
    empty = {"url": "", "version": "", "fingerprint": ""}
    assert be.needs_upload("x", empty)
    assert not be.needs_upload("x", {**empty, "version": "1.45.0", "fingerprint": "x"})

def test_store_info_reads_config_without_importing(tmp_path):
    p = tmp_path / "config.py"
    p.write_text('import nope\nEXTENSION_STORE_URL = "u"\nEXTENSION_STORE_VERSION = "1.2.3"\nEXTENSION_STORE_FINGERPRINT = "f"\n')
    assert be.store_info(p) == {"url": "u", "version": "1.2.3", "fingerprint": "f"}

def test_cli_builds_the_zip(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(be, "DIST", tmp_path)
    assert be.main([]) == 0
    out = capsys.readouterr().out
    assert (tmp_path / f"linguaminer-extension-{be.app_version()}.zip").is_file() and "sha256" in out

def test_cli_changed_writes_github_output(tmp_path, monkeypatch):
    out = tmp_path / "gh"; monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert be.main(["--changed"]) == 0
    lines = dict(l.split("=", 1) for l in out.read_text().splitlines())
    assert lines["version"] == be.app_version() and lines["changed"] in ("true", "false") and len(lines["fingerprint"]) == 64

def test_extension_files_keep_lf():
    assert "extension/** text=auto eol=lf" in (ROOT / ".gitattributes").read_text()
```

- [ ] **Step 2: Run them and see them fail**

  Run: `$PY -m pytest tests/test_build_extension.py -q`

  Expected: FAIL (the module is missing).

- [ ] **Step 3: Write `scripts/build_extension.py`**

  The checks in `problems` are those of spec §2:
  - the manifest is JSON and uses MV3;
  - its version is the app's;
  - no `key` or `update_url`;
  - every file in `FILES` exists;
  - every file the manifest names is in `FILES`: `background.service_worker`, `options_page`, `icons`, `action.default_icon`, `content_scripts[].js` and `web_accessible_resources[].resources`;
  - every `<script src>` in `overlay.html` and `options.html` is in `FILES`;
  - every `__MSG_x__` in the manifest exists in each `_locales/*/messages.json`;
  - after translation, every locale fits `LIMITS`.

  The fingerprint fixes the bytes, so here is the algorithm:

```python
def fingerprint(files):
    h = hashlib.sha256()
    for name in sorted(files):
        data = files[name]
        if name == "manifest.json":
            m = json.loads(data)
            m.pop("version", None)
            data = json.dumps(m, sort_keys=True, ensure_ascii=False).encode()
        h.update(name.encode() + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()
```

  - **`zip_bytes`:** names sorted, `ZipInfo(name, (1980, 1, 1, 0, 0, 0))`, `external_attr = 0o100644 << 16`, `ZIP_DEFLATED`.
  - **`store_problem`:** if `store["version"]` is set, `fp != store["fingerprint"]` and `version_key(manifest_version) <= version_key(store["version"])`, return this message, which must contain the store's version:
    > «la extensión cambió desde la {v} de la tienda con el mismo número: sube la versión (regla 6, docs/specs/2026-12-08-chrome-web-store-design.md)»
  - **`main`:**
    - Run `problems` first. If any, print one per line and return 2.
    - No arguments: write `DIST/linguaminer-extension-<v>.zip`, print the path, size in KB, `sha256` of the zip and `huella`, return 0.
    - `--changed`: if `store_problem` fires, print it and return 2.
    - Otherwise print «sin cambios desde la <v> de la tienda: no hace falta subirla», «cambió desde la <v> de la tienda: hay que subir la <manifest v>» or «aún no hay versión en la tienda».
    - If `GITHUB_OUTPUT` is set, append `changed=`, `version=` and `fingerprint=`. Return 0.

- [ ] **Step 4: Add the config constants, `dist/` and the `.gitattributes` line**

  After adding the line, run `git add --renormalize extension/ && git status --short extension/`. It should show no changes, since the files are already LF.

- [ ] **Step 5: Run the tests and lint**

  Run: `$PY -m pytest tests/test_build_extension.py tests/test_extension.py -q && $PY -m ruff check app/ tests/ && $PY scripts/build_extension.py`

  Expected: PASS. The zip is under `dist/`, and `git status` doesn't show it.

- [ ] **Step 6: Commit**

  `feat(extension): build a checked, reproducible store zip and its fingerprint`

---

### Task 3: La regla de compatibilidad y la dirección de la ficha

**Files:**
- Create: `tests/test_store.py`
- Modify: `app/main.py` (`netflix_guide`, about line 2473), `tests/test_netflix_guide.py`, `static/embed.js` (the comment over `EXT_MIN`)

**Interfaces:**
- Consumes: `be.store_info`, `be.fingerprint`, `be.read_files`, `be.store_problem` and `be.version_key` (Task 2).
- Produces: `GET /api/netflix/guide` returns `"ext_store_url": str` (`""` until there is a listing). The «Nativa» redesign reads it.

- [ ] **Step 1: Write the failing tests**

  In `tests/test_store.py`. Helpers at the top of the file:
  - `be`, the script loaded as in Task 2;
  - `EXT_MIN`, read from `static/embed.js` with `re.search(r'const EXT_MIN = "([\d.]+)"', …)`;
  - `_manifest_version()`, the `version` of `extension/manifest.json`.

```python
def test_store_constants_go_together():
    s = be.store_info()
    assert len({bool(v) for v in s.values()}) == 1, "las tres se rellenan juntas"

def test_store_url_shape_and_docs():
    url = be.store_info()["url"]
    if not url: pytest.skip("aún no hay ficha")
    assert re.fullmatch(r"https://chromewebstore\.google\.com/detail/[\w-]+(/[a-z]{32})?", url)
    for doc in ("README.md", "docs/netflix.md"):
        assert url in (ROOT / doc).read_text(encoding="utf-8")

def test_ext_min_never_passes_the_store():                     # regla 3
    s = be.store_info(); man = _manifest_version()
    if not s["version"]: pytest.skip("aún no hay versión en la tienda")
    assert be.version_key(EXT_MIN) <= be.version_key(s["version"]) <= be.version_key(man)

def test_a_store_number_means_the_same_files():                # regla 6
    s = be.store_info()
    assert be.store_problem(_manifest_version(), be.fingerprint(be.read_files()), s) is None
```

  In `tests/test_netflix_guide.py`:

```python
def test_guide_carries_the_store_url(monkeypatch):
    _anki_closed(monkeypatch)
    assert _client().get("/api/netflix/guide").json()["ext_store_url"] == ""
    monkeypatch.setattr(config, "EXTENSION_STORE_URL", "https://chromewebstore.google.com/detail/abc")
    assert _client().get("/api/netflix/guide").json()["ext_store_url"].endswith("/abc")
```

- [ ] **Step 2: Run them and see them fail**

  Run: `$PY -m pytest tests/test_store.py tests/test_netflix_guide.py -q`

  Expected: `test_guide_carries_the_store_url` FAILS with a `KeyError`. Two store tests skip, because the constants are still empty.

- [ ] **Step 3: Implement**
  - Add `"ext_store_url": config.EXTENSION_STORE_URL` to the dict that `netflix_guide` returns.
  - Rewrite the `EXT_MIN` comment in `embed.js`. It should say: the extension this app needs; it only rises to a version the store has already published (`app/config.py`, `tests/test_store.py`); and the app ignores messages it doesn't know.

- [ ] **Step 4: Run the tests**

  Run: `$PY -m pytest tests/test_store.py tests/test_netflix_guide.py -q`

  Expected: PASS, with two skips.

- [ ] **Step 5: Commit**

  `feat(store): one place for the store listing, and tests for the compatibility rule`

---

### Task 4: El workflow que publica el .zip

**Files:**
- Create: `.github/workflows/extension-zip.yml`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: `python3 scripts/build_extension.py --changed`, which writes `changed`, `version` and `fingerprint` to `GITHUB_OUTPUT`, and `python3 scripts/build_extension.py`, which writes `dist/linguaminer-extension-<v>.zip` (Task 2).

- [ ] **Step 1: Write the failing test** (in `tests/test_store.py`, checking the text of the YAML; there's no PyYAML)

```python
def test_zip_workflow():
    y = (ROOT / ".github/workflows/extension-zip.yml").read_text(encoding="utf-8")
    assert "branches: [main]" in y and "workflow_dispatch" in y
    assert "contents: write" in y and "secrets." not in y
    assert "--latest=false" in y and "extension-v" in y
    assert "build_extension.py --changed" in y
    assert "Extensión" in y and "Chrome Web Store" in y
```

- [ ] **Step 2: Run it and see it fail**

  Run: `$PY -m pytest tests/test_store.py::test_zip_workflow -q`

  Expected: FAIL (`FileNotFoundError`).

- [ ] **Step 3: Write the workflow**

  The header comment, in Spanish, says what it does and why (spec §2).

  Setup:
  - `on: push: branches: [main]` and `workflow_dispatch`;
  - `permissions: contents: write`;
  - one job on `ubuntu-latest`;
  - `actions/checkout@v5`, and the system's `python3`.

  Steps:
  1. `python3 scripts/build_extension.py --changed` (`id: chk`). A rule 6 problem makes it fail, so the job goes red.
  2. If `steps.chk.outputs.changed == 'true'`, run a bash step with `GH_TOKEN: ${{ github.token }}`, `VER` and `FP`:
     - If `gh release view "extension-v$VER"` exists:
       - when its `--json body -q .body` contains `$FP`, exit 0;
       - otherwise print «la extensión cambió otra vez con el mismo número: sube la versión» and exit 1.
     - If it doesn't exist:
       - run `python3 scripts/build_extension.py`;
       - run `gh release create "extension-v$VER" "dist/linguaminer-extension-$VER.zip" --title "Extensión $VER para la Chrome Web Store" --notes "<notes>" --latest=false --target "$GITHUB_SHA"`.

  The notes are in Spanish and English and say three things:
  - this is the package to upload to the Chrome Web Store;
  - it's not for installing by hand;
  - `Huella: $FP`.

- [ ] **Step 4: Run the test**

  Run: `$PY -m pytest tests/test_store.py -q`

  Expected: PASS.

- [ ] **Step 5: Commit**

  `ci: publish the store zip as its own release when the extension changes`

---

### Task 5: El aviso de extensión vieja sabe de dónde viene

**Files:**
- Modify:
  - `extension/overlay.js`;
  - `static/embed.js` (`embedCheckExt`, `embedOnMessage`);
  - `static/i18n.js`: `embed.ext_old` and the new `embed.ext_old_store`, in all three languages;
  - `scripts/netflix_harness/serve.py` (`overlay_html`, `send_head`);
  - `scripts/netflix_harness/fake-netflix.html` (`getURL`).
- Test: `tests/test_extension.py`, `tests/test_netflix.py`

**Interfaces:**
- Produces:
  - The message `{type: "hello", ext: string, install: string}` from `overlay.js`. `install` is the `installType`, or `""`.
  - `embedCheckExt(ext: string, install: string)`.
  - Harness: `&store=1` gives `"normal"`, `&store=err` makes `getSelf` reject, and by default it's `"development"`. `&oldext=1` still works.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_extension.py
def test_overlay_says_how_it_was_installed():
    js = (EXT / "overlay.js").read_text(encoding="utf-8")
    assert "chrome.management.getSelf" in js and "install" in js
    # hello first: the queue is flushed only after hello goes out
    assert js.index('type: "hello"') < js.index("toApp.splice(0)")

# tests/test_netflix.py
def test_old_extension_notice_knows_store_from_folder():
    js = (ROOT / "static/embed.js").read_text(encoding="utf-8")
    assert "function embedCheckExt(ext, install)" in js
    assert '"embed.ext_old_store"' in js and 'install === "development"' in js
    assert 'String(d.install || "")' in js
```

  `test_i18n.py` already requires the same keys in all three languages. Add an assertion that `embed.ext_old` no longer contains «comprensión» / «comprensió» / "comprehension".

- [ ] **Step 2: Run them and see them fail**

  Run: `$PY -m pytest tests/test_extension.py tests/test_netflix.py tests/test_i18n.py -q`

  Expected: FAIL in the three new assertions.

- [ ] **Step 3: Implement**

  **`overlay.js`.** At the start, `const INSTALL = (async () => { try { return (await chrome.management.getSelf()).installType || ""; } catch (e) { return ""; } })();`.

  On `alive`:
  - clear the timer and make the frame visible right away;
  - then `INSTALL.then(install => { post hello {ext: EXT, install}; alive = true; flush toApp })`.

  `alive` only turns true after `hello` goes out.

  **`embed.js`.** If `install` is `""` or `"development"`, use `embed.ext_old`; otherwise `embed.ext_old_store`. The same "copy chrome://extensions" button for both.

  **Texts:**

| key | es | ca | en |
|---|---|---|---|
| `embed.ext_old` | Recarga la extensión de LinguaMiner en chrome://extensions (la flecha circular de su tarjeta): esta versión de la app necesita la nueva | Recarrega l'extensió de LinguaMiner a chrome://extensions (la fletxa circular de la seva targeta): aquesta versió de l'app necessita la nova | Reload the LinguaMiner extension in chrome://extensions (the circular arrow on its card): this version of the app needs the new one |
| `embed.ext_old_store` | Chrome todavía no ha actualizado la extensión de LinguaMiner. Lo hace solo en unas horas; para hacerlo ya, en chrome://extensions activa «Modo de desarrollador» y pulsa «Actualizar». | Chrome encara no ha actualitzat l'extensió de LinguaMiner. Ho fa sol en unes hores; per fer-ho ara, a chrome://extensions activa «Mode de desenvolupador» i prem «Actualitza». | Chrome hasn't updated the LinguaMiner extension yet. It does so by itself within a few hours; to do it now, turn on “Developer mode” in chrome://extensions and click “Update”. |

  **Harness.**
  - `serve.py`: `overlay_html(old_ext: bool, store: str)`. The stub adds `management: { getSelf: () => <Promise> }`: it resolves `{installType: "normal"}` when `store == "1"`, rejects when `"err"`, and otherwise resolves `"development"`. Read the query with `urllib.parse`.
  - `fake-netflix.html`: `getURL("overlay.html")` passes `oldext` and `store` through when present.

- [ ] **Step 4: Run the tests**

  Run: `$PY -m pytest tests/test_extension.py tests/test_netflix.py tests/test_i18n.py -q`

  Expected: PASS.

- [ ] **Step 5: Check it in the harness** (isolated app on 8978, per `scripts/netflix_harness/README.md`, with the Playwright MCP)

  Open these URLs:
  - `…/watch/81234567?port=8978`: no notice.
  - `…&oldext=1`: the folder notice («la flecha circular»).
  - `…&oldext=1&store=1`: the store notice («Actualizar»).
  - `…&store=err`: no notice, the line appears, and the keys work. So `hello` went out with `install: ""` and nothing was lost.

- [ ] **Step 6: Commit**

  `feat(netflix): the old-extension notice tells a store install from a folder one`

---

### Task 6: Dos copias a la vez, una sola capa

**Files:**
- Modify: `extension/content.js` (start of the IIFE), `extension/page.js` (start of the IIFE), `scripts/netflix_harness/fake-netflix.html` (`?dup=1`)
- Test: `tests/test_extension.py`

**Interfaces:**
- Produces:
  - the attribute `data-linguaminer` on `<html>`, with the `chrome.runtime.id` of the copy that won;
  - `data-linguaminer-page="1"` for `page.js`.

- [ ] **Step 1: Write the failing test**

```python
def test_a_second_copy_stays_quiet():
    for f, mark in (("content.js", '"data-linguaminer"'), ("page.js", '"data-linguaminer-page"')):
        js = (EXT / f).read_text(encoding="utf-8")
        body = js[js.index("(() => {"):]
        guard = body.index(mark)
        assert guard < body.index("addEventListener"), f"{f}: la marca va antes de escuchar nada"
        assert "hasAttribute(" + mark in body
```

- [ ] **Step 2: Run it and see it fail**

  Run: `$PY -m pytest tests/test_extension.py::test_a_second_copy_stays_quiet -q`

  Expected: FAIL (`ValueError: substring not found`).

- [ ] **Step 3: Implement**
  - `content.js`, first lines of the IIFE: `const root = document.documentElement; if (root.hasAttribute("data-linguaminer")) return; root.setAttribute("data-linguaminer", chrome.runtime.id);`. Add a comment: with two copies (the folder and the store), the first one to arrive stays.
  - `page.js`: the same with `data-linguaminer-page` and `"1"`.
  - Harness, `?dup=1`: after the two `<script src>` tags, a script adds `page.js` and `content.js` again with `document.createElement("script")`.

- [ ] **Step 4: Run the test, then check the harness**
  - Run: `$PY -m pytest tests/test_extension.py -q`. Expected: PASS.
  - In the harness with `&dup=1`:
    - `document.querySelectorAll("iframe").length === 1`;
    - a jump to a line (the app's A/D keys) adds a single entry to `window.__seeks`.

- [ ] **Step 5: Commit**

  `fix(extension): with two copies installed, only the first one mounts`

---

### Task 7: Quien la instala sin la app

**Files:**
- Create: `docs/extension.md`
- Modify: `extension/background.js`, `extension/content.js` (`onApp`)
- Test: `tests/test_extension.py`, `tests/test_docs.py`

**Interfaces:**
- Produces: the welcome page at `https://thecopybookhare-cmd.github.io/lingua-miner/extension.html`. Task 10 links to it.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_extension.py
WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html"
def test_welcome_page_only_on_first_install():
    js = (EXT / "background.js").read_text(encoding="utf-8")
    assert "chrome.runtime.onInstalled.addListener" in js and 'reason === "install"' in js
    assert WELCOME in js and (ROOT / "docs" / "extension.md").is_file()

def test_offline_note_is_not_repeated():
    js = (EXT / "content.js").read_text(encoding="utf-8")
    case = js[js.index('case "offline":'):js.index('case "cmd":')]
    assert "offlineShown" in case and "note(S.offline)" in case

# tests/test_docs.py
def test_extension_page_says_what_is_missing():
    txt = (ROOT / "docs" / "extension.md").read_text(encoding="utf-8")
    for must in ("install-guide.md", "privacy.md", "asbplayer", "## English", "## Español"):
        assert must in txt
```

- [ ] **Step 2: Run them and see them fail**

  Run: `$PY -m pytest tests/test_extension.py tests/test_docs.py -q`

  Expected: FAIL in the three new tests.

- [ ] **Step 3: Implement**

  **`background.js`.** `chrome.runtime.onInstalled.addListener(({ reason }) => { if (reason === "install") chrome.tabs.create({ url: WELCOME }); })`.

  **`content.js`.**
  - Add `let offlineShown = false;`.
  - In `case "offline"`: `if (!offlineShown) { offlineShown = true; note(S.offline); }`.
  - At the start of `onApp`, any message other than `offline` sets `offlineShown = false`.

  **`docs/extension.md`.** `title: LinguaMiner extension` in the front matter. An `## English` section and an `## Español` section, each with the five points of spec §6:
  - what it does;
  - that it needs the free app, linked to `install-guide.md`, and asbplayer;
  - that the app's 🍿 guide does the rest;
  - how to turn it off (its icon);
  - the privacy policy (`privacy.md`).

  Link `privacy.md` without an anchor: it is created in Task 8, and the docs tests only check links that carry one.

- [ ] **Step 4: Run the tests**

  Run: `$PY -m pytest tests/test_extension.py tests/test_docs.py -q`

  Expected: PASS.

- [ ] **Step 5: Check it in the harness**
  - With the isolated app stopped, the «Abre LinguaMiner…» notice appears once in 60 s.
  - Start the app: the line comes back by itself within 15 s.
  - Stop it again: the notice comes back once.

- [ ] **Step 6: Commit**

  `feat(extension): a welcome page on install, and the "open LinguaMiner" note only once`

---

### Task 8: La política de privacidad

**Files:**
- Create: `docs/privacy.md`
- Test: `tests/test_docs.py`

**Interfaces:**
- Produces: `https://thecopybookhare-cmd.github.io/lingua-miner/privacy.html` (Tasks 7, 10).

- [ ] **Step 1: Write the failing test**

```python
def test_privacy_policy_says_what_the_code_does():
    txt = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8")
    for must in ("## English", "## Español", "127.0.0.1", "8977", "Limited Use",
                 "Chrome Web Store User Data Policy", "github.com/thecopybookhare-cmd/lingua-miner/issues"):
        assert must in txt, must
    assert re.search(r"20\d\d-\d\d-\d\d", txt), "lleva fecha"
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", txt), "sin correos"
```

- [ ] **Step 2: Run it and see it fail**

  Run: `$PY -m pytest tests/test_docs.py -q`

  Expected: FAIL (`FileNotFoundError`).

- [ ] **Step 3: Write `docs/privacy.md`**

  Front matter: `title: Privacy policy`. The date of the day.

  An English section and a Spanish one, each covering spec §9 point by point:
  - what the extension reads (four things) and where;
  - where it goes (only `http://127.0.0.1`, port 8977 by default);
  - what it stores (the port);
  - what it doesn't do;
  - the clipboard;
  - the LinguaMiner app;
  - the Limited Use sentence;
  - contact through issues;
  - changes.

  Before writing each claim, check it against the code (`content.js`, `overlay.js`, `options.js`). The policy can't say anything the code doesn't do, or leave out anything it does.

- [ ] **Step 4: Run the tests**

  Run: `$PY -m pytest tests/test_docs.py -q`

  Expected: PASS.

- [ ] **Step 5: Commit**

  `docs: privacy policy for the extension and the app`

---

### Task 9: El icono, las capturas y el mosaico

**Files:**
- Create:
  - `scripts/store_assets/scene.svg`;
  - `scripts/store_assets/promo.html`;
  - `scripts/store_assets/README.md`;
  - `docs/store/icon-128.png`;
  - `docs/store/promo-440x280.png`;
  - `docs/store/screenshot-{1..4}-{es,en}.png`.
- Modify:
  - `extension/icons/128.png`;
  - `docs/_config.yml` (`exclude: - store/`);
  - `scripts/netflix_harness/fake-netflix.html` (`?clean=1`);
  - `scripts/netflix_harness/serve.py` (route `/store/<file>` → `scripts/store_assets/`).
- Test: `tests/test_store.py`

- [ ] **Step 1: Write the failing test**

```python
from app.imgsize import dimensions
def test_store_images_have_the_right_size():
    d = lambda p: dimensions((ROOT / p).read_bytes())
    assert d("extension/icons/128.png") == d("docs/store/icon-128.png") == (128, 128)
    assert d("docs/store/promo-440x280.png") == (440, 280)
    shots = sorted((ROOT / "docs/store").glob("screenshot-*.png"))
    assert {s.name.rsplit("-", 1)[1] for s in shots} == {"es.png", "en.png"} and len(shots) >= 6
    assert all(d(s.relative_to(ROOT)) == (1280, 800) for s in shots)

def test_store_folder_stays_off_the_website():
    assert "- store/" in (ROOT / "docs/_config.yml").read_text(encoding="utf-8")
```

- [ ] **Step 2: Run it and see it fail**

  Run: `$PY -m pytest tests/test_store.py -q`

  Expected: FAIL (missing files).

- [ ] **Step 3: The icon**

  `ffmpeg -y -i assets/AppIcon-1024.png -vf "scale=96:96:flags=lanczos,format=rgba,pad=128:128:16:16:color=0x00000000" extension/icons/128.png`. The 1024 artwork fills the whole square, so the 16 px margin comes out exact.

  Check: `ffmpeg -i extension/icons/128.png -vf "alphaextract,bbox=min_val=1" -f null - 2>&1 | grep bbox`. It should give `x1:16 x2:111 y1:16 y2:111`. Copy the file to `docs/store/icon-128.png`.

- [ ] **Step 4: The scene, the clean harness and the procedure**
  - **`scene.svg`, 1280×800.** A scene drawn by hand: a street or a room, flat shapes, nothing from third parties, no text. It's the "video" behind the subtitles.
  - **`?clean=1`** in `fake-netflix.html` hides `.bar` and `.player-timedtext`.
  - **`promo.html`** (440×280): the app's gradient, `assets/icon.svg`, «LinguaMiner», and one sample line of coloured words. Use the app's colour classes (copy the CSS variables from `static/`). No other text.
  - **`scripts/store_assets/README.md`**, in English like the harness one, with the exact commands:
    1. Render `scene.svg` to PNG at 1280×800 with the Playwright MCP, at `http://127.0.0.1:8990/store/scene.svg`.
    2. Make `video1.mp4` and `video2.mp4`: `ffmpeg -loop 1 -i scene.png -f lavfi -i sine=frequency=440:duration=60 -t 60 -r 25 -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest …`.
    3. Make the card image and audio: `ffmpeg -i scene.png -vf scale=640:-2 card.jpeg` and `ffmpeg -f lavfi -i sine=frequency=440:duration=3 card.mp3`.
    4. Start the isolated app with `settings.json` = `{"language": "ca", "anki_port": 65010, "ui_lang": "es"}`, written before starting, and `LINGUAMINER_EMBED_ORIGINS=http://127.0.0.1:8990`. Symlink `models` from the usual data folder (`config.default_app_dir()`).
    5. Start `fake_asb.py --lm 8978 --audio card.mp3 --image card.jpeg` and `serve.py`.
    6. `browser_resize` 1280×800 and open `/watch/81234567?port=8978&clean=1`.
    7. Take the four shots of spec §10, in order:
       1. the line and a word's popup;
       2. the editor (Shift+Q);
       3. the comprehension bar (mouse at the top);
       4. the side panel.
    8. Change `ui_lang` to `en` through the app's settings and repeat.
    9. The mosaic: `promo.html` at 440×280.

    It ends by saying: when the «Nativa» redesign lands, redo all of it with these same steps and replace the images in the dashboard.

- [ ] **Step 5: Make the images, following the README** (Playwright MCP; nothing from the real app or Anki)

  Look at each capture. There must be no Netflix logo or content, and no test bars. If a shot doesn't explain itself, three are enough (spec §10): delete the fourth in both languages.

- [ ] **Step 6: Run the tests**

  Run: `$PY -m pytest tests/test_store.py tests/test_extension.py -q`

  Expected: PASS.

- [ ] **Step 7: Commit**

  `feat(store): store icon with its margin, screenshots and promo tile from the harness`

---

### Task 10: La lista del usuario y lo que se le dice a la tienda

**Files:**
- Create: `docs/store/README.md`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes:
  - the texts of Task 1;
  - the images of Task 9;
  - the URLs of Tasks 7 and 8;
  - the release name of Task 4: «Extensión <versión> para la Chrome Web Store», tag `extension-v<versión>`.

- [ ] **Step 1: Write the failing test**

```python
def test_store_guide_has_what_the_dashboard_asks():
    txt = (ROOT / "docs/store/README.md").read_text(encoding="utf-8")
    for must in ("https://thecopybookhare-cmd.github.io/lingua-miner/privacy.html",
                 "Extensión", "para la Chrome Web Store", "storage", "M7375", "127.0.0.1",
                 "LinguaMiner no está afiliado a Netflix ni cuenta con su respaldo. Netflix es una marca de Netflix, Inc.",
                 "LinguaMiner is not affiliated with or endorsed by Netflix. Netflix is a trademark of Netflix, Inc."):
        assert must in txt, must
    for m in re.finditer(r"\]\(([^)]+\.png)\)", txt):
        assert (ROOT / "docs/store" / m.group(1)).is_file(), m.group(1)
    assert txt.count("```") >= 2 * 10, "cada texto para pegar en su bloque"
```

- [ ] **Step 2: Run it and see it fail**

  Run: `$PY -m pytest tests/test_store.py::test_store_guide_has_what_the_dashboard_asks -q`

  Expected: FAIL (`FileNotFoundError`).

- [ ] **Step 3: Check the dashboard wording**

  Fetch these pages (web-fetch) and note the exact label of each field and option:
  - `https://developer.chrome.com/docs/webstore/cws-dashboard-listing`;
  - `…/cws-dashboard-privacy`;
  - `…/cws-dashboard-distribution`;
  - `…/cws-dashboard-test-instructions`;
  - `…/publish`.

  Cover: the data types, the three certifications, the categories, and the field limits. Quote a label only if a page confirms it. If not, describe the field without quoting it (spec, «Lo que queda»).

- [ ] **Step 4: Write `docs/store/README.md`**

  Plain Spanish, steps 0 to 12 of spec §11, and spec §8. Each text to paste goes in its own code block:
  - long description (es, en);
  - single purpose;
  - `storage` justification;
  - netflix.com justification;
  - remote code;
  - data types;
  - privacy URL;
  - reviewer instructions;
  - category, web and support.

  Where an image goes: point to its file, e.g. `![](screenshot-1-es.png)`. Write the long descriptions here, with the content of spec §8.

  Step 0 asks the user to check "Watch → Custom → Releases" on the repository. Step 11 describes the cycle:
  1. GitHub's email;
  2. the .zip of the `extension-v…` release;
  3. «Subir paquete nuevo»;
  4. tell Claude the version once Google publishes it.

  At the end, a short section for whoever maintains the repo, after each publication:
  - fill in the three `EXTENSION_STORE_*` in `app/config.py`, taking the fingerprint from the notes of the release that was uploaded;
  - the first time, put the listing link in `README.md` and `docs/netflix.md`;
  - one commit to `main`.

- [ ] **Step 5: Run the test**

  Run: `$PY -m pytest tests/test_store.py -q`

  Expected: PASS.

- [ ] **Step 6: Commit**

  `docs(store): step-by-step publishing guide with every text the dashboard asks for`

---

### Task 11: Los demás documentos

**Files:**
- Modify:
  - `docs/netflix.md` (step 4, and the update note around line 150);
  - `extension/README.md`;
  - `CONTRIBUTING.md`;
  - `scripts/netflix_harness/README.md`.
- Test: `tests/test_docs.py`

- [ ] **Step 1: Write the failing test**

```python
def test_contributing_explains_the_store_rule():
    txt = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for must in ("build_extension.py --changed", "EXT_MIN", "EXTENSION_STORE_VERSION", "extension-zip.yml"):
        assert must in txt, must

def test_harness_readme_lists_its_switches():
    txt = (ROOT / "scripts/netflix_harness/README.md").read_text(encoding="utf-8")
    for must in ("clean=1", "store=1", "store=err", "dup=1"):
        assert must in txt, must
```

- [ ] **Step 2: Run them and see them fail**

  Run: `$PY -m pytest tests/test_docs.py -q`

  Expected: FAIL.

- [ ] **Step 3: Write**

  **`docs/netflix.md`.**
  - Step 4 says: install it from the Chrome Web Store («Add to Chrome»; the link arrives once it's published, see `docs/store/README.md`). Until then, or for development, load the folder as now.
  - If it was loaded from the folder before, remove that copy in `chrome://extensions`.
  - The note around line 150 explains both cases: the store copy updates by itself; the folder copy, with the arrow.

  **`extension/README.md`.**
  - the name;
  - installing from the store;
  - development (load the folder; `python scripts/build_extension.py`);
  - publishing (`docs/store/README.md`).

  **`CONTRIBUTING.md`.** A section «La extensión y la tienda», in Spanish:
  - rule 3 (spec §3);
  - rule 6;
  - `--changed`;
  - the `extension-zip.yml` workflow;
  - who fills in `EXTENSION_STORE_*`.

  **Harness README.** `clean=1`, `store=1`, `store=err` and `dup=1`: what each does and what to check with it.

- [ ] **Step 4: Run the tests**

  Run: `$PY -m pytest tests/test_docs.py -q`

  Expected: PASS.

- [ ] **Step 5: Commit**

  `docs: the store install, the folder copy, and the release rule for contributors`

---

### Task 12: Comprobación final

- [ ] **Step 1: Run the whole suite and the linters**

  Run: `$PY -m pytest tests/ -q && $PY -m ruff check app/ tests/ && for f in extension/*.js static/embed.js; do node --check "$f"; done`

  Expected: everything passes, with the two store skips.

- [ ] **Step 2: Build the package and look at it**

  Run: `$PY scripts/build_extension.py && unzip -l dist/linguaminer-extension-*.zip`

  Expected: the 13 files of `FILES`, and nothing else.

- [ ] **Step 3: The full harness**

  Everything in its README («What to check»), plus the checks of Tasks 5, 6 and 7, with the Playwright MCP and the isolated app.

- [ ] **Step 4: Real Chrome, only with the user's permission and alongside them**

  Unzip the zip into a temporary folder and load it as unpacked. Check:
  - the new name in Chrome's language;
  - the welcome page opens;
  - on Netflix everything works as in 1.44.0;
  - the icon's title is translated;
  - the options work.

  Then remove it.

- [ ] **Step 5: Final review of the branch**

  `superpowers:requesting-code-review` over `fix/anki-seed..HEAD`. Then `superpowers:finishing-a-development-branch`. Push, PR and merge only with the user's OK.

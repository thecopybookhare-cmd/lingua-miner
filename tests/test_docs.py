"""Links and images in the documentation.

The README and the tutorial are the project's first screen for someone arriving
from Reddit. An image that doesn't exist shows as a broken icon, and a mistyped
anchor leads nowhere; both happen on their own when sections are renumbered or a
screenshot is renamed, and no test saw them.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")),
        *sorted((ROOT / "docs" / "es").glob("*.md"))]


def _anclas(texto: str) -> set[str]:
    """The ones GitHub generates: lowercase, no punctuation (accents stay), spaces to hyphens."""
    return {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
            for h in re.findall(r"^#{1,6} (.+)$", texto, re.M)}


def test_every_image_in_the_docs_exists():
    faltan = []
    for doc in DOCS:
        for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            ref = m.group(1)
            if ref.startswith("http"):
                continue
            if not (doc.parent / ref).exists():
                faltan.append(f"{doc.name} -> {ref}")
    assert not faltan, "imágenes que no existen:\n  " + "\n  ".join(faltan)


def test_internal_anchors_point_somewhere():
    rotas = []
    for doc in DOCS:
        txt = doc.read_text(encoding="utf-8")
        anclas = _anclas(txt)
        for m in re.finditer(r"\]\(#([^)]+)\)", txt):
            if m.group(1) not in anclas:
                rotas.append(f"{doc.name} -> #{m.group(1)}")
    assert not rotas, "anclas rotas dentro del documento:\n  " + "\n  ".join(rotas)


def test_anchors_that_cross_documents_point_somewhere():
    """The tutorial's index is renumbered by hand; the README links to it."""
    rotas = []
    for doc in DOCS:
        for m in re.finditer(r"\]\(([^)#]+\.md)#([^)]+)\)", doc.read_text(encoding="utf-8")):
            destino = (doc.parent / m.group(1)).resolve()
            if not destino.exists():
                rotas.append(f"{doc.name} -> {m.group(1)} (no existe)")
            elif m.group(2) not in _anclas(destino.read_text(encoding="utf-8")):
                rotas.append(f"{doc.name} -> {m.group(1)}#{m.group(2)}")
    assert not rotas, "enlaces entre documentos rotos:\n  " + "\n  ".join(rotas)


def test_the_tutorial_covers_the_reader():
    """It is advertised as "every feature"; the reader was missing for three
    versions."""
    txt = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8").lower()
    for pieza in ("epub", "sentence mode", "open a book"):
        assert pieza in txt, f"el tutorial no menciona «{pieza}»"


def test_the_tutorial_sections_are_numbered_without_gaps():
    txt = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
    nums = [int(n) for n in re.findall(r"^## (\d+)\. ", txt, re.M)]
    assert nums == list(range(1, len(nums) + 1)), f"numeración con saltos: {nums}"


def test_no_text_file_is_read_without_saying_utf8():
    """On Windows, `read_text()` without an encoding uses cp1252 and blows up.

    It really happened: the tests of this very page crashed in Windows CI with
    UnicodeDecodeError, and the audit uncovered that the YouTube import read
    subtitles that way: a Catalan or German `.vtt` brought the whole job down
    on Windows, while on Mac and Linux nothing showed.
    """
    import ast

    faltan = []
    for py in [*(ROOT / "app").rglob("*.py"), *(ROOT / "tests").rglob("*.py")]:
        arbol = ast.parse(py.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if not (isinstance(nodo, ast.Call)
                    and isinstance(nodo.func, ast.Attribute)
                    and nodo.func.attr in ("read_text", "write_text")):
                continue
            # `textimport.read_text(path)` is ours and already tries several
            # encodings; pathlib's takes no positional arguments
            if nodo.func.attr == "read_text" and nodo.args:
                continue
            if not any(k.arg == "encoding" for k in nodo.keywords):
                faltan.append(f"{py.relative_to(ROOT)}:{nodo.lineno}"
                              f" -> {nodo.func.attr}() sin encoding")
    assert not faltan, ("lecturas de texto sin utf-8 explícito:\n  "
                        + "\n  ".join(faltan))


def test_what_a_program_says_is_read_as_utf8():
    """The same, with what ffmpeg, git, uv or node write: `text=True` alone reads it with
    the old alphabet of Windows. Eleven tests failed there for that, and an accent in the
    person's name could bring down the download of a language."""
    import ast
    bad = []
    for py in [*(ROOT / "app").rglob("*.py"), *(ROOT / "tests").rglob("*.py")]:
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            said = {k.arg for k in node.keywords} if isinstance(node, ast.Call) else set()
            if said & {"text", "universal_newlines"} and said & {"capture_output", "stdout", "stderr"} and "encoding" not in said:
                bad.append(f"{py.relative_to(ROOT)}:{node.lineno}")
    assert not bad, "\n".join(bad)


def test_the_tutorial_tells_how_the_anki_import_works():
    """It said the first field of each note was read and that what was imported
    synced by itself with Anki reviews: the former stopped being true, and the
    latter never was for words from an imported deck."""
    txt = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8").lower()
    assert "first field" not in txt
    for pieza in ("21 days", "import the deck again", "set vocabulary level"):
        assert pieza in txt, pieza


def test_the_spanish_tutorial_keeps_up_with_the_english_one():
    """The same sections, pictures and keys, and each page links to the other. A picture of
    the interface with text to read comes in both languages: `-es` is the Spanish one."""
    english = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
    spanish = (ROOT / "docs" / "es" / "tutorial.md").read_text(encoding="utf-8")

    def shape(txt):
        return (re.findall(r"^(#{2,3}(?: \d+\.)?) ", txt, re.M),
                [Path(p).name.replace("-es.", ".") for p in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", txt)],
                [k.replace("espacio", "space") for k in re.findall(r"^\| (`.+?) \|", txt, re.M)])

    assert shape(spanish) == shape(english)
    assert "](es/tutorial.md)" in english.split("\n## ")[0]
    assert "](../tutorial.md)" in spanish.split("\n## ")[0]
    assert "](es/tutorial.html)" in (ROOT / "docs" / "index.md").read_text(encoding="utf-8")


def test_the_spanish_tutorial_uses_the_names_of_the_interface():
    txt = " ".join((ROOT / "docs" / "es" / "tutorial.md").read_text(encoding="utf-8").split())
    js = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    es = js[js.index("\n  es: {"):js.index("\n  ca: {")]
    for key in ("src.title", "nav.library", "hero.open", "hero.online", "hero.import",
                "pl.transcribe", "pl.more", "pl.transcribe_instead", "pl.attach_menu",
                "set.sec_rec", "set.rec_level", "set.rec_high", "set.rec_all",
                "wp.more", "wp.create", "wp.edit_first", "hero.text", "nav.reader",
                "rd.mode", "rd.auto", "rd.undo", "panel.words", "words.level_btn",
                "pl.condensed_dl", "nav.level", "level.load_h", "level.from_anki",
                "level.by_freq", "level.choose", "level.from_app", "level.import",
                "set.ui_lang", "set.study_lang", "set.base_lang", "set.share_row",
                "set.sec_update", "set.sec_keys"):
        name = re.search(rf'"{re.escape(key)}": "([^"]+)"', es)[1]
        assert name in txt, f"{key}: «{name}»"


# ---------- the pages the extension links to ----------

def test_extension_page_says_what_is_missing():
    """It's the first thing seen by someone who installs it from the store without
    having the app."""
    txt = (ROOT / "docs" / "extension.md").read_text(encoding="utf-8")
    for must in ("## English", "## Español"):
        assert must in txt, must
    for must in ("install-guide.md", "privacy.md", "netflix.md"):
        assert txt.count(must) >= 2, f"{must}: en los dos idiomas"


def _section(txt: str, title: str) -> str:
    """From «## title» to the next one of the same level."""
    return re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", txt, re.M | re.S)[1]


@pytest.mark.parametrize("doc, setup, other, folder, click", [
    ("docs/netflix.md", "Set it up", "With asbplayer", "Load unpacked", "Option+Shift+L"),
    ("docs/es/netflix.md", "Prepáralo", "Con asbplayer", "Cargar descomprimida", "Opción+Mayús+L")])
def test_streaming_is_set_up_without_asbplayer(doc, setup, other, folder, click):
    """One extension for both sites; asbplayer and its settings file, at the end."""
    txt = (ROOT / doc).read_text(encoding="utf-8")
    steps, asb = _section(txt, setup), _section(txt, other)
    assert txt.index(f"\n## {setup}\n") < txt.index(f"\n## {other}\n")
    assert folder in steps and click in steps and "Disney+" in steps
    assert not re.search(r"^\s*\d+\. .*asbplayer", steps, re.M), "no step asks for it"
    assert "linguaminer-asbplayer.json" not in steps
    assert "linguaminer-asbplayer.json" in asb and "chromewebstore.google.com" in asb


def test_no_page_says_netflix_needs_asbplayer():
    for doc in (*DOCS, ROOT / "extension" / "README.md"):
        for line in doc.read_text(encoding="utf-8").splitlines():
            if line.startswith("| **asbplayer**"):
                assert "Netflix" not in line.rsplit("|", 2)[1], doc.name
    for doc in ("docs/install-guide.md", "docs/es/install-guide.md", "docs/roadmap.md"):
        txt = (ROOT / doc).read_text(encoding="utf-8")
        assert not re.search(r"two\s+extensions|dos\s+extensiones", txt), doc


def test_privacy_policy_says_what_the_code_does():
    txt = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8")
    for must in ("## English", "## Español"):
        assert must in txt, must
    for must in ("127.0.0.1", "8977", "Limited Use", "Chrome Web Store User Data Policy",
                 "github.com/thecopybookhare-cmd/lingua-miner/issues"):
        assert txt.count(must) >= 2, f"{must}: en los dos idiomas"
    assert re.search(r"20\d\d-\d\d-\d\d", txt), "lleva fecha"
    # the project's email, and no personal one
    mails = re.findall(r"[\w.+-]+@[\w-]+\.\w+", txt)
    assert set(mails) == {"linguaminer@gmail.com"} and txt.count("mailto:") == 2, mails


def test_contributing_explains_the_store_rule():
    txt = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for must in ("build_extension.py --changed", "EXT_MIN", "EXTENSION_STORE_VERSION",
                 "extension-zip.yml", "docs/store/README.md"):
        assert must in txt, must


def test_harness_readme_lists_its_switches():
    txt = (ROOT / "scripts/netflix_harness/README.md").read_text(encoding="utf-8")
    for must in ("clean=1", "store=1", "store=err", "dup=1"):
        assert must in txt, must


def test_the_privacy_policy_names_every_site_the_extension_runs_on():
    """The copy shipped with the app works on more sites than the store one, and
    the page said "Netflix only"."""
    man = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    hosts = {u.split("/")[2] for c in man["content_scripts"] for u in c["matches"]}
    english, spanish = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8").split("## Español")
    for text in (english, spanish):
        assert hosts and all(h in text for h in hosts), hosts


@pytest.mark.parametrize("doc, once", [("docs/next-level.md", "doesn't renew"), ("docs/es/next-level.md", "no se renueva")])
def test_the_next_level_page_has_every_way(doc, once):
    """With the addresses the app needs, and what each one does with what is sent."""
    txt = (ROOT / doc).read_text(encoding="utf-8")
    for must in ("deepl.com/en/developers", "aistudio.google.com/apikey", "https://api.openai.com/v1",
                 "https://openrouter.ai/api/v1", "http://localhost:11434/v1", "http://localhost:1234/v1", "privacy.md"):
        assert must in txt, must
    assert once in " ".join(txt.split()), "DeepL's free amount is given once"


def test_the_next_level_page_is_found():
    for doc in ("README.md", "docs/index.md", "docs/tutorial.md", "docs/features.md"):
        assert "next-level" in (ROOT / doc).read_text(encoding="utf-8"), doc

"""Enlaces e imágenes de la documentación.

El README y el tutorial son la primera pantalla del proyecto para alguien que
llega de Reddit. Una imagen que no existe sale como un icono roto, y un ancla
mal escrita lleva a la nada — las dos cosas pasan solas al renumerar secciones
o al renombrar una captura, y ningún test las veía.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")),
        *sorted((ROOT / "docs" / "es").glob("*.md"))]


def _anclas(texto: str) -> set[str]:
    """Las que genera GitHub: minúsculas, sin puntuación, espacios a guiones."""
    return {re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-")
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
    """El índice del tutorial se renumera a mano; el README lo enlaza."""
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
    """Se anuncia como «every feature»; el lector faltó tres versiones."""
    txt = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8").lower()
    for pieza in ("epub", "sentence mode", "open a book"):
        assert pieza in txt, f"el tutorial no menciona «{pieza}»"


def test_the_tutorial_sections_are_numbered_without_gaps():
    txt = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
    nums = [int(n) for n in re.findall(r"^## (\d+)\. ", txt, re.M)]
    assert nums == list(range(1, len(nums) + 1)), f"numeración con saltos: {nums}"


def test_no_text_file_is_read_without_saying_utf8():
    """En Windows, `read_text()` sin encoding usa cp1252 y revienta.

    Pasó de verdad: los tests de esta misma página cascaron en CI de Windows
    con UnicodeDecodeError, y el audit destapó que la importación de YouTube
    leía así los subtítulos — un `.vtt` catalán o alemán tumbaba el trabajo
    entero en Windows, mientras que en Mac y Linux no se notaba nada.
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
            # `textimport.read_text(path)` es nuestro y ya prueba varios
            # encodings; el de pathlib no lleva argumentos posicionales
            if nodo.func.attr == "read_text" and nodo.args:
                continue
            if not any(k.arg == "encoding" for k in nodo.keywords):
                faltan.append(f"{py.relative_to(ROOT)}:{nodo.lineno}"
                              f" -> {nodo.func.attr}() sin encoding")
    assert not faltan, ("lecturas de texto sin utf-8 explícito:\n  "
                        + "\n  ".join(faltan))


def test_the_tutorial_tells_how_the_anki_import_works():
    """Decía que se leía el primer campo de cada nota y que lo importado se
    sincronizaba solo con los repasos de Anki: lo primero dejó de ser verdad,
    y lo segundo nunca lo fue para las palabras de un mazo importado."""
    txt = (ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8").lower()
    assert "first field" not in txt
    for pieza in ("21 days", "import the deck again", "set vocabulary level"):
        assert pieza in txt, pieza


# ---------- las páginas que enlaza la extensión ----------

def test_extension_page_says_what_is_missing():
    """Es lo primero que ve quien la instala desde la tienda sin tener la app."""
    txt = (ROOT / "docs" / "extension.md").read_text(encoding="utf-8")
    for must in ("## English", "## Español"):
        assert must in txt, must
    for must in ("install-guide.md", "privacy.md", "asbplayer"):
        assert txt.count(must) >= 2, f"{must}: en los dos idiomas"


def test_privacy_policy_says_what_the_code_does():
    txt = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8")
    for must in ("## English", "## Español"):
        assert must in txt, must
    for must in ("127.0.0.1", "8977", "Limited Use", "Chrome Web Store User Data Policy",
                 "github.com/thecopybookhare-cmd/lingua-miner/issues"):
        assert txt.count(must) >= 2, f"{must}: en los dos idiomas"
    assert re.search(r"20\d\d-\d\d-\d\d", txt), "lleva fecha"
    # el correo del proyecto, y ninguno personal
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
    """La copia que va con la app funciona en más webs que la de la tienda, y la
    página decía «solo Netflix»."""
    man = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    hosts = {u.split("/")[2] for c in man["content_scripts"] for u in c["matches"]}
    english, spanish = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8").split("## Español")
    for text in (english, spanish):
        assert hosts and all(h in text for h in hosts), hosts

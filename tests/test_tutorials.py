"""Tutoriales: la guía vive dentro de la app, en capítulos cortos."""
import re
from pathlib import Path

from tests.fakebrowser import needs_node, run_page

STATIC = Path(__file__).parent.parent / "static"
I18N, PAGES, HTML = ((STATIC / f).read_text(encoding="utf-8") for f in ("i18n.js", "pages.js", "index.html"))
CHAPTERS = ["anki", "video", "subs", "colors", "card", "books", "netflix", "known"]


def test_chapter_icons_exist():
    icons = re.findall(r'"(i-[a-z-]+)"', PAGES[PAGES.index("const CHAPTERS"):PAGES.index("function renderChapters")])
    assert len(icons) == len(CHAPTERS)
    for i in icons:
        assert f'id="{i}"' in HTML, i


def test_every_chapter_is_short_and_in_three_languages():
    for c in CHAPTERS:
        for part in ("t", "d", "p"):
            found = re.findall(rf'"tut\.{c}_{part}": "((?:[^"\\]|\\.)*)"', I18N)
            assert len(found) == 3, (c, part)
            if part == "p":
                assert all(3 <= len(p.split("\\n")) <= 6 for p in found), c


@needs_node
def test_chapters_use_your_keys_and_stay_open(tmp_path):
    out = run_page(tmp_path, steps=[{"eval": (
        'setUILang("es"); SETTINGS = { ...SETTINGS, keymap: { ...SETTINGS.keymap, mine: "x" } };'
        ' renderChapters(); const box = $("tut-chapters"); const html = box.innerHTML;'
        ' box.innerHTML = "abierto"; renderChapters(); const again = box.innerHTML;'
        ' setUILang("en"); renderChapters();'
        ' return [html, again, box.innerHTML];')}])
    assert out["errors"] == [], out["errors"]
    html, again, english = out["results"][0]
    assert html.count("<details") == len(CHAPTERS)
    assert "Conecta Anki" in html and "2055492159" in html
    assert "Pulsa X" in html and "{0}" not in html, "la tecla es la que tienes puesta"
    assert again == "abierto", "repintar cerraría el capítulo que estás leyendo"
    assert "Connect Anki" in english
    for page in ("ajustes/anki", "biblioteca", "lector", "netflix", "nivel"):
        assert f'href="#{page}"' in html, page

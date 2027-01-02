"""Tutorials: the guide lives inside the app, in short chapters."""
import re
from pathlib import Path

from tests.fakebrowser import needs_node, run_page

STATIC = Path(__file__).parent.parent / "static"
I18N, PAGES, HTML = ((STATIC / f).read_text(encoding="utf-8") for f in ("i18n.js", "pages.js", "index.html"))
CHAPTERS = ["anki", "netflix", "video", "subs", "colors", "card", "books", "known", "trouble"]
NEXT = ["other"]         # the AIs without a window of their own (keys.js)


def test_chapter_icons_exist():
    icons = re.findall(r'"(i-[a-z-]+)"', PAGES[PAGES.index("const CHAPTERS"):PAGES.index("function renderChapters")])
    assert len(icons) == len(CHAPTERS + NEXT)
    for i in icons:
        assert f'id="{i}"' in HTML, i


def test_every_chapter_is_short_and_in_three_languages():
    for c in CHAPTERS + NEXT:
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


@needs_node
def test_the_other_ais_say_where_they_go(tmp_path):
    """DeepL and Gemini have their own window with drawings: test_keys_page.py."""
    out = run_page(tmp_path, steps=[{"eval": 'setUILang("es"); renderChapters(); return $("tut-next").innerHTML;'}])
    assert out["errors"] == [], out["errors"]
    html = out["results"][0]
    assert html.count("<details") == len(NEXT)
    assert 'href="#ajustes/explain"' in html and 'id="sec-ajustes-explain"' in HTML
    for address in ("api.openai.com/v1", "openrouter.ai/api/v1", "localhost:11434/v1", "localhost:1234/v1"):
        assert address in html, address


def test_the_guide_with_pictures_is_linked():
    assert 'id="sec-tutoriales-next"' in HTML
    for lang, page in (("es", "docs/es/next-level.md"), ("en", "docs/next-level.md")):
        assert I18N.count(f"/blob/main/{page}") == (2 if lang == "es" else 1), "Catalan reads the Spanish one"
        assert (STATIC.parent / page).exists(), page

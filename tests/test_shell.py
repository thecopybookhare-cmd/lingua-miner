"""The app's shell: sidebar, title bar and pages (Nativa, PR 2).

The HTML is read as a tree (html.parser) to check what goes inside what, and
the CSS with the helpers in tests/test_style_tokens.py.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

from tests.test_style_tokens import _blocks, _css, _decl, _raw, _rules, _strip_comments

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")
PAGES_JS = (STATIC / "pages.js").read_text(encoding="utf-8")
I18N_JS = (STATIC / "i18n.js").read_text(encoding="utf-8")

PAGES = ["biblioteca", "netflix", "lector", "palabras", "estadisticas", "nivel",
         "tutoriales", "ajustes"]
NAV_KEYS = ["nav.library", "nav.netflix", "nav.reader", "nav.words", "nav.stats", "nav.level", "nav.tutorials",
            "nav.settings"]


# ---------- the HTML as a tree ----------

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr"}


class _Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.children = []

    @property
    def classes(self):
        return (self.attrs.get("class") or "").split()

    def walk(self):
        for c in self.children:
            yield c
            yield from c.walk()

    def contains(self, other):
        n = other.parent
        while n is not None:
            if n is self:
                return True
            n = n.parent
        return False


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = _Node("#root", {}, None)

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(_Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent


def _tree():
    p = _Tree()
    p.feed(HTML)
    return p.root


ROOT_NODE = _tree()


def _by_id(i):
    found = [n for n in ROOT_NODE.walk() if n.attrs.get("id") == i]
    assert len(found) == 1, f"#{i}: {len(found)} elementos"
    return found[0]


def _keys_inside(node, attr="data-i18n"):
    return [n.attrs[attr] for n in node.walk() if attr in n.attrs]


# ---------- the sidebar ----------

def test_the_app_name_heads_the_sidebar():
    """The app's name, at the top of the bar: not a link and not translated."""
    nav = _by_id("sidebar")
    first = nav.children[0]
    assert first.attrs.get("id") == "side-brand"
    assert re.search(r'<div id="side-brand"[^>]*>.*?LinguaMiner.*?</div>', HTML, re.S)
    assert not any("data-i18n" in n.attrs for n in first.walk())


def test_destinations():
    nav = _by_id("sidebar")
    assert nav.tag == "nav"
    assert nav.attrs.get("data-i18n-aria") == "nav.aria"
    links = [n for n in nav.walk() if n.tag == "a" and "data-page" in n.attrs]
    assert [a.attrs["data-page"] for a in links] == PAGES
    for a, key in zip(links, NAV_KEYS, strict=True):
        assert a.attrs.get("href") == "#" + a.attrs["data-page"]
        assert key in _keys_inside(a), (a.attrs["data-page"], key)
    for p in PAGES:
        assert re.search(rf'<a href="#{p}" data-page="{p}"', HTML), p
    # the "Your progress" group, between Words and Statistics
    seq = [n for n in nav.walk()
           if (n.tag == "a" and "data-page" in n.attrs) or "side-group" in n.classes]
    names = [n.attrs.get("data-page", "group") for n in seq]
    assert names.count("group") == 1
    g = names.index("group")
    assert names[g - 1] == "palabras" and names[g + 1] == "estadisticas", names
    assert seq[g].attrs.get("data-i18n") == "nav.progress"
    # at the bottom: Tutorials, Settings and the Anki status
    foot = [n for n in nav.walk() if "side-foot" in n.classes]
    assert len(foot) == 1
    foot = foot[0]
    inside = [a.attrs["data-page"] for a in links if foot.contains(a)]
    assert inside == ["tutoriales", "ajustes"]
    assert foot.contains(_by_id("anki-badge"))


def test_anki_status_in_the_sidebar():
    badge = _by_id("anki-badge")
    assert badge.tag == "button"
    assert re.search(r'<button id="anki-badge"[^>]*>', HTML)
    assert badge.attrs.get("type") == "button"
    assert badge.attrs.get("data-state") == "wait"      # neither red nor green until asked
    assert "badge" not in badge.classes              # R6: no longer a badge
    kids = [n for n in badge.walk()]
    assert any("dot" in n.classes for n in kids)
    assert any("anki-label" in n.classes for n in kids)
    sub = [n for n in kids if "anki-sub" in n.classes]
    assert len(sub) == 1 and "hidden" in sub[0].attrs
    foot = [n for n in _by_id("sidebar").walk() if "side-foot" in n.classes][0]
    assert foot.contains(badge)
    assert _decl('#anki-badge[data-state="up"] .dot', "background") == "var(--ok)"
    for state in ("down", "squatted"):
        sel = f'#anki-badge[data-state="{state}"] .dot'
        assert _decl(sel, "background") == "var(--err)", state


def test_refresh_anki_writes_the_state():
    body = APP_JS[APP_JS.index("async function refreshAnki"):APP_JS.index("async function refreshDegraded")]
    assert "dataset.state" in body
    for key in ("anki.sending", "anki.up", "anki.squatted", "anki.closed", "anki.queued",
                "tip.anki_up", "tip.anki_badge"):
        assert f't("{key}"' in body or f'"{key}"' in body, key
    assert ".anki-label" in body and ".anki-sub" in body
    assert "className" not in body                   # without the .badge classes


# ---------- the pages ----------

def test_pages():
    for p in PAGES:
        m = re.search(rf'<section id="page-{p}" class="page"([^>]*)>', HTML)
        assert m, p
        assert ("hidden" in m.group(1).split()) == (p != "biblioteca"), p
    lib = _by_id("page-biblioteca")
    for i in ("home", "player"):
        assert lib.contains(_by_id(i)), i
    # the reader has its page: the book list and the open book
    for i in ("books", "reader", "text-input"):
        assert _by_id("page-lector").contains(_by_id(i)), i
    for p in [p for p in PAGES[1:] if p != "lector"]:
        page = _by_id(f"page-{p}")
        assert any("page-body" in n.classes for n in page.children), p
    area = _by_id("page-area")
    ids = [n.attrs.get("id") for n in area.children]
    assert ids[:2] == ["titlebar", "degraded"], ids
    assert ids[2:] == [f"page-{p}" for p in PAGES], ids


def test_app_holds_the_shell():
    app = _by_id("app")
    assert app.tag == "div"
    assert app.attrs.get("data-page") == "biblioteca"
    assert app.attrs.get("data-view") == "list"
    assert [n.attrs.get("id") for n in app.children] == ["sidebar", "sb-scrim", "page-area"]
    assert "hidden" in _by_id("sb-scrim").attrs
    # notices, sheets and dialogs stay outside: they cover any page
    for i in ("toast", "embed-note", "nf-bar", "help-view", "conj-view", "progress-pill",
              "level-dlg", "port-dlg"):
        assert not app.contains(_by_id(i)), i


def test_pages_keep_their_ids():
    settings = _by_id("settings-box")
    assert _by_id("page-ajustes").contains(settings)
    assert "page-body" in settings.classes and "modal-box" not in settings.classes
    for i in ("set-ui-lang", "set-deck", "set-port", "set-keys"):
        assert settings.contains(_by_id(i)), i
    stats = _by_id("stats-box")
    assert _by_id("page-estadisticas").contains(stats)
    assert "page-body" in stats.classes
    assert [n.attrs.get("id") for n in stats.children] == ["stats-body"]
    nf = _by_id("page-netflix")
    for i in ("nf-guide-body", "nfg-st-asb", "nfg-settings", "nf-offer-open"):
        assert nf.contains(_by_id(i)), i
    h2 = [n for n in nf.walk() if n.tag == "h2"]
    assert len(h2) == 1 and "page-h" in h2[0].classes
    assert h2[0].attrs.get("data-i18n") == "nfp.h"
    # the guide, collapsed underneath, keeps its title
    guide = _by_id("nf-guide")
    assert guide.tag == "details" and guide.contains(_by_id("nf-guide-body"))
    assert [n.attrs.get("data-i18n") for n in guide.children if n.tag == "summary"] == ["nfg.title"]


def test_the_header_and_the_modal_windows_are_gone():
    for i in ("brand", "stats-btn", "settings-btn", "nf-btn", "settings-view", "stats-view",
              "nf-guide-view", "stats-close", "settings-close", "nf-guide-close"):
        assert f'id="{i}"' not in HTML, i
    titlebar = _by_id("titlebar")
    for h in (n for n in ROOT_NODE.walk() if n.tag == "header"):
        assert h is titlebar or titlebar.contains(h)


def test_every_referenced_id_exists():
    wanted = set(re.findall(r'\$\("([A-Za-z][\w-]*)"\)', APP_JS))
    have = set(re.findall(r'\bid="([^"]+)"', HTML)) | set(
        re.findall(r'\bid="([A-Za-z][\w-]*)"', APP_JS))
    missing = sorted(wanted - have)
    assert not missing, f"app.js pide ids que no existen: {missing}"


# ---------- the title bar ----------

def test_titlebar():
    tb = _by_id("titlebar")
    tog = _by_id("sb-toggle")
    assert tb.contains(tog) and tog.tag == "button"
    assert tog.attrs.get("aria-controls") == "sidebar"
    assert tog.attrs.get("data-i18n-title") == "nav.toggle"
    assert tog.attrs.get("data-i18n-aria") == "nav.toggle"
    crumb = _by_id("crumb")
    assert tb.contains(crumb) and "hidden" in crumb.attrs
    assert "nav.library" in _keys_inside(crumb)
    title = _by_id("page-title")
    assert tb.contains(title) and title.tag == "h1"
    right = _by_id("title-right")
    assert tb.contains(right)
    for i in ("lib-search-sec", "rec-chip", "comp"):
        assert right.contains(_by_id(i)), i
    search = _by_id("lib-search-sec")
    assert search.tag == "div" and "search-wrap" in search.classes
    assert search.contains(_by_id("lib-search"))
    assert _by_id("home").contains(_by_id("search-results"))


# ---------- the CSS ----------

def _top(selector, prop):
    """Like _decl, but only top-level rules (no @media) and with the exact
    selector: what applies in a wide window."""
    found = None
    for prelude, body in _blocks(_css()):
        if prelude.startswith("@"):
            continue
        for sels, decls in _rules(f"{prelude}{{{body}}}"):
            if selector in sels and prop in decls:
                found = decls[prop]
    return found


def test_shell_css():
    assert _top("#sidebar", "width") == "200px"
    assert _top("#sidebar", "background") == "var(--side)"
    assert _top("#sidebar", "border-right") == "1px solid var(--line)"
    assert _top("#sidebar a", "min-height") == "32px"
    assert _top("#sidebar a", "font-size") == "14px"
    assert _top("#sidebar a .ic", "width") == "18px"
    assert _top("#sidebar a .ic", "height") == "18px"
    assert _top("#sidebar a .ic", "color") == "var(--acc)"
    assert _top('#sidebar a[aria-current="page"]', "background") == "var(--sel)"
    assert _top('#sidebar a[aria-current="page"]', "color") == "var(--ink)"
    assert _top(".side-group", "font-size") == "12px"
    assert _top(".side-group", "font-weight") == "600"
    assert _decl(".side-group", "text-transform") is None
    assert _top("#titlebar", "height") == "48px"
    assert _top("#titlebar", "border-bottom") == "1px solid var(--line)"
    assert _top("#page-title", "font-size") == "15px"
    assert _top("#page-title", "font-weight") == "600"
    assert _top(".page-h", "font-size") == "24px"
    assert _top(".page-h", "font-weight") == "700"


def test_title_right_follows_the_view():
    not_player = '#app:not([data-page="biblioteca"][data-view="player"])'
    not_reader = ':not([data-page="lector"][data-view="reader"])'
    # the "at your level" badge shows with the video and with the book; the
    # "next recommended" one only with the video (nextRec() handles V)
    assert _decl(f"{not_player} #rec-chip", "display") == "none"
    assert _decl(f"{not_player}{not_reader} #comp", "display") == "none"
    assert _decl(f"{not_player} #comp", "display") is None
    # the search, with the library list (also with an open book behind)
    for sel in ('#app:not([data-page="biblioteca"]) #lib-search-sec',
                '#app[data-view="player"] #lib-search-sec'):
        assert _decl(sel, "display") == "none", sel


def test_reader_render_updates_the_comprehension_chip():
    m = re.search(r"function renderReader\(.*?\n\}\n", APP_JS, re.S)
    assert m, "no encuentro renderReader"
    assert "updateComp()" in m.group(0)


def _layer_rules():
    """The rules of the Netflix overlay block (from its comment to the end)."""
    raw = _raw()
    return _rules(_strip_comments(raw[raw.index("/* ---------- embedded over Netflix"):]))


def test_embed_has_no_shell():
    rules = _layer_rules()

    def last(selector, prop):
        found = None
        for sels, decls in rules:
            if selector in sels and prop in decls:
                found = decls[prop]
        return found

    for sel in ("body.embed #sidebar", "body.embed #titlebar", "body.embed #sb-scrim"):
        assert last(sel, "display") == "none !important", sel
    assert last("body.embed #app", "display") == "block"


def _subject(selector):
    """The last compound part of a selector: what the rule applies to."""
    return re.split(r"\s*[>+~]\s*|\s+", selector.strip())[-1]


# #app, #page-area and the pages (.page or its id), not .page-body or .page-h
_PAGE_IDS = "|".join(PAGES)
SHELL = re.compile(rf"(?:^|[^\w-])(?:#app|#page-area|\.page|#page-(?:{_PAGE_IDS}))(?![\w-])")
TRAPS = ("z-index", "transform", "filter", "backdrop-filter", "perspective", "contain",
         "will-change")


def test_fake_fullscreen_covers_the_shell():
    fs = int(_decl("#video-col.fake-fs", "z-index"))
    assert fs == 50
    rules = _rules(_css())
    for sel in ("#sidebar", "#titlebar", "#sb-scrim"):
        zs = [int(d["z-index"]) for sels, d in rules if "z-index" in d
              and any(s == sel or s.endswith(" " + sel) for s in sels)]
        assert zs and max(zs) < fs, (sel, zs)
    # an ancestor with these properties traps the "fixed" video under the bar
    bad = [(s, p) for sels, d in rules for s in sels if SHELL.search(_subject(s))
           for p in TRAPS if p in d]
    assert not bad, bad


# ---------- "Configuración" becomes "Ajustes" ----------

def test_settings_is_called_ajustes_in_spanish():
    # the only one left is the AnkiConnect button inside Anki, which isn't ours
    anki_own = "AnkiConnect → Configuración"
    for path in (STATIC / "i18n.js", ROOT / "app" / "main.py", ROOT / "app" / "ytdlp.py",
                 STATIC / "index.html"):
        text = path.read_text(encoding="utf-8").replace(anki_own, "")
        assert "Configuración" not in text, path.name
    assert re.findall(r'"nav\.settings": "([^"]+)"', I18N_JS) == [
        "Ajustes", "Configuració", "Settings"]
    assert not re.search(r'"hdr\.(stats|settings)"', I18N_JS)


# ---------- navigation (task 3) ----------

EMBED_JS = (STATIC / "embed.js").read_text(encoding="utf-8")
NAV_JS = (STATIC / "nav.js").read_text(encoding="utf-8")


def _close(src, start, open_ch, close_ch):
    """Index of the closing bracket that matches the opening one at `start`."""
    depth = 0
    for i in range(start, len(src)):
        if src[i] == open_ch:
            depth += 1
        elif src[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    raise AssertionError(f"sin cierre para {open_ch} en {start}")


def _fn(name):
    """The body, braces included, of `function name(…) {…}` in app.js."""
    head = f"function {name}("
    i = APP_JS.index(head)
    params_end = _close(APP_JS, i + len(head) - 1, "(", ")")
    body = APP_JS.index("{", params_end)
    return APP_JS[body:_close(APP_JS, body, "{", "}") + 1]


def _keydown_handlers():
    out = []
    for m in re.finditer(r'document\.addEventListener\("keydown", \(e\) => \{', APP_JS):
        body = m.end() - 1
        out.append(APP_JS[body:_close(APP_JS, body, "{", "}") + 1])
    return out


def test_rerenders_do_not_navigate():
    calls = re.findall(r"openSession\(SESSION\.id[^\n]*", APP_JS)
    # the end of a transcription no longer reopens the session: refreshTranscript
    # swaps the lines in place (transcribing while watching)
    assert len(calls) >= 3, calls
    for c in calls:
        assert c.startswith("openSession(SESSION.id, { reload: true })"), c


def test_router_never_runs_embedded():
    assert "if (!EMBED) initNav();" in APP_JS
    entries = {n: _fn(n) for n in ("pushEntry", "replaceEntry")}
    for name, body in entries.items():
        assert body[1:].lstrip().startswith("if (EMBED) return;"), name
    for call in ("history.pushState(", "history.replaceState(", "history.go(",
                 "history.back(", "history.forward("):
        inside = sum(b.count(call) for b in entries.values())
        assert APP_JS.count(call) == inside, call
    assert entries["pushEntry"].count("history.pushState(") == 1
    assert entries["replaceEntry"].count("history.replaceState(") == 1
    init = _fn("initNav")
    for ev in ('addEventListener("popstate"', 'addEventListener("hashchange"'):
        assert init.count(ev) == 1, ev
        assert APP_JS.count(ev) == 1, ev
    for src in (EMBED_JS, NAV_JS):
        for word in ("pushState", "replaceState", "popstate", "hashchange"):
            assert word not in src, word


def test_keys_use_keystarget():
    main = [h for h in _keydown_handlers() if "readerKey(e)" in h]
    assert len(main) == 1
    body = main[0]
    assert "LMNav.keysTarget(" in body
    assert 'if ($("player").hidden ||' not in body
    assert '!$("reader").hidden' not in body
    # the sidebar shortcut is handled before checking whether a field is being typed in
    assert body.index("LMNav.isSidebarShortcut(") < body.index('e.target.tagName === "INPUT"')
    assert 'sbStep("escape")' in body
    # the shortcut sheet (?) doesn't depend on the page
    assert body.index('e.key === "?"') < body.index("LMNav.keysTarget(")


def test_back_buttons_become_the_crumb():
    for i in ("back", "reader-back"):
        assert f'id="{i}"' not in HTML, i
        assert f'$("{i}")' not in APP_JS, i
    assert '$("crumb").onclick' in APP_JS
    assert '"pl.back"' not in I18N_JS


def test_page_title_follows_the_page_and_the_language():
    for key in NAV_KEYS:
        assert f'"{key}"' in APP_JS, key
    # the title is repainted when the interface language changes
    apply = _fn("applySettings")
    assert apply.index("setUILang(") < apply.index("renderTitlebar()")
    # nobody uses their old titles any more
    assert not re.search(r'"(set|stats)\.title"', I18N_JS + APP_JS + HTML)


# ---------- task 3 fixes (round 1) ----------

def test_new_page_starts_at_the_top():
    body = _fn("showPage")
    assert "scrollTo(0, 0)" in body
    line = next(ln for ln in body.splitlines() if "scrollTo(0, 0)" in ln)
    # only on clicking to go to another page; Back and Forward, the browser
    assert "push" in line and "old !== page" in line, line


def test_dual_line_survives_a_closed_session():
    body = _fn("fillDual")
    guard = re.search(r"if \(!SESSION\) return;", body)
    assert guard, "fillDual no mira si hay sesión"
    assert guard.start() < body.index("SESSION."), "lee SESSION. antes de mirarlo"


def test_same_address_is_not_pushed_twice():
    body = _fn("showPage")
    compare = re.search(r"LMNav\.hashFor\([^)]*\) !== location\.hash", body)
    assert compare, "showPage no compara la dirección con la de ahora"
    assert compare.start() < body.index("pushEntry(")
    line = next(ln for ln in body.splitlines() if "pushEntry(" in ln)
    assert "location.hash" in line, line


# ---------- the library ----------

def test_library_actions_row():
    row = [n for n in _by_id("home").walk() if "new-session" in n.classes]
    assert len(row) == 1
    row = row[0]
    open_file = _by_id("open-file")
    assert open_file.tag == "label" and "filebtn" in open_file.classes
    assert open_file.contains(_by_id("file-input"))
    book = _by_id("text-input").parent                 # the books, in Reader
    assert book.tag == "label" and _by_id("page-lector").contains(book)
    yt = [n for n in row.walk() if "yt" in n.classes]
    assert len(yt) == 1
    for i in ("yt-url", "yt-btn", "url-btn"):
        assert yt[0].contains(_by_id(i)), i
    assert row.contains(open_file)
    assert not [n for n in ROOT_NODE.walk() if "hero" in n.classes]
    assert 'id="hero-sub"' not in HTML and "hero.title" not in HTML


def test_home_order():
    ids = ["onboarding", "watch", "sources-sec", "open-file", "search-results", "session-list",
           "sample-cta", "library-empty"]
    pos = [HTML.index(f'id="{i}"') for i in ids]
    assert pos == sorted(pos), pos


def test_card_has_one_secondary_line():
    body = _fn("renderSessionCards")
    assert 'class="scard-sub"' in body
    assert 'class="pills"' not in body and 'class="pill' not in body
    assert '.join(", ")' in body
    assert "·" not in body
    assert "i-chart" not in body


def test_card_css():
    assert _decl(".scard .thumb", "border-radius") == "10px"
    assert _decl(".scard-title", "font-size") == "14px"
    assert _decl(".scard-sub", "font-size") == "13px"
    assert _decl(".scard-sub", "color") == "var(--dim)"
    for sels, decls in _rules(_css()):
        if any(".scard" in s for s in sels) and "box-shadow" in decls:
            assert decls["box-shadow"] == "none", sels


def test_empty_library_has_one_highlighted_action():
    body = _fn("syncLibraryPrimary")
    assert '$("ext-install").classList.toggle("primary"' in body
    for needle in ('$("sample-cta").hidden', '$("onb-download").hidden', '$("onboarding").hidden'):
        assert needle in body, needle
    assert '$("onb-download").classList.toggle("primary"' in body
    assert "sampleShown" in body and "dlShown" in body
    # the sample button is decided when the sessions arrive and when the settings
    # arrive; both times, afterwards, it is decided which one is the filled one
    sample = _fn("syncSampleCta")
    assert sample.index("syncLibraryPrimary()") > sample.index('$("sample-cta").hidden =')
    assert "syncSampleCta()" in _fn("loadSessions")
    assert "syncSampleCta()" in _fn("applySettings")
    onb = _fn("refreshOnboarding")
    assert onb.rindex("syncLibraryPrimary()") > onb.index('$("onb-download").hidden =')
    assert onb.count("syncLibraryPrimary()") == 3   # also on every early exit
    assert re.search(r"if \(!s\) \{[^}]*syncLibraryPrimary\(\)", onb)
    assert re.search(r'\$\("onb-dismiss"\)\.onclick = \(\) => \{[^}]*syncLibraryPrimary\(\)', APP_JS)


def test_onboarding_is_a_grouped_list():
    assert _decl("#onboarding .onb-card", "border") == "1px solid var(--line)"
    assert _decl("#onboarding .onb-card", "border-radius") == "10px"
    assert _decl("#onboarding .onb-card", "background") == "var(--surf)"
    assert _decl("#onboarding .onb-card", "box-shadow") in (None, "none")


# ---------- Settings ----------

SETTINGS_ORDER = ["set.sec_lang", "set.sec_anki", "set.sec_subs", "set.sec_play",
                  "set.sec_cardaudio", "set.sec_dict", "set.sec_mac", "set.sec_deepl", "set.sec_explain", "set.sec_userdict", "set.sec_rec",
                  "set.sec_keys", "set.sec_data", "set.sec_share", "set.sec_update",
                  "set.sec_report"]


def test_the_deepl_key_is_never_shown():
    key = _by_id("set-deepl-key")
    assert key.attrs["type"] == "password" and key.attrs["autocomplete"] == "off"
    # before pasting it, it says what gets sent and to whom
    note = next(n for n in _by_id("sec-ajustes-deepl").walk()
                if n.attrs.get("data-i18n") == "set.deepl_desc")
    assert note.tag == "p"


def test_settings_order():
    page = _by_id("page-ajustes")
    keys = [n.attrs["data-i18n"] for n in page.walk()
            if n.tag == "h3" and "data-i18n" in n.attrs]
    assert keys == SETTINGS_ORDER
    assert "set.sec_asb" not in keys and "set.sec_seed" not in keys
    idioma, anki = _by_id("sec-ajustes-idioma"), _by_id("sec-ajustes-anki")
    assert idioma.tag == anki.tag == "section" and page.contains(idioma) and page.contains(anki)
    assert [n.attrs["data-i18n"] for n in idioma.walk() if n.tag == "h3"] == ["set.sec_lang"]
    assert [n.attrs["data-i18n"] for n in anki.walk() if n.tag == "h3"] == ["set.sec_anki"]
    # what leaves Settings moves to its page as a whole
    assert _by_id("asb-section").tag == "section"
    assert _by_id("page-netflix").contains(_by_id("asb-section"))
    assert _by_id("seed-section").tag == "section"
    assert _by_id("page-nivel").contains(_by_id("seed-section"))
    assert not page.contains(_by_id("asb-section")) and not page.contains(_by_id("seed-section"))
    for i in ("share-section", "update-section", "report-section"):
        assert page.contains(_by_id(i)), i


def test_settings_language_rows_and_base_note():
    idioma = _by_id("sec-ajustes-idioma")
    for i in ("set-lang-section", "set-base-section"):
        row = _by_id(i)
        assert row.tag == "div" and "set-row" in row.classes and "hidden" in row.attrs, i
        assert idioma.contains(row), i
    assert idioma.contains(_by_id("set-ui-lang"))
    # the note doesn't fit in a flex row: it goes under the rows, and hides with the
    # base row
    note = _by_id("set-base-note")
    assert idioma.contains(note) and not _by_id("set-base-section").contains(note)
    assert note.tag == "p" and "dim" in note.classes
    assert 'const baseHidden = bases.length <= 1;' in APP_JS
    assert '$("set-base-section").hidden = baseHidden;' in APP_JS
    assert '$("set-base-note").hidden = baseHidden;' in APP_JS


def test_settings_groups_css():
    assert _decl("#page-ajustes section", "background") == "var(--surf)"
    assert _decl("#page-ajustes section", "border") == "1px solid var(--line)"
    assert _decl("#page-ajustes section", "border-radius") == "10px"
    assert _decl("#page-ajustes section", "box-shadow") in (None, "none")
    assert _decl("#page-ajustes .set-row", "display") == "flex"
    assert _decl("#page-ajustes .set-row", "align-items") == "center"
    assert _decl("#page-ajustes .set-row", "justify-content") == "space-between"
    assert _decl("#page-ajustes .set-row", "min-height") == "40px"
    assert _decl("#page-ajustes .set-row + .set-row", "border-top") == "1px solid var(--line)"
    # the title bar is fixed: without this, on jumping to a section its title ends up
    # underneath
    assert _decl('.page [id^="sec-"]', "scroll-margin-top") == "60px"


# ---------- Netflix ----------

NFG_IDS = ["nfg-anki", "nfg-anki-copy", "nfg-big", "nfg-copy-ext",
           "nfg-manual-list", "nfg-model", "nfg-model-copy", "nfg-reveal", "nfg-settings",
           "nfg-st-asb", "nfg-st-ext", "nfg-st-mine", "nfg-st-settings", "nfg-ext-disney",
           "nfg-st-subs", "nfg-st-track", "nfg-subs", "nfg-track", "nfg-ws", "nfg-ws-copy"]


def test_netflix_page():
    page = _by_id("page-netflix")
    for i in NFG_IDS:
        assert page.contains(_by_id(i)), i
    asb, guide = _by_id("asb-section"), _by_id("nf-guide-body")
    assert page.contains(asb)
    nodes = list(page.walk())
    assert nodes.index(asb) > nodes.index(guide)
    # the "open the guide" button is redundant: the guide is the page
    assert "asb-open-guide" not in HTML and "asb-open-guide" not in APP_JS
    assert "asb_open_guide" not in HTML + APP_JS + I18N_JS
    assert "const PAGE_LEAVERS = { netflix: closeNfGuide };" in APP_JS
    body = _fn("refreshNfGuide")
    assert 'PAGE !== "netflix"' in body and 'page-netflix").hidden' not in body
    # only PAGE_LEAVERS and refreshNfGuide call closeNfGuide; "Open here" doesn't
    assert "closeNfGuide();" in body
    h = APP_JS.index('$("nf-offer-open").onclick')
    assert "closeNfGuide" not in APP_JS[h:APP_JS.index("\n};", h)]
    assert len(re.findall(r'"set\.sec_asb": "[^"]*asbplayer"', I18N_JS)) == 3
    # one place for its addresses, not two
    for gone in ("asb-url", "asb-ws", "asb-model", "asb-settings-file"):
        assert f'"{gone}"' not in HTML + APP_JS, gone


def test_netflix_steps_are_a_grouped_list():
    assert _decl(".nfg-steps", "background") == "var(--surf)"
    assert _decl(".nfg-steps", "border") == "1px solid var(--line)"
    assert _decl(".nfg-steps", "border-radius") == "10px"
    assert _decl(".nfg-steps", "gap") in (None, "0")
    assert _decl(".nfg-step", "background") is None
    assert _decl(".nfg-step", "border") is None
    assert _decl(".nfg-step", "border-radius") is None
    assert _decl(".nfg-step + .nfg-step", "border-top") == "1px solid var(--line)"
    # the Disney+ steps fold like the guide above them
    for p in ("font-size", "font-weight", "cursor"):
        assert _decl("#nf-asb > summary", p) == _decl("#nf-guide > summary", p) is not None, p


def test_asbplayer_toast_points_to_the_streaming_page():
    msgs = re.findall(r'"ts\.nf_connect": "([^"]*)"', I18N_JS)
    assert len(msgs) == 3
    for m in msgs:
        assert "Streaming → asbplayer" in m, m
        for old in ("Netflix y otras webs", "Netflix i altres webs", "Netflix and other sites"):
            assert old not in m, m
    assert "Netflix y otras webs" not in HTML


# ---------- Statistics ----------

STATS_KEYS = {
    "stats.cards": ("tarjetas", "targetes", "cards"),
    "stats.days": ("días seguidos", "dies seguits", "days in a row"),
    "stats.retention_anki": ("retención en Anki", "retenció a l'Anki", "retention in Anki"),
    "stats.h_known": ("Palabras conocidas", "Paraules conegudes", "Known words"),
    "stats.h_daily": ("Tarjetas por día", "Targetes per dia", "Cards per day"),
    "stats.h_reviews": ("Repasos en Anki", "Repassos a l'Anki", "Reviews in Anki"),
    "stats.today": ("Hoy", "Avui", "Today"),
    "stats.next7": ("Próximos 7 días", "Propers 7 dies", "Next 7 days"),
    "stats.next30": ("Próximos 30 días", "Propers 30 dies", "Next 30 days"),
    "stats.no_anki": ("Abre Anki para ver la retención y los repasos.",
                      "Obre l'Anki per veure la retenció i els repassos.",
                      "Open Anki to see retention and reviews."),
    "stats.empty_known": ("Marca más palabras como conocidas para ver tu progreso.",
                          "Marca més paraules com a conegudes per veure el teu progrés.",
                          "Mark more words as known to see your progress."),
    "stats.error": ("No se pudieron cargar las estadísticas.",
                    "No s'han pogut carregar les estadístiques.",
                    "Couldn't load the statistics."),
    "stats.empty_daily": ("No hiciste tarjetas {0}.", "No vas fer targetes {0}.", "No cards {0}."),
    "stats.retention_is": ("Repasos que aciertas", "Repassos que encertes", "Reviews you get right"),
    "stats.loading": ("Cargando…", "Carregant…", "Loading…"),
    "stats.aria_known": ("Palabras conocidas a lo largo del tiempo",
                         "Paraules conegudes al llarg del temps", "Known words over time"),
    "stats.aria_daily": ("Tarjetas hechas cada día", "Targetes fetes cada dia",
                         "Cards made each day"),
}


def test_stats_text_is_translated():
    for frag in ("Palabras conocidas · progreso", "Actividad de minado", "Palabras por estado",
                 "Repasos en Anki (mazo", "Abre Anki para ver", "Cargando…", "tarjetas en",
                 "Carga futura", "maduras (≥", "Marca más palabras como conocidas"):
        assert frag not in PAGES_JS, frag
    for key, vals in STATS_KEYS.items():
        for v in vals:
            assert f'"{key}": "{v}"' in I18N_JS, (key, v)


# ---------- Your level ----------

LEVEL_KEYS = {
    "level.known": ("Conoces {0} palabras de {1}", "Coneixes {0} paraules en {1}",
                    "You know {0} {1} words"),
    "level.learning": (
        "Y estás aprendiendo {0}. Cuentan las de tus vídeos, tus libros y tus series.",
        "I n'estàs aprenent {0}. Compten les dels teus vídeos, els teus llibres i les teves sèries.",
        "And you're learning {0}. Words from your videos, books and shows all count."),
    "level.legend_known": ("Conocidas", "Conegudes", "Known"),
    "level.legend_learning": ("Aprendiendo", "Aprenent", "Learning"),
    "level.scale_h": ("Cuánto entiendes de un vídeo", "Quant entens d'un vídeo",
                      "How much of a video you understand"),
    "level.r_vhard": ("menos del 60 %", "menys del 60 %", "under 60%"),
    "level.r_hard": ("60–74 %", "60–74 %", "60–74%"),
    "level.r_fit": ("75–89 %", "75–89 %", "75–89%"),
    "level.r_easy": ("90 % o más", "90 % o més", "90% or more"),
    "level.load_h": ("Carga lo que ya sabes", "Carrega el que ja saps",
                     "Load what you already know"),
    "level.from_anki": ("Desde tu mazo de Anki", "Des de la teva baralla de l'Anki",
                        "From your Anki deck"),
    "level.from_anki_note": ("Las tarjetas maduras pasan a conocidas",
                             "Les targetes madures passen a conegudes",
                             "Mature cards become known"),
    "level.by_freq": ("Por frecuencia", "Per freqüència", "By frequency"),
    "level.by_freq_note": ("Mira listas de palabras y di hasta cuál las conoces",
                           "Mira llistes de paraules i digues fins a quina les coneixes",
                           "Look at lists of words and say how far you know them"),
    "level.from_app": ("Desde otra app", "Des d'una altra app", "From another app"),
    "level.from_app_note": ("Listas de Migaku, jpdb o LingQ", "Llistes de Migaku, jpdb o LingQ",
                            "Lists from Migaku, jpdb or LingQ"),
    "level.choose": ("Elegir…", "Tria…", "Choose…"),
    "level.import": ("Importar…", "Importa…", "Import…"),
}


def _tags(node):
    return [n for n in node.walk()]


def test_level_page():
    page = _by_id("page-nivel")
    body = [n for n in page.walk() if "page-body" in n.classes][0]
    kids = [n for n in body.children]
    ids = [n.attrs.get("id") for n in kids]
    assert ids[:3] == ["lvl-known", "lvl-learning", "lvl-bar"]
    known, learning, bar = kids[:3]
    assert known.tag == "h2" and "page-h" in known.classes
    assert learning.tag == "p"
    assert bar.attrs.get("role") == "img"
    assert [n.tag + "." + n.attrs.get("class", "") for n in bar.children] == [
        "span.k", "span.l"]
    # the legend, the scale and the loading, in this order
    keys = _keys_inside(body)
    order = [keys.index(k) for k in (
        "level.legend_known", "level.legend_learning", "level.scale_h", "lvl.vhard",
        "level.r_vhard", "lvl.hard", "level.r_hard", "lvl.fit", "level.r_fit", "lvl.easy",
        "level.r_easy", "level.load_h")]
    assert order == sorted(order)
    scale = _by_id("lvl-scale")
    assert scale.tag == "ol"
    lis = [n for n in scale.children if n.tag == "li"]
    assert len(lis) == 4
    for li, (a, b) in zip(lis, (("lvl.vhard", "level.r_vhard"), ("lvl.hard", "level.r_hard"),
                                ("lvl.fit", "level.r_fit"), ("lvl.easy", "level.r_easy")),
                          strict=True):
        assert _keys_inside(li) == [a, b]
    h3s = [n for n in body.walk() if n.tag == "h3"]
    assert h3s[0].attrs.get("data-i18n") == "level.scale_h"
    sec = _by_id("seed-section")
    assert body.contains(sec)
    rows = [n for n in sec.walk() if "lvl-row" in n.classes]
    assert len(rows) == 3
    assert rows[0].attrs.get("id") == "seed-anki"
    assert rows[0].contains(_by_id("seed-deck")) and rows[0].contains(_by_id("seed-btn"))
    assert rows[1].contains(_by_id("set-level-btn"))
    assert rows[2].contains(_by_id("seed-file"))
    assert _by_id("set-level-btn").attrs.get("data-i18n") == "level.choose"
    assert "level.import" in _keys_inside(rows[2])
    for i in ("seed-status", "set-level-status", "seedfile-status"):
        assert sec.contains(_by_id(i)), i
    for n in (_by_id("seed-btn"), _by_id("set-level-btn")):
        assert "primary" not in n.classes
    assert "set.level_note" not in HTML and "set.seedfile_note" not in HTML


def test_level_bar_css():
    assert _decl("#lvl-bar", "background") == "var(--track)"
    assert _decl("#lvl-bar", "border-radius") == "2px"
    assert _decl("#lvl-bar .k", "background") == "var(--acc)"
    assert _decl("#lvl-bar .l", "background") == "var(--w-learn)"
    assert _decl(".lvl-rows", "background") == "var(--surf)"
    assert _decl(".lvl-rows", "border") == "1px solid var(--line)"
    assert _decl(".lvl-rows", "border-radius") == "10px"
    assert _decl(".lvl-rows", "box-shadow") in (None, "none")
    # a line only between visible rows: the Anki one may be hidden
    sel = ".lvl-row:not([hidden]) ~ .lvl-row:not([hidden])"
    assert _decl(sel, "border-top") == "1px solid var(--line)"
    assert _decl(".lvl-row + .lvl-row", "border-top") is None
    # the file button is the same size as "Choose…"
    assert _decl("#page-nivel .filebtn.small", "font-size") == "12px"
    assert _decl("#page-nivel .filebtn.small", "padding") == "6px 10px"


def _load_level_src():
    m = re.search(r"async function loadLevel\(\) \{.*?\n\}\n", APP_JS, re.S)
    assert m, "no encuentro loadLevel"
    return m.group(0)


def test_level_loader():
    assert "nivel: loadLevel" in APP_JS
    src = _load_level_src()
    assert '"/api/stats"' in src
    assert "loadSeedDecks()" in src
    # R23: with no words, the widths are 0 % and not NaN
    assert "total ?" in src or "total >" in src or "total ||" in src
    # R25: if it fails, the error text and never "undefined"
    assert 't("stats.error")' in src and "catch" in src and "status_counts" in src
    # it reloads on closing the dialog, and when an import finishes
    assert 'PAGE === "nivel"' in APP_JS
    assert APP_JS.count("refreshLevel()") >= 3  # dialog, deck and list


def test_level_text_is_translated():
    for key, vals in LEVEL_KEYS.items():
        found = re.findall(rf'"{re.escape(key)}": "([^"]*)"', I18N_JS)
        assert tuple(found) == vals, key
    for old in ("set.level_note", "set.seedfile_note"):
        assert old not in I18N_JS and old not in APP_JS


def test_seed_status_is_not_written_by_the_deck_loader():
    m = re.search(r"async function loadSeedDecks\(\) \{.*?\n\}\n", APP_JS, re.S)
    assert m, "no encuentro loadSeedDecks"
    body = m.group(0)
    assert "errMsg(" not in body
    clear = '$("seed-status").textContent = ""'
    assert body.count(clear) == 2
    # it is only emptied with no decks and in the catch: with decks, the import result
    # stays
    assert "if (!decks.length) " + clear in body
    assert "catch { $(\"seed-anki\").hidden = true; " + clear in body
    # the chosen deck survives the rebuilding of the options
    assert "const prev = sel.value" in body and "decks.includes(prev)" in body


def test_file_buttons_are_keyboard_reachable():
    assert _decl(".filebtn input", "display") != "none"
    assert _decl(".filebtn input", "opacity") == "0"
    assert _decl(".filebtn input", "position") == "absolute"
    assert _decl(".filebtn", "position") == "relative"
    assert _decl(".filebtn:has(input:focus-visible)", "outline") == "2px solid var(--acc)"


# ---------- Tutorials ----------

TUT_KEYS = {
    "tut.first_h": ("Haz tu primera tarjeta en un minuto",
                    "Fes la teva primera targeta en un minut",
                    "Make your first card in a minute"),
    "tut.first_p": ("Un vídeo de 15 segundos en {0}, con los subtítulos hechos.",
                    "Un vídeo de 15 segons en {0}, amb els subtítols fets.",
                    "A 15-second video in {0}, with the subtitles done."),
    "tut.try": ("Probar el ejemplo", "Prova l'exemple", "Try the example"),
    "tut.more": ("Más detalles en la guía (GitHub, en inglés)",
                 "Més detalls a la guia (GitHub, en anglès)",
                 "More details in the guide (GitHub)"),
}


def test_tutorials_page():
    page = _by_id("page-tutoriales")
    body = [n for n in page.walk() if "page-body" in n.classes][0]
    kids = body.children
    # first of all, what there is to have
    ready, *kids = kids
    assert ready.attrs.get("id") == "sec-tutoriales-ready" and "need.h" in _keys_inside(ready)
    assert [n.attrs.get("id") for n in kids[:3]] == ["tut-first", None, "tut-chapters"]
    assert kids[1].tag == "h3" and kids[1].attrs.get("data-i18n") == "tut.guide"
    # what makes it better comes after the guide, with its own name
    assert kids[3].attrs.get("id") == "sec-tutoriales-next" and "tut.next_h" in _keys_inside(kids[3])
    kids = [first := kids[0], *kids[4:]]
    h2 = [n for n in first.walk() if n.tag == "h2"][0]
    assert "page-h" in h2.classes and h2.attrs.get("data-i18n") == "tut.first_h"
    p = _by_id("tut-first-p")
    assert p.tag == "p" and "data-i18n" not in p.attrs  # filled by loadTutorials
    btn = _by_id("tut-sample")
    assert btn.tag == "button" and "primary" in btn.classes
    assert btn.attrs.get("data-i18n") == "tut.try" or "tut.try" in _keys_inside(btn)
    assert sum("primary" in n.classes for n in page.walk()) == 1
    # after: the shortcuts h3, the list and the link
    h3 = kids[1]
    assert h3.tag == "h3" and h3.attrs.get("data-i18n") == "help.title"
    assert kids[2].tag == "div" and kids[2].attrs.get("id") == "tut-keys"
    a = kids[3]
    assert a.tag == "a" and a.attrs.get("target") == "_blank"
    assert a.attrs.get("rel") == "noopener"
    assert a.attrs.get("href") == (
        "https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/docs/tutorial.md")
    assert a.attrs.get("data-i18n") == "tut.more"
    # the sample block is a grouped list
    assert _decl("#tut-first", "border") == "1px solid var(--line)"
    assert _decl("#tut-first", "background") == "var(--surf)"


def test_tutorials_wiring():
    assert "tutoriales: loadTutorials" in APP_JS
    assert "function renderHelp(target" in APP_JS
    assert re.search(r'\$\("sample-btn"\)\.onclick = .*startSample\(', APP_JS)
    assert re.search(r'\$\("tut-sample"\)\.onclick = .*startSample\(', APP_JS)
    m = re.search(r"function loadTutorials\(\) \{.*?\n\}\n", APP_JS, re.S)
    assert m, "no encuentro loadTutorials"
    src = m.group(0)
    assert 'renderHelp($("tut-keys"))' in src
    assert "has_sample" in src and 't("tut.first_p", activeLangName())' in src
    # R28: on reload at #tutoriales, the settings arrive late
    ap = re.search(r"function applySettings\(\) \{.*?\n\}\n", APP_JS, re.S).group(0)
    assert ap.rstrip().endswith('if (PAGE === "tutoriales") loadTutorials();\n}')
    for key, vals in TUT_KEYS.items():
        found = re.findall(rf'"{re.escape(key)}": "([^"]*)"', I18N_JS)
        assert tuple(found) == vals, key
    # the shortcuts are also styled inside the page
    assert "#tut-keys .help-cols" in _raw() and "#tut-keys h3" in _raw()


def test_tutorials_guide_link_is_ink_underlined():
    sel = "#page-tutoriales .page-body > a"
    assert _decl(sel, "color") == "var(--ink)"
    assert _decl(sel, "text-decoration") == "underline"


# ---------- fix round 2: narrow title bar and the word popup ----------

def test_titlebar_chips_shrink_instead_of_overflowing():
    # at 400 px the meter shrinks with an ellipsis and doesn't push the page
    assert _decl(".comp-text", "white-space") == "nowrap"
    assert _decl(".comp-text", "overflow") == "hidden"
    assert _decl(".comp-text", "text-overflow") == "ellipsis"
    assert _decl(".comp", "min-width") == "0"
    assert _decl("#title-right", "flex") == "none"   # the title gives way, not the meter
    assert _decl("#title-right", "min-width") == "0"
    assert _decl("#page-title", "min-width") == "0"
    # the bar button and the breadcrumb stay in view
    assert _decl("#sb-toggle", "flex-shrink") == "0"
    assert _decl("#crumb", "flex-shrink") == "0"


def test_word_popup_stays_inside_the_window():
    body = _fn("positionPopup")
    assert "maxHeight" in body
    assert "#titlebar" in body or 'getElementById("titlebar")' in body or '$("titlebar")' in body
    assert "getBoundingClientRect" in body
    assert "fullscreenElement" in body and "fake-fs" in body and "EMBED" in body
    # above: space up to the bar; below: space up to the window edge
    assert re.search(r"rect\.top\s*-\s*gap\s*-\s*topLimit", body)
    # (outside the video the bottom limit is still the window edge)
    assert re.search(r"bottomLimit\s*-\s*rect\.bottom\s*-\s*gap", body)
    assert re.search(r"innerHeight\s*-\s*8", body)


# ---------- the final run of fixes ----------

def test_focus_is_released_from_the_hidden_page():
    """I2: a page that gets hidden doesn't keep the focus (Space, F, letters)."""
    m = re.search(r"function releaseFocus\([^)]*\) \{.*?\n\}\n", APP_JS, re.S)
    assert m, "no encuentro releaseFocus"
    body = m.group(0)
    assert "document.activeElement" in body and ".blur()" in body
    assert "EMBED" in body
    show = re.search(r"function showPage\(.*?\n\}\n", APP_JS, re.S).group(0)
    assert "releaseFocus(" in show and "old !== page" in show
    close = re.search(r"function closeSession\(.*?\n\}\n", APP_JS, re.S).group(0)
    assert "releaseFocus(" in close


def test_reader_title_is_not_repeated_under_the_title_bar():
    """M2: the book's title is already in the title bar."""
    assert "reader-title" not in HTML + APP_JS + _raw()


def test_session_opened_from_another_page_starts_at_the_top():
    """M3: enterSession resets the scroll when the page really changes."""
    m = re.search(r"function enterSession\(.*?\n\}\n", APP_JS, re.S)
    body = m.group(0)
    assert body.index("from = PAGE;") < body.index("if (opts.reload) return;") < body.index("showPage(")
    assert "from !== home" in body and "window.scrollTo(0, 0)" in body


def test_settings_has_one_filled_button():
    """M1: the update is the only filled action in Settings."""
    page = _by_id("page-ajustes")
    assert [n.attrs["id"] for n in page.walk() if "primary" in n.classes] == ["update-apply"]


def test_settings_does_not_load_the_seed_decks():
    """M7: the seeding decks live in Your level."""
    m = re.search(r"async function openSettings\(\) \{.*?\n\}\n", APP_JS, re.S)
    assert "loadSeedDecks" not in m.group(0)


def test_export_link_is_styled_like_the_guide_link():
    """T5: the export link doesn't use the browser's blue."""
    assert _decl("#set-export", "color") == "var(--ink)"
    assert _decl("#set-export", "text-decoration") == "underline"
    assert _decl("#set-export", "text-underline-offset") == ".2em"


def test_filebtn_ring_is_keyboard_only():
    """T8: the ring of "Open file" doesn't appear after a click."""
    assert _decl(".filebtn:focus-within", "outline") is None
    assert _decl(".filebtn:has(input:focus-visible)", "outline") == "2px solid var(--acc)"


def test_catalan_points_at_the_page_the_sidebar_names():
    """M5: the sidebar says "Configuració", not "Ajustos"."""
    assert "canvia'l a Configuració" in I18N_JS
    assert "canvia'l als Ajustos" not in I18N_JS


def test_word_rows_fit_a_narrow_window():
    # at 420 px the start of the word was cut off and the translation didn't show
    css = _raw()
    narrow = css[css.index("#wl-more { display: block"):].split("@media (max-width: 640px) {", 1)[1][:420]
    assert ".wl-lv, .wl-d { display: none; }" in narrow
    assert "#wl-list .row-s { flex-basis: 100%; }" in narrow

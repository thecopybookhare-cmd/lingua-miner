"""The Netflix page of the mock-up: what is ready, "Open Netflix in Chrome",
how it works and your episodes. The long guide is collapsed underneath."""
import json
import re
import subprocess

import pytest

import app.main as main
from tests.fakebrowser import needs_node, run_page
from tests.test_netflix_guide import _anki_closed, _client, _guide, _hub
from tests.test_shell import HTML, I18N_JS, _by_id

URL = "https://www.netflix.com/browse"


# ---------- opening Netflix in Chrome ----------

def _runs(monkeypatch, installed=()):
    """Stands in for `open -a`: only the browsers in `installed` open."""
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0 if cmd[2] in installed else 1)
    monkeypatch.setattr(main.sys, "platform", "darwin")
    monkeypatch.setattr(main.subprocess, "run", run)
    return calls


def test_open_netflix_in_chrome_on_a_mac(monkeypatch):
    calls = _runs(monkeypatch, installed=("Google Chrome", "Microsoft Edge"))
    r = _client().post("/api/netflix/open")
    assert r.status_code == 200 and r.json()["ok"]
    assert calls == [["open", "-a", "Google Chrome", URL]]


def test_open_netflix_falls_back_to_another_chromium(monkeypatch):
    calls = _runs(monkeypatch, installed=("Microsoft Edge",))
    assert _client().post("/api/netflix/open").json()["ok"]
    assert calls[-1] == ["open", "-a", "Microsoft Edge", URL]


def test_without_chrome_it_says_so_and_gives_the_address(monkeypatch):
    _runs(monkeypatch)
    r = _client().post("/api/netflix/open")
    assert r.status_code == 404 and r.json()["error_key"] == "err.no_chrome"
    assert r.json()["error_args"] == [URL]


def test_open_netflix_on_windows(monkeypatch, tmp_path):
    exe = tmp_path / "Google/Chrome/Application/chrome.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    calls = []
    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "nada"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "nada"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(main.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    assert _client().post("/api/netflix/open").json()["ok"]
    assert calls == [[str(exe), URL]]


def test_open_netflix_on_linux(monkeypatch):
    calls = []
    monkeypatch.setattr(main.sys, "platform", "linux")
    monkeypatch.setattr(main.shutil, "which", lambda n: "/usr/bin/chromium" if n == "chromium" else None)
    monkeypatch.setattr(main.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    assert _client().post("/api/netflix/open").json()["ok"]
    assert calls == [["/usr/bin/chromium", URL]]


def test_open_netflix_is_host_only_and_takes_no_address():
    assert "/api/netflix/open" in main._ADMIN_POSTS
    # a name from the list, the id of a card or a session, or the number of a line: test_streaming.py, test_record_again.py, test_library.py
    assert list(main.StreamingReq.model_fields) == ["site", "card", "session", "line"]


def test_guide_counts_the_episodes(monkeypatch, tmp_path):
    _anki_closed(monkeypatch)
    _hub(monkeypatch)
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    assert _guide()["episodes"] == 0
    for kind in ("asbplayer", "local"):
        main.db.create_session(main.CON, language="ca", title="x", source_type=kind, media_path="",
                               srt_source="srt", model_size="-", duration_secs=1, transcript_json="[]")
    assert _guide()["episodes"] == 1


# ---------- the page ----------

def _texts() -> list[dict[str, str]]:
    """The texts of each language: es, ca and en."""
    return [dict(re.findall(r'"([\w.]+)": "((?:[^"\\]|\\.)*)"', block))
            for block in re.split(r"^  [a-z]{2}: \{$", I18N_JS, flags=re.M)[1:]]


def _state(**kw):
    return {"asb": False, "subs": False, "ext": False, "notes": False, "image": None, "big_image": False,
            "episodes": 0, "language": {"code": "ca", "name": "Català"}, "ws_url": "ws://x/ws",
            "anki_url": "http://x/ankiconnect", "note_type": "LinguaMiner", **kw}


@needs_node
@pytest.mark.parametrize("state, title, ext, guide_open", [
    (_state(), "nfp.h", "nfp.ext_off", True),
    (_state(episodes=3), "nfp.h", "nfp.ext_wait", False),
    (_state(ext=True), "nfp.ready_both", "nfp.ext_on", False),
    # the store's copy asks for Netflix only (STORE_SITES)
    (_state(ext=True, ext_store_url="https://x"), "nfp.ready_h", "nfp.ext_on", False),
    (_state(ext=True, ext_store_url="https://x", sites=["disney"]), "nfp.ready_both", "nfp.ext_on", False),
])
def test_what_is_ready(tmp_path, state, title, ext, guide_open):
    """They need LinguaMiner's extension and nothing else."""
    out = run_page(tmp_path, responses={"/api/netflix/guide": state, "/api/sessions": []}, steps=[{"eval": (
        'setUILang("es"); showPage("netflix"); await refreshNfGuide();'
        ' return [$("nfp-title").textContent, $("nfp-ext").textContent,'
        '  $("nfp-lang").textContent, $("nf-guide").open,'
        f' {json.dumps([title, ext])}.map((k) => t(k))];')}])
    assert out["errors"] == [], out["errors"]
    *seen, lang, is_open, want = out["results"][0]
    assert seen == want
    assert lang == "Català" and bool(is_open) is guide_open


@needs_node
@pytest.mark.parametrize("state, says, how", [
    (_state(), "nfp.site_auto", False),
    (_state(ext=True, sites=["disney"]), "nfp.site_auto", False),
    (_state(ext=True, ext_store_url="https://x", sites=["netflix"]), "nfp.disney_folder", True),
    (_state(ext=True, ext_store_url="https://x", sites=["disney"]), "nfp.site_auto", False),
])
def test_disney_needs_the_same_extension(tmp_path, state, says, how):
    """Since 25 Dec 2026 the extension reads its subtitles too. Only the store's copy
    doesn't go in there yet."""
    out = run_page(tmp_path, [{"eval": f"""setUILang("es"); renderNfGuide({json.dumps(state)});
        return [$("nfp-disney").textContent, t("{says}"), !$("nfp-disney-how").hidden];"""}])
    assert out["errors"] == [], out["errors"]
    seen, want, link = out["results"][0]
    assert seen == want and link is how


def test_the_sites_are_not_a_list_of_things_to_do():
    """An empty circle next to Netflix read as something missing. Only what it takes has one."""
    sites = HTML[HTML.index('id="nfp-sites"'):HTML.index('id="nfp-nochrome"')]
    needs = HTML[HTML.index('id="nfp-ready"'):HTML.index('class="nfp-go"')]
    assert "nfg-mark" not in sites and needs.count("nfg-mark") == 2
    for texts in _texts():
        assert "nfp.site_wait" not in texts and "nfp.site_on" not in texts


@needs_node
def test_its_steps_open_from_the_disney_row(tmp_path):
    out = run_page(tmp_path, [{"eval": """let went = 0; $("nfg-ext-disney").scrollIntoView = () => { went++; };
        $("nf-guide").open = false; $("nfp-disney-how").onclick({ preventDefault() {} });
        return [$("nf-guide").open, went];"""}])
    assert out["errors"] == [] and out["results"][0] == [True, 1]


STEPS = ["nfg-st-ext", "nfg-st-subs", "nfg-st-mine", "nfg-st-asb", "nfg-st-settings", "nfg-st-track"]


@needs_node
@pytest.mark.parametrize("state, done", [
    (_state(), []),
    (_state(ext=True, sites=["netflix"]), ["nfg-st-ext", "nfg-st-subs"]),
    (_state(ext=True, sites=["disney"]), ["nfg-st-ext", "nfg-st-subs"]),
    (_state(asb=True, subs=True), ["nfg-st-asb", "nfg-st-track"]),
    (_state(asb=True, notes=True), ["nfg-st-asb", "nfg-st-settings"]),
])
def test_each_step_ticks_with_what_it_asks_for(tmp_path, state, done):
    out = run_page(tmp_path, [{"eval": f"""const seen = {{}};
        nfMark = (li, state) => {{ seen[li.id] = state; }}; renderNfGuide({json.dumps(state)});
        return {json.dumps(STEPS)}.filter((id) => seen[id] === "done");"""}])
    assert out["errors"] == [], out["errors"]
    assert out["results"][0] == done


def test_asbplayer_is_only_another_way():
    """Nobody has to read about a second extension: it is folded away, at the end."""
    asb = _by_id("asb-section")
    steps = [_by_id(i) for i in STEPS]
    assert [asb.contains(s) for s in steps] == [False] * 3 + [True] * 3
    assert _by_id("nf-asb").tag == "details" and "open" not in _by_id("nf-asb").attrs
    for lang in _texts():
        for key, text in lang.items():
            if key.startswith(("gd.", "tut.", "nfp.")) and key != "nfp.offer" or key.startswith(
                    ("nfg.intro", "nfg.s3", "nfg.s5", "nfg.s6")):
                assert "asbplayer" not in text, key
        assert "asbplayer" in lang["set.sec_asb"] and "Disney" not in lang["set.sec_asb"] + lang["set.asb_desc"]


def test_the_first_card_says_which_icon_to_click():
    """Chrome hides a new extension's icon behind the puzzle piece, and without a click
    on it the card has no voice or picture."""
    for lang in _texts():
        assert "LinguaMiner" in lang["nfg.s3_pin"] and "Chrome" in lang["nfg.s6"]


@needs_node
def test_the_guide_stays_as_you_left_it(tmp_path):
    """The status refreshes every 2 s: it doesn't reopen the guide you closed."""
    out = run_page(tmp_path, responses={"/api/netflix/guide": _state(), "/api/sessions": []}, steps=[{"eval": (
        'showPage("netflix"); await refreshNfGuide(); const first = $("nf-guide").open;'
        ' $("nf-guide").open = false; await refreshNfGuide(); return [first, $("nf-guide").open];')}])
    assert out["errors"] == [] and out["results"][0] == [True, False]


@needs_node
def test_episodes_are_listed_here_too(tmp_path):
    base = {"thumb": None, "duration_secs": 60, "resume_pos": 0, "comp_pct": 70, "new_words": 4,
            "resumed_at": None, "srt_source": "asbplayer"}
    sessions = [{**base, "id": "a", "title": "Merlí 1", "source_type": "asbplayer"},
                {**base, "id": "b", "title": "Un vídeo", "source_type": "local"}]
    out = run_page(tmp_path, responses={"/api/sessions": sessions}, steps=[{"eval": (
        'await loadSessions(); return [$("nf-episodes").innerHTML, $("nf-episodes-sec").hidden,'
        ' $("session-list").innerHTML];')}])
    assert out["errors"] == [], out["errors"]
    episodes, hidden, library = out["results"][0]
    assert "Merlí 1" in episodes and "Un vídeo" not in episodes and not hidden
    assert "#i-tv" in episodes and "#i-folder" not in episodes
    assert "Merlí 1" in library and "Un vídeo" in library


# ---------- the extension, from the store ----------

@needs_node
def test_with_the_extension_in_the_store_nobody_needs_developer_mode(tmp_path):
    """The guide already changed; this page still showed "Load unpacked"."""
    g = {"asb": False, "subs": False, "ext": False, "notes": False, "image": None,
         "big_image": False, "episodes": 0, "language": {"code": "fr", "name": "Francés"},
         "ws_url": "", "anki_url": "", "note_type": "", "ext_store_url": ""}
    seen = '[$("nfg-ext-store").hidden, $("nfg-ext-folder").hidden, $("nfg-ext-disney").hidden]'
    code = f"""renderNfGuide({json.dumps(g)}); const a = {seen};
        renderNfGuide({{...{json.dumps(g)}, ext_store_url: "https://chromewebstore.google.com/detail/abc"}});
        return [a, [...{seen}, $("nfg-ext-link").href]];"""
    out = run_page(tmp_path, [{"eval": code}])
    assert out["errors"] == []
    # the store's copy asks for Netflix only: for Disney+ it has to be swapped
    assert out["results"][0] == [[True, False, True],
                                 [False, True, False, "https://chromewebstore.google.com/detail/abc"]]

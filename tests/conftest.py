import atexit
import os
import shutil
import tempfile
from pathlib import Path

import pytest


def _own_data_folder():
    """A new data folder for this test run, before anything imports `app`:
    importing app.main opens the database, migrates it and makes the day's backup,
    and that way the tests once migrated the real database of whoever ran them.

    From the usual folder (or the one in LINGUAMINER_DIR) only the models are
    linked, and no test may add anything there: see _no_downloads."""
    given = os.environ.pop("LINGUAMINER_DIR", "") or os.environ.pop("CATALAMINER_DIR", "")
    os.environ.pop("CATALAMINER_DIR", None)
    d = Path(tempfile.mkdtemp(prefix="linguaminer-tests-")).resolve()
    os.environ["LINGUAMINER_DIR"] = str(d)
    from app import config
    models = (Path(given) if given else config.default_app_dir()) / "models"
    link = d / "models"
    if models.is_dir():
        shutil.rmtree(link, ignore_errors=True)    # the empty one config has just created
        try:
            link.symlink_to(models.resolve(), target_is_directory=True)
        except OSError:
            link.mkdir(exist_ok=True)   # Windows without permission for links: without models

    def clean():
        if link.is_symlink():
            link.unlink()           # the link, never the models
        shutil.rmtree(d, ignore_errors=True)
    atexit.register(clean)


def _no_downloads():
    """No test reaches the internet, nor the programs it starts: what is missing
    fails at once, as without a connection. Only this computer answers."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        os.environ[k] = os.environ[k.lower()] = "http://127.0.0.1:9"
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost,::1"


_no_downloads()                 # before `app`: huggingface_hub reads it on import
_own_data_folder()


@pytest.fixture(autouse=True)
def no_forms_download(monkeypatch):
    """Neutralises the default forms dictionary: no disk access and no download.
    Tests that need it override _CON/_TRIED or mock
    forms.lookup/known_exact/knows_lower explicitly."""
    from app import forms
    monkeypatch.setattr(forms, "_CON", None)
    monkeypatch.setattr(forms, "_TRIED", True)
    monkeypatch.setattr(forms, "_LANG", "ca")


@pytest.fixture(autouse=True)
def no_real_anki(monkeypatch):
    """No test talks to a real Anki: on the user's Mac theirs listens on 8767,
    one of the ports the app tries. Notes going through /ankiconnect ask for decks
    and create the language's one; without this, a test that didn't fake
    AnkiConnect could touch their collection. Tests that fake requests.post
    (or anki.invoke) carry on as before: their patch wins."""
    import requests

    from app import anki, config
    real_post = requests.post

    def guarded(url, *args, **kwargs):
        if any(str(url).rstrip("/").endswith(f":{p}") for p in config.ANKI_PORTS):
            raise requests.ConnectionError(f"tests: sin AnkiConnect real ({url})")
        return real_post(url, *args, **kwargs)

    monkeypatch.setattr(requests, "post", guarded)
    monkeypatch.setattr(anki, "_PORT", None)


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch, tmp_path):
    """Tests never read or write the user's real settings.json.
    Patched in config: main AND languages.active_code() share it."""
    from app import config
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(config, "ANKI_DESIGN_PATH", tmp_path / "anki-design.json")
    monkeypatch.setattr(config, "ANKI_OWN_DESIGN_PATH", tmp_path / "anki-own-design.json")
    # nor the real DeepL key: a test spends nobody's quota
    from app import deepl
    monkeypatch.setattr(config, "DEEPL_PATH", tmp_path / "deepl.json")
    monkeypatch.setattr(deepl, "_MEMO", {})
    monkeypatch.setattr(deepl, "_NO_PAIR", set())
    monkeypatch.setattr(deepl, "_BLOCK", {"until": 0.0, "why": ""})
    # nor asks the AI model the user has set up
    from app import explain
    monkeypatch.setattr(config, "EXPLAIN_PATH", tmp_path / "explain.json")
    monkeypatch.setattr(explain, "_BLOCK", {"until": 0.0, "why": ""})


@pytest.fixture(autouse=True)
def no_wikdict_download(monkeypatch):
    """Tests never download the real Wiktionary.

    The cache is keyed by (language, base) now that there are English glosses as
    well as Spanish ones; seeding it with None for every combination leaves
    lookup() returning [] without touching the network.
    """
    from app import failures, languages, nouns, slang, wikdict
    monkeypatch.setattr(failures, "PAUSES", ())          # nor waits to ask again
    seeded = {(c, b): None for c in languages.PROFILES for b in ("es", "en")}
    monkeypatch.setattr(wikdict, "_CONS", seeded)
    # the accent-free index is built with the connections in _CONS: another
    # test's one must not be left behind
    monkeypatch.setattr(wikdict, "_FOLDS", {})
    monkeypatch.setattr(wikdict, "_WD", {})
    monkeypatch.setattr(wikdict, "_THREADS", {})
    monkeypatch.setattr(wikdict, "_FAILED_AT", {})
    # nor the slang dictionary (59 MB)
    monkeypatch.setattr(slang, "_CONS", dict(seeded))
    monkeypatch.setattr(slang, "_THREADS", {})
    monkeypatch.setattr(slang, "_FAILED_AT", {})
    # nor the German noun table (~20 MB)
    monkeypatch.setattr(nouns, "_CONS", {c: None for c in languages.PROFILES})


@pytest.fixture(autouse=True)
def no_mac_translator(monkeypatch):
    """With the macOS translator, sentences would come out differently per machine."""
    from app import apple_translate
    monkeypatch.setattr(apple_translate, "_supported_mac", lambda: False)


@pytest.fixture(autouse=True)
def no_media_probe(request, monkeypatch):
    """resolve() asks for one byte of the chosen file to detect a 403 (video
    blocked by country) and whether it is only served to the browser that did the
    extraction. The tests use made-up URLs: without this, each one would make a
    real request. Those testing the check itself carry
    @pytest.mark.real_probe."""
    if request.node.get_closest_marker("real_probe"):
        return
    from app import stream
    monkeypatch.setattr(stream, "_forbidden", lambda url: False)
    monkeypatch.setattr(stream, "_agent_bound", lambda url, headers: False)


@pytest.fixture(autouse=True)
def fresh_youtube_client(monkeypatch):
    """The YouTube client that "worked" is remembered between calls: one test
    mustn't change the order of attempts for the next."""
    from app import ytdlp
    monkeypatch.setattr(ytdlp, "_yt_good", 0)


@pytest.fixture(autouse=True)
def isolated_downloads(monkeypatch, tmp_path):
    """The text import tests used to write their .txt files into the user's real
    downloads folder (@ihonomic saw it in PR #16: there were hundreds)."""
    from app import config
    d = tmp_path / "downloads"
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(config, "DL_DIR", d)


@pytest.fixture(autouse=True)
def isolated_spacy_models(monkeypatch, tmp_path):
    """The spaCy models the app downloads live in its data folder: tests don't load
    the user's, don't write there and don't go out to GitHub (port 9 refuses the
    connection at once)."""
    from app import config
    monkeypatch.setattr(config, "SPACY_DIR", tmp_path / "spacy")
    monkeypatch.setattr(config, "SPACY_COMPAT_URL", "http://127.0.0.1:9/compatibility.json")
    monkeypatch.setattr(config, "SPACY_DOWNLOAD_URL", "http://127.0.0.1:9/download")

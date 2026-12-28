"""The spaCy models live in the app's data folder, not in the venv.

Up to v1.41 they were packages that `spacy.cli.download` installed with pip into
the venv, outside pyproject.toml and uv.lock: `uv sync` (exact by default)
deleted them and recreating the venv lost them. The app carried on with the
regex tokenizer without saying anything, and cards came out with no part of
speech («demà», «adeu»). The download button didn't restore them either: uv's
venv doesn't ship pip.
"""
import json
import subprocess
import sys
import threading
import time
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib import metadata
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, failures, nlp, spacy_models, update

NAME = "ca_core_news_sm"          # the model for Catalan, the default language


@pytest.fixture
def spacy_dir(monkeypatch):
    """The app's model folder (conftest puts it in tmp_path), with nothing loaded
    by other tests and without the package that the venv of whoever runs the
    tests may have installed: with None in sys.modules, find_spec() doesn't
    see it."""
    monkeypatch.setattr(nlp, "_NLPS", {})
    monkeypatch.setitem(sys.modules, NAME, None)
    return config.SPACY_DIR


def _pipeline(path, **meta):
    """A real spaCy pipeline, blank: no weights to download."""
    import spacy
    path.parent.mkdir(parents=True, exist_ok=True)
    spacy.blank("ca").to_disk(path)
    m = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    m.update({"name": "core_news_sm", "version": "3.8.0", **meta})
    (path / "meta.json").write_text(json.dumps(m), encoding="utf-8")
    return path


def _status(tmp_path) -> bool:
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app).get("/api/setup-status").json()["checks"]["spacy"]


@pytest.fixture
def installed_package(tmp_path, monkeypatch):
    """The model as a package installed in the venv: that is how the Docker image
    ships it, and how `spacy download` left it in old installations."""
    site = tmp_path / "site"
    (site / NAME).mkdir(parents=True)
    (site / NAME / "__init__.py").write_text(
        "def load(**overrides):\n"
        "    import spacy\n"
        "    nlp = spacy.blank('ca')\n"
        "    nlp.meta['version'] = 'paquete'\n"
        "    return nlp\n", encoding="utf-8")
    dist = site / f"{NAME}-3.8.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {NAME}\nVersion: 3.8.0\n", encoding="utf-8")
    monkeypatch.delitem(sys.modules, NAME, raising=False)    # spacy_dir was covering it
    monkeypatch.syspath_prepend(str(site))
    yield
    sys.modules.pop(NAME, None)


# ---------- where the model is looked for ----------

def test_setup_status_sees_the_model_in_the_app_data_dir(spacy_dir, tmp_path):
    assert _status(tmp_path) is False
    _pipeline(spacy_dir / NAME)
    assert _status(tmp_path) is True


def test_the_tokenizer_loads_the_model_from_the_app_data_dir(spacy_dir):
    _pipeline(spacy_dir / NAME, version="3.8.0")
    model = nlp._spacy()
    assert model is not None
    assert (model.lang, model.meta["version"]) == ("ca", "3.8.0")


def test_an_installed_package_still_works(spacy_dir, tmp_path, installed_package):
    assert _status(tmp_path) is True
    assert nlp._spacy().meta["version"] == "paquete"


def test_a_model_for_another_spacy_version_does_not_count(spacy_dir, tmp_path):
    """Outside the venv, the model is no longer renewed along with spaCy: if the
    lock raises the spaCy version, the copy in the data folder is left behind
    and the setup assistant has to ask to download it again."""
    _pipeline(spacy_dir / NAME, spacy_version=">=3.0.0,<3.1.0")
    assert _status(tmp_path) is False
    assert nlp._spacy() is None


@pytest.mark.parametrize(("requirements", "ready"), [
    (["lm-test-no-such-package>=1.0"], False),   # not in the venv
    (["packaging>=1000"], False),                # it's there, but it's old
    (["packaging>=20"], True),
])
def test_a_model_counts_only_with_the_packages_it_needs(spacy_dir, tmp_path,
                                                        requirements, ready):
    """Japanese needs sudachipy; Chinese, spacy-pkuseg; Russian, pymorphy3.
    Without them spacy.load() fails, so the model isn't ready."""
    _pipeline(spacy_dir / NAME, requirements=requirements)
    assert _status(tmp_path) is ready
    assert (nlp._spacy() is not None) is ready


@pytest.fixture
def no_warnings():
    failures.reset()
    yield
    failures.reset()


def test_without_a_model_the_app_says_it_is_degraded(spacy_dir, no_warnings):
    """Without a model, the app tokenized with the regex for a month without anyone
    noticing. It still degrades the same way, but now the "working partially"
    notice says so."""
    assert nlp._spacy() is None
    assert any(NAME in m for m in failures.active())


# ---------- the setup assistant's download ----------

class _Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        self.server.seen.append(self.path)


@pytest.fixture
def github(tmp_path, monkeypatch):
    """A fake explosion/spacy-models, on 127.0.0.1: the compatibility table and
    the wheels. `seen` records what was requested."""
    www = tmp_path / "www"
    www.mkdir()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Handler, directory=str(www)))
    srv.seen = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setattr(config, "SPACY_COMPAT_URL", base + "/compatibility.json")
    monkeypatch.setattr(config, "SPACY_DOWNLOAD_URL", base + "/download")
    yield SimpleNamespace(www=www, seen=srv.seen)
    srv.shutdown()
    srv.server_close()


def _wheel(dest, pipe, version, extra=None):
    """As explosion/spacy-models publishes them: the pipeline goes in
    <name>/<name>-<version>/, inside the Python package that wraps it."""
    with zipfile.ZipFile(dest, "w") as z:
        z.writestr(f"{NAME}/__init__.py", "")
        z.writestr(f"{NAME}/meta.json", (pipe / "meta.json").read_text(encoding="utf-8"))
        for f in sorted(pipe.rglob("*")):
            if f.is_file():
                z.write(f, f"{NAME}/{NAME}-{version}/{f.relative_to(pipe).as_posix()}")
        z.writestr(f"{NAME}-{version}.dist-info/METADATA",
                   f"Metadata-Version: 2.1\nName: {NAME}\nVersion: {version}\n")
        for arcname, data in (extra or {}).items():
            z.writestr(arcname, data)


def _publish(github, pipe, version="3.8.0", extra=None):
    """Publishes the wheel and announces it for the installed spaCy. The table has
    another version for another spaCy, which has no wheel: choosing it would be
    a 404."""
    minor = ".".join(metadata.version("spacy").split(".")[:2])
    (github.www / "compatibility.json").write_text(json.dumps({"spacy": {
        "2.3": {NAME: ["2.3.0"]}, minor: {NAME: [version]}}}), encoding="utf-8")
    d = github.www / "download" / f"{NAME}-{version}"
    d.mkdir(parents=True)
    _wheel(d / f"{NAME}-{version}-py3-none-any.whl", pipe, version, extra)


def _run_setup(tmp_path):
    """The assistant's "Download" job, with the other downloads left out."""
    main.CON = main.db.connect(tmp_path / "t.db")
    c = TestClient(main.app)
    with patch("app.main.translate.is_downloaded", return_value=True), \
         patch("app.main._dict"), \
         patch("app.main.forms.lookup", return_value=[]), \
         patch("app.main.wikdict.lookup", return_value=[]), \
         patch("app.main.piper_tts.is_downloaded", return_value=True), \
         patch("spacy.cli.download", side_effect=AssertionError("pip ya no instala modelos")):
        jid = c.post("/api/setup/download").json()["job_id"]
        t0 = time.time()
        while main.jobs.get(jid)["status"] not in ("done", "error"):
            assert time.time() - t0 < 60, "el job no termina"
            time.sleep(0.05)
    assert main.jobs.get(jid)["status"] == "done", main.jobs.get(jid).get("message")
    return c


def test_setup_downloads_the_model_into_the_app_data_dir(spacy_dir, github, tmp_path):
    _publish(github, _pipeline(tmp_path / "pipe"))
    c = _run_setup(tmp_path)
    assert (spacy_dir / NAME / "config.cfg").is_file()
    assert c.get("/api/setup-status").json()["checks"]["spacy"] is True


def test_the_downloaded_model_is_used_without_restarting(spacy_dir, github, tmp_path):
    assert nlp._spacy() is None          # it is recorded that there is no model
    _publish(github, _pipeline(tmp_path / "pipe"))
    _run_setup(tmp_path)
    assert nlp._spacy() is not None


def test_setup_does_not_download_a_model_it_already_has(spacy_dir, github, tmp_path):
    _pipeline(spacy_dir / NAME)
    _run_setup(tmp_path)
    assert github.seen == []


def test_setup_replaces_a_model_left_behind_by_a_spacy_upgrade(spacy_dir, github, tmp_path):
    _pipeline(spacy_dir / NAME, version="3.0.0", spacy_version=">=3.0.0,<3.1.0")
    _publish(github, _pipeline(tmp_path / "pipe", version="3.8.0"))
    c = _run_setup(tmp_path)
    meta = json.loads((spacy_dir / NAME / "meta.json").read_text(encoding="utf-8"))
    assert meta["version"] == "3.8.0"
    assert c.get("/api/setup-status").json()["checks"]["spacy"] is True


def test_a_broken_download_leaves_nothing_half_installed(spacy_dir, github, tmp_path):
    pipe = _pipeline(tmp_path / "pipe")
    (pipe / "config.cfg").unlink()               # a wheel without a whole pipeline
    _publish(github, pipe)
    c = _run_setup(tmp_path)
    assert not (spacy_dir / NAME).exists()
    assert [p.name for p in spacy_dir.iterdir()] == []   # nor temporary leftovers
    assert c.get("/api/setup-status").json()["checks"]["spacy"] is False


def test_a_wheel_cannot_write_outside_the_model_folder(spacy_dir, github, tmp_path):
    _publish(github, _pipeline(tmp_path / "pipe"),
             extra={f"{NAME}/{NAME}-3.8.0/../../escape.txt": "fuera"})
    _run_setup(tmp_path)
    assert list(tmp_path.rglob("escape.txt")) == []
    assert not (spacy_dir / NAME).exists()          # the whole wheel is rejected


# ---------- the packages Japanese, Chinese and Russian require ----------

def test_setup_installs_the_packages_the_model_needs(spacy_dir, github, tmp_path,
                                                     monkeypatch):
    asked = []
    monkeypatch.setattr(spacy_models, "_pip_install", asked.append)
    _publish(github, _pipeline(tmp_path / "pipe", requirements=[
        "lm-test-no-such-package>=1.0", "packaging>=20"]))
    c = _run_setup(tmp_path)
    assert asked == [["lm-test-no-such-package>=1.0"]]     # only what's missing
    # it didn't get installed: the assistant keeps asking for it
    assert c.get("/api/setup-status").json()["checks"]["spacy"] is False


def test_after_uv_sync_only_the_missing_packages_come_back(spacy_dir, github, tmp_path,
                                                          monkeypatch):
    """An exact `uv sync` removes sudachipy from the venv, but the model is still in
    the data folder: the package is reinstalled and the model isn't downloaded
    again."""
    asked = []
    monkeypatch.setattr(spacy_models, "_pip_install", asked.append)
    _pipeline(spacy_dir / NAME, requirements=["lm-test-no-such-package>=1.0"])
    _run_setup(tmp_path)
    assert asked == [["lm-test-no-such-package>=1.0"]]
    assert github.seen == []


@pytest.mark.parametrize(("uv", "cmd"), [
    # uv's venv doesn't ship pip, and opened with a double click the app doesn't have uv
    # on the PATH: `spacy download` found nothing to install with
    ("/home/u/.local/bin/uv",
     ["/home/u/.local/bin/uv", "pip", "install", "--python", sys.executable]),
    (None, [sys.executable, "-m", "pip", "install"]),
])
def test_packages_go_into_the_venv_running_the_app(monkeypatch, uv, cmd):
    monkeypatch.setattr(update, "_uv", lambda: uv)
    seen = []

    def fake_run(c, **k):
        seen.append(c)
        return subprocess.CompletedProcess(c, 0, "", "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    spacy_models._pip_install(["sudachipy>=0.5.2,!=0.6.1"])
    assert seen == [cmd + ["sudachipy>=0.5.2,!=0.6.1"]]


def test_a_failed_package_install_is_an_error(monkeypatch):
    monkeypatch.setattr(update, "_uv", lambda: "uv")
    monkeypatch.setattr(subprocess, "run", lambda c, **k: subprocess.CompletedProcess(
        c, 1, "", "× No solution found when resolving dependencies"))
    with pytest.raises(RuntimeError, match="No solution found"):
        spacy_models._pip_install(["sudachipy>=0.5.2,!=0.6.1"])

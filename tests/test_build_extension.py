"""scripts/build_extension.py: the package uploaded to the Chrome Web Store."""
import importlib.util
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "build_extension", ROOT / "scripts" / "build_extension.py")
be = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(be)

EMPTY = {"url": "", "version": "", "fingerprint": ""}


def _edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def _edit_manifest(d: Path, **kv) -> None:
    _edit_json(d / "manifest.json", lambda m: m.update(kv))


def _edit_locale(d: Path, lang: str, **messages) -> None:
    _edit_json(d / "_locales" / lang / "messages.json",
               lambda m: [m[k].update(message=v) for k, v in messages.items()])


def _extra_script(d: Path) -> None:
    (d / "extra.js").write_text("", encoding="utf-8")
    p = d / "options.html"
    p.write_text(p.read_text(encoding="utf-8") + '<script src="extra.js"></script>',
                 encoding="utf-8")


CASES = [
    (lambda d: _edit_manifest(d, version="0.0.1"), "0.0.1"),
    (lambda d: _edit_manifest(d, key="abc"), "key"),
    (lambda d: _edit_manifest(d, update_url="https://x"), "update_url"),
    (lambda d: _edit_manifest(d, manifest_version=2), "MV3"),
    (_extra_script, "extra.js"),
    (lambda d: _edit_manifest(d, options_page="otra.html"), "otra.html"),
    (lambda d: _edit_manifest(d, name="__MSG_nope__"), "nope"),
    (lambda d: _edit_locale(d, "es", description="x" * 133), "description"),
    (lambda d: (d / "page.js").unlink(), "page.js"),
    (lambda d: (d / "manifest.json").write_text("{", encoding="utf-8"), "JSON"),
]


def test_the_real_extension_has_no_problems():
    assert be.problems() == []


@pytest.mark.parametrize("mutate,needle", CASES)
def test_problems_name_what_is_wrong(tmp_path, mutate, needle):
    d = tmp_path / "ext"
    shutil.copytree(be.EXT, d)
    mutate(d)
    probs = be.problems(d, be.app_version())
    assert probs and any(needle in p for p in probs), probs


def test_zip_holds_exactly_the_list():
    z = zipfile.ZipFile(io.BytesIO(be.zip_bytes(be.read_files())))
    assert sorted(z.namelist()) == sorted(be.FILES) and "manifest.json" in z.namelist()
    assert all(i.date_time == (1980, 1, 1, 0, 0, 0) and i.external_attr >> 16 == 0o100644
               for i in z.infolist())


def test_two_builds_give_the_same_bytes():
    assert be.zip_bytes(be.read_files()) == be.zip_bytes(be.read_files())


def test_fingerprint_ignores_only_the_version():
    f = be.read_files()
    fp = be.fingerprint(f)
    m = json.loads(f["manifest.json"])
    m["version"] = "9.9.9"
    assert be.fingerprint({**f, "manifest.json": json.dumps(m).encode()}) == fp
    assert be.fingerprint({**f, "page.js": f["page.js"] + b"\n"}) != fp
    renamed = {**{k: v for k, v in f.items() if k != "page.js"}, "page2.js": f["page.js"]}
    assert be.fingerprint(renamed) != fp


def test_store_rule_6():
    store = {"url": "u", "version": "1.45.0", "fingerprint": "aaa"}
    assert be.store_problem("1.45.0", "aaa", store) is None
    assert be.store_problem("1.46.0", "bbb", store) is None
    assert "1.45.0" in be.store_problem("1.45.0", "bbb", store)
    assert be.store_problem("1.45.0", "bbb", EMPTY) is None
    assert be.version_key("1.10.0") > be.version_key("1.9.3")


def test_needs_upload():
    assert be.needs_upload("x", EMPTY)
    assert not be.needs_upload("x", {**EMPTY, "version": "1.45.0", "fingerprint": "x"})
    assert be.needs_upload("y", {**EMPTY, "version": "1.45.0", "fingerprint": "x"})


def test_store_info_reads_config_without_importing(tmp_path):
    p = tmp_path / "config.py"
    p.write_text('import nope\nEXTENSION_STORE_URL = "u"\n'
                 'EXTENSION_STORE_VERSION = "1.2.3"\nEXTENSION_STORE_FINGERPRINT = "f"\n', encoding="utf-8")
    assert be.store_info(p) == {"url": "u", "version": "1.2.3", "fingerprint": "f"}


def test_cli_builds_the_zip(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(be, "DIST", tmp_path)
    assert be.main([]) == 0
    out = capsys.readouterr().out
    assert (tmp_path / f"linguaminer-extension-{be.app_version()}.zip").is_file()
    assert "sha256" in out and be.fingerprint(be.read_files()) in out


def test_cli_changed_writes_github_output(tmp_path, monkeypatch):
    out = tmp_path / "gh"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert be.main(["--changed"]) == 0
    lines = dict(line.split("=", 1) for line in out.read_text(encoding="utf-8").splitlines())
    assert lines["version"] == be.app_version()
    assert lines["changed"] in ("true", "false") and len(lines["fingerprint"]) == 64


def test_cli_stops_on_a_problem(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(be, "DIST", tmp_path)
    monkeypatch.setattr(be, "problems", lambda: ["falta page.js"])
    assert be.main([]) == 2 and "falta page.js" in capsys.readouterr().out
    assert not list(tmp_path.glob("*.zip"))


def test_extension_files_keep_lf():
    assert "extension/** text=auto eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")

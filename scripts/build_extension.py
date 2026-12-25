#!/usr/bin/env python3
"""The extension package for the Chrome Web Store.

    python scripts/build_extension.py             # dist/linguaminer-extension-<version>.zip
    python scripts/build_extension.py --changed   # changed since the store version?

It uses only the standard library: GitHub runs it too
(.github/workflows/extension-zip.yml).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import os
import re
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
DIST = ROOT / "dist"

# what goes in the package, and nothing else
FILES = (
    "manifest.json",
    "_locales/en/messages.json", "_locales/es/messages.json",
    "background.js", "content.js", "page.js", "page-subs.js",
    "record.js", "recorder.html", "recorder.js", "webp.js",
    "overlay.html", "overlay.js", "options.html", "options.js",
    "icons/16.png", "icons/48.png", "icons/128.png",
)
# The sites the store package asks for. The folder may have more (the ones being
# tried out): they are removed from the manifest on packaging, along with their
# files. It was decided to start with Netflix only (24 Dec 2026).
STORE_SITES = ("https://www.netflix.com/*",)
# What only going over any other page needs (web-video.js, web-site.js): the store
# package doesn't do it, and doesn't ask for it.
FOLDER_ONLY = ("optional_host_permissions", "cross_origin_embedder_policy")
FOLDER_PERMISSIONS = ("activeTab", "scripting")
LIMITS = {"name": 75, "short_name": 12, "description": 132}     # the store ones
_MSG = re.compile(r"__MSG_(\w+)__")


def app_version(root: Path = ROOT) -> str:
    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def store_manifest(man: dict) -> dict:
    """The manifest with only the sites in STORE_SITES, and what they need."""
    out = {k: v for k, v in json.loads(json.dumps(man)).items() if k not in FOLDER_ONLY}
    if "permissions" in out:
        out["permissions"] = [p for p in out["permissions"] if p not in FOLDER_PERMISSIONS]
    for key in ("content_scripts", "web_accessible_resources"):
        for item in out.get(key, []):
            item["matches"] = [u for u in item.get("matches", []) if u in STORE_SITES]
        if key in out:
            out[key] = [item for item in out[key] if item["matches"]]
    return out


def read_files(ext: Path = EXT) -> dict[str, bytes]:
    files = {name: (ext / name).read_bytes() for name in FILES}
    man = json.loads(files["manifest.json"])
    if store_manifest(man) != man:
        files["manifest.json"] = (json.dumps(store_manifest(man), indent=2, ensure_ascii=False)
                                  + "\n").encode()
    return files


def _named_by(manifest: dict) -> list[str]:
    """The files the manifest names."""
    out = [manifest.get("background", {}).get("service_worker"), manifest.get("options_page")]
    out += manifest.get("icons", {}).values()
    out += manifest.get("action", {}).get("default_icon", {}).values()
    for c in manifest.get("content_scripts", []):
        out += c.get("js", []) + c.get("css", [])
    for r in manifest.get("web_accessible_resources", []):
        out += r.get("resources", [])
    return [n for n in out if n]


def problems(ext: Path = EXT, version: str | None = None) -> list[str]:
    """What prevents packaging it. Empty if it is fine."""
    version = version or app_version()
    out = [f"{name} is missing" for name in FILES if not (ext / name).is_file()]
    if out:
        return out
    try:
        man = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
        locales = {p.parent.name: json.loads(p.read_text(encoding="utf-8"))
                   for p in sorted(ext.glob("_locales/*/messages.json"))}
    except ValueError as e:
        return [f"a file is not valid JSON: {e}"]

    if man.get("manifest_version") != 3:
        out.append("the manifest has to be MV3")
    if man.get("version") != version:
        out.append(f"the manifest says {man.get('version')} and the app is {version}")
    out += [f"the manifest has '{k}': the store adds it itself"
            for k in ("key", "update_url") if k in man]
    out += [f"the manifest names {n}, which is not in the package"
            for n in _named_by(store_manifest(man)) if n not in FILES]
    for page in ("overlay.html", "options.html"):
        html = (ext / page).read_text(encoding="utf-8")
        out += [f"{page} loads {src}, which is not in the package"
                for src in re.findall(r'<script[^>]*\ssrc="([^"]+)"', html) if src not in FILES]

    keys = set(_MSG.findall(json.dumps(man)))
    for lang, messages in locales.items():
        missing = sorted(keys - set(messages))
        out += [f"the text '{k}' is missing in _locales/{lang}" for k in missing]
        if missing:
            continue
        for field, limit in LIMITS.items():
            text = _MSG.sub(lambda m, t=messages: t[m[1]]["message"], man.get(field, ""))
            if not text or len(text) > limit:
                out.append(f"'{field}' in {lang} is {len(text)} long (maximum {limit})")
    return out


def fingerprint(files: dict[str, bytes]) -> str:
    """The fingerprint: the same files give the same one, even if the number changes."""
    h = hashlib.sha256()
    for name in sorted(files):
        data = files[name]
        if name == "manifest.json":
            m = json.loads(data)
            m.pop("version", None)
            data = json.dumps(m, sort_keys=True, ensure_ascii=False).encode()
        h.update(name.encode() + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()


def zip_bytes(files: dict[str, bytes]) -> bytes:
    """Fixed order, date and permissions: the same files give the same bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3                  # otherwise Windows sets its own
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, files[name])
    return buf.getvalue()


def store_info(config_py: Path = ROOT / "app" / "config.py") -> dict[str, str]:
    """What the store already published, read from app/config.py without importing the app."""
    found = {}
    for node in ast.parse(config_py.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.startswith("EXTENSION_STORE_"):
                found[name.removeprefix("EXTENSION_STORE_").lower()] = ast.literal_eval(node.value)
    return {k: found[k] for k in ("url", "version", "fingerprint")}


def version_key(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in v.split("."))


def needs_upload(fp: str, store: dict[str, str]) -> bool:
    return not store["version"] or fp != store["fingerprint"]


def store_problem(manifest_version: str, fp: str, store: dict[str, str]) -> str | None:
    """Rule 6: a number the store published always means the same files."""
    v = store["version"]
    if v and fp != store["fingerprint"] and version_key(manifest_version) <= version_key(v):
        return (f"the extension changed since {v}, the one in the store, with the same number: raise "
                "the version (see \"The extension and the Chrome store\" in CONTRIBUTING.md)")
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The extension package for the Chrome Web Store.")
    ap.add_argument("--changed", action="store_true",
                    help="say whether it changed since the store version, without packaging")
    args = ap.parse_args(argv)

    probs = problems()
    if probs:
        print("\n".join(probs))
        return 2
    files, version = read_files(), app_version()
    fp = fingerprint(files)

    if not args.changed:
        DIST.mkdir(exist_ok=True)
        data = zip_bytes(files)
        path = DIST / f"linguaminer-extension-{version}.zip"
        path.write_bytes(data)
        print(f"{path}\n{len(data) / 1024:.0f} KB\nsha256 {hashlib.sha256(data).hexdigest()}\nfingerprint {fp}")
        return 0

    store = store_info()
    problem = store_problem(version, fp, store)
    if problem:
        print(problem)
        return 2
    changed = needs_upload(fp, store)
    if not store["version"]:
        print("no version in the store yet")
    elif changed:
        print(f"changed since {store['version']}, the one in the store: {version} has to be uploaded")
    else:
        print(f"no changes since {store['version']}, the one in the store: nothing to upload")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"changed={str(changed).lower()}\nversion={version}\nfingerprint={fp}\n")
    return 0


if __name__ == "__main__":
    # the Windows console is not always UTF-8, and the messages have accents
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

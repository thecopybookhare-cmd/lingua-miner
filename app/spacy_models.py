"""The spaCy models, in the app's data folder and not in the venv.

They used to be Python packages that `spacy.cli.download` installed into the
venv with pip. They aren't in pyproject.toml or uv.lock, so `uv sync` (exact by
default) uninstalled them and recreating the venv lost them. And the download
button didn't bring them back: the uv venv doesn't ship pip, and
`spacy download` only tries uv if it is on the PATH, which it isn't when the app
is opened with a double click. The app carried on with the regex tokeniser
without saying so: approximate lemmas and no part of speech.

Now each model is a folder APP_DIR/models/spacy/<nombre>, taken from the same
wheel that `spacy download` fetches, and loaded with spacy.load(path). A package
installed in the venv (the Docker image ships them inside) still counts, behind
the app's copy. The only things that still go into the venv are the packages
some models require (Japanese, Chinese, Russian).
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from importlib import metadata
from pathlib import Path

from . import config, failures, languages


def _meta(d: Path) -> dict | None:
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def _fits_spacy(spec: str | None) -> bool:
    """Does the model work with the installed spaCy? The same check spaCy makes
    when loading it (it only warns), without importing spaCy: the wizard asks
    when the app opens and spaCy takes seconds to import."""
    if not spec:
        return True
    from packaging.specifiers import InvalidSpecifier, SpecifierSet
    try:
        return SpecifierSet(spec).contains(metadata.version("spacy"), prereleases=True)
    except (InvalidSpecifier, metadata.PackageNotFoundError):
        return False


def local_model(name: str) -> Path | None:
    """The model's folder in the data folder, if it is complete and is for this
    spaCy. Outside the venv the model no longer gets renewed along with spaCy:
    when the lock bumps its version, the old copy stops counting and the wizard
    asks to download it again."""
    d = config.SPACY_DIR / name
    meta = _meta(d)
    if meta is None or not (d / "config.cfg").is_file():
        return None
    return d if _fits_spacy(meta.get("spacy_version")) else None


def missing_requirements(d: Path) -> list[str]:
    """The packages the model requires (its meta.json) that aren't in the venv.

    Japanese needs sudachipy; Chinese, spacy-pkuseg; Russian, pymorphy3.
    Without them spacy.load() fails."""
    from packaging.requirements import InvalidRequirement, Requirement
    out = []
    for req in (_meta(d) or {}).get("requirements") or []:
        try:
            r = Requirement(req)
            ok = ((r.marker is not None and not r.marker.evaluate())
                  or r.specifier.contains(metadata.version(r.name), prereleases=True))
        except (InvalidRequirement, metadata.PackageNotFoundError):
            ok = False
        if not ok:
            out.append(req)
    return out


def candidates(name: str) -> list:
    """What spacy.load() can load for this model, in order."""
    out: list = []
    d = local_model(name)
    if d is not None and not missing_requirements(d):
        out.append(d)
    if importlib.util.find_spec(name) is not None:
        out.append(name)
    return out


def available(name: str) -> bool:
    return bool(candidates(name))


def load(name: str, **kwargs):
    """The spaCy pipeline, or None if there is none that loads. The app then
    carries on with the regex tokeniser, but no longer silently: that is how a
    month went by without anyone noticing the model was missing."""
    error = None
    for target in candidates(name):
        try:
            import spacy
            return spacy.load(target, **kwargs)
        except Exception as e:                  # noqa: BLE001 — se prueba el siguiente
            error = e
    failures.warn_once(f"spacy-{name}", f"sin modelo de spaCy ({name}): las palabras "
                       "van sin categoría gramatical y con lemas aproximados", error,
                       say=["deg.no_model", languages.active_code()])
    return None


def install(name: str) -> Path:
    """Gets the model ready: in the data folder (if it wasn't already) and with
    the packages it requires installed in the venv."""
    d = local_model(name)
    if d is None:
        d = _download(name)
    missing = missing_requirements(d)
    if missing:
        _pip_install(missing)
    return d


def _pip_install(reqs: list[str]) -> None:
    """Installs into the venv that runs the app the packages a model requires.

    These do go into the venv (they carry compiled code), so an exact `uv sync`
    may remove them; the wizard will see it and ask for the model again. With uv
    even if it isn't on the PATH: the uv venv doesn't ship pip."""
    from . import update
    uv = update._uv()
    cmd = ([uv, "pip", "install", "--python", sys.executable] if uv
           else [sys.executable, "-m", "pip", "install"])
    r = subprocess.run(cmd + reqs, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    importlib.invalidate_caches()        # so that import and metadata see what's new


def _compatible_version(name: str) -> str:
    """The model version for the installed spaCy, according to the compatibility
    table of explosion/spacy-models (the one `spacy download` looks at)."""
    import requests
    from packaging.version import Version
    v = Version(metadata.version("spacy"))
    key = str(v) if v.is_prerelease else f"{v.major}.{v.minor}"
    r = requests.get(config.SPACY_COMPAT_URL, timeout=30)
    r.raise_for_status()
    versions = r.json().get("spacy", {}).get(key, {}).get(name)
    if not versions:
        raise RuntimeError(f"no hay {name} para spaCy {v}")
    return versions[0]


def _download(name: str) -> Path:
    """Downloads the model's wheel and takes the pipeline folder out of it, which
    sits at <nombre>/<nombre>-<versión>/. The rest of the wheel (the Python
    package that wraps it) isn't needed for spacy.load(path)."""
    import requests
    version = _compatible_version(name)
    url = f"{config.SPACY_DOWNLOAD_URL}/{name}-{version}/{name}-{version}-py3-none-any.whl"
    root = config.SPACY_DIR
    root.mkdir(parents=True, exist_ok=True)
    # Everything is prepared in a temporary folder next to the final one, and only
    # a whole pipeline is moved into place, with a rename: a network drop or an
    # odd wheel can't leave a half model that looks like a good one.
    with tempfile.TemporaryDirectory(dir=root, prefix=f".{name}-",
                                     ignore_cleanup_errors=True) as td:
        whl = Path(td) / "model.whl"
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(whl, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
        new = Path(td) / name
        _extract(whl, f"{name}/{name}-{version}/", new)
        if _meta(new) is None or not (new / "config.cfg").is_file():
            raise RuntimeError(f"la rueda de {name} {version} no trae un pipeline de spaCy")
        dest = root / name
        old = Path(td) / "old"
        if dest.exists():
            dest.rename(old)        # the one for another spaCy: deleted with the temporary folder
        try:
            new.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise
    return dest


def _extract(whl: Path, prefix: str, dest: Path) -> None:
    """The wheel's files under `prefix`, into `dest`. A path that would escape
    `dest` ("../", absolute) invalidates the whole wheel."""
    inside = dest.resolve()
    with zipfile.ZipFile(whl) as z:
        for m in z.infolist():
            if m.is_dir() or not m.filename.startswith(prefix):
                continue
            out = dest / m.filename[len(prefix):]
            if not out.resolve().is_relative_to(inside):
                raise RuntimeError(f"la rueda trae una ruta fuera del modelo: {m.filename}")
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(out, "wb") as f:
                shutil.copyfileobj(src, f)

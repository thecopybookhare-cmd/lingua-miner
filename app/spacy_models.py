"""Los modelos de spaCy, en la carpeta de datos de la app y no en el venv.

Antes eran paquetes de Python que `spacy.cli.download` instalaba con pip en el
venv. No están en pyproject.toml ni en uv.lock, así que `uv sync` (exacto por
defecto) los desinstalaba y recrear el venv los perdía. Y el botón de descarga
no los reponía: el venv de uv no trae pip, y `spacy download` solo prueba con
uv si está en el PATH, que no lo está al abrir la app con doble clic. La app
seguía con el tokenizador regex sin avisar: lemas aproximados y sin categoría
gramatical.

Ahora cada modelo es una carpeta APP_DIR/models/spacy/<nombre>, sacada de la
misma rueda que baja `spacy download`, que se carga con spacy.load(ruta). Un
paquete instalado en el venv (la imagen de Docker los trae dentro) sigue
valiendo, detrás de la copia de la app. Lo único que sigue yendo al venv son
los paquetes que piden algunos modelos (japonés, chino, ruso).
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

from . import config, failures


def _meta(d: Path) -> dict | None:
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def _fits_spacy(spec: str | None) -> bool:
    """¿Vale el modelo para el spaCy instalado? Lo que comprueba spaCy al
    cargarlo (solo avisa), sin importar spaCy: el asistente lo pregunta al
    abrir la app y spaCy tarda segundos en importarse."""
    if not spec:
        return True
    from packaging.specifiers import InvalidSpecifier, SpecifierSet
    try:
        return SpecifierSet(spec).contains(metadata.version("spacy"), prereleases=True)
    except (InvalidSpecifier, metadata.PackageNotFoundError):
        return False


def local_model(name: str) -> Path | None:
    """La carpeta del modelo en la carpeta de datos, si está entera y es para
    este spaCy. Fuera del venv el modelo ya no se renueva con spaCy: cuando
    el lock lo sube de versión, la copia vieja deja de contar y el asistente
    pide bajarla otra vez."""
    d = config.SPACY_DIR / name
    meta = _meta(d)
    if meta is None or not (d / "config.cfg").is_file():
        return None
    return d if _fits_spacy(meta.get("spacy_version")) else None


def missing_requirements(d: Path) -> list[str]:
    """Los paquetes que pide el modelo (su meta.json) y no están en el venv.

    El japonés necesita sudachipy; el chino, spacy-pkuseg; el ruso,
    pymorphy3. Sin ellos spacy.load() falla."""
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
    """Lo que spacy.load() puede cargar para este modelo, por orden."""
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
    """El pipeline de spaCy, o None si no hay ninguno que cargue. La app sigue
    entonces con el tokenizador regex, pero ya no en silencio: así pasó un mes
    sin que nadie notara que faltaba el modelo."""
    error = None
    for target in candidates(name):
        try:
            import spacy
            return spacy.load(target, **kwargs)
        except Exception as e:                  # noqa: BLE001 — se prueba el siguiente
            error = e
    failures.warn_once(f"spacy-{name}", f"sin modelo de spaCy ({name}): las palabras "
                       "van sin categoría gramatical y con lemas aproximados", error)
    return None


def install(name: str) -> Path:
    """Deja el modelo listo: en la carpeta de datos (si no estaba ya) y con
    los paquetes que pida instalados en el venv."""
    d = local_model(name)
    if d is None:
        d = _download(name)
    missing = missing_requirements(d)
    if missing:
        _pip_install(missing)
    return d


def _pip_install(reqs: list[str]) -> None:
    """Instala en el venv que corre la app los paquetes que pide un modelo.

    Estos sí van al venv (llevan código compilado), así que `uv sync` exacto
    puede quitarlos; el asistente lo verá y volverá a pedir el modelo. Con uv
    aunque no esté en el PATH: el venv de uv no trae pip."""
    from . import update
    uv = update._uv()
    cmd = ([uv, "pip", "install", "--python", sys.executable] if uv
           else [sys.executable, "-m", "pip", "install"])
    r = subprocess.run(cmd + reqs, capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    importlib.invalidate_caches()        # que import y metadata vean lo nuevo


def _compatible_version(name: str) -> str:
    """La versión del modelo para el spaCy instalado, según la tabla de
    compatibilidad de explosion/spacy-models (la que mira `spacy download`)."""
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
    """Baja la rueda del modelo y saca de ella la carpeta del pipeline, que
    va en <nombre>/<nombre>-<versión>/. El resto de la rueda (el paquete de
    Python que la envuelve) no hace falta para spacy.load(ruta)."""
    import requests
    version = _compatible_version(name)
    url = f"{config.SPACY_DOWNLOAD_URL}/{name}-{version}/{name}-{version}-py3-none-any.whl"
    root = config.SPACY_DIR
    root.mkdir(parents=True, exist_ok=True)
    # Todo se prepara en una carpeta temporal junto a la definitiva, y solo un
    # pipeline entero pasa a su sitio, con un rename: un corte de red o una
    # rueda rara no pueden dejar un modelo a medias que parezca bueno.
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
            dest.rename(old)        # el de otro spaCy: se borra con la temporal
        try:
            new.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise
    return dest


def _extract(whl: Path, prefix: str, dest: Path) -> None:
    """Los archivos de la rueda que cuelgan de `prefix`, en `dest`. Una ruta
    que se saldría de `dest` («../», absoluta) invalida la rueda entera."""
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

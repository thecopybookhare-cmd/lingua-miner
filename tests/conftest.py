import atexit
import os
import shutil
import tempfile
from pathlib import Path

import pytest


def _own_data_folder():
    """Una carpeta de datos nueva para esta tanda de pruebas, antes de que nada
    importe `app`: importar app.main abre la base, la migra y hace la copia del
    día, y así las pruebas llegaron a migrar la base real de quien las lanzaba.

    De la carpeta de siempre (o la de LINGUAMINER_DIR) solo se enlazan los
    modelos, para no volver a bajar cientos de MB en cada tanda."""
    given = os.environ.pop("LINGUAMINER_DIR", "") or os.environ.pop("CATALAMINER_DIR", "")
    os.environ.pop("CATALAMINER_DIR", None)
    d = Path(tempfile.mkdtemp(prefix="linguaminer-tests-")).resolve()
    os.environ["LINGUAMINER_DIR"] = str(d)
    from app import config
    models = (Path(given) if given else config.default_app_dir()) / "models"
    link = d / "models"
    if models.is_dir():
        shutil.rmtree(link, ignore_errors=True)    # la vacía que acaba de crear config
        try:
            link.symlink_to(models.resolve(), target_is_directory=True)
        except OSError:
            link.mkdir(exist_ok=True)   # Windows sin permiso para enlaces: se bajan

    def clean():
        if link.is_symlink():
            link.unlink()           # el enlace, nunca los modelos
        shutil.rmtree(d, ignore_errors=True)
    atexit.register(clean)


_own_data_folder()


@pytest.fixture(autouse=True)
def no_forms_download(monkeypatch):
    """Neutraliza el diccionario de formas por defecto: sin acceso a disco ni
    descarga. Los tests que lo necesiten sobrescriben _CON/_TRIED o mockean
    forms.lookup/known_exact/knows_lower explícitamente."""
    from app import forms
    monkeypatch.setattr(forms, "_CON", None)
    monkeypatch.setattr(forms, "_TRIED", True)
    monkeypatch.setattr(forms, "_LANG", "ca")


@pytest.fixture(autouse=True)
def no_real_anki(monkeypatch):
    """Ningún test habla con un Anki de verdad: en el Mac del usuario el suyo
    escucha en 8767, uno de los puertos que prueba la app. Las notas que
    pasan por /ankiconnect piden mazos y crean el del idioma; sin esto, una
    prueba que no simulara AnkiConnect podía tocar su colección. Las pruebas
    que simulan requests.post (o anki.invoke) siguen igual: su parche manda."""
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
    """Los tests nunca leen/escriben el settings.json real del usuario.
    Se parchea en config: main Y languages.active_code() la comparten."""
    from app import config
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    # ni la clave de DeepL de verdad: un test no gasta el cupo de nadie
    from app import deepl
    monkeypatch.setattr(config, "DEEPL_PATH", tmp_path / "deepl.json")
    monkeypatch.setattr(deepl, "_MEMO", {})
    monkeypatch.setattr(deepl, "_NO_PAIR", set())
    monkeypatch.setattr(deepl, "_BLOCK", {"until": 0.0, "why": ""})


@pytest.fixture(autouse=True)
def no_wikdict_download(monkeypatch):
    """Los tests nunca descargan el Wikcionario real.

    La caché va por (idioma, base) desde que hay glosas inglesas además de
    españolas; sembrarla con None para todas las combinaciones deja lookup()
    devolviendo [] sin tocar la red.
    """
    from app import languages, nouns, slang, wikdict
    seeded = {(c, b): None for c in languages.PROFILES for b in ("es", "en")}
    monkeypatch.setattr(wikdict, "_CONS", seeded)
    # el índice sin acentos se hace con las conexiones de _CONS: el de otro
    # test no puede quedarse
    monkeypatch.setattr(wikdict, "_FOLDS", {})
    monkeypatch.setattr(wikdict, "_WD", {})
    monkeypatch.setattr(wikdict, "_THREADS", {})
    monkeypatch.setattr(wikdict, "_FAILED_AT", {})
    # ni el diccionario de argot (59 MB)
    monkeypatch.setattr(slang, "_CONS", dict(seeded))
    monkeypatch.setattr(slang, "_THREADS", {})
    monkeypatch.setattr(slang, "_FAILED_AT", {})
    # ni la tabla de sustantivos alemanes (~20 MB)
    monkeypatch.setattr(nouns, "_CONS", {c: None for c in languages.PROFILES})


@pytest.fixture(autouse=True)
def no_mac_translator(monkeypatch):
    """Con el traductor de macOS, las frases saldrían distintas en cada equipo."""
    from app import apple_translate
    monkeypatch.setattr(apple_translate, "_supported_mac", lambda: False)


@pytest.fixture(autouse=True)
def no_media_probe(request, monkeypatch):
    """resolve() pide un byte del archivo elegido para detectar un 403 (vídeo
    bloqueado por país) y si solo se sirve al navegador de la extracción.
    Los tests usan URLs inventadas: sin esto, cada uno
    haría una petición de verdad. Los que prueban la comprobación en sí
    llevan @pytest.mark.real_probe."""
    if request.node.get_closest_marker("real_probe"):
        return
    from app import stream
    monkeypatch.setattr(stream, "_forbidden", lambda url: False)
    monkeypatch.setattr(stream, "_agent_bound", lambda url, headers: False)


@pytest.fixture(autouse=True)
def fresh_youtube_client(monkeypatch):
    """El cliente de YouTube que «funcionó» se recuerda entre llamadas: que
    un test no le cambie el orden de los intentos al siguiente."""
    from app import ytdlp
    monkeypatch.setattr(ytdlp, "_yt_good", 0)


@pytest.fixture(autouse=True)
def isolated_downloads(monkeypatch, tmp_path):
    """Los tests de importar texto escribían sus .txt en la carpeta real de
    descargas del usuario (lo vio @ihonomic en el PR #16: había cientos)."""
    from app import config
    d = tmp_path / "downloads"
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(config, "DL_DIR", d)


@pytest.fixture(autouse=True)
def isolated_spacy_models(monkeypatch, tmp_path):
    """Los modelos de spaCy que baja la app viven en su carpeta de datos: los
    tests no cargan los del usuario ni escriben allí, ni salen a GitHub (el
    puerto 9 rechaza la conexión al momento)."""
    from app import config
    monkeypatch.setattr(config, "SPACY_DIR", tmp_path / "spacy")
    monkeypatch.setattr(config, "SPACY_COMPAT_URL", "http://127.0.0.1:9/compatibility.json")
    monkeypatch.setattr(config, "SPACY_DOWNLOAD_URL", "http://127.0.0.1:9/download")

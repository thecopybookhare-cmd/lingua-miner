"""Los cuatro instaladores tienen que fallar ruidosamente.

Windows se quedó atrás sin que nadie lo notara: install.sh comprobaba que la
app arranca y install.ps1 no, así que un usuario de Windows con la instalación
a medias se llevaba la ventana en blanco igual. Y `$ErrorActionPreference =
"Stop"` no aborta cuando falla un programa externo — solo afecta a los cmdlets
— así que un `uv pip install` roto pasaba de largo y el script terminaba
diciendo "¡Listo!".
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SH = ["install.sh", "bootstrap.sh"]
PS = ["install.ps1", "bootstrap.ps1"]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", SH + PS)
def test_installer_exists_and_is_not_empty(name):
    assert len(read(name).strip()) > 200


@pytest.mark.parametrize("name", SH)
def test_shell_installers_abort_on_error(name):
    assert "set -euo pipefail" in read(name), f"{name} debe abortar al primer fallo"


@pytest.mark.parametrize("name", PS)
def test_powershell_installers_check_native_exit_codes(name):
    """$ErrorActionPreference no cubre los programas externos."""
    src = read(name)
    assert "$ErrorActionPreference" in src
    assert "$LASTEXITCODE" in src, (
        f"{name} llama a programas externos sin mirar su código de salida")


@pytest.mark.parametrize("name", ["install.sh", "install.ps1"])
def test_both_installers_verify_the_app_actually_starts(name):
    """La comprobación que convierte 'ventana en blanco tres días después' en
    'error aquí mismo con la traza delante'."""
    assert "from app.main import app" in read(name), (
        f"{name} no comprueba que la app arranque antes de darse por buena")


@pytest.mark.parametrize("name", ["install.sh", "install.ps1"])
def test_installers_point_at_the_issue_tracker_when_they_fail(name):
    assert "issues" in read(name), (
        f"{name} falla sin decir dónde reportarlo")


def test_powershell_scripts_are_balanced():
    """No hay pwsh en CI para validarlos; al menos que no estén rotos."""
    import re
    pares = {"{": "}", "(": ")", "[": "]"}
    for name in PS:
        limpio = "\n".join(re.sub(r"#.*$", "", ln) for ln in read(name).splitlines())
        pila, en_str = [], None
        for c in limpio:
            if en_str:
                if c == en_str:
                    en_str = None
            elif c in "\"'":
                en_str = c
            elif c in pares:
                pila.append(c)
            elif c in pares.values():
                assert pila and pares[pila.pop()] == c, f"{name}: desbalance"
        assert not pila, f"{name}: {len(pila)} sin cerrar"
        assert en_str is None, f"{name}: comilla sin cerrar"


# ── Windows: nada que se comporte como un troyano ──
# Defender marcó el instalador de doble clic como troyano en un PC de verdad.
# No tenía ningún virus: hacía lo mismo que los que se descargan así, abrir
# PowerShell sin protecciones, bajar un script y ejecutarlo en memoria.

SETUP = "LinguaMiner-Setup.cmd"


def _code(name: str) -> str:
    """El archivo sin comentarios: lo que de verdad se ejecuta."""
    marca = ("rem ", "rem\t", "::") if name.endswith(".cmd") else ("#",)
    return "\n".join(ln for ln in read(name).splitlines()
                     if not ln.strip().lower().startswith(marca))


@pytest.mark.parametrize("name", [SETUP, *PS])
@pytest.mark.parametrize("patron", [
    r"\|\s*iex\b", r"\binvoke-expression\b", r"\birm\b", r"\binvoke-restmethod\b",
    r"\biwr\b", r"\binvoke-webrequest\b", r"downloadstring", r"\bcurl\b",
    r"\bbitsadmin\b", r"\bcertutil\b", r"executionpolicy\s+bypass",
    r"-enc(odedcommand)?\b", r"windowstyle\s+hidden"])
def test_windows_installers_never_download_and_run_a_script(name, patron):
    import re
    assert not re.search(patron, _code(name), re.I), (
        f"{name} usa «{patron}»: es lo que hace saltar a los antivirus")


def test_setup_gets_the_code_with_git_and_runs_the_local_installer():
    src = _code(SETUP)
    assert "git clone" in src and "pull --ff-only" in src
    assert "-ExecutionPolicy RemoteSigned -File" in src
    assert "install.ps1" in src


def test_setup_is_ascii_with_windows_line_endings():
    """cmd.exe lee el archivo con la página de códigos OEM y, con finales de
    línea de Unix, pierde etiquetas y bloques."""
    raw = (ROOT / SETUP).read_bytes()
    raw.decode("ascii")
    assert raw.count(b"\n") == raw.count(b"\r\n")


def test_setup_survives_being_replaced_by_its_own_update():
    """Desde la carpeta de la app, el `git pull` reemplaza este mismo archivo, y
    cmd.exe lo va leyendo por posición mientras corre: todo lo que va después
    tiene que estar en un bloque entre paréntesis, que se lee entero antes."""
    lines = [ln for ln in _code(SETUP).splitlines() if ln.strip()]
    start, end = lines.index("("), len(lines) - 1
    assert lines[end] == ")", "el bloque tiene que ser lo último del archivo"
    pull = next(i for i, ln in enumerate(lines) if "pull --ff-only" in ln)
    assert start < pull < end
    assert lines[end - 1].strip().startswith("exit /b")
    # dentro del bloque, %ERRORLEVEL% se sustituye antes de ejecutar nada
    assert "%errorlevel%" not in "\n".join(lines[start:end]).lower()


def test_setup_closes_every_parenthesis():
    import re
    depth = 0
    for ln in _code(SETUP).splitlines():
        ln = re.sub(r'"[^"]*"', "", ln).replace("^(", "").replace("^)", "")
        depth += ln.count("(") - ln.count(")")
        assert depth >= 0, ln
    assert depth == 0


@pytest.mark.parametrize("name", ["README.md", "docs/install-guide.md"])
def test_docs_never_tell_windows_users_to_paste_a_download_and_run_line(name):
    assert "| iex" not in read(name)


@pytest.mark.skipif(sys.platform == "win32", reason="bash")
def test_the_startup_check_does_not_share_a_file_with_other_users(tmp_path):
    """The errors went to /tmp/linguaminer-smoke.log. On a computer with several
    users, the second one couldn't write there and was told the app doesn't
    start; and a link left there would have emptied a file of theirs."""
    check = read("install.sh").split('echo "-- Checking that the app starts --"')[1].split("# 5)")[0]
    assert "/tmp/" not in check
    python = tmp_path / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    for code, said in ((0, "ok"), (1, "    what went wrong")):
        python.write_text(f"#!/bin/sh\necho 'what went wrong' >&2\nexit {code}\n", encoding="utf-8")
        python.chmod(0o755)
        logs = tmp_path / f"tmp{code}"
        logs.mkdir()
        r = subprocess.run(["bash", "-c", "set -euo pipefail\n" + check], cwd=tmp_path, text=True,
                           capture_output=True, env={**os.environ, "TMPDIR": str(logs)})
        assert r.returncode == code and said in r.stdout, r.stdout + r.stderr
        assert list(logs.iterdir()) == []


def test_windows_installer_says_what_it_is_and_what_it_sends():
    """A signed file needs its name and version inside, and whoever installs it
    is told about the weekly check before it starts, not after."""
    iss = (ROOT / "installer/windows/LinguaMiner.iss").read_text(encoding="utf-8-sig")
    for line in ("VersionInfoVersion={#AppVersion}", "VersionInfoProductVersion={#AppVersion}",
                 "VersionInfoProductName={#AppName}", "VersionInfoDescription={#AppName} Setup"):
        assert f"\n{line}\n" in iss, line
    for lang, week in (("en", "once a week"), ("es", "una vez por semana"), ("ca", "un cop per setmana")):
        welcome = next(x for x in iss.splitlines() if x.startswith(f"{lang}.WelcomeLabel2="))
        assert week in welcome and "/docs/privacy.md" in welcome, lang

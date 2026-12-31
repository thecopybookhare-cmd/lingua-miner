"""The four installers have to fail loudly.

Windows fell behind without anyone noticing: install.sh checked that the app
starts and install.ps1 didn't, so a Windows user with a half-finished install
got the blank window all the same. And `$ErrorActionPreference = "Stop"` doesn't
abort when an external program fails (it only affects cmdlets), so a broken
`uv pip install` went straight past and the script ended by saying "Done!".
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
    """$ErrorActionPreference doesn't cover external programs."""
    src = read(name)
    assert "$ErrorActionPreference" in src
    assert "$LASTEXITCODE" in src, (
        f"{name} llama a programas externos sin mirar su código de salida")


@pytest.mark.parametrize("name", ["install.sh", "install.ps1"])
def test_both_installers_verify_the_app_actually_starts(name):
    """The check that turns 'blank window three days later' into 'error right here
    with the traceback in front'."""
    assert "from app.main import app" in read(name), (
        f"{name} no comprueba que la app arranque antes de darse por buena")


@pytest.mark.parametrize("name", ["install.sh", "install.ps1"])
def test_installers_point_at_the_issue_tracker_when_they_fail(name):
    assert "issues" in read(name), (
        f"{name} falla sin decir dónde reportarlo")


def test_powershell_scripts_are_balanced():
    """There is no pwsh in CI to validate them; at least they shouldn't be broken."""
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


# ── Windows: nothing that behaves like a trojan ──
# Defender flagged the double-click installer as a trojan on a real PC. It had
# no virus: it did the same as the ones downloaded that way, opening PowerShell
# with no protections, downloading a script and running it in memory.

SETUP = "LinguaMiner-Setup.cmd"


def _code(name: str) -> str:
    """The file without comments: what actually runs."""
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
    """cmd.exe reads the file with the OEM code page and, with Unix line endings,
    loses labels and blocks."""
    raw = (ROOT / SETUP).read_bytes()
    raw.decode("ascii")
    assert raw.count(b"\n") == raw.count(b"\r\n")


def test_setup_survives_being_replaced_by_its_own_update():
    """From the app folder, `git pull` replaces this very file, and cmd.exe reads
    it by position while it runs: everything after it has to be in a
    parenthesised block, which is read whole beforehand."""
    lines = [ln for ln in _code(SETUP).splitlines() if ln.strip()]
    start, end = lines.index("("), len(lines) - 1
    assert lines[end] == ")", "el bloque tiene que ser lo último del archivo"
    pull = next(i for i, ln in enumerate(lines) if "pull --ff-only" in ln)
    assert start < pull < end
    assert lines[end - 1].strip().startswith("exit /b")
    # inside the block, %ERRORLEVEL% is substituted before anything runs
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
@pytest.mark.parametrize("manager, args", [
    ("dnf", "install -y espeak-ng"),
    ("pacman", "-S --needed --noconfirm espeak-ng"),
])
def test_espeak_install_is_optional_and_only_runs_when_missing(tmp_path, manager, args):
    src = read("install.sh")
    step = src[src.index("# 2)"):src.index("# 3)")]
    # Only the chosen package manager is available. Even if it fails, setup continues.
    for command, body in [("sudo", 'exec "$@"'), (manager, 'echo "$@"; exit 1')]:
        path = tmp_path / command
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    def run():
        script = 'set -euo pipefail\nPATH="$1"\n' + step + '\necho continued'
        return subprocess.check_output(["bash", "-c", script, "bash", str(tmp_path)], text=True)

    assert run().splitlines() == [args, "continued"]
    (tmp_path / "espeak-ng").touch(mode=0o755)
    assert run().splitlines() == ["continued"]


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
        r = subprocess.run(["bash", "-c", "set -euo pipefail\n" + check], cwd=tmp_path, text=True, encoding="utf-8",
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


# ── Windows: one line, as on a Mac ──
# The .exe isn't signed, and Defender threw it away from a person's Downloads with
# a generic name (Wacatac.B!ml). Meanwhile, what the guide gives is a line that
# downloads no program of ours: Git comes from Microsoft's catalogue, and the
# rest is this repository's code.

GUIDES = ["README.md", "docs/index.md", "docs/install-guide.md", "docs/es/install-guide.md"]


def _windows_line(name: str) -> str:
    lines = [ln for ln in read(name).splitlines() if ln.startswith("winget install --id Git.Git")]
    assert len(lines) == 1, f"{name}: {len(lines)}"
    return lines[0]


def test_every_page_gives_the_same_windows_line():
    assert len({_windows_line(name) for name in GUIDES}) == 1


def test_the_windows_line_installs_and_updates():
    line = _windows_line("docs/install-guide.md")
    steps = [s.strip() for s in line.split("; ")]
    assert "--source winget" in steps[0]               # not the Store, which asks for its own terms
    # winget doesn't refresh it. Without an administrator, Git goes to the user's folder
    assert steps[1] == '$env:Path += ";$env:ProgramFiles\\Git\\cmd;$env:LOCALAPPDATA\\Programs\\Git\\cmd"'
    assert steps[2].startswith("git clone --depth 1 https://github.com/thecopybookhare-cmd/lingua-miner ")
    assert steps[2].endswith('"$HOME\\LinguaMiner"') and len(steps) == 5
    # With a copy already there the clone stops, and the copy may be older than the
    # file of the last step (1.36.1): it has to be updated before that file is opened.
    assert steps[3] == 'git -C "$HOME\\LinguaMiner" pull --ff-only'
    assert steps[4] == '& "$HOME\\LinguaMiner\\LinguaMiner-Setup.cmd"'


def test_the_windows_line_is_not_what_trojans_paste():
    import re
    line = _windows_line("docs/install-guide.md")
    assert not re.search(r"\biex\b|invoke-|\birm\b|\biwr\b|curl|bypass|hidden|-enc|http(?!s://github\.com/thecopybookhare-cmd/)",
                         line, re.I)


def test_no_page_offers_the_unsigned_exe_and_no_release_carries_it():
    for name in GUIDES:
        assert "LinguaMiner-Setup.exe" not in read(name), name
    assert "LinguaMiner-Setup.exe" not in read(".github/workflows/release-assets.yml")


def test_setup_works_on_the_copy_it_came_in():
    """Whoever clones it somewhere else gets that folder installed, not another one."""
    src = _code(SETUP)
    own = src.index('if exist "%~dp0.git" for %%I in ("%~dp0.") do set "DEST=%%~fI"')
    assert src.index('set "DEST=%USERPROFILE%\\LinguaMiner"') < own < src.index("if defined LINGUAMINER_HOME")


def test_windows_gets_icons_that_open_the_window_and_the_app_opens():
    """Same as the .exe left: no black window behind, and nothing to type at the end."""
    src = _code("install.ps1")
    assert "pythonw.exe" in src and "-m app.desktop" in src
    assert "'Programs'" in src and "'Desktop'" in src
    assert "run.bat" not in src
    assert "param([switch]$Open)" in src
    assert "install.ps1\" -Open" in _code(SETUP)
    assert src.index("from app.main import app") < src.index("if ($Open)")


def test_windows_waits_for_the_app_to_close_before_touching_its_files():
    src = _code("install.ps1")
    assert src.index("while (Test-AppOpen)") < src.index("uv sync")


def test_the_line_of_the_guide_is_the_one_that_is_tried():
    flow, script = read(".github/workflows/install-test.yml"), read("installer/windows/paste-line.ps1")
    assert "installer/windows/paste-line.ps1" in flow and "defender-on.ps1" in flow
    assert "docs\\install-guide.md" in script
    assert 'if (-not $env:CI) { throw "Only in CI" }' in script

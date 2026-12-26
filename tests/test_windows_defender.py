"""The Defender check in GitHub Actions has to look like a real PC.

1.46.0's installer passed it with "No threats." and a person's Windows blocked it
as malware the next day. The check had turned sample submission off, and with it
off Defender's "block at first sight" does not work; and the file lacked the mark
that Windows puts on what comes from the internet, the only kind it looks at.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WIN = ROOT / "installer" / "windows"
FLOWS = [ROOT / ".github" / "workflows" / n for n in ("windows-exe.yml", "install-test.yml")]


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_defender_asks_the_cloud_as_on_a_home_pc():
    src = read(WIN / "defender-on.ps1")
    assert "-SubmitSamplesConsent SendSafeSamples" in src
    assert "-DisableBlockAtFirstSeen $false" in src and "-MAPSReporting Advanced" in src


def test_without_the_cloud_the_check_fails_instead_of_passing():
    src = read(WIN / "defender-on.ps1")
    after = src[src.index("-ValidateMapsConnection"):]
    assert "$LASTEXITCODE" in after and "throw" in after


@pytest.mark.parametrize("flow", FLOWS, ids=lambda p: p.name)
def test_every_windows_test_uses_the_same_defender(flow):
    src = read(flow)
    assert "installer/windows/defender-on.ps1" in src
    assert "NeverSend" not in src and "Set-MpPreference" not in src


def test_the_files_are_marked_as_downloaded_before_they_run():
    src = read(WIN / "defender-parts.ps1")
    assert src.index("Zone.Identifier") < src.index("::Start(")
    assert "ZoneId=3" in src


def test_it_tells_which_part_is_blocked():
    """The whole installer, and each suspect apart: a bare Inno Setup installer,
    ours without uv, and uv alone."""
    src = read(WIN / "defender-parts.ps1")
    for name in ("LinguaMiner-Setup.exe", "bare-setup.exe", "no-uv-setup.exe", "uv.exe"):
        assert name in src
        assert name in read(WIN / "build-parts.ps1") or name == "LinguaMiner-Setup.exe"


def test_the_parts_never_reach_a_release():
    assert "build-parts" not in read(ROOT / ".github" / "workflows" / "release-assets.yml")
    assert "build-parts" not in read(WIN / "build.ps1")


@pytest.mark.parametrize("name", ["defender-on.ps1", "defender-parts.ps1"])
def test_they_only_run_in_ci(name):
    assert 'if (-not $env:CI) { throw "Only in CI" }' in read(WIN / name)

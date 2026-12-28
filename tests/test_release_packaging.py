from __future__ import annotations

from pathlib import Path

from pulseflow import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_first_release_version_is_consistent_with_package_metadata() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert __version__ == "1.0.0"
    assert 'version = "1.0.0"' in pyproject


def test_windows_installer_requires_acceptance_of_terms_before_installation() -> None:
    installer = (ROOT / "installer" / "PulseFlow.iss").read_text(encoding="utf-8")
    terms = ROOT / "docs" / "TERMS.txt"

    assert terms.is_file()
    assert "LicenseFile=..\\docs\\TERMS.txt" in installer
    assert "PrivilegesRequired=lowest" in installer
    assert "PulseFlow.exe" in installer
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert (ROOT / "scripts" / "build_windows_icon.py").is_file()
    assert "--icon build/PulseFlow.ico" in workflow
    assert "--add-data" in workflow
    assert "workflow_dispatch" in workflow


def test_privacy_statement_distinguishes_local_storage_from_collection() -> None:
    privacy = (ROOT / "docs" / "PRIVACY.md").read_text(encoding="utf-8")

    assert "does not collect personal information or usage data" in privacy
    assert "stored locally" in privacy
    assert "user-directed sending" in privacy

"""Regression tests for release artifact validation."""

import subprocess
import sys

import pytest

from scripts import validate_package


def _existing_artifacts(directory):
    """Create a wheel and source distribution with expected release filenames."""
    directory.mkdir()
    wheel = directory / "portabilityguard-0.2.0-py3-none-any.whl"
    sdist = directory / "portabilityguard-0.2.0.tar.gz"
    wheel.write_bytes(b"wheel artifact")
    sdist.write_bytes(b"source artifact")
    return wheel, sdist


def _skip_expensive_checks(monkeypatch):
    """Replace archive and installation checks for orchestration tests."""
    monkeypatch.setattr(validate_package, "_validate_wheel_contents", lambda _: None)
    monkeypatch.setattr(validate_package, "_validate_sdist_contents", lambda _: None)
    monkeypatch.setattr(validate_package, "_install_and_validate", lambda *a, **k: None)


def test_dist_dir_uses_existing_artifacts_without_rebuilding_or_changing_them(
    monkeypatch, tmp_path
):
    distribution_directory = tmp_path / "dist"
    wheel, sdist = _existing_artifacts(distribution_directory)
    original = {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (wheel, sdist)
    }
    commands = []

    def fake_run(command, *, cwd, check=True):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(validate_package, "_run", fake_run)
    _skip_expensive_checks(monkeypatch)

    assert validate_package.main(["--dist-dir", str(distribution_directory)]) == 0
    assert commands == [
        [
            sys.executable,
            "-m",
            "twine",
            "check",
            "--strict",
            str(wheel),
            str(sdist),
        ]
    ]
    assert {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (wheel, sdist)
    } == original


def test_default_mode_still_builds_in_temporary_directory(monkeypatch):
    commands = []

    def fake_run(command, *, cwd, check=True):
        commands.append(command)
        if command[2] == "build":
            _existing_artifacts(cwd / "dist")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(validate_package, "_run", fake_run)
    _skip_expensive_checks(monkeypatch)

    assert validate_package.main([]) == 0
    assert [command[2] for command in commands] == ["build", "twine"]


@pytest.mark.parametrize("extra_file", [False, True])
def test_dist_dir_rejects_missing_or_extra_artifacts(monkeypatch, tmp_path, extra_file):
    distribution_directory = tmp_path / "dist"
    wheel, sdist = _existing_artifacts(distribution_directory)
    if extra_file:
        (distribution_directory / "unexpected.txt").write_text(
            "extra", encoding="utf-8"
        )
    else:
        sdist.unlink()
    monkeypatch.setattr(validate_package, "_run", lambda *a, **k: pytest.fail("ran"))

    with pytest.raises(RuntimeError, match="artifact"):
        validate_package.main(["--dist-dir", str(distribution_directory)])
    assert wheel.exists()


def test_dist_dir_detects_artifact_changes_during_validation(monkeypatch, tmp_path):
    distribution_directory = tmp_path / "dist"
    wheel, _ = _existing_artifacts(distribution_directory)
    monkeypatch.setattr(
        validate_package,
        "_run",
        lambda command, *, cwd, check=True: subprocess.CompletedProcess(
            command, 0, "", ""
        ),
    )
    _skip_expensive_checks(monkeypatch)
    monkeypatch.setattr(
        validate_package,
        "_validate_wheel_contents",
        lambda _: wheel.write_bytes(b"changed wheel artifact"),
    )

    with pytest.raises(RuntimeError, match="changed during validation"):
        validate_package.main(["--dist-dir", str(distribution_directory)])


@pytest.mark.parametrize("label,suffix", [("wheel", ".whl"), ("sdist", ".tar.gz")])
def test_artifact_installations_are_offline_and_sdist_build_is_isolated(
    monkeypatch, tmp_path, label, suffix
):
    commands = []
    monkeypatch.setattr(validate_package.venv.EnvBuilder, "create", lambda *a: None)
    monkeypatch.setattr(
        validate_package, "_validate_installed_package", lambda *a, **k: None
    )
    monkeypatch.setattr(
        validate_package, "_run", lambda command, **k: commands.append(command)
    )
    artifact = tmp_path / ("portabilityguard-0.2.0" + suffix)
    validate_package._install_and_validate(
        artifact, temporary_root=tmp_path, label=label
    )
    install = commands[-1]
    assert install[1:4] == ["-m", "pip", "install"]
    assert "--no-index" in install and "--no-deps" in install
    assert "--no-build-isolation" not in install
    assert install[-1] == str(artifact)
    if label == "sdist":
        assert len(commands) == 2
        assert commands[0][1:4] == ["-m", "pip", "download"]
        wheelhouse = str(tmp_path / "build-wheelhouse")
        assert commands[0][commands[0].index("--dest") + 1] == wheelhouse
        assert install[install.index("--find-links") + 1] == wheelhouse
    else:
        assert len(commands) == 1

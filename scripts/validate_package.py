"""Build and validate the wheel in a temporary isolated virtual environment."""

import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _run(command: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a validation command and fail immediately when it is unsuccessful."""
    return subprocess.run(
        command,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _virtual_environment_command(environment: Path, name: str) -> Path:
    """Return a command path inside a POSIX or Windows virtual environment."""
    scripts_directory = environment / ("Scripts" if os.name == "nt" else "bin")
    suffix = ".exe" if os.name == "nt" else ""
    return scripts_directory / f"{name}{suffix}"


def main() -> int:
    """Build, install, and invoke both wheel-provided command entry points."""
    with tempfile.TemporaryDirectory(prefix="portabilityguard-package-") as temporary:
        temporary_root = Path(temporary)
        wheel_directory = temporary_root / "wheel"
        wheel_directory.mkdir()
        _run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                "--no-deps",
                "--no-build-isolation",
                "--wheel-dir",
                str(wheel_directory),
                str(REPOSITORY_ROOT),
            ],
            cwd=temporary_root,
        )

        wheels = tuple(wheel_directory.glob("portabilityguard-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError(f"Expected one wheel, found {len(wheels)}.")

        environment = temporary_root / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = _virtual_environment_command(environment, "python")
        portabilityguard = _virtual_environment_command(environment, "portabilityguard")
        _run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--no-deps",
                "--no-index",
                str(wheels[0]),
            ],
            cwd=temporary_root,
        )

        outside_repository = temporary_root / "outside-repository"
        outside_repository.mkdir()
        console_result = _run(
            [str(portabilityguard), "--version"], cwd=outside_repository
        )
        module_result = _run(
            [str(python), "-m", "portabilityguard", "--version"],
            cwd=outside_repository,
        )
        if console_result.stdout != module_result.stdout:
            raise RuntimeError("The installed entry points report different versions.")

        print(f"Validated {wheels[0].name}: {console_result.stdout.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

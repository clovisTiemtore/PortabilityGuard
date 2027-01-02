"""End-to-end tests for the installed PortabilityGuard command line."""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PROBLEM_PROJECT = REPOSITORY_ROOT / "examples" / "problematic_project"
PORTABLE_PROJECT = REPOSITORY_ROOT / "examples" / "portable_project"
DEMONSTRATION_RUNNER = REPOSITORY_ROOT / "examples" / "run_demo.py"


def _environment() -> dict[str, str]:
    """Return a deterministic environment without repository import shortcuts."""
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["NO_COLOR"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def _run_cli(
    command: Sequence[str],
    *arguments: str | Path,
    cwd: Path,
) -> subprocess.CompletedProcess[str]:
    """Run one CLI command in a real child process."""
    return subprocess.run(
        [*command, *(str(argument) for argument in arguments)],
        cwd=cwd,
        env=_environment(),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@pytest.fixture
def module_command() -> tuple[str, ...]:
    """Return the interpreter-based package entry point."""
    return (sys.executable, "-m", "portabilityguard")


@pytest.fixture
def console_command() -> tuple[str, ...]:
    """Return the console script installed beside the test interpreter."""
    executable = shutil.which("portabilityguard")
    assert executable is not None, "install the project before running its test suite"
    return (executable,)


def test_module_entry_point_scans_a_single_file(
    tmp_path: Path,
    module_command: tuple[str, ...],
) -> None:
    """Scan one Python file through ``python -m portabilityguard``."""
    target = tmp_path / "single_file.py"
    target.write_text('settings = "/etc/portabilityguard.ini"\n', encoding="utf-8")

    result = _run_cli(module_command, "--no-color", target, cwd=tmp_path)

    assert result.returncode == 1
    assert "PG001" in result.stdout
    assert "Python files scanned: 1" in result.stdout
    assert result.stderr == ""


def test_installed_command_scans_the_problem_project(
    tmp_path: Path,
    console_command: tuple[str, ...],
) -> None:
    """Run the installed command outside the repository on a full project."""
    result = _run_cli(console_command, "--no-color", PROBLEM_PROJECT, cwd=tmp_path)

    assert result.returncode == 1
    for rule_id in ("PG001", "PG002", "PG003", "PG004", "PG006"):
        assert rule_id in result.stdout
    assert "Python files scanned: 1" in result.stdout
    assert "Portability issues:    5" in result.stdout
    assert result.stderr == ""


def test_pg005_uses_a_synthetic_inventory_on_every_filesystem(
    tmp_path: Path,
) -> None:
    """Exercise the CLI with colliding path data without creating those paths."""
    target = tmp_path / "synthetic_project"
    target.mkdir()
    (target / "safe.py").write_text("value = 1\n", encoding="utf-8")
    program = """
import sys
from pathlib import Path

from portabilityguard import cli

target = Path(sys.argv[1])

def synthetic_walk(root, *, onerror, followlinks):
    assert Path(root) == target
    assert followlinks is False
    yield str(target), [], ["README.md", "readme.md", "safe.py"]

cli.os.walk = synthetic_walk
raise SystemExit(cli.main(["--no-color", str(target)]))
"""

    result = _run_cli((sys.executable, "-c", program), target, cwd=tmp_path)

    assert result.returncode == 1
    assert "PG005" in result.stdout
    assert "README.md" in result.stdout
    assert "readme.md" in result.stdout
    assert {path.name for path in target.iterdir()} == {"safe.py"}
    assert result.stderr == ""


def test_clean_project_returns_zero(
    tmp_path: Path,
    module_command: tuple[str, ...],
) -> None:
    """Report a clean scan for the documented portable project."""
    result = _run_cli(module_command, "--no-color", PORTABLE_PROJECT, cwd=tmp_path)

    assert result.returncode == 0
    assert "No portability issues found." in result.stdout
    assert "Portability issues:    0" in result.stdout
    assert result.stderr == ""


def test_analysis_error_returns_two(
    tmp_path: Path,
    module_command: tuple[str, ...],
) -> None:
    """Return exit code 2 for a source parsing error."""
    target = tmp_path / "broken.py"
    target.write_text("def broken(:\n", encoding="utf-8")

    result = _run_cli(module_command, "--no-color", target, cwd=tmp_path)

    assert result.returncode == 2
    assert "Analysis errors:       1" in result.stdout
    assert "Analysis error" in result.stderr
    assert "Traceback" not in result.stderr


def test_rule_selection_and_disabling(
    tmp_path: Path,
    module_command: tuple[str, ...],
) -> None:
    """Apply selection first and ignored rules last through the CLI."""
    target = tmp_path / "configured.py"
    target.write_text(
        'settings = "/etc/portabilityguard.ini"\nopen("notes.txt")\n',
        encoding="utf-8",
    )

    result = _run_cli(
        module_command,
        "--no-color",
        "--select",
        "PG001,PG002",
        "--ignore",
        "PG001",
        target,
        cwd=tmp_path,
    )

    assert result.returncode == 1
    assert "PG002" in result.stdout
    assert "PG001" not in result.stdout
    assert result.stderr == ""


def test_path_exclusion_prevents_analysis(
    tmp_path: Path,
    module_command: tuple[str, ...],
) -> None:
    """Exclude a relative directory before discovery and analysis."""
    target = tmp_path / "project"
    excluded = target / "generated"
    excluded.mkdir(parents=True)
    (target / "safe.py").write_text("value = 1\n", encoding="utf-8")
    (excluded / "issue.py").write_text(
        'settings = "/etc/portabilityguard.ini"\n', encoding="utf-8"
    )

    result = _run_cli(
        module_command,
        "--no-color",
        "--exclude",
        "generated",
        target,
        cwd=tmp_path,
    )

    assert result.returncode == 0
    assert "Python files scanned: 1" in result.stdout
    assert "Portability issues:    0" in result.stdout
    assert "issue.py" not in result.stdout
    assert result.stderr == ""


def test_json_export_has_consistent_counters(
    tmp_path: Path,
    module_command: tuple[str, ...],
) -> None:
    """Emit one valid JSON document whose exact counters match its arrays."""
    result = _run_cli(
        module_command,
        "--format",
        "json",
        PROBLEM_PROJECT,
        cwd=tmp_path,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["files_scanned"] == 1
    assert {item["rule_id"] for item in payload["diagnostics"]} == {
        "PG001",
        "PG002",
        "PG003",
        "PG004",
        "PG006",
    }
    assert payload["errors"] == []
    assert payload["summary"] == {
        "analysis_errors": len(payload["errors"]),
        "files_scanned": payload["files_scanned"],
        "portability_issues": len(payload["diagnostics"]),
    }
    assert result.stderr == ""


def test_documented_demonstration_is_reproducible(tmp_path: Path) -> None:
    """Run the documented cross-platform demonstration from outside the repo."""
    result = _run_cli(
        (sys.executable, str(DEMONSTRATION_RUNNER)),
        cwd=tmp_path,
    )

    assert result.returncode == 0
    assert "=== problematic project ===" in result.stdout
    assert "=== portable project ===" in result.stdout
    assert "=== synthetic PG005 collision ===" in result.stdout
    assert "=== synthetic ARCANE filenames ===" in result.stdout
    for number in range(100, 105):
        assert f"PG{number}" in result.stdout
    assert "All demonstration results matched their expectations." in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("rule_id", [f"PG{number}" for number in range(100, 105)])
def test_arcane_demo_selection_and_json(tmp_path, rule_id):
    command = (
        sys.executable,
        str(REPOSITORY_ROOT / "examples" / "arcane_synthetic_demo.py"),
    )
    first = _run_cli(command, "--select", rule_id, "--format", "json", cwd=tmp_path)
    second = _run_cli(command, "--select", rule_id, "--format", "json", cwd=tmp_path)
    assert first.returncode == second.returncode == 1
    assert first.stdout == second.stdout
    payload = json.loads(first.stdout)
    assert {item["rule_id"] for item in payload["diagnostics"]} == {rule_id}
    assert payload["files_scanned"] == 0
    assert payload["errors"] == []
    assert first.stderr == second.stderr == ""


@pytest.mark.parametrize("entry_point", ["console_command", "module_command"])
def test_entry_points_list_all_eleven_rules(tmp_path, request, entry_point):
    result = _run_cli(
        request.getfixturevalue(entry_point), "--list-rules", cwd=tmp_path
    )
    assert result.returncode == 0 and result.stderr == ""
    identifiers = [line.split()[0] for line in result.stdout.splitlines()[1:]]
    assert identifiers == [
        *(f"PG00{number}" for number in range(1, 7)),
        *(f"PG{number}" for number in range(100, 105)),
    ]

"""Run every documented example without executing analyzed project sources."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

EXAMPLES_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = EXAMPLES_ROOT.parent
PROBLEM_PROJECT = EXAMPLES_ROOT / "problematic_project"
PORTABLE_PROJECT = EXAMPLES_ROOT / "portable_project"
ARCANE_DEMO = EXAMPLES_ROOT / "arcane_synthetic_demo.py"
PG005_DEMO = EXAMPLES_ROOT / "pg005_synthetic_demo.py"


def _run_demonstration(
    title: str,
    command: Sequence[str | Path],
    expected_exit_code: int,
) -> None:
    """Run one demonstration and validate its documented exit code."""
    print(f"\n=== {title} ===", flush=True)
    result = subprocess.run(
        [str(argument) for argument in command],
        cwd=REPOSITORY_ROOT,
        check=False,
    )
    if result.returncode != expected_exit_code:
        raise RuntimeError(
            f"{title} returned {result.returncode}; expected {expected_exit_code}."
        )


def main() -> int:
    """Run source and synthetic path demonstrations covering all eleven rules."""
    module_command = (sys.executable, "-m", "portabilityguard", "--no-color")
    _run_demonstration(
        "problematic project",
        (*module_command, PROBLEM_PROJECT),
        expected_exit_code=1,
    )
    _run_demonstration(
        "portable project",
        (*module_command, PORTABLE_PROJECT),
        expected_exit_code=0,
    )
    _run_demonstration(
        "synthetic PG005 collision",
        (sys.executable, PG005_DEMO),
        expected_exit_code=1,
    )
    _run_demonstration(
        "synthetic ARCANE filenames",
        (sys.executable, ARCANE_DEMO),
        expected_exit_code=1,
    )
    print("\nAll demonstration results matched their expectations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

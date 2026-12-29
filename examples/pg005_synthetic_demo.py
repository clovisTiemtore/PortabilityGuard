"""Demonstrate PG005 without creating case-colliding filesystem entries."""

from collections.abc import Iterator
from pathlib import Path

from portabilityguard import cli

EXAMPLES_ROOT = Path(__file__).resolve().parent
PORTABLE_PROJECT = EXAMPLES_ROOT / "portable_project"


def _synthetic_walk(
    root: str | Path,
    *,
    onerror: object,
    followlinks: bool,
) -> Iterator[tuple[str, list[str], list[str]]]:
    """Yield a safe synthetic inventory containing one case collision."""
    del onerror
    assert Path(root) == PORTABLE_PROJECT
    assert followlinks is False
    yield str(PORTABLE_PROJECT), [], ["README.md", "readme.md", "app.py"]


def main() -> int:
    """Run the real CLI against the synthetic path inventory."""
    original_walk = cli.os.walk
    try:
        cli.os.walk = _synthetic_walk
        return cli.main(["--no-color", str(PORTABLE_PROJECT)])
    finally:
        cli.os.walk = original_walk


if __name__ == "__main__":
    raise SystemExit(main())

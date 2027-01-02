"""Demonstrate PG100–PG104 without creating platform-restricted filenames."""

import sys
from pathlib import Path

from portabilityguard import cli, scanner

EXAMPLES_ROOT = Path(__file__).resolve().parent
PORTABLE_PROJECT = EXAMPLES_ROOT / "portable_project"


def main() -> int:
    """Run the CLI with synthetic file and directory names and real source."""
    original_discovery = scanner.discover_paths

    def synthetic_discovery(target: Path, **options: object) -> scanner.DiscoveryResult:
        """Supply paths that cannot be created reliably on all supported hosts."""
        assert target == PORTABLE_PROJECT
        del options
        return scanner.DiscoveryResult(
            (PORTABLE_PROJECT / "app.py",),
            ("app.py", "CON.txt", "bad?.json", "folder.", "x" * 256),
            (),
        )

    try:
        scanner.discover_paths = synthetic_discovery
        return cli.main([str(PORTABLE_PROJECT), "--no-color", *sys.argv[1:]])
    finally:
        scanner.discover_paths = original_discovery


if __name__ == "__main__":
    raise SystemExit(main())

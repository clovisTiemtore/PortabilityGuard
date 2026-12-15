"""Provide a command-line interface for portability analysis."""

import argparse
import os
import sys
import tokenize
from pathlib import Path

from portabilityguard.path_detector import find_absolute_paths

_EXCLUDED_DIRECTORIES = {".git", ".venv", "__pycache__"}


def _discover_python_files(target: Path) -> list[Path]:
    """Return Python files in deterministic order."""
    if target.is_file():
        if target.suffix != ".py":
            raise ValueError(f"Expected a Python file: {target}")
        return [target]

    if not target.is_dir():
        raise ValueError(f"Path does not exist: {target}")

    def raise_walk_error(error: OSError) -> None:
        """Propagate directory traversal errors."""
        raise error

    files: list[Path] = []

    for root, directories, filenames in os.walk(
        target, onerror=raise_walk_error, followlinks=False
    ):
        directories[:] = sorted(
            directory
            for directory in directories
            if directory not in _EXCLUDED_DIRECTORIES
        )

        for filename in sorted(filenames):
            path = Path(root) / filename
            if path.suffix == ".py":
                files.append(path)

    return sorted(files)


def _scan_file(path: Path) -> int:
    """Scan a Python file and return the number of findings."""
    with tokenize.open(path) as source_file:
        source = source_file.read()

    findings = find_absolute_paths(source)

    for line_number, absolute_path in findings:
        print(f"{path}:{line_number}: " f"absolute path detected: {absolute_path}")

    return len(findings)


def main(argv: list[str] | None = None) -> int:
    """Run the PortabilityGuard command-line interface.

    Parameters
    ----------
    argv : list of str or None, optional
        Command-line arguments. If None, arguments are read
        from the command line.

    Returns
    -------
    int
        Exit code: 0 if no issues are found, 1 if portability
        issues are detected, or 2 if an error occurs.

    Raises
    ------
    SystemExit
        If command-line arguments are invalid or help is requested.

    Notes
    -----
    The initial CLI only detects hard-coded absolute paths.
    Python files are analyzed without executing their contents.
    Source encodings are handled using Python's tokenize module.
    Analysis errors take precedence over portability findings.
    """
    parser = argparse.ArgumentParser(
        prog="portabilityguard",
        description="Detect potential portability issues in Python code.",
    )

    parser.add_argument(
        "target",
        type=Path,
        help="Python file or directory to analyze.",
    )

    arguments = parser.parse_args(argv)

    try:
        files = _discover_python_files(arguments.target)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    total_findings = 0
    has_errors = False

    for path in files:
        try:
            total_findings += _scan_file(path)
        except (OSError, SyntaxError, UnicodeError) as error:
            print(f"{path}: analysis error: {error}", file=sys.stderr)
            has_errors = True

    if has_errors:
        return 2

    return 1 if total_findings else 0

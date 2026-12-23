"""Provide a command-line interface for portability analysis."""

import argparse
import os
import sys
import tokenize
import unicodedata
from pathlib import Path

from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.scanner import scan_target


def _escape_cli_text(value: str) -> str:
    """Escape terminal control and Unicode formatting characters."""
    return "".join(
        (
            ascii(character)[1:-1]
            if unicodedata.category(character).startswith("C")
            else character
        )
        for character in value
    )


def _format_diagnostic(diagnostic: Diagnostic) -> str:
    """Format a diagnostic using the existing plain CLI presentation."""
    if (
        diagnostic.rule_id == RuleId.ABSOLUTE_PATH.value
        and diagnostic.subject is not None
    ):
        message = f"absolute path detected: {diagnostic.subject}"
    else:
        message = diagnostic.message

    message = _escape_cli_text(message)
    paths = tuple(_escape_cli_text(path) for path in diagnostic.paths)

    if diagnostic.line_number is None:
        return f"{', '.join(paths)}: {message}"

    return f"{paths[0]}:{diagnostic.line_number}: {message}"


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
    All six core portability rules are run without executing source files.
    Source encodings are handled using Python's tokenize module. Analysis
    errors take precedence over portability findings.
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
        result = scan_target(
            arguments.target,
            walk=os.walk,
            source_opener=tokenize.open,
        )
    except (OSError, ValueError) as error:
        print(f"Error: {_escape_cli_text(str(error))}", file=sys.stderr)
        return 2

    for diagnostic in result.diagnostics:
        print(_format_diagnostic(diagnostic))

    for error in result.errors:
        path = _escape_cli_text(str(error.path))
        message = _escape_cli_text(error.message)
        print(f"{path}: analysis error: {message}", file=sys.stderr)

    if result.errors:
        return 2

    return 1 if result.diagnostics else 0

"""Provide a command-line interface for portability analysis."""

import argparse
import os
import sys
import tokenize
from importlib.metadata import version
from pathlib import Path

from portabilityguard.presentation import (
    format_command_error,
    format_errors,
    format_report,
    should_use_color,
    write_cli_text,
)
from portabilityguard.scanner import scan_target


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(
        prog="portabilityguard",
        description="Detect potential portability issues in Python code.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('portabilityguard')}",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable terminal colors.",
    )
    parser.add_argument(
        "target",
        type=Path,
        help="Python file or directory to analyze.",
    )
    return parser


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
    arguments = _build_parser().parse_args(argv)
    output_color = should_use_color(sys.stdout, disabled=arguments.no_color)
    error_color = should_use_color(sys.stderr, disabled=arguments.no_color)

    try:
        result = scan_target(
            arguments.target,
            walk=os.walk,
            source_opener=tokenize.open,
        )
    except (OSError, ValueError) as error:
        write_cli_text(
            sys.stderr,
            format_command_error(str(error), color=error_color),
        )
        return 2

    write_cli_text(sys.stdout, format_report(result, color=output_color))

    if result.errors:
        write_cli_text(sys.stderr, format_errors(result.errors, color=error_color))

    if result.errors:
        return 2

    return 1 if result.diagnostics else 0

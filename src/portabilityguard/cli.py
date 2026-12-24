"""Provide a command-line interface for portability analysis."""

import argparse
import os
import sys
import tokenize
from importlib.metadata import version
from pathlib import Path

from portabilityguard.configuration import ConfigurationError, build_scan_configuration
from portabilityguard.json_output import format_json_report
from portabilityguard.presentation import (
    escape_cli_text,
    format_command_error,
    format_errors,
    format_report,
    format_rule_list,
    should_use_color,
    write_cli_text,
)
from portabilityguard.scanner import ScanError, ScanResult, scan_target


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
        "--select",
        metavar="RULES",
        help="Run only the comma-separated rule identifiers.",
    )
    parser.add_argument(
        "--ignore",
        metavar="RULES",
        help="Disable comma-separated rules after selection.",
    )
    parser.add_argument(
        "--list-rules",
        action="store_true",
        help="List available rule identifiers and exit.",
    )
    parser.add_argument(
        "--exclude",
        metavar="PATHS",
        help="Exclude comma-separated relative files or directories.",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json"),
        default="text",
        help="Select text (default) or JSON output.",
    )
    parser.add_argument(
        "target",
        nargs="?",
        type=Path,
        help="Python file or directory to analyze.",
    )
    return parser


def _exit_code(result: ScanResult) -> int:
    """Return the stable CLI exit code for a scan result."""
    if result.errors:
        return 2
    return 1 if result.diagnostics else 0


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
    parser = _build_parser()
    arguments = parser.parse_args(argv)

    if arguments.list_rules and arguments.output_format == "json":
        parser.error("--list-rules cannot be combined with --format json")

    try:
        configuration = build_scan_configuration(
            select=arguments.select,
            ignore=arguments.ignore,
            exclude=arguments.exclude,
        )
    except ConfigurationError as error:
        parser.error(escape_cli_text(str(error)))

    if arguments.list_rules:
        output_color = should_use_color(sys.stdout, disabled=arguments.no_color)
        write_cli_text(sys.stdout, format_rule_list(color=output_color))
        return 0

    if arguments.target is None:
        parser.error("the following arguments are required: target")

    try:
        result = scan_target(
            arguments.target,
            walk=os.walk,
            source_opener=tokenize.open,
            configuration=configuration,
        )
    except (OSError, ValueError) as error:
        if arguments.output_format == "json":
            result = ScanResult(
                diagnostics=(),
                errors=(ScanError(arguments.target, str(error)),),
                files_scanned=0,
            )
            write_cli_text(
                sys.stdout,
                format_json_report(arguments.target, result),
            )
            return 2

        error_color = should_use_color(sys.stderr, disabled=arguments.no_color)
        write_cli_text(
            sys.stderr,
            format_command_error(str(error), color=error_color),
        )
        return 2

    if arguments.output_format == "json":
        write_cli_text(
            sys.stdout,
            format_json_report(arguments.target, result),
        )
        return _exit_code(result)

    output_color = should_use_color(sys.stdout, disabled=arguments.no_color)
    error_color = should_use_color(sys.stderr, disabled=arguments.no_color)
    write_cli_text(sys.stdout, format_report(result, color=output_color))

    if result.errors:
        write_cli_text(sys.stderr, format_errors(result.errors, color=error_color))

    return _exit_code(result)

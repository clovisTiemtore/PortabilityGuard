"""Render scanner results for human-readable terminal output."""

import ctypes
import os
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from typing import TextIO

from portabilityguard.diagnostics import Diagnostic
from portabilityguard.rules import RULES, RULES_BY_ID
from portabilityguard.scanner import ScanError, ScanResult

_RESET = "\x1b[0m"
_BOLD = "\x1b[1m"
_CYAN = "\x1b[36m"
_GREEN = "\x1b[32m"
_RED = "\x1b[31m"
_YELLOW = "\x1b[33m"
_ENABLE_PROCESSED_OUTPUT = 0x0001
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
_ANSI_OUTPUT_MODE = _ENABLE_PROCESSED_OUTPUT | _ENABLE_VIRTUAL_TERMINAL_PROCESSING

_GetOsFileHandle = Callable[[int], int]
_GetConsoleMode = Callable[[int, object], int]
_SetConsoleMode = Callable[[int, int], int]


def escape_cli_text(value: str) -> str:
    """Escape terminal control and Unicode formatting characters.

    Parameters
    ----------
    value : str
        Untrusted text originating from analyzed paths or source code.

    Returns
    -------
    str
        Printable text with control characters represented as escapes.
    """
    return "".join(
        (
            ascii(character)[1:-1]
            if unicodedata.category(character).startswith("C")
            else character
        )
        for character in value
    )


def _style(value: str, code: str, enabled: bool) -> str:
    """Apply a trusted ANSI style to already escaped text."""
    if not enabled:
        return value
    return f"{code}{value}{_RESET}"


def _windows_console_functions() -> (
    tuple[_GetOsFileHandle, _GetConsoleMode, _SetConsoleMode]
):
    """Load Windows console functions with pointer-safe signatures."""
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_console_mode = kernel32.GetConsoleMode
    set_console_mode = kernel32.SetConsoleMode

    get_console_mode.argtypes = (
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
    )
    get_console_mode.restype = ctypes.c_int
    set_console_mode.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    set_console_mode.restype = ctypes.c_int

    return msvcrt.get_osfhandle, get_console_mode, set_console_mode


def _enable_windows_virtual_terminal(stream: object) -> bool:
    """Enable ANSI processing for a Windows console stream when possible."""
    try:
        get_handle, get_console_mode, set_console_mode = _windows_console_functions()
        file_number = stream.fileno()
        handle = get_handle(file_number)
        mode = ctypes.c_uint32()
        if not get_console_mode(handle, ctypes.byref(mode)):
            return False
        if mode.value & _ANSI_OUTPUT_MODE == _ANSI_OUTPUT_MODE:
            return True
        return bool(
            set_console_mode(
                handle,
                mode.value | _ANSI_OUTPUT_MODE,
            )
        )
    except (AttributeError, ImportError, OSError, TypeError, ValueError):
        return False


def should_use_color(
    stream: object,
    *,
    disabled: bool = False,
    environment: Mapping[str, str] | None = None,
) -> bool:
    """Return whether ANSI colors should be emitted to a stream.

    Parameters
    ----------
    stream : object
        Output stream that may expose an ``isatty()`` method.
    disabled : bool, optional
        Whether color was explicitly disabled by the command line.
    environment : mapping of str to str or None, optional
        Environment used for ``NO_COLOR`` and ``TERM``. The process
        environment is used when omitted.

    Returns
    -------
    bool
        True only for an interactive terminal that permits ANSI colors.

    Notes
    -----
    Windows console streams receive ANSI output only after Virtual Terminal
    processing has been verified or enabled. Redirected streams always receive
    plain text on every supported operating system.
    """
    variables = os.environ if environment is None else environment
    if disabled or variables.get("NO_COLOR") or variables.get("TERM") == "dumb":
        return False

    is_terminal = getattr(stream, "isatty", None)
    if not callable(is_terminal):
        return False
    if not is_terminal():
        return False
    return os.name != "nt" or _enable_windows_virtual_terminal(stream)


def write_cli_text(stream: TextIO, value: str) -> None:
    """Write one CLI line using only characters supported by the stream.

    Parameters
    ----------
    stream : TextIO
        Text stream receiving the rendered output.
    value : str
        Fully rendered report or error text.

    Notes
    -----
    Characters unavailable in a redirected stream's encoding are represented
    with Python backslash escapes. This preserves output and exit-code behavior
    on terminals and files with limited encodings.
    """
    encoding = stream.encoding
    if encoding is not None:
        value = value.encode(encoding, errors="backslashreplace").decode(encoding)
    stream.write(f"{value}\n")


def format_diagnostic(diagnostic: Diagnostic, *, color: bool) -> str:
    """Format one diagnostic as a structured human-readable block.

    Parameters
    ----------
    diagnostic : Diagnostic
        Standard or external portability finding to render.
    color : bool
        Whether to add ANSI styles to trusted presentation labels.

    Returns
    -------
    str
        Multiline diagnostic block.

    Notes
    -----
    Unknown rule identifiers use ``Diagnostic.message`` as their title and
    retain all optional model fields. Known path rules also display the
    detector message so lengths, thresholds and other details remain visible.
    """
    rule_id = escape_cli_text(diagnostic.rule_id)
    paths = tuple(escape_cli_text(path) for path in diagnostic.paths)
    definition = RULES_BY_ID.get(diagnostic.rule_id)
    title = escape_cli_text(
        definition.description if definition is not None else diagnostic.message
    )

    styled_rule_id = _style(rule_id, _YELLOW, color)
    if diagnostic.line_number is None:
        lines = [styled_rule_id]
    elif paths:
        lines = [f"{styled_rule_id}  {paths[0]}:{diagnostic.line_number}"]
    else:
        lines = [f"{styled_rule_id}  line {diagnostic.line_number}"]

    lines.append(f"       {_style(title, _BOLD, color)}")

    if (
        diagnostic.line_number is None
        and definition is not None
        and diagnostic.message != definition.description
    ):
        lines.append(f"       {escape_cli_text(diagnostic.message)}")

    if diagnostic.line_number is None and paths:
        lines.append("       Paths:")
        lines.extend(f"         {path}" for path in paths)

    if diagnostic.subject is not None:
        lines.append(f"       {escape_cli_text(diagnostic.subject)}")
    if diagnostic.platform is not None:
        lines.append(f"       Platform: {escape_cli_text(diagnostic.platform)}")
    if diagnostic.suggestion is not None:
        suggestion = escape_cli_text(diagnostic.suggestion)
        lines.append(f"       Suggestion: {suggestion}")

    return "\n".join(lines)


def format_rule_list(*, color: bool) -> str:
    """Format the ordered catalog of available rules.

    Parameters
    ----------
    color : bool
        Whether to add ANSI styles to trusted presentation labels.

    Returns
    -------
    str
        Rule identifiers and descriptions without a trailing newline.
    """
    lines = [_style("Available rules", _BOLD, color)]
    lines.extend(
        f"  {_style(rule.rule_id, _YELLOW, color)}  {rule.description}"
        for rule in RULES
    )
    return "\n".join(lines)


def _format_summary(result: ScanResult, *, color: bool) -> str:
    """Format exact scan counters."""
    return "\n".join(
        (
            _style("Summary", _BOLD, color),
            f"  Python files scanned: {result.files_scanned}",
            f"  Portability issues:    {len(result.diagnostics)}",
            f"  Analysis errors:       {len(result.errors)}",
        )
    )


def format_report(result: ScanResult, *, color: bool) -> str:
    """Format diagnostics and the summary for standard output.

    Parameters
    ----------
    result : ScanResult
        Scanner result whose diagnostics and counts should be displayed.
    color : bool
        Whether to add ANSI styles to trusted presentation labels.

    Returns
    -------
    str
        Complete standard-output report without a trailing newline.
    """
    sections = [_style("PortabilityGuard", f"{_BOLD}{_CYAN}", color)]
    sections.extend(
        format_diagnostic(diagnostic, color=color) for diagnostic in result.diagnostics
    )

    if not result.diagnostics and not result.errors:
        sections.append(_style("No portability issues found.", _GREEN, color))

    sections.append(_format_summary(result, color=color))
    return "\n\n".join(sections)


def format_errors(errors: Iterable[ScanError], *, color: bool) -> str:
    """Format recoverable analysis errors for standard error.

    Parameters
    ----------
    errors : iterable of ScanError
        Discovery, reading, decoding, or parsing errors to display.
    color : bool
        Whether to add ANSI styles to trusted presentation labels.

    Returns
    -------
    str
        Error blocks separated by blank lines, without a trailing newline.
    """
    blocks = []
    for error in errors:
        label = _style("Analysis error", _RED, color)
        path = escape_cli_text(str(error.path))
        message = escape_cli_text(error.message)
        blocks.append(f"{label}  {path}\n                {message}")
    return "\n\n".join(blocks)


def format_command_error(message: str, *, color: bool) -> str:
    """Format a command or invalid-target error for standard error.

    Parameters
    ----------
    message : str
        Error details that may contain untrusted path text.
    color : bool
        Whether to add an ANSI style to the trusted error label.

    Returns
    -------
    str
        Escaped one-line command error.
    """
    label = _style("Error", _RED, color)
    return f"{label}: {escape_cli_text(message)}"

"""Tests for terminal-independent CLI presentation."""

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from portabilityguard import presentation
from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.presentation import (
    escape_cli_text,
    format_command_error,
    format_diagnostic,
    format_errors,
    format_report,
    format_rule_list,
    should_use_color,
    write_cli_text,
)
from portabilityguard.scanner import ScanError, ScanResult


class FakeTerminal:
    """Expose a configurable terminal capability for color tests."""

    def __init__(self, is_terminal: bool) -> None:
        self.is_terminal = is_terminal

    def isatty(self) -> bool:
        return self.is_terminal


class FakeWindowsTerminal(FakeTerminal):
    """Expose a Windows-compatible file descriptor for VT tests."""

    def fileno(self) -> int:
        return 7


def test_format_source_diagnostic_uses_structured_fields() -> None:
    diagnostic = Diagnostic(
        rule_id=RuleId.ABSOLUTE_PATH.value,
        paths=("config.py",),
        line_number=8,
        message="Hard-coded absolute path 'C:/Users/Alice/config.json'.",
        subject="C:/Users/Alice/config.json",
        suggestion="Use pathlib with a configurable base directory.",
    )

    assert format_diagnostic(diagnostic, color=False) == (
        "PG001  config.py:8\n"
        "       Hard-coded absolute path\n"
        "       C:/Users/Alice/config.json\n"
        "       Suggestion: Use pathlib with a configurable base directory."
    )


@pytest.mark.parametrize(
    ("rule_id", "title"),
    [
        (RuleId.ABSOLUTE_PATH.value, "Hard-coded absolute path"),
        (RuleId.MISSING_ENCODING.value, "Missing file encoding"),
        (RuleId.PLATFORM_ENV_VAR.value, "Platform-specific environment variable"),
        (RuleId.PLATFORM_COMMAND.value, "Platform-specific command"),
        (RuleId.CASE_COLLISION.value, "Case-insensitive path collision"),
        (RuleId.PLATFORM_OS_API.value, "Platform-specific OS API call"),
    ],
)
def test_format_diagnostic_has_readable_core_rule_title(
    rule_id: str, title: str
) -> None:
    diagnostic = Diagnostic(
        rule_id=rule_id,
        paths=("sample.py",),
        message="Detector detail.",
    )

    assert title in format_diagnostic(diagnostic, color=False)


def test_format_rule_list_uses_catalog_order_and_descriptions() -> None:
    assert format_rule_list(color=False) == (
        "Available rules\n"
        "  PG001  Hard-coded absolute path\n"
        "  PG002  Missing file encoding\n"
        "  PG003  Platform-specific environment variable\n"
        "  PG004  Platform-specific command\n"
        "  PG005  Case-insensitive path collision\n"
        "  PG006  Platform-specific OS API call\n"
        "  PG100  Reserved Windows device name\n"
        "  PG101  Invalid filename character\n"
        "  PG102  Trailing space or period\n"
        "  PG103  Excessive file or directory component length\n"
        "  PG104  Excessive full path length"
    )


def test_format_diagnostic_displays_platform() -> None:
    diagnostic = Diagnostic(
        rule_id=RuleId.PLATFORM_COMMAND.value,
        paths=("tasks.py",),
        line_number=3,
        message="Platform-specific command.",
        subject="robocopy",
        platform="Windows",
    )

    rendered = format_diagnostic(diagnostic, color=False)

    assert "       robocopy" in rendered
    assert "       Platform: Windows" in rendered
    assert "Suggestion:" not in rendered


def test_format_path_diagnostic_groups_every_relative_path() -> None:
    diagnostic = Diagnostic(
        rule_id=RuleId.CASE_COLLISION.value,
        paths=("docs/README.md", "docs/readme.md"),
        message="Paths collide on a case-insensitive filesystem.",
        suggestion="Rename the paths so they differ by more than letter case.",
    )

    assert format_diagnostic(diagnostic, color=False) == (
        "PG005\n"
        "       Case-insensitive path collision\n"
        "       Paths collide on a case-insensitive filesystem.\n"
        "       Paths:\n"
        "         docs/README.md\n"
        "         docs/readme.md\n"
        "       Suggestion: Rename the paths so they differ by more than letter "
        "case."
    )


def test_format_unknown_path_rule_supports_future_detectors() -> None:
    diagnostic = Diagnostic(
        rule_id="PG900",
        paths=("assets/CON.txt",),
        message="Filename is reserved on Windows.",
        platform="Windows",
        suggestion="Choose a portable filename.",
        subject="CON.txt",
    )

    assert format_diagnostic(diagnostic, color=False) == (
        "PG900\n"
        "       Filename is reserved on Windows.\n"
        "       Paths:\n"
        "         assets/CON.txt\n"
        "       CON.txt\n"
        "       Platform: Windows\n"
        "       Suggestion: Choose a portable filename."
    )


def test_format_diagnostic_handles_missing_paths() -> None:
    diagnostic = Diagnostic(
        rule_id="PG904",
        paths=(),
        line_number=4,
        message="Generic portability finding.",
    )

    assert format_diagnostic(diagnostic, color=False) == (
        "PG904  line 4\n       Generic portability finding."
    )


def test_format_report_has_exact_summary_and_diagnostic_count() -> None:
    diagnostics = (
        Diagnostic("PG100", ("first.py",), "First issue.", line_number=1),
        Diagnostic("PG101", ("second.py",), "Second issue.", line_number=2),
    )
    result = ScanResult(
        diagnostics=diagnostics,
        errors=(ScanError(path=Path("broken.py"), message="invalid syntax"),),
        files_scanned=24,
    )

    rendered = format_report(result, color=False)

    assert rendered.endswith(
        "Summary\n"
        "  Python files scanned: 24\n"
        "  Portability issues:    2\n"
        "  Analysis errors:       1"
    )
    assert "No portability issues found." not in rendered


def test_format_clean_report_has_clear_success_message() -> None:
    result = ScanResult(diagnostics=(), errors=(), files_scanned=0)

    assert format_report(result, color=False) == (
        "PortabilityGuard\n\n"
        "No portability issues found.\n\n"
        "Summary\n"
        "  Python files scanned: 0\n"
        "  Portability issues:    0\n"
        "  Analysis errors:       0"
    )


def test_format_errors_keeps_analysis_details_separate() -> None:
    errors = (
        ScanError(path=Path("broken.py"), message="invalid syntax"),
        ScanError(path=Path("unreadable.py"), message="permission denied"),
    )

    assert format_errors(errors, color=False) == (
        "Analysis error  broken.py\n"
        "                invalid syntax\n\n"
        "Analysis error  unreadable.py\n"
        "                permission denied"
    )


def test_format_command_error_escapes_untrusted_message() -> None:
    assert format_command_error("missing\npath", color=False) == r"Error: missing\npath"


def test_untrusted_fields_are_escaped_before_rendering() -> None:
    diagnostic = Diagnostic(
        rule_id="PG1\x1b00",
        paths=("bad\nname.py",),
        line_number=1,
        message="message\x07",
        platform="Win\tdows",
        suggestion="fix\x1b[31m",
        subject="subject\r",
    )
    error = ScanError(path=Path("bad\nname.py"), message="failure\x07")

    rendered = format_diagnostic(diagnostic, color=False)
    rendered_error = format_errors((error,), color=False)

    assert "\x1b" not in rendered
    assert "\x07" not in rendered
    assert "\t" not in rendered
    assert "\r" not in rendered
    assert len(rendered.splitlines()) == 5
    assert len(rendered_error.splitlines()) == 2
    assert r"PG1\x1b00" in rendered
    assert r"bad\nname.py" in rendered
    assert r"message\x07" in rendered
    assert r"Win\tdows" in rendered
    assert r"fix\x1b[31m" in rendered
    assert r"subject\r" in rendered
    assert r"bad\nname.py" in rendered_error
    assert r"failure\x07" in rendered_error


def test_escape_cli_text_keeps_printable_unicode() -> None:
    assert escape_cli_text("café") == "café"


@pytest.mark.parametrize(
    ("is_terminal", "disabled", "environment", "expected"),
    [
        (True, False, {}, True),
        (False, False, {}, False),
        (True, True, {}, False),
        (True, False, {"NO_COLOR": "1"}, False),
        (True, False, {"NO_COLOR": ""}, True),
        (True, False, {"TERM": "dumb"}, False),
    ],
)
def test_color_decision_is_terminal_and_environment_aware(
    monkeypatch: pytest.MonkeyPatch,
    is_terminal: bool,
    disabled: bool,
    environment: dict[str, str],
    expected: bool,
) -> None:
    monkeypatch.setattr(presentation.os, "name", "posix")

    assert (
        should_use_color(
            FakeTerminal(is_terminal),
            disabled=disabled,
            environment=environment,
        )
        is expected
    )


def test_color_decision_handles_stream_without_isatty() -> None:
    assert should_use_color(object(), environment={}) is False


@pytest.mark.parametrize(("enabled", "expected"), [(True, True), (False, False)])
def test_color_decision_requires_windows_virtual_terminal_support(
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,
    expected: bool,
) -> None:
    monkeypatch.setattr(presentation.os, "name", "nt")
    monkeypatch.setattr(
        presentation,
        "_enable_windows_virtual_terminal",
        lambda stream: enabled,
    )

    assert should_use_color(FakeTerminal(True), environment={}) is expected


def test_load_windows_console_functions_configures_safe_handle_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeFunction:
        def __init__(self) -> None:
            self.argtypes = None
            self.restype = None

        def __call__(self, *args: object) -> int:
            return 1

    get_mode = FakeFunction()
    set_mode = FakeFunction()
    kernel32 = SimpleNamespace(GetConsoleMode=get_mode, SetConsoleMode=set_mode)

    def get_handle(descriptor: int) -> int:
        return descriptor + 100

    monkeypatch.setitem(
        sys.modules,
        "msvcrt",
        SimpleNamespace(get_osfhandle=get_handle),
    )
    monkeypatch.setattr(
        presentation.ctypes,
        "WinDLL",
        lambda *args, **kwargs: kernel32,
        raising=False,
    )

    loaded_handle, loaded_get_mode, loaded_set_mode = (
        presentation._windows_console_functions()
    )

    assert loaded_handle(7) == 107
    assert loaded_get_mode is get_mode
    assert loaded_set_mode is set_mode
    assert get_mode.argtypes is not None
    assert get_mode.restype is presentation.ctypes.c_int
    assert set_mode.argtypes is not None
    assert set_mode.restype is presentation.ctypes.c_int


@pytest.mark.parametrize(
    ("initial_mode", "get_succeeds", "set_succeeds", "expected", "set_calls"),
    [
        (5, True, True, True, []),
        (0, False, True, False, []),
        (0, True, True, True, [(107, 5)]),
        (0, True, False, False, [(107, 5)]),
        (4, True, True, True, [(107, 5)]),
    ],
)
def test_enable_windows_virtual_terminal(
    monkeypatch: pytest.MonkeyPatch,
    initial_mode: int,
    get_succeeds: bool,
    set_succeeds: bool,
    expected: bool,
    set_calls: list[tuple[int, int]],
) -> None:
    actual_set_calls: list[tuple[int, int]] = []

    def get_mode(handle: int, mode_pointer: object) -> bool:
        assert handle == 107
        mode_pointer._obj.value = initial_mode
        return get_succeeds

    def set_mode(handle: int, mode: int) -> bool:
        actual_set_calls.append((handle, mode))
        return set_succeeds

    monkeypatch.setattr(
        presentation,
        "_windows_console_functions",
        lambda: (lambda descriptor: descriptor + 100, get_mode, set_mode),
    )

    assert (
        presentation._enable_windows_virtual_terminal(FakeWindowsTerminal(True))
        is expected
    )
    assert actual_set_calls == set_calls


def test_enable_windows_virtual_terminal_handles_unavailable_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_to_load() -> object:
        raise ImportError("Windows console API unavailable")

    monkeypatch.setattr(presentation, "_windows_console_functions", fail_to_load)

    assert (
        presentation._enable_windows_virtual_terminal(FakeWindowsTerminal(True))
        is False
    )


def test_write_cli_text_escapes_characters_unsupported_by_stream() -> None:
    stream = SimpleNamespace(encoding="ascii", written="")
    stream.write = lambda value: setattr(stream, "written", stream.written + value)

    write_cli_text(stream, "café")

    assert stream.written == r"caf\xe9" + "\n"


def test_colored_report_has_same_text_when_ansi_is_removed() -> None:
    result = ScanResult(
        diagnostics=(Diagnostic("PG100", ("sample.py",), "Future issue."),),
        errors=(),
        files_scanned=1,
    )

    plain = format_report(result, color=False)
    colored = format_report(result, color=True)

    assert "\x1b[" in colored
    assert re.sub(r"\x1b\[[0-9;]*m", "", colored) == plain


def test_colored_errors_have_same_text_when_ansi_is_removed() -> None:
    errors = (ScanError(path=Path("broken.py"), message="invalid syntax"),)

    plain = format_errors(errors, color=False)
    colored = format_errors(errors, color=True)

    assert "\x1b[" in colored
    assert re.sub(r"\x1b\[[0-9;]*m", "", colored) == plain

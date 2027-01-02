"""Tests for the PortabilityGuard command-line interface."""

import io
import json
import runpy
import sys
from importlib.metadata import version
from pathlib import Path

import pytest

from portabilityguard import cli, presentation
from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.scanner import ScanError, ScanResult


class FakeOutput(io.StringIO):
    """Capture output while exposing a configurable TTY state."""

    def __init__(self, is_terminal: bool) -> None:
        super().__init__()
        self.is_terminal = is_terminal

    def isatty(self) -> bool:
        return self.is_terminal


def test_detect_absolute_path(tmp_path, capsys):
    """Report an absolute path and return exit code 1."""
    target = tmp_path / "example.py"
    target.write_text('path = "/home/alice/data.txt"\n', encoding="utf-8")

    assert cli.main([str(target)]) == 1

    captured = capsys.readouterr()
    assert f"PG001  {target}:1" in captured.out
    assert "Hard-coded absolute path" in captured.out
    assert "/home/alice/data.txt" in captured.out
    assert "Portability issues:    1" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('open("notes.txt")\n', "Missing file encoding"),
        ('import os\ncache = os.environ["APPDATA"]\n', "APPDATA"),
        (
            'import subprocess\nsubprocess.run(["chmod", "+x", "app"])\n',
            "chmod",
        ),
        ("import os\nos.fork()\n", "os.fork"),
    ],
)
def test_report_each_source_rule(tmp_path, capsys, source, expected):
    """Report findings from every source-based diagnostic adapter."""
    target = tmp_path / "example.py"
    target.write_text(source, encoding="utf-8")

    assert cli.main([str(target)]) == 1

    captured = capsys.readouterr()
    assert expected in captured.out
    assert captured.err == ""


def test_report_multiple_rule_findings_in_one_file(tmp_path, capsys):
    """Report each independent portability rule found in one source file."""
    target = tmp_path / "multiple.py"
    target.write_text(
        "import os\n"
        "import subprocess\n"
        'path = "/etc/hosts"\n'
        'open("notes.txt")\n'
        'cache = os.environ["LOCALAPPDATA"]\n'
        'subprocess.run(["robocopy", "source", "destination"])\n'
        "os.getuid()\n",
        encoding="utf-8",
    )

    assert cli.main([str(target)]) == 1

    output = capsys.readouterr().out
    for marker in (
        "/etc/hosts",
        "Missing file encoding",
        "LOCALAPPDATA",
        "robocopy",
        "os.getuid",
    ):
        assert marker in output


def test_escape_control_characters_in_diagnostic_output(tmp_path, capsys):
    """Prevent analyzed source from injecting terminal control sequences."""
    target = tmp_path / "hostile.py"
    target.write_text('path = "/tmp/\x1b]0;title\x07"\n', encoding="utf-8")

    assert cli.main([str(target)]) == 1

    output = capsys.readouterr().out
    assert "\x1b" not in output
    assert "\x07" not in output
    assert r"\x1b]0;title\x07" in output


def test_report_case_collision_from_relative_non_python_paths(
    tmp_path, capsys, monkeypatch
):
    """Report PG005 for collected relative paths, including non-Python files."""
    safe = tmp_path / "safe.py"
    safe.write_text("value = 1\n", encoding="utf-8")

    def synthetic_walk(target, *, onerror, followlinks):
        assert followlinks is False
        yield str(tmp_path), [], ["README.md", "readme.md", "safe.py"]

    monkeypatch.setattr(cli.os, "walk", synthetic_walk)

    assert cli.main([str(tmp_path)]) == 1

    captured = capsys.readouterr()
    assert "README.md" in captured.out
    assert "readme.md" in captured.out
    assert captured.err == ""


def test_portable_file(tmp_path, capsys):
    """Return exit code 0 for a portable file."""
    target = tmp_path / "safe.py"
    target.write_text('path = "data/file.txt"\n', encoding="utf-8")

    assert cli.main([str(target)]) == 0

    captured = capsys.readouterr()
    assert "No portability issues found." in captured.out
    assert "Python files scanned: 1" in captured.out
    assert "Portability issues:    0" in captured.out
    assert "Analysis errors:       0" in captured.out
    assert captured.err == ""


def test_multiple_findings(tmp_path, capsys):
    """Report every absolute path found in a file."""
    target = tmp_path / "multiple.py"
    target.write_text(
        'first = "/etc/hosts"\nsecond = "/tmp/data.txt"\n',
        encoding="utf-8",
    )

    assert cli.main([str(target)]) == 1
    output = capsys.readouterr().out
    assert output.count("PG001  ") == 2
    assert "Portability issues:    2" in output


def test_recursive_scan(tmp_path, capsys):
    """Discover Python files recursively in deterministic order."""
    nested = tmp_path / "nested"
    nested.mkdir()

    first = tmp_path / "a.py"
    second = nested / "b.py"

    first.write_text('path = "/tmp/first.txt"\n', encoding="utf-8")
    second.write_text('path = "/tmp/second.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 1

    output = capsys.readouterr().out
    assert output.index(str(first)) < output.index(str(second))
    assert "Python files scanned: 2" in output
    assert "Portability issues:    2" in output


@pytest.mark.parametrize("directory", [".git", ".venv", "venv", "__pycache__"])
def test_excluded_directories(tmp_path, capsys, directory):
    """Ignore Python files inside excluded directories."""
    excluded = tmp_path / directory
    excluded.mkdir()

    target = excluded / "ignored.py"
    target.write_text('path = "/tmp/ignored.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "Python files scanned: 0" in output
    assert "Portability issues:    0" in output
    assert "ignored.py" not in output


def test_ignore_non_python_files(tmp_path, capsys):
    """Ignore non-Python files during directory scans."""
    target = tmp_path / "example.txt"
    target.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "Python files scanned: 0" in output
    assert "Portability issues:    0" in output
    assert "/tmp/data.txt" not in output


def test_empty_directory(tmp_path):
    """Return exit code 0 for an empty directory."""
    assert cli.main([str(tmp_path)]) == 0


def test_missing_file(tmp_path, capsys):
    """Report a nonexistent target without a traceback."""
    target = tmp_path / "missing.py"

    assert cli.main([str(target)]) == 2

    captured = capsys.readouterr()
    assert "Path does not exist" in captured.err
    assert "Traceback" not in captured.err


def test_invalid_file_extension(tmp_path, capsys):
    """Reject a non-Python file supplied directly."""
    target = tmp_path / "example.txt"
    target.write_text("example", encoding="utf-8")

    assert cli.main([str(target)]) == 2
    assert "Expected a Python file" in capsys.readouterr().err


def test_invalid_python_syntax(tmp_path, capsys):
    """Report syntax errors without a traceback."""
    target = tmp_path / "invalid.py"
    target.write_text("def broken(:\n", encoding="utf-8")

    assert cli.main([str(target)]) == 2

    captured = capsys.readouterr()
    assert "Analysis error" in captured.err
    assert "Traceback" not in captured.err


def test_read_error(tmp_path, capsys, monkeypatch):
    """Handle unreadable files independently of OS permissions."""
    target = tmp_path / "unreadable.py"
    target.touch()

    def fail_open(*args, **kwargs):
        raise PermissionError("Permission denied")

    monkeypatch.setattr(cli.tokenize, "open", fail_open)

    assert cli.main([str(target)]) == 2
    assert "Permission denied" in capsys.readouterr().err


def test_directory_walk_error(tmp_path, capsys, monkeypatch):
    """Handle errors during recursive directory traversal."""

    def fail_walk(*args, **kwargs):
        kwargs["onerror"](PermissionError("Permission denied"))
        return iter(())

    monkeypatch.setattr(cli.os, "walk", fail_walk)

    assert cli.main([str(tmp_path)]) == 2
    assert "Permission denied" in capsys.readouterr().err


def test_directory_walk_error_does_not_discard_other_analysis(
    tmp_path, capsys, monkeypatch
):
    """Keep scanning discovered files after a recoverable traversal error."""
    valid = tmp_path / "valid.py"
    valid.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    def partial_walk(target, *, onerror, followlinks):
        onerror(PermissionError(13, "Permission denied", str(tmp_path / "blocked")))
        yield str(tmp_path), [], ["valid.py"]

    monkeypatch.setattr(cli.os, "walk", partial_walk)

    assert cli.main([str(tmp_path)]) == 2

    captured = capsys.readouterr()
    assert "Hard-coded absolute path" in captured.out
    assert "/tmp/data.txt" in captured.out
    assert "Permission denied" in captured.err


def test_declared_source_encoding(tmp_path, capsys):
    """Respect the encoding declared in a Python source file."""
    target = tmp_path / "encoded.py"
    target.write_bytes(
        '# coding: latin-1\npath = "/tmp/caf\xe9.txt"\n'.encode("latin-1")
    )

    assert cli.main([str(target)]) == 1
    assert "/tmp/caf\u00e9.txt" in capsys.readouterr().out


def test_invalid_encoding(tmp_path, capsys):
    """Handle source decoding errors."""
    target = tmp_path / "invalid_encoding.py"
    target.write_bytes(b"# coding: ascii\n# comment\nvalue = '\xff'\n")

    assert cli.main([str(target)]) == 2
    assert "Analysis error" in capsys.readouterr().err


def test_errors_take_precedence(tmp_path, capsys):
    """Return exit code 2 when findings and errors coexist."""
    invalid = tmp_path / "a_invalid.py"
    valid = tmp_path / "b_valid.py"

    invalid.write_text("def broken(:\n", encoding="utf-8")
    valid.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 2

    captured = capsys.readouterr()
    assert "Hard-coded absolute path" in captured.out
    assert "Analysis error" in captured.err


def test_missing_argument(capsys):
    """Return exit code 2 when no target is provided."""
    with pytest.raises(SystemExit) as error:
        cli.main([])

    assert error.value.code == 2
    assert "usage:" in capsys.readouterr().err


def test_help(capsys):
    """Display command-line help."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--help"])

    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "usage:" in output
    assert "--version" in output
    assert "--no-color" in output
    assert "--select" in output
    assert "--ignore" in output
    assert "--list-rules" in output
    assert "--exclude" in output
    assert "--format" in output


def test_list_rules_does_not_require_or_scan_a_target(capsys, monkeypatch):
    """List the central rule catalog without invoking discovery."""

    def forbidden_scan(*args, **kwargs):
        pytest.fail("the scanner must not run for --list-rules")

    monkeypatch.setattr(cli, "scan_target", forbidden_scan)

    assert cli.main(["--list-rules"]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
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
        "  PG104  Excessive full path length\n"
    )
    assert captured.err == ""


def test_list_rules_rejects_json_format(capsys):
    """Reject an undefined JSON catalog schema explicitly."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--list-rules", "--format", "json"])

    assert error.value.code == 2
    assert (
        "--list-rules cannot be combined with --format json" in capsys.readouterr().err
    )


def test_list_rules_still_validates_configuration_options(capsys):
    """Reject invalid scan options even when catalog listing needs no target."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--list-rules", "--select", "PG999"])

    assert error.value.code == 2
    assert "Unknown rule identifier(s): PG999" in capsys.readouterr().err


def test_rule_selection_and_ignore_priority(tmp_path, capsys):
    """Run only selected rules and apply ignored identifiers last."""
    target = tmp_path / "sample.py"
    target.write_text('path = "/etc/hosts"\nopen("notes.txt")\n', encoding="utf-8")

    assert (
        cli.main(
            [
                "--select",
                "PG001,PG002",
                "--ignore",
                "PG001",
                str(target),
            ]
        )
        == 1
    )

    output = capsys.readouterr().out
    assert "PG002" in output
    assert "PG001" not in output
    assert "/etc/hosts" not in output


def test_ignoring_all_rules_keeps_empty_configuration(tmp_path, capsys):
    """Do not reactivate defaults when every rule is ignored."""
    target = tmp_path / "invalid.py"
    target.write_text("def broken(:\n", encoding="utf-8")
    ignored = ",".join(rule.value for rule in RuleId)

    assert cli.main(["--ignore", ignored, str(target)]) == 0

    captured = capsys.readouterr()
    assert "Python files scanned: 0" in captured.out
    assert "Portability issues:    0" in captured.out
    assert "Analysis errors:       0" in captured.out
    assert captured.err == ""


def test_invalid_rule_identifiers_are_explicit(capsys):
    """Reject every unknown selected or ignored identifier together."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--select", "PG999", "--ignore", "PG998", "project"])

    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "Unknown rule identifier(s): PG998, PG999" in message
    assert "Available rules: PG001, PG002, PG003, PG004, PG005, PG006" in message


def test_invalid_rule_identifier_cannot_inject_terminal_controls(capsys):
    """Escape control characters before argparse writes an option error."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--select", "PG999\x1b[2J\nINJECTED", "project"])

    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "\x1b" not in message
    assert r"PG999\x1b[2J\nINJECTED" in message


def test_cli_exclusions_apply_before_pg005(tmp_path, capsys, monkeypatch):
    """Remove an excluded file from path collision input."""
    safe = tmp_path / "safe.py"
    safe.write_text("value = 1\n", encoding="utf-8")

    def synthetic_walk(target, *, onerror, followlinks):
        yield str(tmp_path), [], ["README.md", "readme.md", "safe.py"]

    monkeypatch.setattr(cli.os, "walk", synthetic_walk)

    assert cli.main(["--exclude", "readme.md", str(tmp_path)]) == 0

    output = capsys.readouterr().out
    assert "PG005" not in output
    assert "Portability issues:    0" in output


def test_explicit_text_format_preserves_default_output(tmp_path, capsys):
    """Keep the historical report byte-for-byte as the text default."""
    target = tmp_path / "safe.py"
    target.write_text("value = 1\n", encoding="utf-8")

    assert cli.main([str(target)]) == 0
    default = capsys.readouterr()
    assert cli.main(["--format", "text", str(target)]) == 0
    explicit = capsys.readouterr()

    assert explicit == default


@pytest.mark.parametrize(
    ("result", "expected_code"),
    [
        (ScanResult((), (), 1), 0),
        (ScanResult((Diagnostic("PG100", ("é.py",), "Issue."),), (), 1), 1),
        (ScanResult((), (ScanError(Path("cassé.py"), "invalid syntax"),), 1), 2),
    ],
)
def test_json_format_is_the_only_stdout_document(
    monkeypatch, capsys, result, expected_code
):
    """Emit one parseable JSON document for every completed exit status."""
    monkeypatch.setattr(cli, "scan_target", lambda *args, **kwargs: result)

    assert cli.main(["--format", "json", "projet-é"]) == expected_code

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["target"] == "projet-é"
    assert payload["files_scanned"] == result.files_scanned
    assert payload["summary"]["portability_issues"] == len(result.diagnostics)
    assert payload["summary"]["analysis_errors"] == len(result.errors)
    assert "\x1b[" not in captured.out
    assert captured.err == ""


def test_json_format_reports_missing_target_as_valid_json(tmp_path, capsys):
    """Represent target-validation failures with the same JSON schema."""
    target = tmp_path / "missing.py"

    assert cli.main(["--format", "json", str(target)]) == 2

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["target"] == str(target)
    assert payload["files_scanned"] == 0
    assert payload["diagnostics"] == []
    assert payload["errors"][0]["path"] == str(target)
    assert "Path does not exist" in payload["errors"][0]["message"]
    assert payload["summary"]["analysis_errors"] == 1
    assert captured.err == ""


def test_json_format_reports_target_os_error_as_valid_json(monkeypatch, capsys):
    """Serialize an inaccessible target failure without stderr text."""

    def inaccessible_target(*args, **kwargs):
        raise PermissionError("Permission denied")

    monkeypatch.setattr(cli, "scan_target", inaccessible_target)

    assert cli.main(["--format", "json", "blocked"]) == 2

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["target"] == "blocked"
    assert payload["errors"] == [{"path": "blocked", "message": "Permission denied"}]
    assert captured.err == ""


def test_json_format_preserves_every_pg005_path(tmp_path, capsys, monkeypatch):
    """Keep the complete collision group through CLI JSON integration."""
    safe = tmp_path / "safe.py"
    safe.write_text("value = 1\n", encoding="utf-8")

    def synthetic_walk(target, *, onerror, followlinks):
        yield str(tmp_path), [], ["README.md", "readme.md", "safe.py"]

    monkeypatch.setattr(cli.os, "walk", synthetic_walk)

    assert cli.main(["--format", "json", str(tmp_path)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["diagnostics"][0]["rule_id"] == "PG005"
    assert payload["diagnostics"][0]["paths"] == ["README.md", "readme.md"]


def test_select_disables_pg005_even_when_collision_exists(
    tmp_path, capsys, monkeypatch
):
    """Do not run the path adapter unless PG005 is active."""
    safe = tmp_path / "safe.py"
    safe.write_text("value = 1\n", encoding="utf-8")

    def synthetic_walk(target, *, onerror, followlinks):
        yield str(tmp_path), [], ["README.md", "readme.md", "safe.py"]

    monkeypatch.setattr(cli.os, "walk", synthetic_walk)

    assert cli.main(["--format", "json", "--select", "PG001", str(tmp_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["files_scanned"] == 1
    assert payload["diagnostics"] == []


def test_json_format_never_enables_terminal_colors(tmp_path, monkeypatch):
    """Keep machine output free of ANSI escapes even on a TTY."""
    target = tmp_path / "issue.py"
    target.write_text('path = "/etc/hosts"\n', encoding="utf-8")
    output = FakeOutput(is_terminal=True)
    errors = FakeOutput(is_terminal=True)
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stderr", errors)

    assert cli.main(["--format", "json", str(target)]) == 1

    assert json.loads(output.getvalue())["diagnostics"][0]["rule_id"] == "PG001"
    assert "\x1b[" not in output.getvalue()
    assert errors.getvalue() == ""


def test_version(capsys):
    """Display the installed package version without scanning."""
    with pytest.raises(SystemExit) as error:
        cli.main(["--version"])

    assert error.value.code == 0
    assert (
        capsys.readouterr().out == f"portabilityguard {version('portabilityguard')}\n"
    )


@pytest.mark.parametrize(
    ("diagnostics", "errors", "expected_code"),
    [
        ((), (), 0),
        ((Diagnostic("PG100", ("file.py",), "Issue."),), (), 1),
        ((), (ScanError(Path("broken.py"), "invalid syntax"),), 2),
        (
            (Diagnostic("PG100", ("file.py",), "Issue."),),
            (ScanError(Path("broken.py"), "invalid syntax"),),
            2,
        ),
    ],
)
def test_exit_codes_and_stream_separation(
    monkeypatch, capsys, diagnostics, errors, expected_code
):
    """Preserve exit codes while keeping analysis errors on stderr."""
    result = ScanResult(
        diagnostics=diagnostics,
        errors=errors,
        files_scanned=3,
    )
    monkeypatch.setattr(cli, "scan_target", lambda *args, **kwargs: result)

    assert cli.main(["project"]) == expected_code

    captured = capsys.readouterr()
    assert "Python files scanned: 3" in captured.out
    assert "Portability issues:" in captured.out
    assert ("Analysis error" in captured.err) is bool(errors)
    assert "\x1b[" not in captured.out
    assert "\x1b[" not in captured.err


def test_no_color_overrides_interactive_terminal(tmp_path, monkeypatch):
    """Force plain output when --no-color is used on a TTY."""
    target = tmp_path / "issue.py"
    target.write_text('path = "/etc/hosts"\n', encoding="utf-8")
    output = FakeOutput(is_terminal=True)
    errors = FakeOutput(is_terminal=True)
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stderr", errors)

    assert cli.main(["--no-color", str(target)]) == 1

    assert "\x1b[" not in output.getvalue()
    assert errors.getvalue() == ""


def test_interactive_terminal_uses_color(tmp_path, monkeypatch):
    """Use ANSI styles for an interactive compatible terminal."""
    target = tmp_path / "issue.py"
    target.write_text('path = "/etc/hosts"\n', encoding="utf-8")
    output = FakeOutput(is_terminal=True)
    errors = FakeOutput(is_terminal=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr(
        presentation,
        "_enable_windows_virtual_terminal",
        lambda stream: True,
    )
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stderr", errors)

    assert cli.main([str(target)]) == 1

    assert "\x1b[" in output.getvalue()
    assert errors.getvalue() == ""


def test_stdout_and_stderr_choose_color_independently(monkeypatch):
    """Keep redirected errors plain when standard output is interactive."""
    result = ScanResult(
        diagnostics=(Diagnostic("PG100", ("file.py",), "Issue."),),
        errors=(ScanError(Path("broken.py"), "invalid syntax"),),
        files_scanned=2,
    )
    output = FakeOutput(is_terminal=True)
    errors = FakeOutput(is_terminal=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr(
        presentation,
        "_enable_windows_virtual_terminal",
        lambda stream: True,
    )
    monkeypatch.setattr(cli, "scan_target", lambda *args, **kwargs: result)
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stderr", errors)

    assert cli.main(["project"]) == 2

    assert "\x1b[" in output.getvalue()
    assert "\x1b[" not in errors.getvalue()
    assert "Analysis error" in errors.getvalue()


def test_limited_stdout_encoding_preserves_exit_code(monkeypatch):
    """Escape diagnostic text that a redirected output cannot encode."""
    result = ScanResult(
        diagnostics=(Diagnostic("PG100", ("café.py",), "Unicode path."),),
        errors=(),
        files_scanned=1,
    )
    buffer = io.BytesIO()
    output = io.TextIOWrapper(buffer, encoding="ascii", errors="strict")
    errors = io.StringIO()
    monkeypatch.setattr(cli, "scan_target", lambda *args, **kwargs: result)
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stderr", errors)

    assert cli.main(["project"]) == 1

    output.flush()
    assert r"caf\xe9.py" in buffer.getvalue().decode("ascii")
    assert errors.getvalue() == ""


def test_limited_stderr_encoding_preserves_exit_code(monkeypatch):
    """Escape analysis errors that a redirected error stream cannot encode."""
    result = ScanResult(
        diagnostics=(),
        errors=(ScanError(Path("café.py"), "permission denied"),),
        files_scanned=1,
    )
    output = io.StringIO()
    buffer = io.BytesIO()
    errors = io.TextIOWrapper(buffer, encoding="ascii", errors="strict")
    monkeypatch.setattr(cli, "scan_target", lambda *args, **kwargs: result)
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stderr", errors)

    assert cli.main(["project"]) == 2

    errors.flush()
    assert r"caf\xe9.py" in buffer.getvalue().decode("ascii")
    assert "Python files scanned: 1" in output.getvalue()


def test_module_entry_point(tmp_path, monkeypatch):
    """Execute the package through its module entry point."""
    target = tmp_path / "safe.py"
    target.write_text("value = 42\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["portabilityguard", str(target)])

    with pytest.raises(SystemExit) as error:
        runpy.run_module("portabilityguard", run_name="__main__")

    assert error.value.code == 0


def test_module_import_does_not_run_cli(monkeypatch):
    """Ensure importing the entry point does not execute the CLI."""

    def unexpected_call(*args, **kwargs):
        pytest.fail("CLI must not run when imported")

    monkeypatch.setattr(cli, "main", unexpected_call)

    runpy.run_module(
        "portabilityguard.__main__",
        run_name="portabilityguard_test",
    )


def test_json_reports_io_and_path_encoding_findings(tmp_path, capsys):
    """Export expanded PG002 findings through the scanner and CLI."""
    target = tmp_path / "example.py"
    target.write_text(
        'import io\nfrom pathlib import Path\nio.open("a")\nPath("b").open()\n',
        encoding="utf-8",
    )

    assert cli.main(["--format", "json", "--select", "PG002", str(target)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert [
        (item["rule_id"], item["line_number"]) for item in report["diagnostics"]
    ] == [
        ("PG002", 3),
        ("PG002", 4),
    ]

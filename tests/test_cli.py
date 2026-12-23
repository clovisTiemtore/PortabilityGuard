"""Tests for the PortabilityGuard command-line interface."""

import runpy
import sys

import pytest

from portabilityguard import cli


def test_detect_absolute_path(tmp_path, capsys):
    """Report an absolute path and return exit code 1."""
    target = tmp_path / "example.py"
    target.write_text('path = "/home/alice/data.txt"\n', encoding="utf-8")

    assert cli.main([str(target)]) == 1

    captured = capsys.readouterr()
    assert f"{target}:1: absolute path detected: /home/alice/data.txt" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('open("notes.txt")\n', "open() uses text mode"),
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
        "open() uses text mode",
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
    assert captured.out == ""
    assert captured.err == ""


def test_multiple_findings(tmp_path, capsys):
    """Report every absolute path found in a file."""
    target = tmp_path / "multiple.py"
    target.write_text(
        'first = "/etc/hosts"\nsecond = "/tmp/data.txt"\n',
        encoding="utf-8",
    )

    assert cli.main([str(target)]) == 1
    assert len(capsys.readouterr().out.splitlines()) == 2


def test_recursive_scan(tmp_path, capsys):
    """Discover Python files recursively in deterministic order."""
    nested = tmp_path / "nested"
    nested.mkdir()

    first = tmp_path / "a.py"
    second = nested / "b.py"

    first.write_text('path = "/tmp/first.txt"\n', encoding="utf-8")
    second.write_text('path = "/tmp/second.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 1

    output = capsys.readouterr().out.splitlines()
    assert len(output) == 2
    assert str(first) in output[0]
    assert str(second) in output[1]


@pytest.mark.parametrize("directory", [".git", ".venv", "venv", "__pycache__"])
def test_excluded_directories(tmp_path, capsys, directory):
    """Ignore Python files inside excluded directories."""
    excluded = tmp_path / directory
    excluded.mkdir()

    target = excluded / "ignored.py"
    target.write_text('path = "/tmp/ignored.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == ""


def test_ignore_non_python_files(tmp_path, capsys):
    """Ignore non-Python files during directory scans."""
    target = tmp_path / "example.txt"
    target.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == ""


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
    assert "analysis error" in captured.err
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
    assert "absolute path detected: /tmp/data.txt" in captured.out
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
    assert "analysis error" in capsys.readouterr().err


def test_errors_take_precedence(tmp_path, capsys):
    """Return exit code 2 when findings and errors coexist."""
    invalid = tmp_path / "a_invalid.py"
    valid = tmp_path / "b_valid.py"

    invalid.write_text("def broken(:\n", encoding="utf-8")
    valid.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    assert cli.main([str(tmp_path)]) == 2

    captured = capsys.readouterr()
    assert "absolute path detected" in captured.out
    assert "analysis error" in captured.err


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
    assert "usage:" in capsys.readouterr().out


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

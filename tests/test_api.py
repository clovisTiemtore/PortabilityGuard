"""Tests for the public Python scanning API."""

from pathlib import Path

import pytest

from portabilityguard import scanner
from portabilityguard.api import (
    ConfigurationError,
    ScanError,
    ScanResult,
    scan_project,
    scan_source,
)


def test_source_and_file_return_the_same_sorted_diagnostics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = (
        "import os, subprocess\n"
        "os.fork()\n"
        'open("notes.txt")\n'
        'cache = os.environ["APPDATA"]\n'
        'subprocess.run(["chmod", "+x", "app"])\n'
        'path = "/etc/hosts"\n'
        "raise RuntimeError('must never execute')\n"
    )
    target = tmp_path / "app.py"
    target.write_text(source, encoding="utf-8")

    result = scan_source(source, file_path=target)

    assert isinstance(result, ScanResult)
    assert result == scan_project(str(target))
    assert result.errors == ()
    assert result.files_scanned == 1
    assert [item.rule_id for item in result.diagnostics] == [
        "PG006",
        "PG002",
        "PG003",
        "PG004",
        "PG001",
    ]
    assert all(item.paths == (str(target),) for item in result.diagnostics)
    assert capsys.readouterr() == ("", "")


def test_source_uses_label_without_discovery_or_file_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*args, **kwargs):
        pytest.fail("In-memory analysis must not access the filesystem")

    monkeypatch.setattr(scanner, "discover_paths", forbidden)
    monkeypatch.setattr(scanner, "read_python_source", forbidden)
    result = scan_source('open("notes.txt")', "missing.py")
    assert result.diagnostics[0].paths == ("missing.py",)
    assert scan_source("value = 1").diagnostics == ()


@pytest.mark.parametrize(
    "label", ["notebook://session/cell-1", "./app.py", "src//app.py"]
)
def test_source_preserves_literal_label_for_diagnostics_and_errors(label: str) -> None:
    result = scan_source('open("notes.txt")', file_path=label)
    assert result.diagnostics[0].paths == (label,)

    broken = scan_source("def broken(:", file_path=label)
    assert broken.errors[0].path == label


def test_source_syntax_error_is_returned_without_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = scan_source("def broken(:")
    assert result.files_scanned == 1
    assert result.diagnostics == ()
    (error,) = result.errors
    assert isinstance(error, ScanError)
    assert error.path == "<string>"
    assert error.message
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("failure", [MemoryError, RecursionError])
def test_source_reports_parser_resource_limits(
    monkeypatch: pytest.MonkeyPatch, failure: type[Exception]
) -> None:
    def fail(*args, **kwargs):
        raise failure

    monkeypatch.setattr(scanner, "run_source_adapters", fail)
    result = scan_source("pass", file_path="sample.py")
    assert result.errors == (
        ScanError("sample.py", "analysis exceeded parser resource limits"),
    )


def test_source_requires_text() -> None:
    with pytest.raises(TypeError, match="source must be a string"):
        scan_source(b"pass")


def test_source_skips_path_rules_even_when_selected() -> None:
    # A path-only selection must not parse even malformed source.
    assert scan_source("def broken(:", select="PG005") == ScanResult((), ())
    result = scan_source('open("file.txt")', select=["PG005", "PG002"])
    assert [item.rule_id for item in result.diagnostics] == ["PG002"]


@pytest.mark.parametrize("scan", [scan_project, scan_source])
def test_rule_options_use_selection_then_ignore(scan, tmp_path: Path) -> None:
    source = 'path = "/etc/hosts"\nopen("file.txt")\nos.fork()'
    target = tmp_path / "sample.py"
    target.write_text(source, encoding="utf-8")
    value = target if scan is scan_project else source

    result = scan(value, select=["PG002", "PG001", "PG002"], ignore="PG001")
    assert [item.rule_id for item in result.diagnostics] == ["PG002"]
    assert scan(value, select=[], ignore=[]).files_scanned == 0
    assert scan(value, select="PG002", ignore=["PG002"]) == ScanResult((), ())
    assert scan(value, select="PG001,PG002", ignore=()).diagnostics == (
        scan(value, select=("PG001", "PG002")).diagnostics
    )
    assert scan(value, ignore="PG001,PG002").diagnostics == (
        scan(value, ignore=["PG001", "PG002"]).diagnostics
    )


@pytest.mark.parametrize("scan", [scan_project, scan_source])
@pytest.mark.parametrize(
    "options",
    [
        {"select": ["PG999"]},
        {"ignore": "PG999"},
        {"select": [""]},
        {"ignore": ""},
        {"select": ["PG001,PG002"]},
        {"ignore": ["PG001,PG002"]},
    ],
)
def test_invalid_rule_options_raise_configuration_error(scan, options) -> None:
    with pytest.raises(ConfigurationError):
        scan("missing.py", **options)


def test_project_exclusions_and_recoverable_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    generated = tmp_path / "generated" / "api"
    generated.mkdir(parents=True)
    (generated / "skip.py").write_text("def broken(:", encoding="utf-8")
    (tmp_path / "other.py").write_text("os.fork()", encoding="utf-8")
    broken = tmp_path / "bad.py"
    broken.write_text("def broken(:", encoding="utf-8")
    valid = tmp_path / "valid.py"
    valid.write_text('open("file.txt")', encoding="utf-8")

    result = scan_project(tmp_path, exclude=[r"generated\api", "other.py"])

    assert result.files_scanned == 2
    assert [error.path for error in result.errors] == [broken]
    assert [item.paths for item in result.diagnostics] == [(str(valid),)]
    assert scan_project(valid, exclude="valid.py") == ScanResult((), ())
    assert capsys.readouterr() == ("", "")


def test_project_exclusions_preserve_commas_in_collection_items(tmp_path: Path) -> None:
    for name in ("data,old", "data", "old"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "sample.py").write_text('open("notes.txt")', encoding="utf-8")

    literal = scan_project(tmp_path, exclude=["data,old"])
    separated = scan_project(tmp_path, exclude="data,old")

    assert literal.files_scanned == 2
    assert {item.paths for item in literal.diagnostics} == {
        (str(tmp_path / "data" / "sample.py"),),
        (str(tmp_path / "old" / "sample.py"),),
    }
    assert separated.files_scanned == 1
    assert separated.diagnostics[0].paths == (str(tmp_path / "data,old" / "sample.py"),)


def test_project_path_rules_use_the_filtered_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Use a synthetic inventory on case-insensitive filesystems too.
    def walk(target, *, onerror, followlinks):
        yield str(target), [], ["README.md", "readme.md", "broken.py"]

    monkeypatch.setattr(scanner.os, "walk", walk)
    (tmp_path / "broken.py").write_text("def broken(:", encoding="utf-8")
    result = scan_project(tmp_path, select="PG005")
    assert result.files_scanned == 0
    assert result.errors == ()
    assert [item.paths for item in result.diagnostics] == [("README.md", "readme.md")]
    filtered = scan_project(tmp_path, select="PG005", exclude="readme.md")
    assert filtered == ScanResult((), ())


def test_project_rejects_invalid_exclusions_and_targets(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="Invalid exclusion"):
        scan_project(tmp_path, exclude=["../outside"])
    with pytest.raises(ValueError, match="Path does not exist"):
        scan_project(tmp_path / "missing.py")
    text = tmp_path / "notes.txt"
    text.touch()
    with pytest.raises(ValueError, match="Expected a Python file"):
        scan_project(text)

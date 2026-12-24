"""Tests for the unified portability scanner."""

import io
import os
import tokenize
from pathlib import Path
from types import SimpleNamespace

import pytest

import portabilityguard.scanner as scanner
from portabilityguard.configuration import ScanConfiguration, build_scan_configuration
from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.rules import RULES_BY_ID, RuleDefinition
from portabilityguard.scanner import (
    discover_paths,
    read_python_source,
    run_source_adapters,
    scan_target,
    sort_diagnostics,
)


def test_discover_single_python_file(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text("value = 1\n", encoding="utf-8")

    discovery = discover_paths(target)

    assert discovery.python_files == (target,)
    assert discovery.relative_paths == ("sample.py",)
    assert discovery.errors == ()


def test_discover_rejects_non_python_file(tmp_path: Path) -> None:
    target = tmp_path / "sample.txt"
    target.write_text("text\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Expected a Python file"):
        discover_paths(target)


def test_discover_rejects_missing_target(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Path does not exist"):
        discover_paths(tmp_path / "missing.py")


def test_discover_project_collects_relative_files_and_directories(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    assets = tmp_path / "assets"
    package.mkdir()
    assets.mkdir()
    module = package / "module.py"
    module.write_text("value = 1\n", encoding="utf-8")
    (assets / "logo.svg").write_text("<svg/>\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("project\n", encoding="utf-8")

    discovery = discover_paths(tmp_path)

    assert discovery.python_files == (module,)
    assert discovery.relative_paths == (
        "README.md",
        "assets",
        "assets/logo.svg",
        "package",
        "package/module.py",
    )
    assert discovery.errors == ()


def test_discover_applies_additional_exclusions_before_collecting_paths(
    tmp_path: Path,
) -> None:
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "ignored.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "package" / "build").mkdir(parents=True)
    (tmp_path / "package" / "build" / "ignored.txt").write_text(
        "ignored\n", encoding="utf-8"
    )
    (tmp_path / "generated" / "api").mkdir(parents=True)
    (tmp_path / "generated" / "api" / "ignored.py").write_text(
        "value = 1\n", encoding="utf-8"
    )
    visible = tmp_path / "generated" / "apis" / "visible.py"
    visible.parent.mkdir(parents=True)
    visible.write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "skip.py").write_text("value = 1\n", encoding="utf-8")

    discovery = discover_paths(
        tmp_path,
        excluded_paths=("build", "generated/api", "skip.py"),
    )

    assert discovery.python_files == (visible,)
    assert discovery.relative_paths == (
        "generated",
        "generated/apis",
        "generated/apis/visible.py",
        "package",
    )


def test_discover_can_exclude_a_direct_python_target(tmp_path: Path) -> None:
    target = tmp_path / "ignored.py"
    target.write_text("value = 1\n", encoding="utf-8")

    discovery = discover_paths(target, excluded_paths=("ignored.py",))

    assert discovery.python_files == ()
    assert discovery.relative_paths == ()
    assert discovery.errors == ()


def test_discover_defensively_skips_excluded_root_from_custom_walker(
    tmp_path: Path,
) -> None:
    excluded_root = tmp_path / "generated" / "api"

    def stubborn_walk(target, *, onerror, followlinks):
        directories = ["nested"]
        yield str(excluded_root), directories, ["ignored.py"]
        assert directories == []

    discovery = discover_paths(
        tmp_path,
        walk=stubborn_walk,
        excluded_paths=("generated/api",),
    )

    assert discovery.python_files == ()
    assert discovery.relative_paths == ()
    assert discovery.errors == ()


@pytest.mark.parametrize("directory", [".git", ".venv", "venv", "__pycache__"])
def test_discover_excludes_directory_and_its_paths(
    tmp_path: Path, directory: str
) -> None:
    excluded = tmp_path / directory
    excluded.mkdir()
    (excluded / "ignored.py").write_text(
        'path = "/tmp/ignored.txt"\n', encoding="utf-8"
    )
    visible = tmp_path / "visible.py"
    visible.write_text("value = 1\n", encoding="utf-8")

    discovery = discover_paths(tmp_path)

    assert discovery.python_files == (visible,)
    assert discovery.relative_paths == ("visible.py",)


def test_discover_avoids_file_and_directory_symbolic_links(tmp_path: Path) -> None:
    real_directory = tmp_path / "real"
    real_directory.mkdir()
    real_file = real_directory / "module.py"
    real_file.write_text("value = 1\n", encoding="utf-8")
    linked_file = tmp_path / "linked.py"
    linked_directory = tmp_path / "linked-directory"

    try:
        linked_file.symlink_to(real_file)
        linked_directory.symlink_to(real_directory, target_is_directory=True)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"symbolic links are unavailable: {error}")

    discovery = discover_paths(tmp_path)

    assert discovery.python_files == (real_file,)
    assert discovery.relative_paths == ("real", "real/module.py")


@pytest.mark.parametrize(
    ("attributes", "expected"),
    [
        (scanner.stat.FILE_ATTRIBUTE_REPARSE_POINT, True),
        (0, False),
    ],
)
def test_windows_reparse_points_are_treated_as_link_like_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attributes: int,
    expected: bool,
) -> None:
    directory = tmp_path / "directory"
    monkeypatch.setattr(Path, "is_symlink", lambda self: False)
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda self: SimpleNamespace(st_file_attributes=attributes),
    )

    assert scanner._is_link_like_directory(directory, is_windows=True) is expected


def test_unavailable_windows_reparse_metadata_is_not_treated_as_a_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = tmp_path / "vanished"
    monkeypatch.setattr(Path, "is_symlink", lambda self: False)

    def fail_lstat(self):
        raise FileNotFoundError(str(self))

    monkeypatch.setattr(Path, "lstat", fail_lstat)

    assert scanner._is_link_like_directory(directory, is_windows=True) is False


def test_discover_does_not_analyze_special_python_file(tmp_path: Path) -> None:
    if not hasattr(os, "mkfifo"):
        pytest.skip("FIFO files are unavailable")

    fifo = tmp_path / "blocked.py"
    os.mkfifo(fifo)

    discovery = discover_paths(tmp_path)

    assert discovery.python_files == ()
    assert discovery.relative_paths == ("blocked.py",)


def test_discover_records_error_for_vanished_python_file(tmp_path: Path) -> None:
    def stale_walk(target, *, onerror, followlinks):
        yield str(tmp_path), [], ["vanished.py"]

    discovery = discover_paths(tmp_path, walk=stale_walk)

    assert discovery.python_files == ()
    assert discovery.relative_paths == ("vanished.py",)
    assert len(discovery.errors) == 1
    assert discovery.errors[0].path == tmp_path / "vanished.py"
    assert "vanished.py" in discovery.errors[0].message


def test_discover_rejects_symbolic_link_target(tmp_path: Path) -> None:
    real_file = tmp_path / "real.py"
    real_file.write_text("value = 1\n", encoding="utf-8")
    linked_file = tmp_path / "linked.py"

    try:
        linked_file.symlink_to(real_file)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"symbolic links are unavailable: {error}")

    with pytest.raises(ValueError, match="symbolic link"):
        discover_paths(linked_file)


def test_discover_records_walk_error_and_keeps_discovered_paths(
    tmp_path: Path,
) -> None:
    valid = tmp_path / "valid.py"
    valid.write_text("value = 1\n", encoding="utf-8")
    blocked = tmp_path / "blocked"

    def fake_walk(target, *, onerror, followlinks):
        assert Path(target) == tmp_path
        assert followlinks is False
        onerror(PermissionError(13, "Permission denied", str(blocked)))
        yield str(tmp_path), [], ["valid.py"]

    discovery = discover_paths(tmp_path, walk=fake_walk)

    assert discovery.python_files == (valid,)
    assert discovery.relative_paths == ("valid.py",)
    assert len(discovery.errors) == 1
    assert discovery.errors[0].path == blocked
    assert "Permission denied" in discovery.errors[0].message


def test_discover_records_error_raised_directly_by_walker(tmp_path: Path) -> None:
    blocked = tmp_path / "blocked"

    def failing_walk(target, *, onerror, followlinks):
        raise PermissionError(13, "Permission denied", str(blocked))
        yield  # pragma: no cover

    discovery = discover_paths(tmp_path, walk=failing_walk)

    assert discovery.python_files == ()
    assert discovery.relative_paths == ()
    assert len(discovery.errors) == 1
    assert discovery.errors[0].path == blocked
    assert "Permission denied" in discovery.errors[0].message


def test_read_python_source_uses_injected_tokenize_style_opener(
    tmp_path: Path,
) -> None:
    target = tmp_path / "encoded.py"
    opened: list[Path] = []

    def fake_open(path):
        opened.append(Path(path))
        return io.StringIO("name = 'café'\n")

    assert read_python_source(target, source_opener=fake_open) == "name = 'café'\n"
    assert opened == [target]


def test_read_python_source_respects_declared_encoding(tmp_path: Path) -> None:
    target = tmp_path / "encoded.py"
    target.write_bytes('# coding: latin-1\nname = "caf\xe9"\n'.encode("latin-1"))

    assert "café" in read_python_source(target)


def test_read_python_source_raises_for_invalid_encoding(tmp_path: Path) -> None:
    target = tmp_path / "invalid.py"
    target.write_bytes(b"# coding: ascii\nvalue = '\xff'\n")

    with pytest.raises(UnicodeError):
        read_python_source(target)


def test_run_source_adapters_integrates_every_source_rule() -> None:
    source = (
        "import os\n"
        "import subprocess\n"
        'config = "/etc/portabilityguard.conf"\n'
        'open("notes.txt")\n'
        'cache = os.environ["APPDATA"]\n'
        'subprocess.run(["chmod", "+x", "app"])\n'
        "os.fork()\n"
    )

    diagnostics = run_source_adapters(source, "sample.py")

    assert [diagnostic.rule_id for diagnostic in diagnostics] == [
        RuleId.ABSOLUTE_PATH.value,
        RuleId.MISSING_ENCODING.value,
        RuleId.PLATFORM_ENV_VAR.value,
        RuleId.PLATFORM_COMMAND.value,
        RuleId.PLATFORM_OS_API.value,
    ]
    assert {diagnostic.paths for diagnostic in diagnostics} == {("sample.py",)}


def test_run_source_adapters_executes_only_selected_source_rules() -> None:
    source = 'path = "/etc/hosts"\nopen("notes.txt")\n'

    diagnostics = run_source_adapters(
        source,
        "sample.py",
        rules=(RULES_BY_ID[RuleId.MISSING_ENCODING.value],),
    )

    assert [diagnostic.rule_id for diagnostic in diagnostics] == [
        RuleId.MISSING_ENCODING.value
    ]


def test_scan_collects_multiple_findings_from_multiple_files(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    first = tmp_path / "first.py"
    second = package / "second.py"
    first.write_text('path = "/etc/hosts"\nopen("notes.txt")\n', encoding="utf-8")
    second.write_text(
        'import os\ncache = os.environ["LOCALAPPDATA"]\nos.getuid()\n',
        encoding="utf-8",
    )

    result = scan_target(tmp_path)

    assert result.files_scanned == 2
    assert result.errors == ()
    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.ABSOLUTE_PATH.value,
        RuleId.MISSING_ENCODING.value,
        RuleId.PLATFORM_ENV_VAR.value,
        RuleId.PLATFORM_OS_API.value,
    ]
    assert {diagnostic.paths for diagnostic in result.diagnostics} == {
        (str(first),),
        (str(second),),
    }


def test_scan_detects_case_collisions_in_directories_and_non_python_files(
    tmp_path: Path,
) -> None:
    safe = tmp_path / "safe.py"
    safe.write_text("value = 1\n", encoding="utf-8")

    def synthetic_walk(target, *, onerror, followlinks):
        assert Path(target) == tmp_path
        assert followlinks is False
        yield str(tmp_path), ["Data", "data"], [
            "README.md",
            "readme.md",
            "safe.py",
        ]

    result = scan_target(tmp_path, walk=synthetic_walk)

    assert result.errors == ()
    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.CASE_COLLISION.value,
        RuleId.CASE_COLLISION.value,
    ]
    assert [diagnostic.paths for diagnostic in result.diagnostics] == [
        ("Data", "data"),
        ("README.md", "readme.md"),
    ]


def test_scan_exclusions_remove_paths_from_case_collision_analysis(
    tmp_path: Path,
) -> None:
    def synthetic_walk(target, *, onerror, followlinks):
        yield str(tmp_path), ["Build", "build", "Data", "data"], [
            "README.md",
            "readme.md",
        ]

    configuration = build_scan_configuration(exclude="build,readme.md")

    result = scan_target(tmp_path, walk=synthetic_walk, configuration=configuration)

    assert [diagnostic.paths for diagnostic in result.diagnostics] == [("Data", "data")]


def test_scan_path_rule_does_not_read_python_sources(tmp_path: Path) -> None:
    target = tmp_path / "module.py"
    target.write_text("def broken(:\n", encoding="utf-8")
    configuration = ScanConfiguration(rules=(RULES_BY_ID[RuleId.CASE_COLLISION.value],))

    def forbidden_open(path):
        pytest.fail(f"source opener called for {path}")

    result = scan_target(
        tmp_path,
        source_opener=forbidden_open,
        configuration=configuration,
    )

    assert result.files_scanned == 0
    assert result.diagnostics == ()
    assert result.errors == ()


def test_scan_with_no_active_rules_does_not_analyze_python_files(
    tmp_path: Path,
) -> None:
    target = tmp_path / "module.py"
    target.write_text("def broken(:\n", encoding="utf-8")

    def forbidden_open(path):
        pytest.fail(f"source opener called for {path}")

    result = scan_target(
        tmp_path,
        source_opener=forbidden_open,
        configuration=ScanConfiguration(rules=()),
    )

    assert result == scanner.ScanResult(diagnostics=(), errors=(), files_scanned=0)


def test_scan_executes_a_future_external_source_rule(tmp_path: Path) -> None:
    target = tmp_path / "module.py"
    target.write_text("value = 1\n", encoding="utf-8")

    def diagnose_future(source: str, path: Path) -> list[Diagnostic]:
        assert source == "value = 1\n"
        return [Diagnostic("PG100", (str(path),), "Future diagnostic")]

    configuration = ScanConfiguration(
        rules=(
            RuleDefinition(
                rule_id="PG100",
                description="Future diagnostic",
                source_adapter=diagnose_future,
            ),
        )
    )

    result = scan_target(target, configuration=configuration)

    assert result.files_scanned == 1
    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == ["PG100"]


def test_scan_continues_after_read_error(tmp_path: Path) -> None:
    unreadable = tmp_path / "a_unreadable.py"
    valid = tmp_path / "b_valid.py"
    unreadable.touch()
    valid.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    def selective_open(path):
        if Path(path) == unreadable:
            raise PermissionError("Permission denied")
        return tokenize.open(path)

    result = scan_target(tmp_path, source_opener=selective_open)

    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.ABSOLUTE_PATH.value
    ]
    assert result.diagnostics[0].paths == (str(valid),)
    assert len(result.errors) == 1
    assert result.errors[0].path == unreadable
    assert "Permission denied" in result.errors[0].message


def test_scan_continues_after_syntax_and_encoding_errors(tmp_path: Path) -> None:
    invalid_syntax = tmp_path / "a_syntax.py"
    invalid_encoding = tmp_path / "b_encoding.py"
    valid = tmp_path / "c_valid.py"
    invalid_syntax.write_text("def broken(:\n", encoding="utf-8")
    invalid_encoding.write_bytes(b"# coding: ascii\nvalue = '\xff'\n")
    valid.write_text('open("notes.txt")\n', encoding="utf-8")

    result = scan_target(tmp_path)

    assert result.files_scanned == 3
    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.MISSING_ENCODING.value
    ]
    assert [error.path for error in result.errors] == [
        invalid_syntax,
        invalid_encoding,
    ]


@pytest.mark.parametrize("failure", [MemoryError, RecursionError])
def test_scan_continues_after_parser_resource_error(
    tmp_path: Path, monkeypatch, failure: type[BaseException]
) -> None:
    hostile = tmp_path / "a_hostile.py"
    valid = tmp_path / "b_valid.py"
    hostile.write_text("value = 1\n", encoding="utf-8")
    valid.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")
    original_run_source_adapters = scanner.run_source_adapters

    def selective_failure(source, file_path):
        if Path(file_path) == hostile:
            raise failure
        return original_run_source_adapters(source, file_path)

    monkeypatch.setattr(scanner, "run_source_adapters", selective_failure)

    result = scan_target(tmp_path)

    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.ABSOLUTE_PATH.value
    ]
    assert len(result.errors) == 1
    assert result.errors[0].path == hostile
    assert result.errors[0].message == "analysis exceeded parser resource limits"


def test_scan_runs_path_analysis_despite_source_error(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.py"
    invalid.write_text("def broken(:\n", encoding="utf-8")

    def synthetic_walk(target, *, onerror, followlinks):
        yield str(tmp_path), ["Data", "data"], ["invalid.py"]

    result = scan_target(tmp_path, walk=synthetic_walk)

    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.CASE_COLLISION.value
    ]
    assert len(result.errors) == 1


def test_sort_diagnostics_orders_by_path_line_and_rule() -> None:
    diagnostics = [
        Diagnostic(
            rule_id=RuleId.MISSING_ENCODING.value,
            paths=("b.py",),
            line_number=2,
            message="second file",
        ),
        Diagnostic(
            rule_id=RuleId.ABSOLUTE_PATH.value,
            paths=("a.py",),
            line_number=2,
            message="second line",
        ),
        Diagnostic(
            rule_id=RuleId.PLATFORM_OS_API.value,
            paths=("a.py",),
            line_number=1,
            message="later rule",
        ),
        Diagnostic(
            rule_id=RuleId.MISSING_ENCODING.value,
            paths=("a.py",),
            line_number=1,
            message="earlier rule",
        ),
    ]

    ordered = sort_diagnostics(reversed(diagnostics))

    assert [
        (diagnostic.paths, diagnostic.line_number, diagnostic.rule_id)
        for diagnostic in ordered
    ] == [
        (("a.py",), 1, "PG002"),
        (("a.py",), 1, "PG006"),
        (("a.py",), 2, "PG001"),
        (("b.py",), 2, "PG002"),
    ]


def test_scan_diagnostics_are_deterministic_for_unsorted_walk(tmp_path: Path) -> None:
    first = tmp_path / "a.py"
    second = tmp_path / "b.py"
    first.write_text('open("notes.txt")\n', encoding="utf-8")
    second.write_text('path = "/tmp/data.txt"\n', encoding="utf-8")

    def unsorted_walk(target, *, onerror, followlinks):
        yield str(tmp_path), [], ["b.py", "a.py"]

    result = scan_target(tmp_path, walk=unsorted_walk)

    assert [diagnostic.paths for diagnostic in result.diagnostics] == [
        (str(first),),
        (str(second),),
    ]


def test_scanner_does_not_execute_analyzed_source(tmp_path: Path) -> None:
    target = tmp_path / "sample.py"
    target.write_text(
        'raise RuntimeError("must not run")\npath = "/etc/hosts"\n',
        encoding="utf-8",
    )

    result = scan_target(target)

    assert result.files_scanned == 1
    assert result.errors == ()
    assert [diagnostic.rule_id for diagnostic in result.diagnostics] == [
        RuleId.ABSOLUTE_PATH.value
    ]

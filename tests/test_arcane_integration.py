"""Cross-platform regressions for the ARCANE scanner integration."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from portabilityguard import cli, scanner
from portabilityguard.api import scan_project, scan_source
from portabilityguard.configuration import build_scan_configuration
from portabilityguard.non_portable_path_detector import diagnose_non_portable_paths
from portabilityguard.presentation import format_diagnostic
from portabilityguard.rules import RULES_BY_ID

ARCANE_IDS = tuple(f"PG{number}" for number in range(100, 105))
PATH_IDS = ("PG005", *ARCANE_IDS)
INVENTORY = ("CON.txt", "con.TXT", "bad?.txt", "folder.", "x" * 256)


def inventory_scan(monkeypatch, tmp_path, paths=INVENTORY, **options):
    monkeypatch.setattr(
        scanner,
        "discover_paths",
        lambda *args, **kwargs: scanner.DiscoveryResult((), tuple(paths), ()),
    )
    return scan_project(tmp_path, **options)


@pytest.mark.parametrize("rule_id", ARCANE_IDS)
def test_each_arcane_rule_can_be_selected_alone(monkeypatch, tmp_path, rule_id):
    result = inventory_scan(monkeypatch, tmp_path, select=rule_id)
    assert {item.rule_id for item in result.diagnostics} == {rule_id}
    assert result.files_scanned == 0
    assert result.errors == ()
    assert all(item.line_number is None for item in result.diagnostics)


@pytest.mark.parametrize("rule_id", ARCANE_IDS)
def test_each_arcane_rule_can_be_ignored(monkeypatch, tmp_path, rule_id):
    result = inventory_scan(monkeypatch, tmp_path, ignore=rule_id)
    assert {item.rule_id for item in result.diagnostics} == set(PATH_IDS) - {rule_id}


def test_shared_detector_runs_once_and_preserves_every_field(monkeypatch, tmp_path):
    adapter = RULES_BY_ID["PG100"].project_adapter
    spy = Mock(wraps=diagnose_non_portable_paths)
    monkeypatch.setattr(
        "portabilityguard.diagnostic_adapters.diagnose_non_portable_paths", spy
    )
    assert all(RULES_BY_ID[rule].project_adapter is adapter for rule in ARCANE_IDS)
    result = inventory_scan(monkeypatch, tmp_path)
    spy.assert_called_once_with(INVENTORY, base_directory=tmp_path.absolute())
    expected = diagnose_non_portable_paths(
        INVENTORY, base_directory=tmp_path.absolute()
    )
    assert tuple(
        item for item in result.diagnostics if item.rule_id != "PG005"
    ) == scanner.sort_diagnostics(expected)
    assert len(result.diagnostics) == len(set(result.diagnostics))
    assert sum(item.rule_id == "PG005" for item in result.diagnostics) == 1
    assert result == inventory_scan(monkeypatch, tmp_path, paths=reversed(INVENTORY))


@pytest.mark.parametrize("select", ["PG005", "PG002", []])
def test_external_detector_is_not_called_when_disabled(monkeypatch, tmp_path, select):
    spy = Mock(side_effect=AssertionError("external detector executed"))
    monkeypatch.setattr(
        "portabilityguard.diagnostic_adapters.diagnose_non_portable_paths", spy
    )
    inventory_scan(monkeypatch, tmp_path, select=select)
    spy.assert_not_called()


@pytest.mark.parametrize("rule_id", PATH_IDS)
def test_source_scan_skips_every_inventory_rule(rule_id):
    assert scan_source(
        "def invalid(:", "notebook://CON./cell", select=rule_id
    ) == scanner.ScanResult((), (), 0)


@pytest.mark.parametrize("single_file", [False, True])
@pytest.mark.parametrize("relative", [False, True])
def test_pg104_uses_absolute_target_base_without_repeating_target(
    monkeypatch, tmp_path, single_file, relative
):
    project = tmp_path / "project"
    project.mkdir()
    source = project / "sample.py"
    source.write_text("def invalid(:", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    target = source if single_file else project
    if relative:
        target = target.relative_to(tmp_path)
    spy = Mock(wraps=diagnose_non_portable_paths)
    monkeypatch.setattr(
        "portabilityguard.diagnostic_adapters.diagnose_non_portable_paths", spy
    )
    result = scan_project(target, select="PG104")
    spy.assert_called_once_with(("sample.py",), base_directory=project.absolute())
    assert result.files_scanned == 0
    assert result.errors == ()


@pytest.mark.parametrize("extra", [0, 1])
def test_full_path_utf16_boundary(monkeypatch, tmp_path, extra):
    base_units = (
        len(str(tmp_path.absolute()).replace("\\", "/").rstrip("/").encode("utf-16-le"))
        // 2
    )
    # Separator and terminating null count too; an astral character uses two units.
    remaining = 260 - base_units - 2
    path = "😀" + "a" * (remaining - 2 + extra)
    result = inventory_scan(monkeypatch, tmp_path, paths=[path], select="PG104")
    assert len(result.diagnostics) == extra
    if extra:
        finding = result.diagnostics[0]
        assert "261" in finding.message and "260" in finding.message
        assert finding.subject is None


@pytest.mark.parametrize(
    "component,expected",
    [("é" * 255, False), ("😀" * 127 + "a", False), ("😀" * 128, True)],
)
def test_component_utf16_boundary(monkeypatch, tmp_path, component, expected):
    result = inventory_scan(monkeypatch, tmp_path, paths=[component], select="PG103")
    assert bool(result.diagnostics) is expected
    if expected:
        finding = result.diagnostics[0]
        rendered = format_diagnostic(finding, color=False)
        assert "256" in rendered and "255" in rendered
        assert finding.subject == component


def test_multiple_violations_and_terminal_escaping(monkeypatch, tmp_path):
    result = inventory_scan(
        monkeypatch, tmp_path, paths=["CON./bad\x1b?.txt"], select=ARCANE_IDS
    )
    assert {item.rule_id for item in result.diagnostics} == {"PG100", "PG101", "PG102"}
    for finding in result.diagnostics:
        rendered = format_diagnostic(finding, color=False)
        assert "\x1b" not in rendered
        assert "\\x1b" in rendered
        assert finding.paths == ("CON./bad\x1b?.txt",)
        assert finding.platform == "Windows"
        assert finding.suggestion


def test_filtered_inventory_includes_directories_and_non_python_files(
    monkeypatch, tmp_path
):
    (tmp_path / "broken.py").write_text("def invalid(:", encoding="utf-8")
    visited = []

    def walk(root, *, onerror, followlinks):
        directories = [
            ".git",
            ".venv",
            "venv",
            "__pycache__",
            "generated",
            "AUX",
            "linked",
        ]
        yield str(root), directories, ["broken.py", "CON.csv", "skip?.txt", "link?.txt"]
        visited.extend(directories)
        for directory in directories:
            yield str(root / directory), [], ["bad?.json"]

    original_is_symlink = Path.is_symlink
    monkeypatch.setattr(
        Path,
        "is_symlink",
        lambda self: self.name in {"linked", "link?.txt"} or original_is_symlink(self),
    )
    result = scanner.scan_target(
        tmp_path,
        walk=walk,
        source_opener=lambda _: pytest.fail("path-only scan read source"),
        configuration=build_scan_configuration(
            select=PATH_IDS, exclude=["generated", "skip?.txt"]
        ),
    )
    assert visited == ["AUX"]
    assert {path for item in result.diagnostics for path in item.paths} == {
        "AUX",
        "AUX/bad?.json",
        "CON.csv",
    }
    assert result.files_scanned == 0 and result.errors == ()


@pytest.mark.parametrize("output_format", ["text", "json"])
def test_cli_mixed_source_and_inventory_errors(
    monkeypatch, tmp_path, capsys, output_format
):
    (tmp_path / "broken.py").write_text("def broken(:", encoding="utf-8")
    (tmp_path / "good.py").write_text(
        'import io\nio.open("data.txt")', encoding="utf-8"
    )

    monkeypatch.setattr(
        scanner,
        "discover_paths",
        lambda *args, **kwargs: scanner.DiscoveryResult(
            (tmp_path / "broken.py", tmp_path / "good.py"),
            ("broken.py", "good.py", *INVENTORY),
            (scanner.ScanError(tmp_path, "unreadable directory"),),
        ),
    )
    assert cli.main([str(tmp_path), "--format", output_format, "--no-color"]) == 2
    captured = capsys.readouterr()
    if output_format == "json":
        payload = json.loads(captured.out)
        assert {item["rule_id"] for item in payload["diagnostics"]} == {
            "PG002",
            *PATH_IDS,
        }
        assert len(payload["errors"]) == 2
        assert payload["files_scanned"] == 2
        assert all(
            item["line_number"] is None
            for item in payload["diagnostics"]
            if item["rule_id"] in PATH_IDS
        )
        assert captured.err == ""
    else:
        assert all(rule_id in captured.out for rule_id in ("PG002", *PATH_IDS))
        assert "256" in captured.out and "255" in captured.out
        assert "unreadable directory" in captured.err

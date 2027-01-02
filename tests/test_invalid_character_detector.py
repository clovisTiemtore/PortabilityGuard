"""Tests for invalid Windows filename character detection."""

import pytest

from portabilityguard._invalid_character_detector import detect_invalid_characters
from portabilityguard.diagnostics import Diagnostic


@pytest.mark.parametrize("character", list('<>:"|?*'))
@pytest.mark.parametrize("is_directory", [False, True])
def test_detects_prohibited_characters(character: str, is_directory: bool) -> None:
    invalid = f"report{character}2026"
    components = ("data", invalid, "main.py") if is_directory else ("data", invalid)
    path = "/".join(components)

    [finding] = detect_invalid_characters(path, components)

    assert isinstance(finding, Diagnostic)
    assert finding.rule_id == "PG101"
    assert finding.paths == (path,)
    assert finding.subject == invalid
    assert finding.platform == "Windows"
    assert finding.line_number is None
    assert finding.message
    assert finding.suggestion


@pytest.mark.parametrize("codepoint", range(32))
@pytest.mark.parametrize("is_directory", [False, True])
def test_detects_control_characters(codepoint: int, is_directory: bool) -> None:
    invalid = f"name{chr(codepoint)}test"
    components = (invalid, "file.txt") if is_directory else ("data", invalid)
    path = "/".join(components)

    [finding] = detect_invalid_characters(path, components)

    assert finding.rule_id == "PG101"
    assert finding.paths == (path,)
    assert finding.subject == invalid


@pytest.mark.parametrize(
    "component",
    [
        "main.py",
        "annual report-2026.csv",
        "résumé.pdf",
        "日本語.txt",
        "cafe\u0301.txt",
        "emoji_😀.txt",
        "rapport？.txt",
        "name\x7f.txt",
        "name\u0085.txt",
        "CON.txt",  # PG100, not PG101.
        "folder ",  # PG102, not PG101.
        "file.",
        ".",
        "..",
    ],
)
def test_ignores_components_without_pg101_violation(component: str) -> None:
    assert detect_invalid_characters(component, (component,)) == []


@pytest.mark.parametrize(
    "path", ["src/data/main.py", r"src\data\main.py", r"src/data\main.py"]
)
def test_path_separators_are_not_invalid_characters(path: str) -> None:
    assert detect_invalid_characters(path, ("src", "data", "main.py")) == []


def test_reports_one_finding_per_invalid_component_in_order() -> None:
    path = r"./data?/sub<dir\report:*?.txt"
    components = ("data?", "sub<dir", "report:*?.txt")

    findings = detect_invalid_characters(path, iter(components))

    assert [finding.subject for finding in findings] == list(components)
    assert all(finding.rule_id == "PG101" for finding in findings)
    assert all(finding.paths == (path,) for finding in findings)


def test_empty_components_produce_no_findings() -> None:
    assert detect_invalid_characters("", ()) == []

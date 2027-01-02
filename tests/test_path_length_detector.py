"""Tests for component and full-path length portability diagnostics."""

from pathlib import PurePosixPath, PureWindowsPath

import pytest

from portabilityguard._path_length_detector import detect_path_lengths
from portabilityguard.diagnostics import Diagnostic


@pytest.mark.parametrize("length, expected", [(254, 0), (255, 0), (256, 1)])
@pytest.mark.parametrize("is_directory", [False, True])
def test_default_component_boundary(length: int, expected: int, is_directory: bool):
    component = "a" * length
    parts = (component, "file.txt") if is_directory else ("data", component)
    path = "/".join(parts)

    findings = detect_path_lengths(path, parts)

    assert len(findings) == expected
    for finding in findings:
        assert isinstance(finding, Diagnostic)
        assert finding.rule_id == "PG103"
        assert finding.paths == (path,)
        assert finding.subject == component
        assert finding.platform == "Windows"
        assert finding.line_number is None
        assert str(length) in finding.message
        assert "255" in finding.message
        assert "potential" in finding.message
        assert finding.suggestion


@pytest.mark.parametrize("length, expected", [(259, 0), (260, 0), (261, 1)])
def test_default_full_path_boundary_including_null(length: int, expected: int):
    # C:/base has 7 units; add one separator and one terminating null.
    component = "a" * (length - 9)

    findings = detect_path_lengths(component, (component,), base_directory="C:/base")

    assert len(findings) == expected
    for finding in findings:
        assert isinstance(finding, Diagnostic)
        assert finding.rule_id == "PG104"
        assert finding.paths == (component,)
        assert finding.subject is None
        assert finding.platform == "Windows"
        assert finding.line_number is None
        assert str(length) in finding.message
        assert "260" in finding.message
        assert "potential" in finding.message
        assert finding.suggestion


@pytest.mark.parametrize("length, expected", [(3, 0), (4, 0), (5, 1)])
def test_configurable_component_threshold(length: int, expected: int):
    component = "x" * length
    findings = detect_path_lengths(component, (component,), max_component_length=4)

    assert [finding.rule_id for finding in findings] == ["PG103"] * expected


@pytest.mark.parametrize("length, expected", [(4, 0), (5, 0), (6, 1)])
def test_configurable_full_path_threshold(length: int, expected: int):
    component = "x" * length
    findings = detect_path_lengths(
        component, (component,), base_directory="/base", max_path_length=12
    )

    assert [finding.rule_id for finding in findings] == ["PG104"] * expected


def test_full_path_not_checked_without_base_directory():
    parts = ("a" * 200, "b" * 200)
    path = "/".join(parts)

    assert detect_path_lengths(path, parts, max_path_length=1) == []


def test_component_check_still_runs_without_base_directory():
    [finding] = detect_path_lengths("long", ("long",), max_component_length=3)

    assert finding.rule_id == "PG103"


@pytest.mark.parametrize(
    "component, limit, expected",
    [
        ("é" * 255, 255, 0),
        ("é" * 256, 255, 1),
        ("😀" * 127 + "a", 255, 0),
        ("😀" * 128, 255, 1),
        ("日本語", 3, 0),
        ("e\u0301", 1, 1),  # No Unicode normalization.
        ("\ud800", 1, 0),  # A surrogate does not crash the lexical detector.
    ],
)
def test_utf16_component_measurement(component: str, limit: int, expected: int):
    findings = detect_path_lengths(component, (component,), max_component_length=limit)

    assert len(findings) == expected


def test_utf16_full_path_measurement_includes_base_and_null():
    # /😀/é uses five code units, plus the terminating null.
    path = "é"
    assert (
        detect_path_lengths(path, (path,), base_directory="/😀", max_path_length=6)
        == []
    )
    [finding] = detect_path_lengths(
        path, (path,), base_directory="/😀", max_path_length=5
    )
    assert finding.rule_id == "PG104"
    assert "6" in finding.message


@pytest.mark.parametrize(
    "base, budget",
    [
        ("C:/base", 12),
        (r"C:\base", 12),
        ("C:/base/", 12),
        ("C:\\base\\\\", 12),
        (PureWindowsPath("C:/base"), 12),
        (PurePosixPath("/base"), 10),
        ("/", 5),
        ("\\", 5),
        ("C:/", 7),
        ("//server/share/", 19),
        ("relative", 13),
    ],
)
def test_base_paths_and_pathlike_objects(base, budget: int):
    path = "abc"
    assert (
        detect_path_lengths(path, (path,), base_directory=base, max_path_length=budget)
        == []
    )
    [finding] = detect_path_lengths(
        path, (path,), base_directory=base, max_path_length=budget - 1
    )
    assert finding.rule_id == "PG104"


def test_multiple_findings_preserve_original_path_and_component_order():
    path = r"./longdir//./longfile\a"
    parts = ("longdir", "longfile", "a")

    findings = detect_path_lengths(
        path,
        iter(parts),
        max_component_length=3,
        max_path_length=10,
        base_directory="/root",
    )

    assert [finding.rule_id for finding in findings] == ["PG103", "PG103", "PG104"]
    assert [finding.subject for finding in findings] == ["longdir", "longfile", None]
    assert all(finding.paths == (path,) for finding in findings)


def test_parent_components_are_counted_only_in_full_path():
    path = "../a"
    parts = ("..", "a")
    assert detect_path_lengths(path, parts, max_component_length=1) == []
    [finding] = detect_path_lengths(
        path, parts, base_directory="/", max_component_length=1, max_path_length=5
    )
    assert finding.rule_id == "PG104"


@pytest.mark.parametrize("base", [None, "/very/long/base"])
def test_empty_components_produce_no_findings(base):
    assert detect_path_lengths("", (), base_directory=base, max_path_length=1) == []


@pytest.mark.parametrize("argument", ["max_component_length", "max_path_length"])
@pytest.mark.parametrize("value", [0, -1])
def test_rejects_non_positive_thresholds(argument: str, value: int):
    with pytest.raises(ValueError, match=argument):
        detect_path_lengths("a", ("a",), **{argument: value})


@pytest.mark.parametrize("argument", ["max_component_length", "max_path_length"])
@pytest.mark.parametrize("value", [True, 1.5, "255"])
def test_rejects_non_integer_thresholds(argument: str, value):
    with pytest.raises(TypeError, match=argument):
        detect_path_lengths("a", ("a",), **{argument: value})


def test_rejects_empty_base_directory():
    with pytest.raises(ValueError, match="base_directory"):
        detect_path_lengths("a", ("a",), base_directory="")


def test_rejects_bytes_base_directory():
    with pytest.raises(TypeError, match="base_directory"):
        detect_path_lengths("a", ("a",), base_directory=b"/base")

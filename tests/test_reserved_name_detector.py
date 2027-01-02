"""Test detection of reserved Windows device names."""

import pytest

from portabilityguard._reserved_name_detector import detect_reserved_names


@pytest.mark.parametrize(
    "component",
    [
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        "con",
        "nUl",
        "Aux",
        "PRN.txt",
        "NUL.tar.gz",
        "CON .txt",
        "CON ",
        "nul.",
    ],
)
def test_reserved_names(component):
    """Report reserved names regardless of case or extension."""
    path = f"data/{component}"

    results = detect_reserved_names(path, ("data", component))

    assert len(results) == 1

    diagnostic = results[0]

    assert diagnostic.rule_id == "PG100"
    assert diagnostic.paths == (path,)
    assert diagnostic.subject == component
    assert diagnostic.platform == "Windows"
    assert diagnostic.line_number is None
    assert diagnostic.message
    assert diagnostic.suggestion


@pytest.mark.parametrize("prefix", ["COM", "LPT"])
@pytest.mark.parametrize("digit", list("123456789¹²³"))
@pytest.mark.parametrize("extension", ["", ".txt"])
def test_reserved_device_names(prefix, digit, extension):
    """Report all supported serial and parallel device names."""
    component = f"{prefix}{digit}{extension}"
    path = f"devices/{component}"

    results = detect_reserved_names(path, ("devices", component))

    assert len(results) == 1
    assert results[0].rule_id == "PG100"
    assert results[0].subject == component
    assert results[0].paths == (path,)


@pytest.mark.parametrize(
    "component",
    [
        "file.txt",
        "console.txt",
        "auxiliary.py",
        "null.csv",
        "printer.txt",
        "COM",
        "LPT",
        "COM0.txt",
        "LPT0.txt",
        "COM10.txt",
        "LPT10.txt",
        "COM01.txt",
        "COM⁴.txt",
        "LPT²0.txt",
        ".CON",
        "my.CON",
        "résumé.pdf",
        ".",
        "..",
        "",
    ],
)
def test_valid_names(component):
    """Avoid reporting components that are not reserved names."""
    path = f"data/{component}"

    assert detect_reserved_names(path, ("data", component)) == []


def test_multiple_reserved_components():
    """Report multiple reserved components in a single path."""
    path = "data/AUX/COM1/NUL.txt"

    results = detect_reserved_names(
        path,
        ("data", "AUX", "COM1", "NUL.txt"),
    )

    assert len(results) == 3
    assert [result.subject for result in results] == [
        "AUX",
        "COM1",
        "NUL.txt",
    ]
    assert all(result.paths == (path,) for result in results)
    assert all(result.rule_id == "PG100" for result in results)


def test_empty_components():
    """Return no findings when no components are supplied."""
    assert detect_reserved_names("", ()) == []

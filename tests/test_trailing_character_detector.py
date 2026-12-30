"""Test detection of Windows-incompatible trailing characters."""

import pytest

from portabilityguard._trailing_character_detector import (
    detect_trailing_characters,
)


@pytest.mark.parametrize(
    "component",
    [
        "file.txt ",
        "folder.",
        "folder   ",
        "folder...",
        "folder. ",
        "folder .",
        " ",
        "...",
        "résumé.pdf.",
    ],
)
def test_invalid_trailing_characters(component):
    """Report components ending with spaces or periods."""
    path = f"data/{component}"

    results = detect_trailing_characters(path, ("data", component))

    assert len(results) == 1

    diagnostic = results[0]

    assert diagnostic.rule_id == "PG102"
    assert diagnostic.paths == (path,)
    assert diagnostic.subject == component
    assert diagnostic.platform == "Windows"
    assert diagnostic.line_number is None
    assert diagnostic.message
    assert diagnostic.suggestion


@pytest.mark.parametrize(
    "component",
    [
        "file.txt",
        "my file.txt",
        "settings.local.json",
        "résumé.pdf",
        ".gitignore",
        "my.folder",
        "folder name",
        ".",
        "..",
    ],
)
def test_valid_components(component):
    """Ignore valid names and special path components."""
    path = f"data/{component}"

    assert detect_trailing_characters(path, ("data", component)) == []


def test_multiple_invalid_components():
    """Report multiple invalid components in one path."""
    path = "data/folder /config.json."

    results = detect_trailing_characters(
        path,
        ("data", "folder ", "config.json."),
    )

    assert len(results) == 2
    assert [result.subject for result in results] == [
        "folder ",
        "config.json.",
    ]
    assert all(result.paths == (path,) for result in results)


def test_empty_components():
    """Return no findings when no components are supplied."""
    assert detect_trailing_characters("", ()) == []

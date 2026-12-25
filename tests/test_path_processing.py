"""Tests for cross-platform path processing."""

from pathlib import PurePosixPath, PureWindowsPath

import pytest

from portabilityguard._path_processing import split_path


class _BytesPath:
    """Path-like object that returns bytes, which is not supported."""

    def __fspath__(self):
        return b"src/main.py"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("main.py", ("main.py",)),
        ("src/main.py", ("src", "main.py")),
        ("src/data/CON.txt", ("src", "data", "CON.txt")),
        ("src\\data\\CON.txt", ("src", "data", "CON.txt")),
        ("src\\data/CON.txt", ("src", "data", "CON.txt")),
        ("src//data///main.py", ("src", "data", "main.py")),
        ("src\\\\data", ("src", "data")),
        ("./src/./main.py", ("src", "main.py")),
        ("src/data/", ("src", "data")),
        ("../logs/a.txt", ("..", "logs", "a.txt")),
        ("src/../a.txt", ("src", "..", "a.txt")),
        ("/src/main.py", ("src", "main.py")),
        ("\\src\\main.py", ("src", "main.py")),
        ("C:\\data\\a.txt", ("C:", "data", "a.txt")),
        ("documents/résumé.pdf", ("documents", "résumé.pdf")),
        ("reports/report 2026.csv", ("reports", "report 2026.csv")),
    ],
)
def test_split_path_returns_the_components(path, expected):
    assert split_path(path) == expected


@pytest.mark.parametrize("path", ["", ".", "./", "/", "\\", "//", ".\\.\\"])
def test_split_path_gives_no_component_for_an_empty_path(path):
    assert split_path(path) == ()


def test_split_path_accepts_path_like_objects():
    assert split_path(PurePosixPath("src/data/main.py")) == ("src", "data", "main.py")


def test_split_path_applies_the_windows_convention_to_any_path_like():
    assert split_path(PureWindowsPath("src\\data\\CON.txt")) == (
        "src",
        "data",
        "CON.txt",
    )


def test_split_path_gives_the_same_result_for_str_and_path_like():
    text = "src/data/main.py"

    assert split_path(PurePosixPath(text)) == split_path(text)


def test_split_path_returns_a_tuple():
    assert isinstance(split_path("src/main.py"), tuple)


@pytest.mark.parametrize("path", [b"src/main.py", None, 42, 3.5, ["src", "main.py"]])
def test_split_path_rejects_unsupported_types(path):
    with pytest.raises(TypeError):
        split_path(path)


def test_split_path_rejects_a_path_like_returning_bytes():
    with pytest.raises(TypeError):
        split_path(_BytesPath())

"""Tests for cross-platform path processing."""

from dataclasses import FrozenInstanceError
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from portabilityguard._path_processing import (
    ProcessedPath,
    process_paths,
    split_path,
)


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
        ("data/folder /config.json.", ("data", "folder ", "config.json.")),
        ("reports/file?.txt", ("reports", "file?.txt")),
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


def test_process_paths_gives_an_empty_list_for_an_empty_collection():
    assert process_paths([]) == []


def test_process_paths_keeps_the_original_path_and_its_components():
    assert process_paths(["src\\data/CON.txt"]) == [
        ProcessedPath("src\\data/CON.txt", ("src", "data", "CON.txt"))
    ]


def test_process_paths_converts_path_like_objects_without_changing_them():
    result = process_paths([PureWindowsPath("src\\main.py"), PurePosixPath("a/b.py")])

    assert [item.original for item in result] == ["a/b.py", "src\\main.py"]


@pytest.mark.parametrize("empty", ["", ".", "./", "/", "\\", ".\\."])
def test_process_paths_skips_paths_without_components(empty):
    assert process_paths([empty, "a.txt"]) == [ProcessedPath("a.txt", ("a.txt",))]


def test_process_paths_reports_identical_strings_once():
    result = process_paths(["a.txt", "a.txt", "src/a.txt", "src/a.txt"])

    assert [item.original for item in result] == ["a.txt", "src/a.txt"]


def test_process_paths_keeps_different_spellings_of_the_same_path():
    result = process_paths(["./a.txt", "a.txt", "src//a.txt", "src/a.txt"])

    assert [item.original for item in result] == [
        "./a.txt",
        "a.txt",
        "src//a.txt",
        "src/a.txt",
    ]
    assert result[0].components == result[1].components == ("a.txt",)


def test_process_paths_sorts_by_original_path():
    result = process_paths(["b.txt", "A.txt", "a/b.txt", "a.txt"])

    assert [item.original for item in result] == [
        "A.txt",
        "a.txt",
        "a/b.txt",
        "b.txt",
    ]


def test_process_paths_gives_the_same_result_whatever_the_collection():
    paths = ["src/main.py", "data/CON.txt", "reports/file?.txt", "a.txt"]
    expected = process_paths(paths)

    assert process_paths(reversed(paths)) == expected
    assert process_paths(tuple(paths)) == expected
    assert process_paths(set(paths)) == expected
    assert process_paths(path for path in paths) == expected


@pytest.mark.parametrize("path", [b"a.txt", None, 42, ["a.txt"]])
def test_process_paths_rejects_unsupported_items(path):
    with pytest.raises(TypeError):
        process_paths(["a.txt", path])


@pytest.mark.parametrize("single", ["src/main.py", b"src/main.py", PurePosixPath("a")])
def test_process_paths_rejects_a_single_path(single):
    with pytest.raises(TypeError):
        process_paths(single)


def test_processed_path_is_immutable():
    item = ProcessedPath("a.txt", ("a.txt",))

    with pytest.raises(FrozenInstanceError):
        item.original = "b.txt"


def test_process_paths_does_not_need_existing_files(tmp_path):
    missing = tmp_path / "absent" / "file.txt"

    assert process_paths([missing])[0].original == str(missing)

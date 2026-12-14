"""Tests for case-insensitive path collision detection."""

from itertools import permutations

import pytest

from portabilityguard.case_collision_detector import find_case_insensitive_collisions


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        (["src/utils.py", "src/Utils.py"], [["src/Utils.py", "src/utils.py"]]),
        (
            ["config/settings.json", "config/Settings.json"],
            [["config/Settings.json", "config/settings.json"]],
        ),
        (
            ["src/Utils.py", "src/utils.py", "src/UTILS.py"],
            [["src/UTILS.py", "src/Utils.py", "src/utils.py"]],
        ),
        (
            ["src/tools/Config.py", "src/tools/config.py"],
            [["src/tools/Config.py", "src/tools/config.py"]],
        ),
        (
            ["src/Tools/config.py", "Src/tools/config.py"],
            [["Src/tools/config.py", "src/Tools/config.py"]],
        ),
    ],
)
def test_finds_case_collisions(paths: list[str], expected: list[list[str]]) -> None:
    assert find_case_insensitive_collisions(paths) == expected


def test_reports_multiple_groups_in_the_same_order_for_each_permutation() -> None:
    paths = [
        "src/utils.py",
        "Config/settings.json",
        "src/Utils.py",
        "config/Settings.json",
    ]
    expected = [
        ["Config/settings.json", "config/Settings.json"],
        ["src/Utils.py", "src/utils.py"],
    ]

    for order in permutations(paths):
        assert find_case_insensitive_collisions(order) == expected


def test_ignores_duplicate_paths_in_a_collision() -> None:
    paths = ["src/Utils.py", "src/utils.py", "src/Utils.py", "src/utils.py"]

    assert find_case_insensitive_collisions(paths) == [["src/Utils.py", "src/utils.py"]]


def test_normalizes_separators_and_keeps_original_paths_in_a_collision() -> None:
    paths = [r".\src\Utils.py", "src//Utils.py", "src/utils.py"]

    assert find_case_insensitive_collisions(paths) == [
        [r".\src\Utils.py", "src//Utils.py", "src/utils.py"],
    ]


def test_uses_unicode_casefolding() -> None:
    paths = ["docs/Straße.txt", "docs/STRASSE.txt"]

    assert find_case_insensitive_collisions(paths) == [
        ["docs/STRASSE.txt", "docs/Straße.txt"],
    ]


@pytest.mark.parametrize(
    "paths",
    [
        [],
        ["src/utils.py"],
        ["src/utils.py", "src/utils.py"],
        ["src/utils.py", "tests/utils.py"],
        ["src/config.py", "src/helpers.py"],
        ["Src/config.py", "src/helpers.py"],
        [r"src\Utils.py", "./src/Utils.py", "src//./Utils.py"],
        ["src/../Utils.py", "utils.py"],
        ["docs/café.txt", "docs/cafe\u0301.txt"],
    ],
)
def test_ignores_paths_without_a_case_collision(paths: list[str]) -> None:
    assert find_case_insensitive_collisions(paths) == []

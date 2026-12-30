"""Test the public detection of non-portable paths."""

from pathlib import PurePosixPath

import pytest

from portabilityguard import (
    Diagnostic,
    diagnose_non_portable_paths,
    find_non_portable_paths,
)


def _rule_ids(diagnostics):
    return [diagnostic.rule_id for diagnostic in diagnostics]


def test_empty_collection_has_no_findings():
    assert find_non_portable_paths([]) == []


def test_portable_paths_have_no_findings():
    assert find_non_portable_paths(["src/main.py", "docs/readme.md"]) == []


def test_reserved_name_is_reported_with_the_original_path():
    result = find_non_portable_paths(["src/aux.txt"])

    assert len(result) == 1
    assert isinstance(result[0], Diagnostic)
    assert result[0].rule_id == "PG100"
    assert result[0].paths == ("src/aux.txt",)
    assert result[0].subject == "aux.txt"
    assert result[0].line_number is None


def test_trailing_character_is_reported():
    result = find_non_portable_paths(["docs/notes."])

    assert _rule_ids(result) == ["PG102"]
    assert result[0].paths == ("docs/notes.",)
    assert result[0].subject == "notes."


def test_original_spelling_is_preserved_for_backslashes():
    result = find_non_portable_paths(["src\\NUL.txt"])

    assert result[0].paths == ("src\\NUL.txt",)
    assert result[0].subject == "NUL.txt"


def test_one_path_can_have_several_findings():
    result = find_non_portable_paths(["con/report."])

    assert sorted(_rule_ids(result)) == ["PG100", "PG102"]
    assert {diagnostic.paths for diagnostic in result} == {("con/report.",)}


def test_every_component_is_checked():
    result = find_non_portable_paths(["aux/nul/ok.txt"])

    assert [diagnostic.subject for diagnostic in result] == ["aux", "nul"]


def test_findings_follow_the_sorted_original_paths():
    result = find_non_portable_paths(["z/con", "a/prn"])

    assert [diagnostic.paths for diagnostic in result] == [("a/prn",), ("z/con",)]


def test_result_does_not_depend_on_the_collection():
    paths = ["b/con", "a/aux.", "c/ok"]

    expected = find_non_portable_paths(paths)

    assert find_non_portable_paths(reversed(paths)) == expected
    assert find_non_portable_paths(tuple(paths)) == expected
    assert find_non_portable_paths(set(paths)) == expected
    assert find_non_portable_paths(path for path in paths) == expected


def test_duplicate_paths_are_reported_once():
    assert len(find_non_portable_paths(["con", "con"])) == 1


def test_path_like_objects_are_accepted():
    result = find_non_portable_paths([PurePosixPath("src/nul")])

    assert result[0].paths == ("src/nul",)


def test_reserved_names_check_can_be_disabled():
    result = find_non_portable_paths(["con/report."], check_reserved_names=False)

    assert _rule_ids(result) == ["PG102"]


def test_invalid_characters_check_can_be_disabled():
    result = find_non_portable_paths(["con/report."], check_invalid_characters=False)

    assert _rule_ids(result) == ["PG100"]


def test_all_checks_disabled_has_no_findings():
    result = find_non_portable_paths(
        ["con/report."],
        check_reserved_names=False,
        check_invalid_characters=False,
    )

    assert result == []


def test_single_path_instead_of_collection_is_rejected():
    with pytest.raises(TypeError):
        find_non_portable_paths("con")


def test_options_must_be_passed_by_keyword():
    with pytest.raises(TypeError):
        find_non_portable_paths(["con"], False)  # noqa: FBT003


def test_does_not_access_the_filesystem():
    assert _rule_ids(find_non_portable_paths(["/nonexistent/dir/con"])) == ["PG100"]


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"check_reserved_names": False},
        {"check_invalid_characters": False},
    ],
)
def test_diagnose_returns_the_same_findings(options):
    paths = ["con/report.", "b/aux", "ok.txt"]

    assert diagnose_non_portable_paths(paths, **options) == find_non_portable_paths(
        paths, **options
    )


def test_invalid_character_is_reported():
    result = find_non_portable_paths(["docs/what?.txt"])

    assert _rule_ids(result) == ["PG101"]
    assert result[0].paths == ("docs/what?.txt",)
    assert result[0].subject == "what?.txt"


def test_control_character_is_reported():
    assert _rule_ids(find_non_portable_paths(["bad\x01name"])) == ["PG101"]


def test_invalid_and_trailing_characters_are_both_reported():
    result = find_non_portable_paths(["a|b."])

    assert sorted(_rule_ids(result)) == ["PG101", "PG102"]


def test_disabling_invalid_characters_also_skips_pg101():
    result = find_non_portable_paths(["a|b"], check_invalid_characters=False)

    assert result == []

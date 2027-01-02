"""Tests for the public diagnostic model and detector adapters."""

from collections.abc import Callable
from dataclasses import FrozenInstanceError
from importlib import import_module
from pathlib import Path

import pytest

import portabilityguard
from portabilityguard import (
    Diagnostic,
    RuleId,
    diagnose_absolute_paths,
    diagnose_case_insensitive_collisions,
    diagnose_missing_encodings,
    diagnose_platform_specific_commands,
    diagnose_platform_specific_env_vars,
    diagnose_platform_specific_os_calls,
    find_platform_specific_os_calls,
)
from portabilityguard.encoding_detector import MISSING_ENCODING_MESSAGE


def test_core_rule_ids_are_stable_and_unique() -> None:
    assert {rule.name: rule.value for rule in RuleId} == {
        "ABSOLUTE_PATH": "PG001",
        "MISSING_ENCODING": "PG002",
        "PLATFORM_ENV_VAR": "PG003",
        "PLATFORM_COMMAND": "PG004",
        "CASE_COLLISION": "PG005",
        "PLATFORM_OS_API": "PG006",
    }


def test_public_api_exports_both_detector_interfaces() -> None:
    assert set(portabilityguard.__all__) == {
        "Diagnostic",
        "RuleId",
        "diagnose_absolute_paths",
        "diagnose_case_insensitive_collisions",
        "diagnose_missing_encodings",
        "diagnose_non_portable_paths",
        "diagnose_platform_specific_commands",
        "diagnose_platform_specific_env_vars",
        "diagnose_platform_specific_os_calls",
        "find_absolute_paths",
        "find_case_insensitive_collisions",
        "find_missing_encodings",
        "find_non_portable_paths",
        "find_platform_specific_commands",
        "find_platform_specific_env_vars",
        "find_platform_specific_os_calls",
        "is_absolute_path",
    }
    assert all(hasattr(portabilityguard, name) for name in portabilityguard.__all__)


@pytest.mark.parametrize(
    ("module", "function"),
    [
        ("path_detector", "find_absolute_paths"),
        ("path_detector", "is_absolute_path"),
        ("encoding_detector", "find_missing_encodings"),
        ("env_detector", "find_platform_specific_env_vars"),
        ("command_detector", "find_platform_specific_commands"),
        ("os_detector", "find_platform_specific_os_calls"),
        ("case_collision_detector", "find_case_insensitive_collisions"),
    ],
)
def test_package_reexports_legacy_functions_directly(
    module: str, function: str
) -> None:
    detector = import_module(f"portabilityguard.{module}")

    assert getattr(portabilityguard, function) is getattr(detector, function)


def test_absolute_path_diagnostics_preserve_source_order_and_literals() -> None:
    source = 'paths = ("/etc/hosts", "C:/Users/Alice/config")'
    file_path = Path("src") / "settings.py"
    findings = diagnose_absolute_paths(source, file_path)

    assert [(item.line_number, item.subject) for item in findings] == [
        (1, "/etc/hosts"),
        (1, "C:/Users/Alice/config"),
    ]
    for item in findings:
        assert item.rule_id == "PG001"
        assert item.paths == (str(file_path),)
        assert item.platform is None
        assert item.subject is not None and item.subject in item.message
        assert item.suggestion


def test_encoding_diagnostics_keep_the_original_message() -> None:
    source = 'open("data.bin", "rb")\nopen("notes.txt", encoding=None)'
    [finding] = diagnose_missing_encodings(source, "src/reader.py")

    assert finding.rule_id == "PG002"
    assert finding.paths == ("src/reader.py",)
    assert finding.line_number == 2
    assert finding.message == MISSING_ENCODING_MESSAGE
    assert finding.platform is None
    assert finding.subject is None
    assert finding.suggestion


def test_environment_diagnostic_reports_the_variable_and_platform() -> None:
    [finding] = diagnose_platform_specific_env_vars(
        'import os\ncache = os.environ["LOCALAPPDATA"]', "cache.py"
    )

    assert finding.rule_id == "PG003"
    assert finding.paths == ("cache.py",)
    assert finding.line_number == 2
    assert finding.subject == "LOCALAPPDATA"
    assert "LOCALAPPDATA" in finding.message
    assert finding.platform == "Windows"
    assert finding.suggestion


def test_command_diagnostics_keep_each_commands_platform() -> None:
    source = 'subprocess.run(["chmod"])\nsubprocess.run(["robocopy"])'
    findings = diagnose_platform_specific_commands(source, "tasks.py")

    assert [(item.line_number, item.subject, item.platform) for item in findings] == [
        (1, "chmod", "POSIX"),
        (2, "robocopy", "Windows"),
    ]
    for item in findings:
        assert item.rule_id == "PG004"
        assert item.paths == ("tasks.py",)
        assert item.subject is not None and item.subject in item.message
        assert item.suggestion


def test_collision_diagnostics_keep_all_affected_paths_in_group_order() -> None:
    paths = ["src/utils.py", "config/app.py", r"src\Utils.py", "config/App.py"]
    findings = diagnose_case_insensitive_collisions(iter(paths))

    assert [item.paths for item in findings] == [
        ("config/App.py", "config/app.py"),
        ("src/utils.py", r"src\Utils.py"),
    ]
    for item in findings:
        assert item.rule_id == "PG005"
        assert item.line_number is None
        assert item.platform is None
        assert item.subject is None
        assert item.message
        assert item.suggestion


def test_os_call_diagnostics_preserve_findings_and_recommendations() -> None:
    source = (
        "import os\n"
        'os.startfile("document.pdf")\n'
        "os.getcwd()\n"
        "os.fork()\n"
        "os.getuid()\n"
    )
    file_path = Path("src") / "process.py"
    findings = diagnose_platform_specific_os_calls(source, file_path)

    assert len(findings) == 3
    assert [
        (item.line_number, item.subject, item.platform, item.suggestion)
        for item in findings
    ] == find_platform_specific_os_calls(source)
    for item in findings:
        assert item.rule_id == "PG006"
        assert item.paths == (str(file_path),)
        assert item.subject is not None and item.subject in item.message


@pytest.mark.parametrize(
    "diagnose",
    [
        diagnose_absolute_paths,
        diagnose_missing_encodings,
        diagnose_platform_specific_env_vars,
        diagnose_platform_specific_commands,
        diagnose_platform_specific_os_calls,
    ],
)
def test_source_adapters_keep_empty_results_and_parse_errors(
    diagnose: Callable[[str, str], list[Diagnostic]],
) -> None:
    assert diagnose("pass", "sample.py") == []

    with pytest.raises(SyntaxError):
        diagnose("value =", "sample.py")


def test_collision_adapter_returns_empty_list_without_conflicts() -> None:
    assert diagnose_case_insensitive_collisions(["src/main.py", "tests/main.py"]) == []


def test_model_accepts_a_path_only_finding_from_an_external_rule() -> None:
    finding = Diagnostic(
        rule_id="PG199",
        paths=("data/example.txt",),
        message="Example path finding.",
        subject="example.txt",
    )

    assert finding.rule_id == "PG199"
    assert finding.subject == "example.txt"
    assert finding.line_number is None
    assert finding.platform is None
    assert finding.suggestion is None


def test_diagnostic_rejects_attribute_assignment() -> None:
    finding = Diagnostic(
        rule_id=RuleId.ABSOLUTE_PATH.value,
        paths=("sample.py",),
        message="Hard-coded absolute path.",
    )

    with pytest.raises(FrozenInstanceError):
        finding.message = "Updated message."

    assert finding.message == "Hard-coded absolute path."

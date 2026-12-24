"""Tests for command-line scan configuration."""

import pytest

from portabilityguard.configuration import (
    ConfigurationError,
    build_scan_configuration,
)
from portabilityguard.diagnostics import RuleId


def _rule_ids(configuration) -> tuple[str, ...]:
    return tuple(rule.rule_id for rule in configuration.rules)


def test_configuration_enables_every_rule_by_default() -> None:
    configuration = build_scan_configuration()

    assert _rule_ids(configuration) == tuple(rule.value for rule in RuleId)
    assert configuration.excluded_paths == ()


def test_select_is_trimmed_deduplicated_and_ordered_by_catalog() -> None:
    configuration = build_scan_configuration(select=" PG006,PG001,PG006 ")

    assert _rule_ids(configuration) == ("PG001", "PG006")


def test_ignore_has_priority_over_select() -> None:
    configuration = build_scan_configuration(
        select="PG001,PG002,PG003",
        ignore="PG002,PG006",
    )

    assert _rule_ids(configuration) == ("PG001", "PG003")


def test_ignoring_every_rule_keeps_configuration_empty() -> None:
    configuration = build_scan_configuration(
        ignore=",".join(rule.value for rule in RuleId)
    )

    assert configuration.rules == ()


def test_unknown_rule_identifiers_are_reported_together() -> None:
    with pytest.raises(ConfigurationError) as error:
        build_scan_configuration(select="PG999,PG001", ignore="PG998")

    message = str(error.value)
    assert "PG998" in message
    assert "PG999" in message
    assert "Available rules: PG001, PG002, PG003, PG004, PG005, PG006" in message


@pytest.mark.parametrize(
    ("option", "value"),
    [("select", ""), ("select", "PG001,"), ("ignore", ",PG001")],
)
def test_empty_rule_identifier_is_rejected(option: str, value: str) -> None:
    with pytest.raises(ConfigurationError, match="empty rule identifier"):
        build_scan_configuration(**{option: value})


def test_exclusions_are_normalized_and_deduplicated() -> None:
    configuration = build_scan_configuration(
        exclude=r"build,generated\api,./dist,build"
    )

    assert configuration.excluded_paths == ("build", "generated/api", "dist")


@pytest.mark.parametrize(
    "exclude",
    ["", "/build", r"C:\build", r"C:build", "../build", "."],
)
def test_invalid_exclusion_is_rejected(exclude: str) -> None:
    with pytest.raises(ConfigurationError, match="Invalid exclusion"):
        build_scan_configuration(exclude=exclude)

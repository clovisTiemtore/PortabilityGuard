"""Tests for the central portability rule catalog."""

import pytest

from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.rules import RULES, RULES_BY_ID, RuleDefinition


def test_catalog_contains_each_core_rule_once_in_stable_order() -> None:
    assert tuple(rule.rule_id for rule in RULES) == tuple(rule.value for rule in RuleId)
    assert tuple(RULES_BY_ID) == tuple(rule.value for rule in RuleId)
    assert len(RULES_BY_ID) == len(RULES)


def test_catalog_definitions_have_one_adapter_and_a_description() -> None:
    for rule in RULES:
        assert bool(rule.source_adapter) ^ bool(rule.path_adapter)
        assert rule.description


def test_rule_definition_accepts_future_string_path_rule() -> None:
    def diagnose_paths(paths):
        return [Diagnostic("PG100", tuple(paths), "Future path issue.")]

    rule = RuleDefinition(
        rule_id="PG100",
        description="Future path issue",
        path_adapter=diagnose_paths,
    )

    assert rule.rule_id == "PG100"
    assert rule.path_adapter is diagnose_paths


@pytest.mark.parametrize(
    ("source_adapter", "path_adapter"),
    [(None, None), (lambda source, path: [], lambda paths: [])],
)
def test_rule_definition_requires_exactly_one_adapter(
    source_adapter, path_adapter
) -> None:
    with pytest.raises(ValueError, match="exactly one adapter"):
        RuleDefinition(
            rule_id="PG999",
            description="Invalid rule",
            source_adapter=source_adapter,
            path_adapter=path_adapter,
        )

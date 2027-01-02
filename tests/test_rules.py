"""Tests for the central portability rule catalog."""

import pytest

from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.rules import RULES, RULES_BY_ID, RuleDefinition


def test_catalog_contains_each_core_rule_once_in_stable_order() -> None:
    assert tuple(rule.rule_id for rule in RULES) == (
        *tuple(rule.value for rule in RuleId),
        "PG100",
        "PG101",
        "PG102",
        "PG103",
        "PG104",
    )
    assert tuple(RULES_BY_ID) == (
        *tuple(rule.value for rule in RuleId),
        "PG100",
        "PG101",
        "PG102",
        "PG103",
        "PG104",
    )
    assert len(RULES_BY_ID) == len(RULES)


def test_catalog_definitions_have_one_adapter_and_a_description() -> None:
    for rule in RULES:
        assert (
            sum(
                adapter is not None
                for adapter in (
                    rule.source_adapter,
                    rule.path_adapter,
                    rule.project_adapter,
                )
            )
            == 1
        )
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


@pytest.mark.parametrize("other", ["source_adapter", "path_adapter"])
def test_project_adapter_cannot_be_combined_with_another_strategy(other):
    with pytest.raises(ValueError, match="exactly one adapter"):
        RuleDefinition(
            "PG900",
            "Ambiguous",
            project_adapter=lambda paths, base: [],
            **{other: lambda *args: []},
        )

"""Define the ordered catalog of PortabilityGuard rules."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from portabilityguard.diagnostic_adapters import (
    diagnose_absolute_paths,
    diagnose_case_insensitive_collisions,
    diagnose_missing_encodings,
    diagnose_platform_specific_commands,
    diagnose_platform_specific_env_vars,
    diagnose_platform_specific_os_calls,
    diagnose_project_paths,
)
from portabilityguard.diagnostics import Diagnostic, RuleId

SourceAdapter = Callable[[str, Path | str], list[Diagnostic]]
PathAdapter = Callable[[Iterable[str]], list[Diagnostic]]
ProjectAdapter = Callable[[Iterable[str], Path | None], list[Diagnostic]]


@dataclass(frozen=True)
class RuleDefinition:
    """Describe a rule and the adapter used to execute it.

    Parameters
    ----------
    rule_id : str
        Stable identifier for the rule. String identifiers allow future
        external rules to join the catalog without extending ``RuleId``.
    description : str
        Short human-readable description used by CLI presentations.
    source_adapter : callable or None, optional
        Adapter that analyzes one Python source file.
    path_adapter : callable or None, optional
        Adapter that analyzes the collected relative path inventory.
    project_adapter : callable or None, optional
        Adapter receiving the inventory and absolute base directory. Rules
        sharing this adapter execute it once and select findings by rule ID.

    Raises
    ------
    ValueError
        If the definition does not have exactly one adapter kind.
    """

    rule_id: str
    description: str
    source_adapter: SourceAdapter | None = None
    path_adapter: PathAdapter | None = None
    project_adapter: ProjectAdapter | None = None

    def __post_init__(self) -> None:
        """Validate that the rule has exactly one execution strategy."""
        if (
            sum(
                adapter is not None
                for adapter in (
                    self.source_adapter,
                    self.path_adapter,
                    self.project_adapter,
                )
            )
            != 1
        ):
            raise ValueError("A rule must define exactly one adapter.")


RULES: Final[tuple[RuleDefinition, ...]] = (
    RuleDefinition(
        rule_id=RuleId.ABSOLUTE_PATH.value,
        description="Hard-coded absolute path",
        source_adapter=diagnose_absolute_paths,
    ),
    RuleDefinition(
        rule_id=RuleId.MISSING_ENCODING.value,
        description="Missing file encoding",
        source_adapter=diagnose_missing_encodings,
    ),
    RuleDefinition(
        rule_id=RuleId.PLATFORM_ENV_VAR.value,
        description="Platform-specific environment variable",
        source_adapter=diagnose_platform_specific_env_vars,
    ),
    RuleDefinition(
        rule_id=RuleId.PLATFORM_COMMAND.value,
        description="Platform-specific command",
        source_adapter=diagnose_platform_specific_commands,
    ),
    RuleDefinition(
        rule_id=RuleId.CASE_COLLISION.value,
        description="Case-insensitive path collision",
        path_adapter=diagnose_case_insensitive_collisions,
    ),
    RuleDefinition(
        rule_id=RuleId.PLATFORM_OS_API.value,
        description="Platform-specific OS API call",
        source_adapter=diagnose_platform_specific_os_calls,
    ),
    RuleDefinition(
        rule_id="PG100",
        description="Reserved Windows device name",
        project_adapter=diagnose_project_paths,
    ),
    RuleDefinition(
        rule_id="PG101",
        description="Invalid filename character",
        project_adapter=diagnose_project_paths,
    ),
    RuleDefinition(
        rule_id="PG102",
        description="Trailing space or period",
        project_adapter=diagnose_project_paths,
    ),
    RuleDefinition(
        rule_id="PG103",
        description="Excessive file or directory component length",
        project_adapter=diagnose_project_paths,
    ),
    RuleDefinition(
        rule_id="PG104",
        description="Excessive full path length",
        project_adapter=diagnose_project_paths,
    ),
)

RULES_BY_ID: Final = MappingProxyType({rule.rule_id: rule for rule in RULES})

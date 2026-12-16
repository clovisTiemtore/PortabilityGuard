"""Define the common diagnostic model and stable core rule identifiers."""

from dataclasses import dataclass
from enum import Enum, unique


@unique
class RuleId(str, Enum):
    """Identify the core PortabilityGuard rules by their stable string values."""

    ABSOLUTE_PATH = "PG001"
    MISSING_ENCODING = "PG002"
    PLATFORM_ENV_VAR = "PG003"
    PLATFORM_COMMAND = "PG004"
    CASE_COLLISION = "PG005"
    PLATFORM_OS_API = "PG006"


@dataclass(frozen=True)
class Diagnostic:
    """Describe a portability finding in source code or supplied paths.

    Parameters
    ----------
    rule_id : str
        Stable identifier for the rule. Use a ``RuleId`` value for core rules.
        External detectors may use identifiers from their own reserved range.
    paths : tuple of str
        Affected paths. A source finding has one file path and a collision
        has every path in the group. Paths retain their supplied spelling.
    message : str
        Human-readable description of the finding.
    line_number : int or None, optional
        One-based source line number, or ``None`` for path-only findings.
    platform : str or None, optional
        Associated platform when the rule provides one.
    suggestion : str or None, optional
        Suggested resolution when applicable.
    subject : str or None, optional
        Matched value when available, such as a path literal, command name,
        environment variable, or component of an affected path.
    """

    rule_id: str
    paths: tuple[str, ...]
    message: str
    line_number: int | None = None
    platform: str | None = None
    suggestion: str | None = None
    subject: str | None = None

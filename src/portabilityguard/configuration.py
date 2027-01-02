"""Resolve configurable rule selection and path exclusions."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from portabilityguard.rules import RULES, RULES_BY_ID, RuleDefinition


class ConfigurationError(ValueError):
    """Report an invalid command-line scan configuration."""


@dataclass(frozen=True)
class ScanConfiguration:
    """Describe the rules and additional exclusions for a scan.

    Parameters
    ----------
    rules : tuple of RuleDefinition, optional
        Ordered rules to execute. The empty tuple deliberately disables every
        rule and must not be replaced by the defaults.
    excluded_paths : tuple of str, optional
        Normalized relative path patterns excluded before path collection.
    """

    rules: tuple[RuleDefinition, ...] = RULES
    excluded_paths: tuple[str, ...] = ()


def _parse_rule_ids(
    value: str | Iterable[str] | None, option: str
) -> tuple[str, ...] | None:
    if value is None:
        return None

    items = value.split(",") if isinstance(value, str) else value
    identifiers = tuple(item.strip() for item in items)
    if any(not identifier for identifier in identifiers):
        raise ConfigurationError(f"--{option} contains an empty rule identifier.")
    return identifiers


def _validate_rule_ids(*identifier_groups: tuple[str, ...] | None) -> None:
    unknown = sorted(
        {
            identifier
            for identifiers in identifier_groups
            if identifiers is not None
            for identifier in identifiers
            if identifier not in RULES_BY_ID
        }
    )
    if not unknown:
        return

    available = ", ".join(rule.rule_id for rule in RULES)
    raise ConfigurationError(
        f"Unknown rule identifier(s): {', '.join(unknown)}. "
        f"Available rules: {available}."
    )


def _normalize_exclusion(value: str) -> str:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    windows_path = PureWindowsPath(normalized)
    if (
        not value
        or path.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
        or path == PurePosixPath(".")
        or ".." in path.parts
    ):
        raise ConfigurationError(f"Invalid exclusion: {value!r}.")
    return path.as_posix()


def _parse_exclusions(value: str | Iterable[str] | None) -> tuple[str, ...]:
    if value is None:
        return ()

    if isinstance(value, str):
        value = (part.strip() for part in value.split(","))

    exclusions: list[str] = []
    for raw_exclusion in value:
        exclusion = _normalize_exclusion(raw_exclusion)
        if exclusion not in exclusions:
            exclusions.append(exclusion)
    return tuple(exclusions)


def build_scan_configuration(
    *,
    select: str | Iterable[str] | None = None,
    ignore: str | Iterable[str] | None = None,
    exclude: str | Iterable[str] | None = None,
) -> ScanConfiguration:
    """Build a validated scan configuration from rule and path options.

    Parameters
    ----------
    select : str or iterable of str or None, optional
        Comma-separated rule identifiers or one identifier per item.
        All catalog rules are selected when omitted.
    ignore : str or iterable of str or None, optional
        Rule identifiers to disable after selection, in the same format as
        ``select``.
    exclude : str or iterable of str or None, optional
        Comma-separated relative paths or an iterable of individual paths.
        Only the string form splits on commas and strips surrounding spaces.

    Returns
    -------
    ScanConfiguration
        Immutable configuration in catalog order.

    Raises
    ------
    ConfigurationError
        If a rule identifier or exclusion is invalid.
    """
    selected_ids = _parse_rule_ids(select, "select")
    ignored_ids = _parse_rule_ids(ignore, "ignore")
    _validate_rule_ids(selected_ids, ignored_ids)

    enabled = (
        {rule.rule_id for rule in RULES} if selected_ids is None else set(selected_ids)
    )
    if ignored_ids is not None:
        enabled.difference_update(ignored_ids)

    return ScanConfiguration(
        rules=tuple(rule for rule in RULES if rule.rule_id in enabled),
        excluded_paths=_parse_exclusions(exclude),
    )

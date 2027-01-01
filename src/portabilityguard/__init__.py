"""Expose detectors and diagnostics for Python source and relative paths."""

from portabilityguard.case_collision_detector import find_case_insensitive_collisions
from portabilityguard.command_detector import find_platform_specific_commands
from portabilityguard.diagnostic_adapters import (
    diagnose_absolute_paths,
    diagnose_case_insensitive_collisions,
    diagnose_missing_encodings,
    diagnose_platform_specific_commands,
    diagnose_platform_specific_env_vars,
    diagnose_platform_specific_os_calls,
)
from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.encoding_detector import find_missing_encodings
from portabilityguard.env_detector import find_platform_specific_env_vars
from portabilityguard.non_portable_path_detector import (
    diagnose_non_portable_paths,
    find_non_portable_paths,
)
from portabilityguard.os_detector import find_platform_specific_os_calls
from portabilityguard.path_detector import find_absolute_paths, is_absolute_path

__all__ = [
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
]

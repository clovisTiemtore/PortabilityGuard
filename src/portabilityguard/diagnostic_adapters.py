"""Convert existing detector results to common portability diagnostics."""

from collections.abc import Iterable
from os import PathLike, fspath
from pathlib import Path

from portabilityguard.case_collision_detector import find_case_insensitive_collisions
from portabilityguard.command_detector import find_platform_specific_commands
from portabilityguard.diagnostics import Diagnostic, RuleId
from portabilityguard.encoding_detector import find_missing_encodings
from portabilityguard.env_detector import find_platform_specific_env_vars
from portabilityguard.non_portable_path_detector import diagnose_non_portable_paths
from portabilityguard.os_detector import find_platform_specific_os_calls
from portabilityguard.path_detector import find_absolute_paths


def diagnose_project_paths(
    paths: Iterable[str], base_directory: Path | None
) -> list[Diagnostic]:
    """Run the contributed filename detector with project scan context.

    Parameters
    ----------
    paths : iterable of str
        Filtered relative file and directory inventory.
    base_directory : pathlib.Path or None
        Absolute scan directory, or the parent of a single-file target.

    Returns
    -------
    list of Diagnostic
        Original PG100 through PG104 findings, without conversion or filtering.
    """
    return diagnose_non_portable_paths(paths, base_directory=base_directory)


def diagnose_absolute_paths(
    source: str, file_path: str | PathLike[str]
) -> list[Diagnostic]:
    """Report hard-coded absolute paths in Python source as PG001 diagnostics.

    Parameters
    ----------
    source : str
        Python source code to parse.
    file_path : str or os.PathLike
        Path to attach to each finding.

    Returns
    -------
    list of Diagnostic
        Findings in source order, with the path literal as the subject.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    paths = (fspath(file_path),)
    return [
        Diagnostic(
            rule_id=RuleId.ABSOLUTE_PATH.value,
            paths=paths,
            line_number=line,
            message=f"Hard-coded absolute path {literal!r}.",
            suggestion="Use pathlib with a configurable base directory.",
            subject=literal,
        )
        for line, literal in find_absolute_paths(source)
    ]


def diagnose_missing_encodings(
    source: str, file_path: str | PathLike[str]
) -> list[Diagnostic]:
    """Report text-mode ``open()`` calls without an encoding as PG002 diagnostics.

    Parameters
    ----------
    source : str
        Python source code to parse.
    file_path : str or os.PathLike
        Path to attach to each finding.

    Returns
    -------
    list of Diagnostic
        Findings in source order, with the original detector messages.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    paths = (fspath(file_path),)
    return [
        Diagnostic(
            rule_id=RuleId.MISSING_ENCODING.value,
            paths=paths,
            line_number=line,
            message=message,
            suggestion="Pass an explicit encoding when opening text files.",
        )
        for line, message in find_missing_encodings(source)
    ]


def diagnose_platform_specific_env_vars(
    source: str, file_path: str | PathLike[str]
) -> list[Diagnostic]:
    """Report reads of Windows environment variables as PG003 diagnostics.

    Parameters
    ----------
    source : str
        Python source code to parse.
    file_path : str or os.PathLike
        Path to attach to each finding.

    Returns
    -------
    list of Diagnostic
        Findings in source order, with the environment variable as the subject.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    paths = (fspath(file_path),)
    return [
        Diagnostic(
            rule_id=RuleId.PLATFORM_ENV_VAR.value,
            paths=paths,
            line_number=line,
            message=f"Direct read of Windows environment variable {variable!r}.",
            platform="Windows",
            suggestion="Provide a cross-platform fallback with os.environ.get().",
            subject=variable,
        )
        for line, variable in find_platform_specific_env_vars(source)
    ]


def diagnose_platform_specific_commands(
    source: str, file_path: str | PathLike[str]
) -> list[Diagnostic]:
    """Report platform-specific subprocess commands as PG004 diagnostics.

    Parameters
    ----------
    source : str
        Python source code to parse.
    file_path : str or os.PathLike
        Path to attach to each finding.

    Returns
    -------
    list of Diagnostic
        Findings in source order, with the command as the subject and its
        associated platform.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    paths = (fspath(file_path),)
    return [
        Diagnostic(
            rule_id=RuleId.PLATFORM_COMMAND.value,
            paths=paths,
            line_number=line,
            message=f"Subprocess command {command!r} is associated with {platform}.",
            platform=platform,
            suggestion="Choose a portable command or an alternative for the target OS.",
            subject=command,
        )
        for line, command, platform in find_platform_specific_commands(source)
    ]


def diagnose_case_insensitive_collisions(paths: Iterable[str]) -> list[Diagnostic]:
    """Report case-insensitive path collisions as PG005 diagnostics.

    Parameters
    ----------
    paths : iterable of str
        Relative path strings under a common root.

    Returns
    -------
    list of Diagnostic
        One finding per collision group, retaining its order and every
        affected path. Line number and platform are ``None``.
    """
    return [
        Diagnostic(
            rule_id=RuleId.CASE_COLLISION.value,
            paths=tuple(group),
            message="Paths collide on a case-insensitive filesystem.",
            suggestion="Rename the paths so they differ by more than letter case.",
        )
        for group in find_case_insensitive_collisions(paths)
    ]


def diagnose_platform_specific_os_calls(
    source: str, file_path: str | PathLike[str]
) -> list[Diagnostic]:
    """Report platform-specific OS API calls as PG006 diagnostics.

    Parameters
    ----------
    source : str
        Python source code to parse.
    file_path : str or os.PathLike
        Path to attach to each finding.

    Returns
    -------
    list of Diagnostic
        Findings in source order, with the API name as the subject and the
        original platform and recommendation.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    paths = (fspath(file_path),)
    return [
        Diagnostic(
            rule_id=RuleId.PLATFORM_OS_API.value,
            paths=paths,
            line_number=line,
            message=f"OS API call {api_name!r} is associated with {platform}.",
            platform=platform,
            suggestion=recommendation,
            subject=api_name,
        )
        for line, api_name, platform, recommendation in find_platform_specific_os_calls(
            source
        )
    ]

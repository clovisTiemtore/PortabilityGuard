"""Discover project paths and run the core portability diagnostics."""

import os
import stat
import tokenize
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO, TypeVar

from portabilityguard.configuration import ScanConfiguration
from portabilityguard.diagnostics import Diagnostic
from portabilityguard.rules import RULES, ProjectAdapter, RuleDefinition

_EXCLUDED_DIRECTORIES = frozenset({".git", ".venv", "venv", "__pycache__"})

WalkFunction = Callable[..., Iterable[tuple[str, list[str], list[str]]]]
SourceOpener = Callable[[Path], TextIO]
_SourcePath = TypeVar("_SourcePath", str, Path)


@dataclass(frozen=True)
class ScanError:
    """Describe a recoverable filesystem or source-analysis error.

    Parameters
    ----------
    path : pathlib.Path or str
        Project path or in-memory source label associated with the error.
    message : str
        Human-readable error details.
    """

    path: Path | str
    message: str


@dataclass(frozen=True)
class DiscoveryResult:
    """Contain the deterministic inventory produced for a scan target.

    Parameters
    ----------
    python_files : tuple of pathlib.Path
        Real Python files to analyze.
    relative_paths : tuple of str
        Real file and directory paths relative to the project root.
    errors : tuple of ScanError
        Recoverable errors raised while traversing the project.
    """

    python_files: tuple[Path, ...]
    relative_paths: tuple[str, ...]
    errors: tuple[ScanError, ...]


@dataclass(frozen=True)
class ScanResult:
    """Contain sorted diagnostics and recoverable analysis errors.

    Parameters
    ----------
    diagnostics : tuple of Diagnostic
        Deterministically ordered findings from the enabled rules.
    errors : tuple of ScanError
        Deterministically ordered discovery and source-analysis errors.
    files_scanned : int, optional
        Number of Python sources whose analysis was attempted, including
        reading, decoding, or parsing failures. An in-memory source counts
        as one when at least one source rule is enabled.
    """

    diagnostics: tuple[Diagnostic, ...]
    errors: tuple[ScanError, ...]
    files_scanned: int = 0


def _error_sort_key(error: ScanError) -> tuple[str, str, str]:
    """Return a total ordering key for analysis errors."""
    path = error.path.as_posix() if isinstance(error.path, Path) else error.path
    return (path.casefold(), path, error.message)


def _is_excluded(relative_path: str, excluded_paths: tuple[str, ...]) -> bool:
    """Return whether an additional exclusion matches a relative path."""
    parts = relative_path.split("/")
    return any(
        ("/" not in exclusion and exclusion in parts)
        or relative_path == exclusion
        or relative_path.startswith(f"{exclusion}/")
        for exclusion in excluded_paths
    )


def _is_link_like_directory(
    path: Path,
    *,
    is_windows: bool | None = None,
) -> bool:
    """Return whether a directory is a symbolic link or Windows reparse point."""
    if path.is_symlink():
        return True
    if is_windows is None:
        is_windows = os.name == "nt"
    if not is_windows:
        return False

    try:
        attributes = path.lstat().st_file_attributes
    except (AttributeError, OSError):
        return False
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def discover_paths(
    target: Path,
    *,
    walk: WalkFunction | None = None,
    excluded_paths: tuple[str, ...] = (),
) -> DiscoveryResult:
    """Discover Python sources and relative project paths.

    Parameters
    ----------
    target : pathlib.Path
        Python file or project directory to inventory.
    walk : callable or None, optional
        Directory walker compatible with :func:`os.walk`. This is injectable
        for deterministic, cross-platform tests.
    excluded_paths : tuple of str, optional
        Additional normalized relative paths to omit before collection. A
        single-component value matches that file or directory name at any
        depth. A multi-component value matches that exact relative path and
        its descendants. Matching is case-sensitive and does not use globs.

    Returns
    -------
    DiscoveryResult
        Python files, all relative real paths, and recoverable walk errors.

    Raises
    ------
    ValueError
        If the target is missing, is a symbolic link, or is not a Python file
        or directory.

    Notes
    -----
    Symbolic links are neither collected nor traversed. Excluded directories
    are removed before traversal and do not participate in path diagnostics.
    """
    target = Path(target)

    if target.is_symlink():
        raise ValueError(f"A symbolic link cannot be scanned directly: {target}")

    if target.is_file():
        if target.suffix != ".py":
            raise ValueError(f"Expected a Python file: {target}")
        if _is_excluded(target.name, excluded_paths):
            return DiscoveryResult((), (), ())
        return DiscoveryResult((target,), (target.name,), ())

    if not target.is_dir():
        raise ValueError(f"Path does not exist: {target}")

    python_files: set[Path] = set()
    relative_paths: set[str] = set()
    errors: list[ScanError] = []

    def record_walk_error(error: OSError) -> None:
        """Record an error and allow traversal of other branches to continue."""
        error_path = Path(error.filename) if error.filename else target
        errors.append(ScanError(error_path, str(error)))

    walker = walk or os.walk

    try:
        entries = walker(target, onerror=record_walk_error, followlinks=False)
        for root, directories, filenames in entries:
            root_path = Path(root)
            if root_path != target:
                root_relative = root_path.relative_to(target).as_posix()
                if _is_excluded(root_relative, excluded_paths):
                    directories[:] = []
                    continue
            visible_directories = [
                directory
                for directory in sorted(directories)
                if directory not in _EXCLUDED_DIRECTORIES
                and not _is_link_like_directory(root_path / directory)
                and not _is_excluded(
                    (root_path / directory).relative_to(target).as_posix(),
                    excluded_paths,
                )
            ]
            directories[:] = visible_directories

            for directory in visible_directories:
                path = root_path / directory
                relative_paths.add(path.relative_to(target).as_posix())

            for filename in sorted(filenames):
                path = root_path / filename
                relative_path = path.relative_to(target).as_posix()
                if path.is_symlink() or _is_excluded(relative_path, excluded_paths):
                    continue

                relative_paths.add(relative_path)
                if path.suffix == ".py":
                    try:
                        mode = path.lstat().st_mode
                    except OSError as error:
                        errors.append(ScanError(path, str(error)))
                        continue
                    if stat.S_ISREG(mode):
                        python_files.add(path)
    except OSError as error:
        record_walk_error(error)

    ordered_errors = tuple(sorted(set(errors), key=_error_sort_key))
    return DiscoveryResult(
        python_files=tuple(sorted(python_files, key=lambda path: path.as_posix())),
        relative_paths=tuple(sorted(relative_paths)),
        errors=ordered_errors,
    )


def read_python_source(path: Path, *, source_opener: SourceOpener | None = None) -> str:
    """Read Python source using its declared encoding.

    Parameters
    ----------
    path : pathlib.Path
        Python source file to read.
    source_opener : callable or None, optional
        Read-only opener compatible with :func:`tokenize.open`.

    Returns
    -------
    str
        Decoded Python source text.
    """
    opener = source_opener or tokenize.open
    with opener(path) as source_file:
        return source_file.read()


def run_source_adapters(
    source: str,
    file_path: Path | str,
    *,
    rules: Iterable[RuleDefinition] | None = None,
) -> list[Diagnostic]:
    """Run selected source-based diagnostic adapters.

    Parameters
    ----------
    source : str
        Python source code to analyze without executing it.
    file_path : pathlib.Path or str
        Path label attached to each diagnostic.
    rules : iterable of RuleDefinition or None, optional
        Rules whose source adapters should run. All catalog source rules run
        when omitted; path-only definitions are ignored.

    Returns
    -------
    list of Diagnostic
        Diagnostics returned by the selected source rules.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    return [
        diagnostic
        for rule in (RULES if rules is None else rules)
        if (adapter := rule.source_adapter) is not None
        for diagnostic in adapter(source, file_path)
    ]


def _diagnostic_sort_key(
    diagnostic: Diagnostic,
) -> tuple[str, str, bool, int, str, tuple[str, ...], str, str]:
    """Return a total ordering key for a diagnostic."""
    normalized_paths = tuple(path.replace("\\", "/") for path in diagnostic.paths)
    primary_path = normalized_paths[0] if normalized_paths else ""
    return (
        primary_path.casefold(),
        primary_path,
        diagnostic.line_number is None,
        diagnostic.line_number or 0,
        diagnostic.rule_id,
        normalized_paths,
        diagnostic.subject or "",
        diagnostic.message,
    )


def sort_diagnostics(diagnostics: Iterable[Diagnostic]) -> tuple[Diagnostic, ...]:
    """Return diagnostics in deterministic path, line, and rule order.

    Parameters
    ----------
    diagnostics : iterable of Diagnostic
        Findings to order.

    Returns
    -------
    tuple of Diagnostic
        Findings ordered with a total, platform-independent string key.
    """
    return tuple(sorted(diagnostics, key=_diagnostic_sort_key))


def scan_target(
    target: Path,
    *,
    walk: WalkFunction | None = None,
    source_opener: SourceOpener | None = None,
    configuration: ScanConfiguration | None = None,
) -> ScanResult:
    """Analyze a Python file or project with configured rules.

    Parameters
    ----------
    target : pathlib.Path
        Python file or project directory to scan.
    walk : callable or None, optional
        Directory walker forwarded to :func:`discover_paths`.
    source_opener : callable or None, optional
        Source opener forwarded to :func:`read_python_source`.
    configuration : ScanConfiguration or None, optional
        Active rules and additional exclusions. All eleven rules run with
        the historical discovery behavior when omitted.

    Returns
    -------
    ScanResult
        Sorted diagnostics and recoverable errors.

    Raises
    ------
    ValueError
        If the scan target is invalid.

    Notes
    -----
    Source errors affect only their file. Path-collision analysis still runs
    over the available project inventory when another analysis fails.
    """
    target = Path(target)
    discovery = discover_paths(
        target,
        walk=walk,
        excluded_paths=configuration.excluded_paths if configuration else (),
    )
    base_directory = (target.parent if target.is_file() else target).absolute()
    return _scan_sources(
        discovery.python_files,
        lambda path: read_python_source(path, source_opener=source_opener),
        configuration,
        relative_paths=discovery.relative_paths,
        discovery_errors=discovery.errors,
        base_directory=base_directory,
    )


def _scan_sources(
    python_files: tuple[_SourcePath, ...],
    read_source: Callable[[_SourcePath], str],
    configuration: ScanConfiguration | None,
    *,
    relative_paths: tuple[str, ...] | None = None,
    discovery_errors: tuple[ScanError, ...] = (),
    base_directory: Path | None = None,
) -> ScanResult:
    """Analyze sources and run path rules only when an inventory is available."""
    active_configuration = configuration or ScanConfiguration()
    diagnostics: list[Diagnostic] = []
    errors = list(discovery_errors)
    source_rules = tuple(
        rule for rule in active_configuration.rules if rule.source_adapter is not None
    )

    for path in python_files if source_rules else ():
        try:
            source = read_source(path)
            if configuration is None:
                diagnostics.extend(run_source_adapters(source, path))
            else:
                diagnostics.extend(
                    run_source_adapters(source, path, rules=source_rules)
                )
        except (MemoryError, RecursionError):
            errors.append(ScanError(path, "analysis exceeded parser resource limits"))
        except (OSError, SyntaxError, UnicodeError) as error:
            errors.append(ScanError(path, str(error)))

    if relative_paths is not None:
        project_adapters: dict[ProjectAdapter, set[str]] = {}
        for rule in active_configuration.rules:
            if rule.path_adapter is not None:
                diagnostics.extend(rule.path_adapter(relative_paths))
            if rule.project_adapter is not None:
                project_adapters.setdefault(rule.project_adapter, set()).add(
                    rule.rule_id
                )
        for adapter, rule_ids in project_adapters.items():
            diagnostics.extend(
                finding
                for finding in adapter(relative_paths, base_directory)
                if finding.rule_id in rule_ids
            )

    return ScanResult(
        diagnostics=sort_diagnostics(diagnostics),
        errors=tuple(sorted(set(errors), key=_error_sort_key)),
        files_scanned=len(python_files) if source_rules else 0,
    )

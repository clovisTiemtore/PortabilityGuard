"""Discover project paths and run the core portability diagnostics."""

import os
import stat
import tokenize
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from portabilityguard.diagnostic_adapters import (
    diagnose_absolute_paths,
    diagnose_case_insensitive_collisions,
    diagnose_missing_encodings,
    diagnose_platform_specific_commands,
    diagnose_platform_specific_env_vars,
    diagnose_platform_specific_os_calls,
)
from portabilityguard.diagnostics import Diagnostic

_EXCLUDED_DIRECTORIES = frozenset({".git", ".venv", "venv", "__pycache__"})

WalkFunction = Callable[..., Iterable[tuple[str, list[str], list[str]]]]
SourceOpener = Callable[[Path], TextIO]
SourceAdapter = Callable[[str, Path], list[Diagnostic]]

_SOURCE_ADAPTERS: tuple[SourceAdapter, ...] = (
    diagnose_absolute_paths,
    diagnose_missing_encodings,
    diagnose_platform_specific_env_vars,
    diagnose_platform_specific_commands,
    diagnose_platform_specific_os_calls,
)


@dataclass(frozen=True)
class ScanError:
    """Describe a recoverable filesystem or source-analysis error.

    Parameters
    ----------
    path : pathlib.Path
        Path whose discovery, reading, or analysis failed.
    message : str
        Human-readable error details.
    """

    path: Path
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
        Deterministically ordered findings from the six core rules.
    errors : tuple of ScanError
        Deterministically ordered discovery and source-analysis errors.
    files_scanned : int, optional
        Number of discovered regular Python files whose analysis was attempted,
        including files that produced reading, decoding, or parsing errors.
    """

    diagnostics: tuple[Diagnostic, ...]
    errors: tuple[ScanError, ...]
    files_scanned: int = 0


def _error_sort_key(error: ScanError) -> tuple[str, str, str]:
    """Return a total ordering key for analysis errors."""
    path = error.path.as_posix()
    return (path.casefold(), path, error.message)


def discover_paths(
    target: Path, *, walk: WalkFunction | None = None
) -> DiscoveryResult:
    """Discover Python sources and relative project paths.

    Parameters
    ----------
    target : pathlib.Path
        Python file or project directory to inventory.
    walk : callable or None, optional
        Directory walker compatible with :func:`os.walk`. This is injectable
        for deterministic, cross-platform tests.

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
            visible_directories = [
                directory
                for directory in sorted(directories)
                if directory not in _EXCLUDED_DIRECTORIES
                and not (root_path / directory).is_symlink()
            ]
            directories[:] = visible_directories

            for directory in visible_directories:
                path = root_path / directory
                relative_paths.add(path.relative_to(target).as_posix())

            for filename in sorted(filenames):
                path = root_path / filename
                if path.is_symlink():
                    continue

                relative_paths.add(path.relative_to(target).as_posix())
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


def run_source_adapters(source: str, file_path: Path | str) -> list[Diagnostic]:
    """Run every source-based core diagnostic adapter.

    Parameters
    ----------
    source : str
        Python source code to analyze without executing it.
    file_path : pathlib.Path or str
        Path label attached to each diagnostic.

    Returns
    -------
    list of Diagnostic
        Diagnostics from PG001, PG002, PG003, PG004, and PG006.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.
    """
    path = Path(file_path)
    return [
        diagnostic
        for adapter in _SOURCE_ADAPTERS
        for diagnostic in adapter(source, path)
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
) -> ScanResult:
    """Analyze a Python file or project with all six core rules.

    Parameters
    ----------
    target : pathlib.Path
        Python file or project directory to scan.
    walk : callable or None, optional
        Directory walker forwarded to :func:`discover_paths`.
    source_opener : callable or None, optional
        Source opener forwarded to :func:`read_python_source`.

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
    discovery = discover_paths(target, walk=walk)
    diagnostics: list[Diagnostic] = []
    errors = list(discovery.errors)

    for path in discovery.python_files:
        try:
            source = read_python_source(path, source_opener=source_opener)
            diagnostics.extend(run_source_adapters(source, path))
        except (MemoryError, RecursionError):
            errors.append(ScanError(path, "analysis exceeded parser resource limits"))
        except (OSError, SyntaxError, UnicodeError) as error:
            errors.append(ScanError(path, str(error)))

    diagnostics.extend(diagnose_case_insensitive_collisions(discovery.relative_paths))

    return ScanResult(
        diagnostics=sort_diagnostics(diagnostics),
        errors=tuple(sorted(set(errors), key=_error_sort_key)),
        files_scanned=len(discovery.python_files),
    )

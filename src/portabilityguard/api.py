"""Scan Python projects and in-memory source without invoking the CLI."""

from collections.abc import Iterable
from pathlib import Path

from portabilityguard.configuration import ConfigurationError, build_scan_configuration
from portabilityguard.scanner import ScanError, ScanResult, _scan_sources, scan_target

__all__ = [
    "ConfigurationError",
    "ScanError",
    "ScanResult",
    "scan_project",
    "scan_source",
]


def scan_project(
    target: str | Path,
    *,
    select: str | Iterable[str] | None = None,
    ignore: str | Iterable[str] | None = None,
    exclude: str | Iterable[str] | None = None,
) -> ScanResult:
    """Scan a Python file or a directory recursively.

    Parameters
    ----------
    target : str or pathlib.Path
        Python file or project directory.
    select : str or iterable of str, optional
        Rule IDs to run. Use a comma-separated string or one ID per iterable item.
        Omitting this option enables all rules. An empty iterable enables none.
    ignore : str or iterable of str, optional
        Rule IDs to disable after selection, in the same format as ``select``.
    exclude : str or iterable of str, optional
        Comma-separated relative paths or an iterable of paths to omit
        from discovery, including the path inventory. Each iterable item is
        a single path, even if it contains commas.
        A single name matches at any depth. A multi-component path matches
        from the project root. Matching is case-sensitive and uses no globs.

    Returns
    -------
    ScanResult
        Sorted diagnostics, recoverable errors and the number of Python files
        whose source analysis was attempted. Path-only scans count zero files.

    Raises
    ------
    ConfigurationError
        If a rule ID or exclusion is invalid.
    ValueError
        If the target is missing, a symbolic link or a non-Python file.

    Examples
    --------
    >>> from tempfile import TemporaryDirectory
    >>> with TemporaryDirectory() as folder:
    ...     path = Path(folder) / "app.py"
    ...     _ = path.write_text('open("notes.txt")', encoding="utf-8")
    ...     result = scan_project(folder, select=["PG002"], exclude="build")
    ...     print(result.files_scanned, result.diagnostics[0].rule_id)
    1 PG002
    """
    configuration = build_scan_configuration(
        select=select, ignore=ignore, exclude=exclude
    )
    return scan_target(Path(target), configuration=configuration)


def scan_source(
    source: str,
    file_path: str | Path = "<string>",
    *,
    select: str | Iterable[str] | None = None,
    ignore: str | Iterable[str] | None = None,
) -> ScanResult:
    """Analyze Python source in memory without executing it or reading files.

    Parameters
    ----------
    source : str
        Python source text.
    file_path : str or pathlib.Path, optional
        Label for diagnostics and errors. String labels are preserved exactly.
        The file need not exist.
    select : str or iterable of str, optional
        Comma-separated rule IDs or one ID per iterable item. By default all
        source rules run. An empty iterable enables none.
    ignore : str or iterable of str, optional
        Rule IDs to disable after selection, in the same format as ``select``.

    Returns
    -------
    ScanResult
        Sorted diagnostics and recoverable errors, including syntax errors.
        The count is one if source analysis was attempted and zero otherwise.

    Raises
    ------
    ConfigurationError
        If a rule ID is invalid.
    TypeError
        If ``source`` is not a string.

    Notes
    -----
    A source string has no project path inventory. Rules that require one,
    such as PG005 (case-insensitive path collisions), are skipped even when
    explicitly selected. Use ``scan_project`` for those rules.

    Examples
    --------
    >>> result = scan_source('open("notes.txt")', file_path="app.py")
    >>> [(item.rule_id, item.line_number) for item in result.diagnostics]
    [('PG002', 1)]
    """
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    configuration = build_scan_configuration(select=select, ignore=ignore)
    return _scan_sources((file_path,), lambda _: source, configuration)

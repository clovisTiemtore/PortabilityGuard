"""Detect supplied paths that cannot be used on every operating system."""

from collections.abc import Iterable
from os import PathLike

from portabilityguard._invalid_character_detector import detect_invalid_characters
from portabilityguard._path_processing import process_paths
from portabilityguard._reserved_name_detector import detect_reserved_names
from portabilityguard._trailing_character_detector import detect_trailing_characters
from portabilityguard.diagnostics import Diagnostic


def find_non_portable_paths(
    paths: Iterable[str | PathLike[str]],
    *,
    check_reserved_names: bool = True,
    check_invalid_characters: bool = True,
) -> list[Diagnostic]:
    """Find relative paths that are not portable across operating systems.

    Parameters
    ----------
    paths : iterable of str or path-like
        Relative paths to check. Backslashes are treated as separators.
    check_reserved_names : bool, default True
        Report reserved Windows names (``PG100``).
    check_invalid_characters : bool, default True
        Report characters prohibited in Windows names (``PG101``) and
        components ending with a space or a period (``PG102``).

    Returns
    -------
    list of Diagnostic
        One diagnostic per finding, ordered by original path and then by
        component. A path with several problems has several diagnostics.
        The list is empty when no problem is found.

    Raises
    ------
    TypeError
        If ``paths`` is a single path or contains an unsupported item.

    Notes
    -----
    ``Diagnostic.paths`` holds the original spelling of the path and
    ``Diagnostic.subject`` the faulty component. The result does not depend
    on the order or the type of ``paths``. No filesystem access is performed.

    Examples
    --------
    >>> [d.rule_id for d in find_non_portable_paths(["src/aux.txt", "ok.py"])]
    ['PG100']
    """
    diagnostics: list[Diagnostic] = []

    for processed in process_paths(paths):
        if check_reserved_names:
            diagnostics.extend(
                detect_reserved_names(processed.original, processed.components)
            )
        if check_invalid_characters:
            diagnostics.extend(
                detect_invalid_characters(processed.original, processed.components)
            )
            diagnostics.extend(
                detect_trailing_characters(processed.original, processed.components)
            )

    return diagnostics


def diagnose_non_portable_paths(
    paths: Iterable[str | PathLike[str]],
    *,
    check_reserved_names: bool = True,
    check_invalid_characters: bool = True,
) -> list[Diagnostic]:
    """Diagnose relative paths that are not portable across operating systems.

    Parameters
    ----------
    paths : iterable of str or path-like
        Relative paths to check.
    check_reserved_names : bool, default True
        Report reserved Windows names (``PG100``).
    check_invalid_characters : bool, default True
        Report characters prohibited in Windows names (``PG101``) and
        components ending with a space or a period (``PG102``).

    Returns
    -------
    list of Diagnostic
        The diagnostics returned by :func:`find_non_portable_paths`.

    See Also
    --------
    find_non_portable_paths : Detect the findings.
    """
    return find_non_portable_paths(
        paths,
        check_reserved_names=check_reserved_names,
        check_invalid_characters=check_invalid_characters,
    )

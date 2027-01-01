"""Detect supplied paths that cannot be used on every operating system."""

from collections.abc import Iterable
from os import PathLike

from portabilityguard._invalid_character_detector import detect_invalid_characters
from portabilityguard._path_length_detector import detect_path_lengths
from portabilityguard._path_processing import process_paths
from portabilityguard._reserved_name_detector import detect_reserved_names
from portabilityguard._trailing_character_detector import detect_trailing_characters
from portabilityguard.diagnostics import Diagnostic


def find_non_portable_paths(
    paths: Iterable[str | PathLike[str]],
    *,
    check_reserved_names: bool = True,
    check_invalid_characters: bool = True,
    check_length: bool = True,
    max_component_length: int = 255,
    max_path_length: int = 260,
    base_directory: str | PathLike[str] | None = None,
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
    check_length : bool, default True
        Report components that are too long (``PG103``) and, when
        ``base_directory`` is given, full paths that are too long (``PG104``).
    max_component_length : int, default 255
        Longest accepted component, in UTF-16 code units.
    max_path_length : int, default 260
        Longest accepted full path, in UTF-16 code units, including the
        terminating null.
    base_directory : str or path-like or None, default None
        Directory in which the paths are assumed to be placed. The full-path
        length is only checked when it is given.

    Returns
    -------
    list of Diagnostic
        One diagnostic per finding, ordered by original path and then by
        rule. A path with several problems has several diagnostics. The list
        is empty when no problem is found.

    Raises
    ------
    TypeError
        If ``paths`` is a single path or contains an unsupported item, or if
        a length option has the wrong type.
    ValueError
        If a length threshold is not positive or ``base_directory`` is empty.

    Notes
    -----
    ``Diagnostic.paths`` holds the original spelling of the path and
    ``Diagnostic.subject`` the faulty component, or ``None`` for ``PG104``,
    which concerns the full path. The result does not depend
    on the order or the type of ``paths``. Length findings are potential
    risks, not guarantees, and a length equal to its threshold is accepted.
    The length options are checked even when ``paths`` is empty, unless
    ``check_length`` is false. No filesystem access is performed.

    Examples
    --------
    >>> [d.rule_id for d in find_non_portable_paths(["src/aux.txt", "ok.py"])]
    ['PG100']
    """
    length_options = {
        "max_component_length": max_component_length,
        "max_path_length": max_path_length,
        "base_directory": base_directory,
    }
    if check_length:
        detect_path_lengths("", (), **length_options)

    diagnostics: list[Diagnostic] = []

    for processed in process_paths(paths):
        original, components = processed.original, processed.components
        if check_reserved_names:
            diagnostics.extend(detect_reserved_names(original, components))
        if check_invalid_characters:
            diagnostics.extend(detect_invalid_characters(original, components))
            diagnostics.extend(detect_trailing_characters(original, components))
        if check_length:
            diagnostics.extend(
                detect_path_lengths(original, components, **length_options)
            )

    return diagnostics


def diagnose_non_portable_paths(
    paths: Iterable[str | PathLike[str]],
    *,
    check_reserved_names: bool = True,
    check_invalid_characters: bool = True,
    check_length: bool = True,
    max_component_length: int = 255,
    max_path_length: int = 260,
    base_directory: str | PathLike[str] | None = None,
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
    check_length : bool, default True
        Report components that are too long (``PG103``) and full paths that
        are too long (``PG104``, only with ``base_directory``).
    max_component_length : int, default 255
        Longest accepted component, in UTF-16 code units.
    max_path_length : int, default 260
        Longest accepted full path, in UTF-16 code units, including the
        terminating null.
    base_directory : str or path-like or None, default None
        Directory in which the paths are assumed to be placed.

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
        check_length=check_length,
        max_component_length=max_component_length,
        max_path_length=max_path_length,
        base_directory=base_directory,
    )

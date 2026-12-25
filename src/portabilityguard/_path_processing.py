"""Process supplied paths independently of the host operating system."""

from collections.abc import Iterable
from dataclasses import dataclass
from os import PathLike, fspath
from pathlib import PurePosixPath


def _as_text(path: str | PathLike[str]) -> str:
    """Return the string form of a path, rejecting anything but text.

    Parameters
    ----------
    path : str or os.PathLike
        Path to convert.

    Returns
    -------
    str
        The path exactly as supplied.

    Raises
    ------
    TypeError
        If `path` is not a string or a path-like object returning a string.
    """
    text = fspath(path)
    if not isinstance(text, str):
        raise TypeError(
            f"path must be a str or a path-like object returning str, "
            f"not {type(text).__name__}"
        )
    return text


def split_path(path: str | PathLike[str]) -> tuple[str, ...]:
    r"""Split a relative path into its components.

    Parameters
    ----------
    path : str or os.PathLike
        Path to split. It may use forward slashes, backslashes, or both as
        separators.

    Returns
    -------
    tuple of str
        The components of the path, from the outermost directory to the file
        name. The tuple is empty when the path has no component.

    Raises
    ------
    TypeError
        If `path` is not a string or a path-like object returning a string.
        Bytes are not supported.

    Notes
    -----
    The split follows the convention of the case-insensitive collision
    detector. Backslashes become forward slashes, then POSIX path syntax
    collapses redundant separators and drops ``.`` components. ``..``
    components are preserved. Leading separators are ignored, so the result
    never contains a root.

    Windows drive prefixes such as ``C:`` are not interpreted and remain a
    regular component. Absolute paths are the concern of the absolute-path
    detector.

    The result depends only on the supplied string. The filesystem is never
    accessed and the host operating system has no influence.

    Examples
    --------
    >>> split_path("src\\data//./CON.txt")
    ('src', 'data', 'CON.txt')
    >>> split_path("../logs/a.txt")
    ('..', 'logs', 'a.txt')
    >>> split_path(".")
    ()
    """
    posix_path = PurePosixPath(_as_text(path).replace("\\", "/"))
    if posix_path.anchor:
        return posix_path.parts[1:]
    return posix_path.parts


@dataclass(frozen=True)
class ProcessedPath:
    """Describe a supplied path and its components.

    Parameters
    ----------
    original : str
        The path exactly as supplied, used to report findings.
    components : tuple of str
        The components of the path, as returned by ``split_path()``.
    """

    original: str
    components: tuple[str, ...]


def process_paths(paths: Iterable[str | PathLike[str]]) -> list[ProcessedPath]:
    """Prepare a collection of paths for the portability checks.

    Parameters
    ----------
    paths : iterable of str or os.PathLike
        Relative paths to prepare. A list, a tuple, a set or a generator are
        all accepted. A single path is not a collection and is rejected.

    Returns
    -------
    list of ProcessedPath
        One item per distinct supplied string, sorted by original path.

    Raises
    ------
    TypeError
        If `paths` is a single path instead of a collection, or if an item is
        not a string or a path-like object returning a string.

    Notes
    -----
    Path-like objects are converted with ``os.fspath()`` and the original
    spelling is never modified. Identical strings are reported once, while
    different spellings of the same path, such as ``./a.txt`` and ``a.txt``,
    are kept so that each one can be reported as supplied. Paths without any
    component, such as ``""``, ``"."`` or ``"/"``, are skipped because there
    is nothing to analyze.

    The result is sorted by original path. It is therefore identical for the
    same paths whatever the type and the order of the collection, including a
    ``set``, whose iteration order is not stable between runs. The filesystem
    is never accessed.

    Examples
    --------
    >>> process_paths(["src/main.py", "", "data/CON.txt", "src/main.py"])
    ... # doctest: +NORMALIZE_WHITESPACE
    [ProcessedPath(original='data/CON.txt', components=('data', 'CON.txt')),
     ProcessedPath(original='src/main.py', components=('src', 'main.py'))]
    """
    if isinstance(paths, (str, bytes, PathLike)):
        raise TypeError(
            "paths must be a collection of paths, not a single path of type "
            f"{type(paths).__name__}"
        )

    originals = {_as_text(path) for path in paths}
    processed = []
    for original in sorted(originals):
        components = split_path(original)
        if components:
            processed.append(ProcessedPath(original, components))
    return processed

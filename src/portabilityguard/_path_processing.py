"""Process supplied paths independently of the host operating system."""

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

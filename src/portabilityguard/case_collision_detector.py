"""Detect case-insensitive collisions among supplied relative paths."""

from collections.abc import Iterable
from pathlib import PurePosixPath


def find_case_insensitive_collisions(paths: Iterable[str]) -> list[list[str]]:
    """Group relative paths that collide under case-insensitive comparison.

    Parameters
    ----------
    paths : iterable of str
        Relative path strings under a common root. Each string may use forward
        slashes, backslashes, or both as separators.

    Returns
    -------
    list of list of str
        One list of distinct original input paths per collision. Groups are
        sorted by their case-folded normalized path. Paths within each group
        are sorted lexicographically.

    Notes
    -----
    Normalization converts backslashes to forward slashes and uses POSIX
    path syntax to collapse redundant separators and ``.`` components. It
    preserves ``..`` components. A group is reported when at least two distinct
    normalized spellings share a ``casefold()`` key. Equivalent spellings
    alone, such as ``./src/main.py`` and ``src/main.py``, form no collision.

    The detector compares complete paths using only the supplied strings.
    Directory names participate in comparisons, and a shared directory prefix
    alone forms no collision. Filesystem access, symbolic link resolution,
    filesystem-specific Unicode normalization, and filename restrictions are
    outside the scope of the check.

    Examples
    --------
    >>> find_case_insensitive_collisions(["src/utils.py", "src/Utils.py"])
    [['src/Utils.py', 'src/utils.py']]
    >>> find_case_insensitive_collisions(["src/utils.py", "tests/utils.py"])
    []
    """
    groups: dict[str, dict[str, set[str]]] = {}
    for path in paths:
        normalized = PurePosixPath(path.replace("\\", "/")).as_posix()
        spellings = groups.setdefault(normalized.casefold(), {})
        spellings.setdefault(normalized, set()).add(path)

    collisions = []
    for _, spellings in sorted(groups.items()):
        if len(spellings) > 1:
            collisions.append(
                sorted(path for originals in spellings.values() for path in originals)
            )
    return collisions

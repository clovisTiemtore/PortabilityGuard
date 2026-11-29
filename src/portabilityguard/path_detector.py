"""Detect hard-coded absolute paths in Python source code.

Path classification uses both POSIX and Windows syntax on every host.
"""

import ast
from pathlib import PurePosixPath, PureWindowsPath


def is_absolute_path(path: str) -> bool:
    """Check whether a path is absolute under POSIX or Windows rules.

    Parameters
    ----------
    path : str
        Path text to classify.

    Returns
    -------
    bool
        True if either path flavor considers the path absolute.

    Notes
    -----
    The check depends only on path syntax. Drive-relative Windows paths
    such as ``C:notes.txt`` are relative.

    Examples
    --------
    >>> is_absolute_path("/etc/hosts")
    True
    >>> is_absolute_path("C:/Users/Alice/notes.txt")
    True
    >>> is_absolute_path("C:notes.txt")
    False
    """
    return PurePosixPath(path).is_absolute() or PureWindowsPath(path).is_absolute()


def find_absolute_paths(source: str) -> list[tuple[int, str]]:
    """Find string constants that represent absolute paths.

    Parameters
    ----------
    source : str
        Python source code to parse.

    Returns
    -------
    list of tuple
        One ``(line_number, path)`` pair per match, in source order.
        Line numbers start at one.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.

    Notes
    -----
    The detector parses the source without executing it. It inspects all
    string constants, including docstrings and literal fragments of f-strings.
    Runtime string construction and whether a value is used for file access
    are outside the scope of the check.

    Examples
    --------
    >>> find_absolute_paths('config = "/etc/hosts"')
    [(1, '/etc/hosts')]
    >>> find_absolute_paths('config = "data/input.csv"')
    []
    """
    tree = ast.parse(source)
    findings = [
        (node.lineno, node.col_offset, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and is_absolute_path(node.value)
    ]
    findings.sort(key=lambda finding: (finding[0], finding[1]))
    return [(line_number, path) for line_number, _, path in findings]

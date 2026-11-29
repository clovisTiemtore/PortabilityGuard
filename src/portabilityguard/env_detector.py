"""Detect direct reads of platform-specific environment variables.

The rule inspects the source syntax independently of the host environment.
"""

import ast


def find_platform_specific_env_vars(source: str) -> list[tuple[int, str]]:
    """Find direct reads of Windows-specific environment variables.

    Parameters
    ----------
    source : str
        Python source code to parse.

    Returns
    -------
    list of tuple
        One ``(line_number, variable_name)`` pair per match, in source order.
        Line numbers start at one.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.

    Notes
    -----
    The detector parses the source without executing it. It matches reads
    spelled ``os.environ[...]`` with the exact keys ``APPDATA`` and
    ``LOCALAPPDATA``. Method calls such as ``os.environ.get()``, aliases,
    computed keys, and assignment or deletion targets are outside its scope.
    The check matches reads even inside guards or where ``os`` is rebound.

    Examples
    --------
    >>> find_platform_specific_env_vars('cache = os.environ["APPDATA"]')
    [(1, 'APPDATA')]
    >>> find_platform_specific_env_vars('os.environ.get("APPDATA", "/tmp")')
    []
    """
    findings = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Subscript) or not isinstance(node.ctx, ast.Load):
            continue

        environ = node.value
        key = node.slice
        if (
            isinstance(environ, ast.Attribute)
            and environ.attr == "environ"
            and isinstance(environ.value, ast.Name)
            and environ.value.id == "os"
            and isinstance(key, ast.Constant)
            and isinstance(key.value, str)
            and key.value in ("APPDATA", "LOCALAPPDATA")
        ):
            findings.append((node.lineno, node.col_offset, key.value))

    findings.sort()
    return [(line_number, variable) for line_number, _, variable in findings]

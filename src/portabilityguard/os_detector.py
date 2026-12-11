"""Detect potentially non-portable Python OS API calls."""

import ast

_OS_APIS = {
    "startfile": (
        "Windows",
        "Use a platform-aware file-opening mechanism.",
    ),
    "fork": (
        "POSIX",
        "Consider using multiprocessing or subprocess.",
    ),
    "getuid": (
        "POSIX",
        "Avoid relying on POSIX-specific user identifiers.",
    ),
}


def find_platform_specific_os_calls(
    source: str,
) -> list[tuple[int, str, str, str]]:
    """Find platform-specific OS API calls in Python source code.

    Parameters
    ----------
    source : str
        Python source code to parse.

    Returns
    -------
    list of tuple
        One ``(line_number, api_name, platform, recommendation)``
        tuple per match, in source order. Line numbers start at one
        and refer to the start of the call.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.

    Notes
    -----
    The detector parses the source without executing it.
    It recognizes direct calls to ``os.startfile()``, ``os.fork()``,
    and ``os.getuid()``. Alias resolution, name rebinding, and
    platform guard analysis are outside the scope of this check.

    Findings indicate potential portability risks.

    Examples
    --------
    >>> find_platform_specific_os_calls("os.fork()")[0][:3]
    (1, 'os.fork', 'POSIX')
    >>> find_platform_specific_os_calls("os.startfile('file.txt')")[0][:3]
    (1, 'os.startfile', 'Windows')
    >>> find_platform_specific_os_calls("os.getcwd()")
    []
    """
    findings: list[tuple[int, int, str, str, str]] = []

    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue

        function = node.func

        if (
            not isinstance(function, ast.Attribute)
            or not isinstance(function.value, ast.Name)
            or function.value.id != "os"
        ):
            continue

        api = _OS_APIS.get(function.attr)

        if api is not None:
            platform, recommendation = api

            findings.append(
                (
                    node.lineno,
                    node.col_offset,
                    f"os.{function.attr}",
                    platform,
                    recommendation,
                )
            )

    findings.sort()

    return [
        (line_number, api_name, platform, recommendation)
        for line_number, _, api_name, platform, recommendation in findings
    ]

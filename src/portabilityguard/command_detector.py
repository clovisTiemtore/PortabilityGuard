"""Detect potentially non-portable commands in ``subprocess.run()`` calls."""

import ast

_COMMAND_PLATFORMS = {"robocopy": "Windows", "chmod": "POSIX"}


def find_platform_specific_commands(source: str) -> list[tuple[int, str, str]]:
    """Find platform-specific command names in direct ``subprocess.run()`` calls.

    Parameters
    ----------
    source : str
        Python source code to parse.

    Returns
    -------
    list of tuple
        One ``(line_number, command, platform)`` tuple per match, in source
        order. Line numbers start at one and refer to the start of the call.
        The platform is ``Windows`` for ``robocopy`` or ``POSIX`` for ``chmod``.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.

    Notes
    -----
    The detector parses the source without executing it. It checks the first
    element of a list or tuple literal passed as the first positional argument
    to ``subprocess.run()``. Command names are matched exactly. Shell strings,
    computed commands, keyword-only arguments, and alias resolution are
    outside the scope of the check. Findings indicate potential portability
    risks. Actual command availability depends on the target environment.

    Examples
    --------
    >>> find_platform_specific_commands('subprocess.run(["robocopy", "a", "b"])')
    [(1, 'robocopy', 'Windows')]
    >>> find_platform_specific_commands('subprocess.run(("chmod", "+x", "app"))')
    [(1, 'chmod', 'POSIX')]
    >>> find_platform_specific_commands('subprocess.run(["git", "status"])')
    []
    """
    findings: list[tuple[int, int, str, str]] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not node.args:
            continue

        function = node.func
        if (
            not isinstance(function, ast.Attribute)
            or function.attr != "run"
            or not isinstance(function.value, ast.Name)
            or function.value.id != "subprocess"
        ):
            continue

        arguments = node.args[0]
        if not isinstance(arguments, (ast.List, ast.Tuple)) or not arguments.elts:
            continue

        command = arguments.elts[0]
        if not isinstance(command, ast.Constant) or not isinstance(command.value, str):
            continue

        platform = _COMMAND_PLATFORMS.get(command.value)
        if platform is not None:
            findings.append((node.lineno, node.col_offset, command.value, platform))

    findings.sort()
    return [
        (line_number, command, platform)
        for line_number, _, command, platform in findings
    ]

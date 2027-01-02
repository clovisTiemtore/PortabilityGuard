"""Detect Windows-incompatible trailing characters in path components."""

from collections.abc import Iterable

from portabilityguard.diagnostics import Diagnostic


def detect_trailing_characters(
    path: str,
    components: Iterable[str],
) -> list[Diagnostic]:
    """Detect path components ending with spaces or periods.

    Parameters
    ----------
    path : str
        Original input path.
    components : iterable of str
        Components of the processed path.

    Returns
    -------
    list of Diagnostic
        Findings for components ending with spaces or periods.

    Notes
    -----
    The special path components ``.`` and ``..`` are ignored.
    No filesystem access is performed.
    """
    diagnostics: list[Diagnostic] = []

    for component in components:
        if component in (".", ".."):
            continue

        if component.endswith((" ", ".")):
            diagnostics.append(
                Diagnostic(
                    rule_id="PG102",
                    paths=(path,),
                    message="Path component ends with a space or period.",
                    platform="Windows",
                    suggestion="Remove trailing spaces and periods.",
                    subject=component,
                )
            )

    return diagnostics

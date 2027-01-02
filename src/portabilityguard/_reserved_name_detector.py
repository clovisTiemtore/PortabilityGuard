"""Detect reserved Windows device names in path components."""

from collections.abc import Iterable

from portabilityguard.diagnostics import Diagnostic

_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"{prefix}{digit}" for prefix in ("COM", "LPT") for digit in "123456789¹²³"}
)


def detect_reserved_names(
    path: str,
    components: Iterable[str],
) -> list[Diagnostic]:
    """Detect reserved Windows names in path components.

    Parameters
    ----------
    path : str
        Original input path.
    components : iterable of str
        Components of the processed path.

    Returns
    -------
    list of Diagnostic
        Findings for components using reserved Windows names.

    Notes
    -----
    Matching is case-insensitive and ignores file extensions.
    Spaces before the first period are ignored.
    No filesystem access is performed.
    """
    diagnostics: list[Diagnostic] = []

    for component in components:
        name = component.split(".", 1)[0].rstrip(" ").upper()

        if name in _RESERVED_NAMES:
            diagnostics.append(
                Diagnostic(
                    rule_id="PG100",
                    paths=(path,),
                    message="Path component uses a reserved Windows name.",
                    platform="Windows",
                    suggestion="Rename the component using a non-reserved name.",
                    subject=component,
                )
            )

    return diagnostics

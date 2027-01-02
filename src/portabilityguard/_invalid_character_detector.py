"""Detect characters prohibited in ordinary Windows path components."""

from collections.abc import Iterable

from portabilityguard.diagnostics import Diagnostic

_INVALID_CHARACTERS = frozenset('<>:"|?*')


def detect_invalid_characters(
    path: str,
    components: Iterable[str],
) -> list[Diagnostic]:
    """Detect characters prohibited in Windows file and directory names.

    Parameters
    ----------
    path : str
        Original input path, preserved in every diagnostic.
    components : iterable of str
        Components of the processed path, in path order.

    Returns
    -------
    list of Diagnostic
        One PG101 diagnostic per component containing a prohibited character,
        in component order. An empty list means no violation was found.

    Notes
    -----
    The rule checks the reserved characters and control codes U+0000 through
    U+001F prohibited in ordinary Windows names. Forward and backward slashes
    are handled as separators by path processing, not by this detector.
    Other Unicode characters are not rejected by this rule. Reserved names
    and trailing spaces or periods are handled by separate rules.
    No filesystem access is performed.
    """
    diagnostics: list[Diagnostic] = []

    for component in components:
        if any(
            character in _INVALID_CHARACTERS or ord(character) < 32
            for character in component
        ):
            diagnostics.append(
                Diagnostic(
                    rule_id="PG101",
                    paths=(path,),
                    message="Path component contains a prohibited Windows character.",
                    platform="Windows",
                    suggestion="Rename the component without prohibited characters.",
                    subject=component,
                )
            )

    return diagnostics

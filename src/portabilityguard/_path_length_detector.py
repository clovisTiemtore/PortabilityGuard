"""Detect potential portability risks caused by long paths and names."""

from collections.abc import Iterable
from os import PathLike, fspath

from portabilityguard.diagnostics import Diagnostic


def _utf16_length(text: str) -> int:
    """Return the number of UTF-16 code units without a byte order mark."""
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def _validate_threshold(value: int, name: str) -> None:
    """Require a positive integer length threshold."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer.")
    if value <= 0:
        raise ValueError(f"{name} must be positive.")


def _base_prefix(base_directory: str | PathLike[str]) -> str:
    """Return the supplied base with exactly one trailing separator."""
    base = fspath(base_directory)
    if not isinstance(base, str):
        raise TypeError("base_directory must be a text path.")
    if not base:
        raise ValueError("base_directory must not be empty.")
    return base.replace("\\", "/").rstrip("/") + "/"


def detect_path_lengths(
    path: str,
    components: Iterable[str],
    *,
    max_component_length: int = 255,
    max_path_length: int = 260,
    base_directory: str | PathLike[str] | None = None,
) -> list[Diagnostic]:
    """Report potential Windows portability risks caused by long paths.

    Parameters
    ----------
    path : str
        Original input path, preserved in every diagnostic.
    components : iterable of str
        Components of the processed relative path, in path order.
    max_component_length : int, default 255
        Maximum number of UTF-16 code units allowed per file or directory
        component, excluding a terminating null character.
    max_path_length : int, default 260
        Maximum number of UTF-16 code units allowed for the constructed full
        path, including the terminating null character.
    base_directory : str or os.PathLike or None, default None
        Base directory used for full-path analysis. If omitted, only
        component lengths are checked. Supply an absolute base for an
        absolute-path length estimate.

    Returns
    -------
    list of Diagnostic
        One PG103 diagnostic per overlong component, in component order,
        followed by one PG104 diagnostic if the full path exceeds its limit.
        The list is empty when no threshold is exceeded.

    Raises
    ------
    TypeError
        If a threshold is not an integer or the base is not a text path.
    ValueError
        If a threshold is not positive or the supplied base is empty.

    Notes
    -----
    Lengths are measured in UTF-16 code units to approximate Windows Unicode
    APIs: supplementary characters such as emoji count as two units. No
    Unicode normalization is applied. A length equal to its threshold is
    accepted; only lengths strictly above the threshold are reported.

    The full-path length counts the supplied base, separators, processed
    components, and one terminating null. Trailing base separators are
    replaced by a single separator. Repeated separators and single-dot
    components in the input path are handled by path processing. Parent
    components remain lexical and are counted in the full path, but are not
    checked as names. The base is not resolved or checked for existence, so
    a relative base provides only a lexical estimate. Empty component
    collections produce no findings.

    The default component limit is common on Windows filesystems but varies
    by filesystem. Other systems may measure lengths in encoded bytes.
    The full-path threshold models the legacy Windows MAX_PATH limit, which
    includes the terminating null. Extended-length paths and applications
    that opt in to Windows long-path support may exceed this limit. These
    diagnostics are therefore potential portability risks, not guarantees
    of invalid names or paths. No filesystem access is performed.
    """
    _validate_threshold(max_component_length, "max_component_length")
    _validate_threshold(max_path_length, "max_path_length")
    base_prefix = None if base_directory is None else _base_prefix(base_directory)
    parts = tuple(components)
    diagnostics: list[Diagnostic] = []

    for component in parts:
        if component in (".", ".."):
            continue
        length = _utf16_length(component)
        if length > max_component_length:
            diagnostics.append(
                Diagnostic(
                    rule_id="PG103",
                    paths=(path,),
                    message=(
                        f"Component length {length} exceeds the configured limit "
                        f"of {max_component_length} UTF-16 code units; "
                        "potential Windows portability risk."
                    ),
                    platform="Windows",
                    suggestion="Shorten the file or directory name.",
                    subject=component,
                )
            )

    if base_prefix is not None and parts:
        full_path = base_prefix + "/".join(parts)
        length = _utf16_length(full_path) + 1  # Windows terminating null.
        if length > max_path_length:
            diagnostics.append(
                Diagnostic(
                    rule_id="PG104",
                    paths=(path,),
                    message=(
                        f"Full path length {length} exceeds the configured limit "
                        f"of {max_path_length} UTF-16 code units, including the "
                        "terminating null; potential Windows portability risk."
                    ),
                    platform="Windows",
                    suggestion="Shorten the path or choose a shorter base directory.",
                )
            )

    return diagnostics

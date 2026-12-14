"""Tests for platform-specific Python OS API detection."""

import pytest

from portabilityguard.os_detector import find_platform_specific_os_calls


@pytest.mark.parametrize(
    ("call", "api_name", "platform", "recommendation"),
    [
        (
            'os.startfile("document.pdf")',
            "os.startfile",
            "Windows",
            "Use a platform-aware file-opening mechanism.",
        ),
        (
            "os.fork()",
            "os.fork",
            "POSIX",
            "Consider using multiprocessing or subprocess.",
        ),
        (
            "os.getuid()",
            "os.getuid",
            "POSIX",
            "Avoid relying on POSIX-specific user identifiers.",
        ),
    ],
)
def test_detects_platform_specific_calls(
    call: str,
    api_name: str,
    platform: str,
    recommendation: str,
) -> None:
    source = f"import os\n{call}\n"

    assert find_platform_specific_os_calls(source) == [
        (2, api_name, platform, recommendation)
    ]


@pytest.mark.parametrize(
    "source",
    [
        "",
        "import os",
        "os.getcwd()",
        "os.listdir('.')",
        "os.remove('file.txt')",
        "os.path.join('a', 'b')",
        "os.getenv('HOME')",
        "os.fork",
        "os.getuid",
        "os.startfile",
        "fork()",
        "other.fork()",
        "other.getuid()",
        "other.startfile('file.txt')",
        "tools.os.fork()",
        "import os as operating_system\noperating_system.fork()",
        "from os import fork\nfork()",
        "# os.fork()",
        'message = "os.startfile()"',
        'message = "os.getuid()"',
        '"""os.fork()"""',
        "print('hello')",
    ],
)
def test_ignores_expressions_outside_the_rule(source: str) -> None:
    assert find_platform_specific_os_calls(source) == []


def test_reports_start_of_multiline_call() -> None:
    source = 'import os\nos.startfile(\n    "document.pdf"\n)\n'

    findings = find_platform_specific_os_calls(source)

    assert len(findings) == 1
    assert findings[0][:3] == (2, "os.startfile", "Windows")


def test_returns_multiple_findings_in_source_order() -> None:
    source = (
        "import os\n" "os.fork()\n" "os.getuid()\n" 'os.startfile("document.pdf")\n'
    )

    findings = find_platform_specific_os_calls(source)

    assert [finding[:3] for finding in findings] == [
        (2, "os.fork", "POSIX"),
        (3, "os.getuid", "POSIX"),
        (4, "os.startfile", "Windows"),
    ]


def test_preserves_order_on_the_same_line() -> None:
    source = "os.fork(); os.getuid()"

    findings = find_platform_specific_os_calls(source)

    assert [finding[:3] for finding in findings] == [
        (1, "os.fork", "POSIX"),
        (1, "os.getuid", "POSIX"),
    ]


def test_returns_nested_calls_in_source_order() -> None:
    source = "wrap(os.fork()); os.getuid()"

    findings = find_platform_specific_os_calls(source)

    assert [finding[:3] for finding in findings] == [
        (1, "os.fork", "POSIX"),
        (1, "os.getuid", "POSIX"),
    ]


def test_raises_syntax_error_for_malformed_source() -> None:
    with pytest.raises(SyntaxError):
        find_platform_specific_os_calls("os.fork(")


def test_does_not_execute_source() -> None:
    source = 'raise RuntimeError("must not run")\nos.fork()\n'

    findings = find_platform_specific_os_calls(source)

    assert len(findings) == 1
    assert findings[0][:3] == (2, "os.fork", "POSIX")

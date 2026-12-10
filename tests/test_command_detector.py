"""Tests for platform-specific subprocess command detection."""

import pytest

from portabilityguard.command_detector import find_platform_specific_commands


@pytest.mark.parametrize(
    ("arguments", "command", "platform"),
    [
        ('["robocopy", "source", "destination"]', "robocopy", "Windows"),
        ('("robocopy",)', "robocopy", "Windows"),
        ('["chmod", mode, filename]', "chmod", "POSIX"),
        ('("chmod", "+x", "app")', "chmod", "POSIX"),
    ],
)
def test_detects_literal_commands_in_lists_and_tuples(
    arguments: str, command: str, platform: str
) -> None:
    source = f"import subprocess\nsubprocess.run({arguments}, check=True)\n"

    assert find_platform_specific_commands(source) == [(2, command, platform)]


def test_reports_the_start_of_a_multiline_call() -> None:
    source = '\nsubprocess.run(\n    [\n        "chmod",\n        "+x",\n    ]\n)\n'

    assert find_platform_specific_commands(source) == [(2, "chmod", "POSIX")]


def test_returns_multiple_findings_in_source_order() -> None:
    source = (
        'results = (wrap(subprocess.run(["robocopy"])), subprocess.run(("chmod",)))\n'
        "\n"
        'subprocess.run(["robocopy"])\n'
    )

    assert find_platform_specific_commands(source) == [
        (1, "robocopy", "Windows"),
        (1, "chmod", "POSIX"),
        (3, "robocopy", "Windows"),
    ]


@pytest.mark.parametrize(
    "source",
    [
        "",
        "subprocess.run()",
        "subprocess.run([])",
        "subprocess.run(())",
        'subprocess.run(args=["chmod"])',
        'subprocess.run(["git", "status"])',
        'subprocess.run(["python", "chmod"])',
        'subprocess.run(["ROBOCOPY"])',
        'subprocess.run(["/bin/chmod"])',
        'subprocess.run([""])',
        'subprocess.run([b"chmod"])',
        "subprocess.run([None])",
        'subprocess.run([command, "chmod"])',
        'subprocess.run(["ch" + "mod"])',
        'subprocess.run([f"ch{suffix}"])',
        'subprocess.run([*prefix, "chmod"])',
        'args = ["chmod"]\nsubprocess.run(args)',
        'subprocess.run(*(["chmod"],))',
        'subprocess.run("chmod +x app", shell=True)',
        'subprocess.call(["chmod"])',
        'subprocess.Popen(["robocopy"])',
        'import subprocess as sp\nsp.run(["robocopy"])',
        'from subprocess import run\nrun(["chmod"])',
        'tools.subprocess.run(["chmod"])',
        '# subprocess.run(["robocopy"])',
        "example = 'subprocess.run([\"chmod\"])'",
    ],
)
def test_ignores_expressions_outside_the_rule(source: str) -> None:
    assert find_platform_specific_commands(source) == []


def test_raises_syntax_error_for_malformed_source() -> None:
    with pytest.raises(SyntaxError):
        find_platform_specific_commands('subprocess.run(["chmod"]')


def test_does_not_execute_source() -> None:
    source = 'raise RuntimeError("must not run")\nsubprocess.run(["chmod"])\n'

    assert find_platform_specific_commands(source) == [(2, "chmod", "POSIX")]

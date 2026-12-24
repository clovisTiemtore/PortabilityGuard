"""Tests for deterministic machine-readable scan reports."""

import json
from pathlib import Path

from portabilityguard.diagnostics import Diagnostic
from portabilityguard.json_output import format_json_report
from portabilityguard.scanner import ScanError, ScanResult


def test_json_report_contains_complete_structured_result() -> None:
    result = ScanResult(
        diagnostics=(
            Diagnostic(
                rule_id="PG005",
                paths=("docs/README.md", "docs/readme.md"),
                message="Paths collide.",
                suggestion="Rename one path.",
            ),
            Diagnostic(
                rule_id="PG100",
                paths=("café.py",),
                line_number=2,
                message="Future issue.",
                platform="Windows",
                subject="café",
            ),
        ),
        errors=(ScanError(Path("cassé.py"), "invalid syntax"),),
        files_scanned=3,
    )

    payload = json.loads(format_json_report(Path("projet-é"), result))

    assert payload == {
        "target": "projet-é",
        "files_scanned": 3,
        "diagnostics": [
            {
                "rule_id": "PG005",
                "paths": ["docs/README.md", "docs/readme.md"],
                "message": "Paths collide.",
                "line_number": None,
                "platform": None,
                "suggestion": "Rename one path.",
                "subject": None,
            },
            {
                "rule_id": "PG100",
                "paths": ["café.py"],
                "message": "Future issue.",
                "line_number": 2,
                "platform": "Windows",
                "suggestion": None,
                "subject": "café",
            },
        ],
        "errors": [{"path": "cassé.py", "message": "invalid syntax"}],
        "summary": {
            "files_scanned": 3,
            "portability_issues": 2,
            "analysis_errors": 1,
        },
    }


def test_json_report_is_deterministic_ascii_json_without_ansi() -> None:
    result = ScanResult(
        diagnostics=(Diagnostic("PG001", ("é.py",), "Issue \x1b[31m"),),
        errors=(),
        files_scanned=1,
    )

    first = format_json_report("é.py", result)
    second = format_json_report("é.py", result)

    assert first == second
    assert first.isascii()
    assert "\\u00e9" in first
    assert "\\u001b" in first
    assert "\x1b" not in first
    assert json.loads(first)["target"] == "é.py"


def test_json_report_represents_empty_result() -> None:
    payload = json.loads(format_json_report("empty", ScanResult((), (), 0)))

    assert payload["diagnostics"] == []
    assert payload["errors"] == []
    assert payload["summary"] == {
        "files_scanned": 0,
        "portability_issues": 0,
        "analysis_errors": 0,
    }

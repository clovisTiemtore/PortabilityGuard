"""Serialize scan results as deterministic JSON documents."""

import json
from pathlib import Path
from typing import Any

from portabilityguard.diagnostics import Diagnostic
from portabilityguard.scanner import ScanError, ScanResult


def _diagnostic_payload(diagnostic: Diagnostic) -> dict[str, Any]:
    """Return every diagnostic field in a JSON-compatible mapping."""
    return {
        "rule_id": diagnostic.rule_id,
        "paths": list(diagnostic.paths),
        "message": diagnostic.message,
        "line_number": diagnostic.line_number,
        "platform": diagnostic.platform,
        "suggestion": diagnostic.suggestion,
        "subject": diagnostic.subject,
    }


def _error_payload(error: ScanError) -> dict[str, str]:
    """Return a scan error in a JSON-compatible mapping."""
    return {"path": str(error.path), "message": error.message}


def format_json_report(target: str | Path, result: ScanResult) -> str:
    """Render a complete scan result as deterministic valid JSON.

    Parameters
    ----------
    target : str or pathlib.Path
        Target spelling supplied for the scan.
    result : ScanResult
        Scanner result, including recoverable errors and exact counters.

    Returns
    -------
    str
        Indented JSON document without a trailing newline. Optional
        diagnostic fields are retained as JSON ``null`` values, and non-ASCII
        text is escaped so the document can be written to any text stream.
    """
    payload = {
        "target": str(target),
        "files_scanned": result.files_scanned,
        "diagnostics": [
            _diagnostic_payload(diagnostic) for diagnostic in result.diagnostics
        ],
        "errors": [_error_payload(error) for error in result.errors],
        "summary": {
            "files_scanned": result.files_scanned,
            "portability_issues": len(result.diagnostics),
            "analysis_errors": len(result.errors),
        },
    }
    return json.dumps(
        payload,
        allow_nan=False,
        ensure_ascii=True,
        indent=2,
        sort_keys=True,
    )

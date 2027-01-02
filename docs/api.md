# Python scanning API

Import both functions from `portabilityguard.api`. They return a `ScanResult`
without printing a report or executing the code under analysis.

## Scan a file or directory

Pass a Python file or a directory as a string or `pathlib.Path`. Directory
scans recurse into subdirectories and inventory file and directory paths, including non-Python files, for PG005 and
PG100–PG104.

```python
from pathlib import Path

from portabilityguard.api import scan_project

result = scan_project(
    Path("src"),
    select=["PG001", "PG002", "PG005"],
    exclude=["generated", "vendor/legacy"],
)

for error in result.errors:
    print(error.path, error.message)

for finding in result.diagnostics:
    print(finding.rule_id, finding.paths, finding.line_number)
```

Exclusions apply to both source analysis and the path inventory. In this
example, `generated` matches that name at any depth, while `vendor/legacy`
matches the path under `src` and its descendants. Matching is case-sensitive
and uses no glob patterns.

## Scan a string

```python
from portabilityguard.api import scan_source

result = scan_source('open("notes.txt")', file_path="editor.py", ignore="PG001")
assert result.diagnostics[0].rule_id == "PG002"
assert result.diagnostics[0].paths == ("editor.py",)
assert result.diagnostics[0].line_number == 1
```

The optional `file_path` labels diagnostics and errors. It defaults to
`<string>` and the scanner never opens it. A string label such as
`notebook://session/cell-1` appears unchanged in `Diagnostic.paths` and
`ScanError.path`. Project scans still report errors with `pathlib.Path` objects.

In-memory source provides no inventory of neighboring paths, so
`scan_source()` skips PG005 (case-insensitive path collisions) and all five
filename rules PG100–PG104, even when explicitly selected. Use
`scan_project()` for inventory analysis. A path-only in-memory scan does not
parse the supplied source and counts zero attempted analyses.

## Options and results

Both functions accept `select` and `ignore` as comma-separated strings or
iterables of rule IDs. Each item must be a single ID. For example,
`select="PG001,PG002"` and `select=["PG001", "PG002"]` are equivalent,
while `select=["PG001,PG002"]` raises `ConfigurationError`.

By default, all applicable rules run. An empty `select` iterable disables
every rule. The scanner applies `ignore` after
`select`. Only `scan_project()` accepts `exclude`, in the same formats.
Use `exclude=["data,old"]` to omit the single directory named `data,old`.
The string `exclude="data,old"` omits two names, `data` and `old`.

- `diagnostics` is a tuple of findings sorted by path, line and rule. A path
  collision lists the conflicting paths. All path-level findings have no line
  number; filename findings retain the affected component as `subject`, except
  PG104, which has no subject.
- `errors` is a tuple of recoverable errors, including syntax errors. A
  project scan can return findings from other files alongside these errors.
- `files_scanned` counts attempted source analyses, including failed ones.
  An in-memory scan counts as one attempt. A path-only scan counts as zero.

Invalid rule IDs and exclusions raise `ConfigurationError`. A missing target,
a direct symbolic link or a non-Python file raises `ValueError`.


## Filename rules and full-path estimates

The catalog exposes exactly eleven rules: PG001–PG006 and PG100–PG104.
`scan_project(".", select="PG100,PG104", ignore="PG100", exclude="generated")`
executes only PG104 against the filtered inventory. Each new rule can be
selected or ignored independently. PG100 detects reserved Windows device names;
PG101 detects invalid characters; PG102 detects trailing spaces or periods;
PG103 detects components exceeding 255 UTF-16 code units; PG104 detects full
paths exceeding 260 units, including a terminating null. Equal lengths are
accepted and astral characters use two units.

Project scans pass the absolute target directory as the PG104 base; single-file
scans use the absolute parent, with only the filename in the inventory. Full
path length is an estimate that changes with the base directory and depends on
Windows long-path support. Path findings include the original detector message,
platform, suggestion and subject. Multiple violations per path are retained.

The shared ARCANE detector runs once per scan and its diagnostics are filtered
by enabled identifiers. Default/custom exclusions and symlink protections apply
before all path rules. See [the architecture](architecture.md) for details.
The low-level `portabilityguard.find_non_portable_paths()` and
`portabilityguard.diagnose_non_portable_paths()` APIs retain their configurable
thresholds and flags. No public detector signature has changed.

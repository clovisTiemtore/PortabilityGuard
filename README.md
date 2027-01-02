# PortabilityGuard

[![Tests on main](https://github.com/clovisTiemtore/PortabilityGuard/actions/workflows/pr_pytest.yml/badge.svg?branch=main&event=push)](https://github.com/clovisTiemtore/PortabilityGuard/actions/workflows/pr_pytest.yml)
[![Code quality on main](https://github.com/clovisTiemtore/PortabilityGuard/actions/workflows/pr_quality.yml/badge.svg?branch=main&event=push)](https://github.com/clovisTiemtore/PortabilityGuard/actions/workflows/pr_quality.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

PortabilityGuard is a Python library that flags source code which may behave
differently on Windows, Linux, and macOS. It inspects Python's abstract syntax
tree (AST) without executing the analyzed code. The project was developed as
part of an open-source development course at ENSISA.

PortabilityGuard supports Python 3.10, 3.11, and 3.12 with zero runtime
dependencies. Version 0.1.0 is published. This branch prepares version 0.2.0;
its release date is pending maintainer agreement and it is not yet published.

## Features

- `find_absolute_paths(source)` detects hard-coded POSIX and Windows paths.
- `find_missing_encodings(source)` detects text-mode file open calls that rely on
  the system's default encoding.
- `find_platform_specific_env_vars(source)` detects direct reads of `APPDATA` and
  `LOCALAPPDATA` through `os.environ[...]`.
- `find_platform_specific_commands(source)` flags potentially non-portable
  commands in `subprocess.run()` calls.
- `find_platform_specific_os_calls(source)` detects platform-specific
  Python OS API calls.
- `find_case_insensitive_collisions(paths)` groups relative paths that can
  collide on case-insensitive filesystems.
- `find_non_portable_paths(paths)` reports relative paths with names that are
  not valid on every operating system, as `Diagnostic` objects.
- The command-line scanner runs all eleven rules against one Python file or a
  complete project without executing the analyzed code.
- The installable `portabilityguard` command presents structured diagnostics,
  suggested resolutions, terminal-aware colors, and exact scan counters.
- CLI rule selection and path exclusions limit a scan before detector
  execution, while deterministic JSON output supports automated consumers.

## Installation

Create and activate a virtual environment on Linux or macOS.

```sh
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, use these commands.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the published 0.1.0 release from
[PyPI](https://pypi.org/project/portabilityguard/0.1.0/) in the active environment:

```sh
python -m pip install portabilityguard==0.1.0
portabilityguard --version
python -m portabilityguard --version
```

The installation provides the `portabilityguard` command. Module-based
execution with `python -m portabilityguard` remains available.

To use the upcoming 0.2.0 functionality, install from a checkout containing
these changes:

```sh
python -m pip install .
```

For development in a repository checkout, use the editable installation with
the test and quality tools.

```sh
python -m pip install -e ".[dev]"
```

## Usage

Pass Python source text to the source-code detectors. Their findings are tuples
in source order, each starting with a one-based line number. The subprocess
detector returns `(line_number, command, platform)` tuples. A source parse
error raises `SyntaxError`. The case-collision detector accepts relative paths
and returns groups of conflicting paths. All detectors return an empty list
when they find no matches.

### Structured diagnostics

Import the `diagnose_*` adapters, `Diagnostic`, and `RuleId` directly from
`portabilityguard`. The existing `find_*` functions are also available there
and retain their original return formats and module imports.

```python
from portabilityguard import (
    diagnose_absolute_paths,
    diagnose_case_insensitive_collisions,
)

[finding] = diagnose_absolute_paths('config = "/etc/hosts"', "src/config.py")
print(finding.rule_id, finding.paths, finding.line_number)
# PG001 ('src/config.py',) 1

[collision] = diagnose_case_insensitive_collisions(["src/Utils.py", "src/utils.py"])
print(collision.rule_id, collision.paths)
# PG005 ('src/Utils.py', 'src/utils.py')
```

A `Diagnostic` is an immutable record with `rule_id`, `paths`, and `message`.
It also carries a one-based `line_number`, `platform`, `suggestion`, and
`subject` when available. `paths` is a tuple containing the source file path
or every path in a collision group. The optional `subject` records the
matched value, such as a path literal, command, or filename component.

| Rule | Finding | Adapter |
| --- | --- | --- |
| `PG001` | Hard-coded absolute paths | `diagnose_absolute_paths` |
| `PG002` | Missing text encoding | `diagnose_missing_encodings` |
| `PG003` | Platform-specific environment variables | `diagnose_platform_specific_env_vars` |
| `PG004` | Platform-specific subprocess commands | `diagnose_platform_specific_commands` |
| `PG005` | Case-insensitive path collisions | `diagnose_case_insensitive_collisions` |
| `PG006` | Platform-specific OS API calls | `diagnose_platform_specific_os_calls` |

The source adapters take source text and a file path label, and propagate
`SyntaxError` from the underlying detector. The path adapter takes relative
path strings. The adapters work with caller-supplied data, so a scanner can
handle file discovery, reading, and errors separately.

`PG100`–`PG104` are the ARCANE filename rules from
[issue #25](https://github.com/clovisTiemtore/PortabilityGuard/issues/25).
They run automatically in project scans and remain available through
`find_non_portable_paths()` and `diagnose_non_portable_paths()`. Their rule IDs
are strings; the original six-member `RuleId` enum remains unchanged.

### Project and in-memory scanning API

```python
from portabilityguard.api import scan_project, scan_source

project = scan_project(".", select="PG100,PG104", exclude="generated")
source = scan_source('open("notes.txt")', file_path="notebook://session/cell-1")
```

Both return structured `ScanResult` objects without printing. In-memory scans
skip PG005 and PG100–PG104 because they have no path inventory. See the
[API guide](docs/api.md) for options, errors, exact labels and scan counts.

### Hard-coded absolute paths

```python
from portabilityguard.path_detector import find_absolute_paths

source = (
    'config = "/etc/hosts"\n'
    'cache = "C:/Users/Alice/cache"\n'
    'relative = "data/input.csv"\n'
)
print(find_absolute_paths(source))
# [(1, '/etc/hosts'), (2, 'C:/Users/Alice/cache')]
```

The rule checks both path formats on every operating system. It examines all
string constants, including docstrings and literal fragments of f-strings.
Runtime path construction, path existence, and actual file access are outside
its scope.

### Missing text encodings

```python
from portabilityguard.encoding_detector import find_missing_encodings

source = (
    'open("report.txt", "w", encoding=None)\n'
    'open("data.bin", "rb")\n'
    'open("config.txt", encoding="utf-8")\n'
)
print(find_missing_encodings(source))
# [(1, 'open() uses text mode without an explicit encoding; results may vary across platforms.')]
```

The rule recognizes built-in `open()`, `io.open()`, and `Path.open()` calls
when their imports and receivers can be identified statically. Aliases such as
`import io as streams`, `import pathlib as pl`, `from io import open as
stream_open`, and `from pathlib import Path as P` are supported. For example:

```python
import io
from pathlib import Path

io.open("report.txt")          # PG002
path = Path("config.txt")
path.open(mode="r")            # PG002
path.open(encoding="utf-8")    # No PG002
```

A missing encoding or a literal `None` selects the default encoding. The rule
checks positional and keyword arguments using each call's signature: `mode`
and `encoding` are the second and fourth arguments of `open()` and `io.open()`,
and the first and third arguments of `Path.open()`. Binary modes, dynamic or
invalid modes, unpacking, duplicate or unrecognized arguments, and non-`None`
encoding expressions are skipped.

Name tracking covers direct imports and simple assignments from a known Path
constructor or Path variable. Rebinding and shadowing invalidate known names;
assignments in conditional or complex control flow are treated conservatively.
The detector does not infer types across calls, parameters, attributes or
containers, resolve dynamic imports, follow runtime mutation or monkey-patching,
or evaluate expressions. Some valid calls are therefore deliberately skipped.
Analyzed source is never executed.

### Windows environment variables

```python
from portabilityguard.env_detector import find_platform_specific_env_vars

source = (
    "import os\n"
    'config = os.environ["APPDATA"]\n'
    'cache = os.environ["LOCALAPPDATA"]\n'
    'fallback = os.environ.get("APPDATA", "/tmp")\n'
)
print(find_platform_specific_env_vars(source))
# [(2, 'APPDATA'), (3, 'LOCALAPPDATA')]
```

The rule matches direct reads of the two literal keys regardless of the host
environment. Calls to `.get()`, aliases, computed keys, and assignment or
deletion targets are outside its scope. The rule matches syntax even inside
guards or where `os` is rebound.

### Platform-specific subprocess commands

```python
from portabilityguard.command_detector import find_platform_specific_commands

source = (
    'import subprocess\n'
    'subprocess.run(["robocopy", "source", "destination"])\n'
    'subprocess.run(("chmod", "+x", "app"))\n'
    'subprocess.run(["git", "status"])\n'
)
print(find_platform_specific_commands(source))
# [(2, 'robocopy', 'Windows'), (3, 'chmod', 'POSIX')]
```

Each finding is a `(line_number, command, platform)` tuple. The rule checks
for the exact names `robocopy` (Windows) and `chmod` (POSIX-oriented) at the
start of a list or tuple literal supplied as the first positional argument of
`subprocess.run()`. Aliases, other subprocess functions, keyword arguments such
as `args=`, shell strings, and computed command names are outside its scope.
Findings indicate potential portability risks. Actual availability depends on
the target environment.

### Platform-specific Python OS API calls

```python
from portabilityguard.os_detector import find_platform_specific_os_calls

source = (
    "import os\n"
    'os.startfile("document.pdf")\n'
    "os.fork()\n"
    "os.getuid()\n"
    "os.getcwd()\n"
)

for finding in find_platform_specific_os_calls(source):
    print(finding)
```

Each finding is a `(line_number, api_name, platform, recommendation)` tuple.

The detector recognizes the following direct calls:

| API | Platform |
| --- | --- |
| `os.startfile()` | Windows |
| `os.fork()` | POSIX |
| `os.getuid()` | POSIX |

The detector analyzes Python source code without executing it.
Comments, string literals, unrelated functions, and attribute references
without calls are ignored.

Alias resolution, name rebinding, and platform guard analysis are
outside its scope. Findings indicate potential portability risks.

### Case-insensitive path collisions

```python
from portabilityguard.case_collision_detector import find_case_insensitive_collisions

paths = ["src/utils.py", "tests/utils.py", "src/Utils.py", "src/UTILS.py"]
print(find_case_insensitive_collisions(paths))
# [['src/UTILS.py', 'src/Utils.py', 'src/utils.py']]
```

The rule compares complete paths relative to a common root. It converts
backslashes to forward slashes, collapses repeated separators and `.`
components, and preserves `..` components. It groups distinct normalized
spellings by `casefold()`, so separator differences alone create no collision.
Each group contains sorted original paths with exact duplicates removed.
Groups are sorted by the case-folded normalized path.

The detector works entirely on the supplied strings. A shared directory prefix
alone creates no collision. Symbolic links, filesystem-specific Unicode
normalization, and filename restrictions are outside its scope.

### Non-portable path names

```python
from portabilityguard import find_non_portable_paths

paths = ["src/aux.txt", "docs/notes.", "src/main.py"]
for finding in find_non_portable_paths(paths):
    print(finding.rule_id, finding.paths, finding.subject)
# PG102 ('docs/notes.',) notes.
# PG100 ('src/aux.txt',) aux.txt
```

`find_non_portable_paths(paths)` checks each component of relative paths and
returns a list of `Diagnostic` objects, empty if nothing is found. `paths`
holds the original path and `subject` the faulty component. `subject` is
`None` for `PG104`, which concerns the full path and no single component.
`diagnose_non_portable_paths(paths)` returns the same result.

| Rule | Finding | Option |
| --- | --- | --- |
| `PG100` | Reserved Windows names such as `CON` or `COM1` | `check_reserved_names` |
| `PG101` | Characters not allowed in Windows names, such as `?` or `*` | `check_invalid_characters` |
| `PG102` | Names ending with a space or a period | `check_invalid_characters` |
| `PG103` | Names longer than `max_component_length` (255) | `check_length` |
| `PG104` | Full paths longer than `max_path_length` (260) | `check_length` |

The checks are on by default and are passed by keyword. Lengths are counted
in UTF-16 code units, and a length equal to the limit is accepted. `PG104` is
only checked when `base_directory` is given, and counts that directory, the
separators and a final null. Length findings are potential risks, not
guarantees. Backslashes count as separators. The functions never access the
filesystem.

## Command-line interface

Scan a Python file or an entire directory from the terminal:

```bash
portabilityguard example.py
portabilityguard ./my_project
portabilityguard --help
portabilityguard --version
portabilityguard --no-color ./my_project
portabilityguard --list-rules
portabilityguard . --select PG100,PG104
portabilityguard . --ignore PG101
portabilityguard . --exclude generated
portabilityguard --select PG001,PG002 --ignore PG002 ./my_project
portabilityguard --exclude build,dist,generated/api ./my_project
portabilityguard --format json ./my_project
```

The equivalent module form is also supported:

```bash
python -m portabilityguard ./my_project
```

Example output:

```text
PortabilityGuard

PG001  my_project/config.py:4
       Hard-coded absolute path
       /home/alice/data.csv
       Suggestion: Use pathlib with a configurable base directory.

Summary
  Python files scanned: 1
  Portability issues:    1
  Analysis errors:       0
```

The unified scanner runs `PG001`–`PG006` and `PG100`–`PG104`.
Source rules analyze Python files. PG005 and the five ARCANE rules analyze the
filtered relative inventory of files and directories, including non-Python
files. PG005 groups conflicting paths into one diagnostic. Filename findings
retain each original relative path and affected component, without a line
number. Several rules may report the same path.

For PG104 the scanner supplies the absolute scan directory, or the parent of a
single-file target. Full-path length is an estimate depending on this base and
Windows long-path support; moving the project can change findings. Actual
lengths and thresholds appear in both text and JSON output. Default thresholds
remain 255 and 260 UTF-16 code units. Use the low-level detector API above to
customize thresholds.

`--list-rules` displays exactly eleven ordered identifiers and descriptions
without scanning a target. Rule listing is text-only; combining it with
`--format json` is rejected. All five ARCANE rules share one detector execution
per scan. See [the integration architecture](docs/architecture.md).

`--select` accepts a comma-separated list and enables only those rules. When it
is omitted, all current catalog rules are selected. `--ignore` is applied after
selection and therefore has priority. Disabling every rule is valid and does
not reactivate the defaults. Only enabled adapters run.

Directory scans are recursive and exclude `.git`, `.venv`, `venv`, and
`__pycache__`. Symbolic links are skipped and never followed. On Windows,
directory reparse points such as NTFS junctions are skipped as well. Python
sources are opened with `tokenize.open()`, which respects declared source
encodings. Analyzed files are never executed or modified.

`--exclude` adds comma-separated, relative file or directory exclusions. The
values are trimmed, backslashes are normalized to forward slashes, and
duplicates are ignored. A one-component value such as `build` matches that
exact path component at any depth, whether it names a file or directory. A
multi-component value such as `generated/api` matches that exact root-relative
path and all its descendants. Matching is literal and case-sensitive: glob
characters have no special meaning, and `build` does not match `Build`.
Absolute paths, `.` and parent traversal with `..` are rejected. Additional
Windows drive-qualified values such as `C:\build` and `C:build` are also
rejected because they are not target-relative. Additional exclusions are
applied before recursion, Python-file discovery, and the relative path
inventory, so excluded paths cannot produce PG005 or PG100–PG104 findings. The four default
exclusions remain directory-only and are always active.

In the default `--format text` mode, diagnostics are printed to standard output
in deterministic path, line, and rule order, followed by a summary. Discovery,
reading, decoding, and syntax errors are printed to standard error, while their
count remains visible in the standard-output summary. A recoverable error in
one path does not prevent independent files or the available path inventory
from being analyzed. Explicit `--format text` output is identical to the
default output.

`Python files scanned` counts regular `.py` files discovered and selected for
analysis. A file remains in this count when its analysis was attempted but
reading, decoding, or parsing failed. Non-Python files, excluded directories,
symbolic links, special files, and paths that disappear before they can be
selected are not counted. `Portability issues` counts diagnostics, so one
PG005 collision group counts as one issue. `Analysis errors` counts recoverable
discovery and source-analysis errors. When no source-based rule is enabled —
including scans selecting only PG005 or PG100–PG104, or ignoring every rule — Python sources
are not read and `Python files scanned` is `0`.

With `--format json`, stdout contains exactly one JSON document and stderr
remains empty for completed scans, including recoverable analysis errors. ANSI
colors and supplemental text are never emitted. The document contains the
target, `files_scanned`, ordered structured diagnostics, ordered errors, and a
summary with all three counters. Every diagnostic includes `rule_id`, `paths`,
`message`, `line_number`, `platform`, `suggestion`, and `subject`; unavailable
fields are JSON `null`, and every path in a PG005 collision is retained. The
JSON is deterministic and safely represents Unicode. An inaccessible,
unsupported, or nonexistent target also produces this valid schema with an
error entry and exit code `2`.

```json
{
  "diagnostics": [],
  "errors": [],
  "files_scanned": 1,
  "summary": {
    "analysis_errors": 0,
    "files_scanned": 1,
    "portability_issues": 0
  },
  "target": "example.py"
}
```

Colors are enabled only when the corresponding output stream is an interactive
terminal. On Windows, Virtual Terminal processing must also be available or
successfully enabled; otherwise the command falls back to plain text instead
of emitting unsupported ANSI sequences. Redirected output is always plain
text. Use `--no-color` to force plain text; the conventional non-empty
`NO_COLOR` environment variable and a `TERM=dumb` terminal also disable colors.
If a stream's text encoding cannot represent a diagnostic character, the
character is written as a backslash escape instead of aborting the scan. These
rules keep output portable across Windows, Linux, and macOS.

When a valid scan finds no diagnostics and no analysis errors, the command
prints `No portability issues found.` before the summary.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | No findings or analysis errors. |
| `1` | Potential portability issues detected. |
| `2` | Command, filesystem, or analysis error. |

Analysis errors take precedence over portability findings.

## Demonstration projects

The [`examples/`](examples/) directory contains two small equivalent projects:

- `problematic_project` deliberately triggers `PG001`, `PG002`, `PG003`,
  `PG004`, and `PG006`;
- `portable_project` uses caller-provided paths, explicit encodings,
  configurable fallbacks, the active Python interpreter, and a portable user
  lookup so its scan is clean.

Run the complete, self-checking demonstration after installing the project:

```sh
python examples/run_demo.py
```

The runner scans both projects without importing or executing their source.
It also demonstrates `PG005` with a synthetic path inventory containing the
strings `README.md` and `readme.md`, and PG100–PG104 using synthetic reserved,
invalid, trailing-character and excessive-length names. No forbidden or
case-colliding files are created or
committed, so the demonstration behaves identically on case-sensitive and
case-insensitive filesystems. Expected diagnostics, counters, exit codes, and
individual commands are documented in the
[`examples` guide](examples/README.md).

## Testing

With the development tools installed, run pytest with line and branch coverage
and check formatting, lint, pre-commit hooks, and whitespace errors.

```sh
python -m pytest
python -m black --check .
python -m ruff check .
python -m pre_commit run --all-files --show-diff-on-failure
python -m build
python -m twine check --strict dist/*
python scripts/validate_package.py
git diff --check
```

GitHub Actions runs pytest on Ubuntu, Windows, and macOS with Python 3.10,
3.11, and 3.12. A separate job runs pre-commit. The E2E suite launches real
child processes for the installed `portabilityguard` command and the
`python -m portabilityguard` entry point. Temporary directories isolate files,
syntax errors, exclusions, JSON output, and rule configuration.

### Validate the distributions

Package validation is intentionally separate from pytest so normal test runs
do not rebuild environments or install build-system requirements. From a
development environment where the project requirements are already installed,
run:

```sh
python scripts/validate_package.py
```

The script builds one wheel and one source distribution, runs `twine check
--strict`, inspects package discovery, metadata, licensing, the console entry
point, and the absence of runtime dependencies, and installs each artifact in
its own temporary virtual environment. From temporary directories outside the
repository it invokes both CLI entry points and verifies all eleven rules,
text and JSON output, exit codes 0, 1, and 2, rule selection, exclusions, and
the public scanning API. Both artifact installations are offline. Sdist build
tools are first downloaded to a temporary wheelhouse; the isolated build uses
only that local wheelhouse. Initial builds and tool provisioning require index
access. All temporary artifacts and environments are removed on completion.
Use `python scripts/validate_package.py --dist-dir dist` to validate existing
artifacts without rebuilding or modifying them.

## Release process

The maintainer checklist, protected `pypi` environment settings, PyPI Trusted
Publisher configuration, publication gates, and post-publication verification
are documented in the [release guide](docs/release.md). Publishing is performed
only by the release workflow after an explicit stable GitHub Release is
published; ordinary pushes and pull requests cannot publish.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup and the issue,
pull request, and review workflow.

## Authors

- [Clovis Tiemtoré](https://github.com/clovisTiemtore)
- [Erwan Vangu](https://github.com/erwan75019)

## License

PortabilityGuard is distributed under the [MIT License](LICENSE).

## ARCANE contributors

The filename detector was contributed by the ARCANE team in
[PR #51](https://github.com/clovisTiemtore/PortabilityGuard/pull/51):

- [Emilie-Th](https://github.com/Emilie-Th): reserved device names, trailing
  spaces and periods, and contribution integration.
- [Jlos75](https://github.com/Jlos75) (Jean): invalid filename characters and
  component/full-path length checks.
- [Davy-37](https://github.com/Davy-37) (Davy Nziengui): path processing,
  detector orchestration and public diagnostic API.

These identities were verified against the merged GitHub commit authors
(`024bd6f`, `82d0dce`, `89d2384`) and existing contribution history. Integration
retains their implementation, APIs and Git history.

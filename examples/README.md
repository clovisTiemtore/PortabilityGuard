# PortabilityGuard examples

These examples demonstrate the eleven rules prepared for PortabilityGuard 0.2.0.
They are static-analysis fixtures: PortabilityGuard reads and parses the source
files but never imports or executes them.

After installing the project, run every demonstration from the repository
root:

```sh
python examples/run_demo.py
```

The demonstration runner only starts PortabilityGuard processes. It validates
the expected exit code from each scan and exits with `0` when every result is
correct.

## Deliberately problematic project

[`problematic_project/app.py`](problematic_project/app.py) contains exactly one
example of every source-based rule:

| Rule | Demonstrated problem | Expected subject |
| --- | --- | --- |
| `PG001` | Hard-coded absolute configuration path | `/etc/portabilityguard/demo.ini` |
| `PG002` | Text file opened without an encoding | `open()` |
| `PG003` | Direct read of a Windows-only environment variable | `APPDATA` |
| `PG004` | POSIX-specific subprocess command | `chmod` |
| `PG006` | POSIX-specific Python OS API | `os.getuid` |

Scan it directly with either supported entry point:

```sh
portabilityguard --no-color examples/problematic_project
python -m portabilityguard --no-color examples/problematic_project
```

Expected result: exit code `1`, one Python file scanned, five portability
issues, no analysis errors, and one diagnostic for each rule listed above.

## Portable project

[`portable_project/app.py`](portable_project/app.py) implements the same small
configuration, cache, script-launching, and user-identification concerns with:

- a caller-provided base directory;
- an explicit UTF-8 encoding;
- a configurable environment variable with a fallback;
- the active Python interpreter instead of an OS-specific command;
- `getpass.getuser()` instead of a POSIX-only user identifier.

```sh
portabilityguard --no-color examples/portable_project
```

Expected result: exit code `0`, one Python file scanned, no portability issues,
and no analysis errors.

## Safe PG005 demonstration

Case-sensitive filesystems can store `README.md` and `readme.md` side by side,
while common case-insensitive filesystems cannot do so reliably. The repository
therefore never contains such a pair.

[`pg005_synthetic_demo.py`](pg005_synthetic_demo.py) supplies those two path
strings through a synthetic directory inventory in a separate process and
runs the real CLI parser, scanner, PG005 adapter, presentation, and exit-code
logic. It does not create either colliding path, so the same demonstration is
safe and deterministic on Windows, Linux, and macOS.

```sh
python examples/pg005_synthetic_demo.py
```

Expected result: exit code `1`, one `PG005` diagnostic listing both synthetic
paths, one Python file scanned, and no analysis errors.

## Safe ARCANE filename demonstration

[`arcane_synthetic_demo.py`](arcane_synthetic_demo.py) passes a synthetic
inventory through the real scanner and CLI. It never creates invalid names:

| Rule | Synthetic example |
| --- | --- |
| PG100 | `CON.txt` |
| PG101 | `bad?.json` |
| PG102 | `folder.` (directory) |
| PG103 | A component of 256 `x` characters |
| PG104 | That component combined with the absolute project directory |

```sh
python examples/arcane_synthetic_demo.py
python examples/arcane_synthetic_demo.py --select PG100,PG104 --format json
```

The default produces five findings, one Python file scanned, no analysis
errors, and exit code `1`. The selected path-only scan produces two findings
and zero Python files scanned. PG104's actual length varies with checkout
location. Very long checkout locations can also cause PG104 in the other
examples; their documented counts assume ordinary checkout paths below the
260-unit threshold.

## Safety note

Do not run or import the files in either example project. Some calls in the
problematic project are intentionally platform-specific. Use only the scanner
commands above; PortabilityGuard analyzes their syntax without executing it.

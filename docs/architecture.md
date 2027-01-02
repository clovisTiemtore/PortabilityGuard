# Scanner integration

The rule catalog in `rules.py` contains eleven ordered definitions. `RuleId`
retains the six original identifiers; external identifiers remain strings.
Each definition has exactly one execution strategy: `source_adapter`,
`path_adapter`, or `project_adapter`. Existing one-argument path adapters and
source adapters retain their interfaces.

`scan_project()` and the CLI share `scan_target()`. Discovery builds a sorted,
deduplicated inventory of relative file and directory paths, including
non-Python files. Default exclusions, custom exclusions and symbolic-link
protections apply before analysis. The scan root itself is the base directory,
not an inventory entry. Direct file targets retain the Python-file requirement.

PG005 uses its original path adapter once. PG100–PG104 share
`diagnose_project_paths`, a thin adapter around the contributed
`diagnose_non_portable_paths()`. The scanner groups selected rules by that
adapter, calls it once per scan, then retains only diagnostics whose identifiers
are enabled in that group. Thus PG101 and PG102 can be selected independently
although the detector's low-level option enables both. Selecting no ARCANE rule
never calls the external detector. No contributed detection algorithm, public
API or diagnostic field is changed.

This produces one copy of each detector finding, alongside PG005 collision
groups. Distinct affected inventory paths can each report the same problematic
ancestor component; these are intentional per-path findings, not repeated
execution. One path can also legitimately have several different violations.

For PG104, the adapter receives the absolute target directory, or the absolute
parent of a single-file target. Inventory paths stay relative, so the target is
not appended twice. The contributed defaults remain 255 UTF-16 code units per
component and 260 for the full path, including separators and a terminating
null. Equality is accepted; astral Unicode characters count as two units.
These are estimates based on the scan location. Moving the project changes the
base length, and Windows long-path support and filesystem limits affect actual
usability. The scanner does not emulate drive mappings or rewrite paths.
Backslashes retain the contributor's interpretation as path separators.

Source analysis and path analysis are independent. Path-only scans never open
or parse Python sources and report `files_scanned == 0`. Recoverable source or
traversal errors do not prevent analysis of the available inventory.
`scan_source()` supplies no inventory, so all six path rules are skipped,
even when explicitly selected. Virtual source labels remain unchanged.

Diagnostics pass unchanged through deterministic sorting and JSON serialization.
Path findings have no artificial line number. Text presentation shows the
catalog title and the detector's message, including actual lengths and limits,
and escapes terminal controls. The existing JSON fields and exit codes remain
unchanged.

`tests/test_arcane_integration.py` verifies shared execution, independent rule
selection, preserved diagnostics, exclusions, source errors, safe presentation,
base directories and UTF-16 boundaries. Invalid host filenames use synthetic
inventories. CLI subprocess tests and distribution validation exercise the same
integration without creating forbidden filenames or case collisions.

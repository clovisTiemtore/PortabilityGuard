# Changelog

This file records notable changes to PortabilityGuard and follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## 0.2.0 - release date pending

In preparation; not yet published. Maintainers will agree on the final date.

### Added

- Added `find_non_portable_paths()` and `diagnose_non_portable_paths()` to
  detect relative paths with reserved Windows names (`PG100`), characters not
  allowed in Windows names (`PG101`), names ending with a space or a period
  (`PG102`), or names and full paths that are too long (`PG103`, `PG104`).
- Added `portabilityguard.api.scan_project()` and `scan_source()` with rule
  selection, project exclusions, structured results and exact virtual labels.
  In-memory analysis skips all path-inventory rules.
- Integrated ARCANE rules PG100–PG104 into the CLI and project scanner with
  independent selection/ignoring and one shared detector call per inventory.
  Files and directories, including non-Python files, respect existing exclusions
  and symlink protections. PG005 remains independently available.
- Supplied absolute directory/single-file-parent bases for PG104 estimates,
  preserving UTF-16 thresholds and original diagnostic fields. Text reports
  show actual lengths and limits; JSON retains its existing schema.
- Extended cross-platform synthetic demonstrations and distribution validation
  to all eleven rules and the public scanning API, with offline installations
  of both artifacts after staging sdist build tools.
- Credited ARCANE contributors [Emilie-Th](https://github.com/Emilie-Th),
  [Jlos75](https://github.com/Jlos75) and [Davy-37](https://github.com/Davy-37),
  preserving their detector implementation, public APIs and merged history.

### Changed

- Prepared package version 0.2.0 with zero runtime dependencies and the existing
  protected release workflow. Updated the guide for the configured Trusted
  Publisher and future release approval.
- Extended PG002 to recognize statically identifiable `io.open()` and
  `pathlib.Path.open()` calls, including supported imports and simple Path
  assignments, while handling shadowing and ambiguous calls conservatively.

## [0.1.0] - 2026-12-29

Published on PyPI as version 0.1.0.

### Added

- Completed PyPI metadata for the two authors, MIT license, supported Python
  versions, project links, explicit `src` package discovery, and the existing
  `portabilityguard` console entry point while retaining zero runtime
  dependencies.
- Added release distribution validation for the wheel and source distribution,
  including strict Twine checks, separate isolated installations, both CLI
  entry points, all six core rules, JSON output, exit codes, rule selection,
  exclusions, and the public API. The release workflow validates the exact
  built artifacts without rebuilding or modifying them.
- Added a release-only GitHub Actions workflow with stable-tag and `main`
  ancestry gates, immutable job artifacts, a protected `pypi` environment, and
  tokenless PyPI Trusted Publishing.
- Added a maintainer release guide covering environment protection, Trusted
  Publisher setup, the complete publication procedure, and post-publication
  verification.
- Set up an installable Python package and documented development installation.
  ([#2](https://github.com/clovisTiemtore/PortabilityGuard/pull/2))
- Added detection of hard-coded POSIX and Windows absolute paths, with source
  line numbers. ([#6](https://github.com/clovisTiemtore/PortabilityGuard/pull/6))
- Added detection of text-mode `open()` calls that depend on the system's
  default encoding. ([#14](https://github.com/clovisTiemtore/PortabilityGuard/pull/14))
- Added detection of direct reads of `APPDATA` and `LOCALAPPDATA` through
  `os.environ[...]`. ([#13](https://github.com/clovisTiemtore/PortabilityGuard/pull/13))
- Added detection of `robocopy` (Windows) and `chmod` (POSIX-oriented) as
  literal command names in the first positional list or tuple of direct
  `subprocess.run()` calls. ([#11](https://github.com/clovisTiemtore/PortabilityGuard/issues/11))
- Added case-insensitive collision detection for supplied relative path strings.
  The rule groups conflicting paths using normalized separators and `casefold()`
  without accessing the filesystem. ([#12](https://github.com/clovisTiemtore/PortabilityGuard/issues/12))
- Added automated pytest coverage and pre-commit checks with Black and Ruff.
  GitHub Actions runs pytest on Ubuntu, Windows, and macOS with Python 3.10,
  3.11, and 3.12. ([#5](https://github.com/clovisTiemtore/PortabilityGuard/pull/5))
- Added a contribution guide and GitHub templates for bug reports, feature
  requests, and pull requests. ([#18](https://github.com/clovisTiemtore/PortabilityGuard/pull/18))
- Added a typed `Diagnostic` model, stable core rule identifiers, and public
  adapters for the six existing detectors. The original detector functions
  retain their return formats. ([#28](https://github.com/clovisTiemtore/PortabilityGuard/issues/28))
- Added an initial command-line scanner for Python files and directories,
  with recursive discovery, absolute-path detection, error handling,
  and documented exit codes.
  ([#9](https://github.com/clovisTiemtore/PortabilityGuard/issues/9))
- Added a unified command-line scanner that runs all six core diagnostic
  adapters, inventories relative file and directory paths for case-collision
  checks, skips excluded directories and symbolic links, and continues after
  recoverable analysis errors.
  ([#29](https://github.com/clovisTiemtore/PortabilityGuard/issues/29))
- Added detection of platform-specific Python OS API calls
  (`os.startfile()`, `os.fork()`, and `os.getuid()`), with line
  numbers, platforms, and suggested resolutions.
  ([#8](https://github.com/clovisTiemtore/PortabilityGuard/issues/8))
- Added the installable `portabilityguard` command with help, version, and
  no-color options; structured diagnostics and suggestions; grouped PG005
  paths; terminal-aware colors; clean-scan messaging; and exact summary counts.
  The Python-file count includes files whose analysis was attempted but ended
  in a reading, decoding, or parsing error. Windows colors verify or enable
  Virtual Terminal processing, and limited output encodings use safe backslash
  escapes rather than interrupting the command.
  ([#31](https://github.com/clovisTiemtore/PortabilityGuard/issues/31))
- Added a central extensible rule catalog and CLI options to select or ignore
  rules, list the catalog without a target, and exclude additional relative
  files or directories before discovery and PG005 path collection. Added
  deterministic JSON reports with structured diagnostics, complete PG005 path
  groups, recoverable errors, exact counters, explicit null fields, and valid
  error documents for invalid scan targets. Scans with no active source rule
  do not read Python files and report zero files scanned.
  ([#32](https://github.com/clovisTiemtore/PortabilityGuard/issues/32))
- Added documented problematic and portable demonstration projects covering
  the six 0.1.0 rules, including a filesystem-independent synthetic PG005
  example that never creates case-colliding files. Added subprocess-based E2E
  coverage for both CLI entry points, exit codes, analysis errors, rule
  configuration, exclusions, JSON counters, and clean scans, plus an offline
  wheel-validation script that installs into an isolated virtual environment
  and runs outside the repository.
  ([#33](https://github.com/clovisTiemtore/PortabilityGuard/issues/33))

### Changed

- Updated CI to run on pushes to `main`, cache pip downloads and pre-commit
  environments, cancel superseded runs, and show diffs when hooks fail.
  ([#16](https://github.com/clovisTiemtore/PortabilityGuard/pull/16))
- Standardized NumPy-style docstrings with detector examples and documented
  behavior and limitations. ([#20](https://github.com/clovisTiemtore/PortabilityGuard/pull/20))
- Rewrote the README in English, improved installation and usage instructions,
  and added CI status badges. ([#22](https://github.com/clovisTiemtore/PortabilityGuard/pull/22))

### Fixed

- Corrected missing-encoding detection to flag text-mode `open()` calls that
  pass `None` as the encoding, either positionally or by keyword.
  ([#14](https://github.com/clovisTiemtore/PortabilityGuard/pull/14))

[Unreleased]: https://github.com/clovisTiemtore/PortabilityGuard/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/clovisTiemtore/PortabilityGuard/releases/tag/v0.1.0

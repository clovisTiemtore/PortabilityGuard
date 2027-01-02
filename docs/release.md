# Release procedure

This guide covers the upcoming PortabilityGuard 0.2.0 release and later releases.
It does not authorize an individual contributor to publish. A maintainer with
repository administration access and a PyPI account must complete the external
configuration checks and approve each deployment.

Version 0.1.0 has been published. Version 0.2.0 is in preparation and has not
been published; its final release date is pending maintainer agreement. It
includes the public scanning API, PG002 improvements and ARCANE filename rules
PG100–PG104, alongside the original PG001–PG006.

## Verify existing repository protection

The release workflow and Trusted Publisher are already configured. Verify the
protected GitHub environment before each release; these are the settings to
retain:

1. Open **Settings > Environments > New environment** in the
   `clovisTiemtore/PortabilityGuard` repository.
2. Name the environment exactly `pypi`. The name is part of the PyPI OIDC
   identity and must match `.github/workflows/release.yml`.
3. Add at least one trusted maintainer or team under **Required reviewers** and
   enable **Prevent self-review**.
4. Disable administrator bypass for deployment protection rules when the
   repository plan exposes that option.
5. Restrict deployment branches and tags to selected tags matching `v*`.
   The workflow independently enforces the stricter stable
   `vMAJOR.MINOR.PATCH` form and verifies that the tagged commit is in `main`.
6. Do not add a PyPI password, API token, or other publication credential to
   the environment, repository, organization, or source tree.

The environment approval is a final human gate after the unprivileged build
job has passed. Only the publication job receives `id-token: write`; the build
job cannot request a PyPI OIDC token.

Repository or organization Actions policy should allow the four `actions/*`
actions and `pypa/gh-action-pypi-publish`, and should require full commit SHA
pins if that policy is available. The release workflow currently uses these
official, signature-verified commits:

| Action | Release/ref | Commit SHA |
| --- | --- | --- |
| `actions/checkout` | `v6` | `d23441a48e516b6c34aea4fa41551a30e30af803` |
| `actions/setup-python` | `v6` | `ece7cb06caefa5fff74198d8649806c4678c61a1` |
| `actions/upload-artifact` | `v6` | `b7c566a772e6b6bfb58ed0dc250532a479d7789f` |
| `actions/download-artifact` | `v7` | `37930b1c2abaa49bbe596cd826c3c89aef350131` |
| `pypa/gh-action-pypi-publish` | `v1.14.3` | `7245906fb61fa33a13554f9d5fb856fe61758086` |

These mappings and GitHub's `verification.verified` result were checked on
2026-12-28. Update a pin only in a reviewed pull request after resolving the
official release ref and confirming the new commit has a valid signature.

## PyPI Trusted Publisher

Use the existing publisher in the project's [Publishing settings](https://pypi.org/manage/project/portabilityguard/settings/publishing/).
Do not create a new pending publisher. Confirm that its identity still matches:

| PyPI field | Value |
| --- | --- |
| PyPI project name | `portabilityguard` |
| GitHub owner | `clovisTiemtore` |
| GitHub repository | `PortabilityGuard` |
| Workflow filename | `release.yml` |
| Environment name | `pypi` |

The owner, repository, workflow filename and environment are exact OIDC
identity fields; a mismatch causes publication to fail safely. If settings have
changed, maintainers must restore the reviewed configuration before release.

Trusted Publishing creates a short-lived credential for the approved job. Do
not configure `PYPI_API_TOKEN`, a `.pypirc`, an action `password`, or permanent
upload credentials.

## Prepare a release

All release changes must reach `main` through the normal protected pull request
process. Do not tag a feature branch or an unreviewed commit.

1. Apply Semantic Versioning. Bug fixes increment the patch number,
   backward-compatible functionality increments the minor number, and breaking
   public API changes increment the major number. During the `0.x` series,
   document any compatibility decision explicitly and avoid unannounced API
   breakage.
2. Set the same version in `pyproject.toml` and the release heading in
   `CHANGELOG.md`. Keep the release date pending until maintainers agree on it;
   replace the pending heading with the agreed date before tagging. Keep an
   `[Unreleased]` section and distinguish published installation instructions
   from upcoming release functionality in the README.
3. Confirm that the release notes describe only shipped behavior and do not
   claim PyPI publication before it occurs.
4. Recheck the existing PyPI project, Trusted Publisher and environment protections.
5. Start from a clean checkout of the latest `main`, install the development
   extra, and run every release check. Use an empty `dist/` directory; move old
   artifacts aside before building to avoid mixing versions:

   ```sh
   python -m pip install -e ".[dev]"
   python -m pytest
   python -m black --check .
   python -m ruff check .
   python -m pre_commit run --all-files
   python -m build
   python -m twine check --strict dist/*
   python scripts/validate_package.py
   python scripts/validate_package.py --dist-dir dist/
   git diff --check
   ```

   The `--dist-dir` option validates the already-built wheel and source
   distribution in `dist/` without rebuilding them. It requires exactly one
   artifact of each format, runs strict Twine, archive, isolated installation,
   CLI, and public API checks, and verifies that the artifact contents and file
   metadata remain unchanged. The workflow uploads these same files after
   validation. Running `python scripts/validate_package.py` without the option
   retains the standalone behavior of building into a temporary directory.
   Validation checks exactly eleven catalog rules, both entry points, the public
   scanning API, PG002 improvements, synthetic filename findings, metadata and
   zero runtime dependencies. Both artifacts install with `--no-index --no-deps`
   into separate clean virtual environments outside the repository. Sdist build
   tools (`setuptools>=77.0.0`, `wheel` and their dependencies) are downloaded to
   a temporary wheelhouse first; the subsequent isolated build and installation
   use only that wheelhouse. Thus initial provisioning/building needs network
   access, while artifact installation does not.

6. Inspect `dist/`. Version 0.2.0 must produce exactly
   `portabilityguard-0.2.0-py3-none-any.whl` and
   `portabilityguard-0.2.0.tar.gz`. Do not upload local artifacts manually.
7. Obtain the required pull request approval and all protected `main` checks,
   then merge. Re-fetch `main` and confirm the release commit is the reviewed
   commit:

   ```sh
   git switch main
   git pull --ff-only origin main
   git status --short
   git log -1 --oneline
   ```

## Tag and publish the GitHub Release

Create the tag only after the release commit is on `main`. A signed tag is
preferred when the maintainer has signing configured:

```sh
git tag -s v0.2.0 -m "PortabilityGuard 0.2.0"
git push origin v0.2.0
```

On GitHub, create a **draft** Release for `v0.2.0`, copy the 0.2.0 changelog
notes, and verify the target commit. Leave **Set as a pre-release** cleared.
Draft creation and editing do not publish to PyPI. When every field has been
reviewed, explicitly choose **Publish release**.

Publishing the GitHub Release is the only event accepted by the release
workflow. Pull requests, ordinary pushes, tag pushes by themselves, draft
releases, and release edits do not publish. The build job then rejects:

- draft or prerelease payloads;
- tags other than stable `vMAJOR.MINOR.PATCH` values;
- a tag that differs from `v` plus the `pyproject.toml` version;
- a release event commit that differs from the tag target; and
- a tagged commit that is not an ancestor of the current `origin/main`.

The unprivileged job reruns the test, style, build, strict Twine, isolated
installation, and whitespace checks. It validates the exact wheel and source
distribution in `dist/` before uploading them as one immutable GitHub Actions
artifact. The separate publication job downloads that exact artifact, waits
for approval on the protected `pypi` environment, requests a short-lived OIDC
token, and invokes the official PyPA publishing action once.

Before approving the environment deployment, review the workflow run, release
tag, target commit, generated artifact names, and completed checks. Reject the
deployment if any value is unexpected.

## Post-publication verification

After the workflow succeeds, verify the external state before announcing the
release:

1. Confirm that <https://pypi.org/project/portabilityguard/0.2.0/> shows the
   expected description, MIT license, Python requirement, project links, wheel,
   source distribution, hashes, and Trusted Publishing provenance.
2. Confirm that there are no runtime dependencies and that the wheel is tagged
   `py3-none-any`.
3. Use a new directory and virtual environment that are not inside the source
   checkout:

   ```sh
   python -m venv portabilityguard-verification
   source portabilityguard-verification/bin/activate
   python -m pip install --no-cache-dir portabilityguard==0.2.0
   portabilityguard --version
   python -m portabilityguard --version
   portabilityguard --list-rules
   python -c "import portabilityguard; print(sorted(portabilityguard.__all__))"
   ```

   On Windows PowerShell, activate with
   `portabilityguard-verification\Scripts\Activate.ps1`.

4. Confirm both version commands print `portabilityguard 0.2.0` and
   `--list-rules` lists exactly eleven rules: `PG001`–`PG006` and `PG100`–`PG104`.
   Verify `portabilityguard.api.scan_project()` and `scan_source()` as well.
5. Download each published format independently and inspect the filenames:

   ```sh
   python -m pip download --no-deps --only-binary=:all: portabilityguard==0.2.0
   python -m pip download --no-deps --no-binary=:all: portabilityguard==0.2.0
   ```

6. Change the changelog comparison links or release notes only through a new
   reviewed pull request, then announce the release.

PyPI versions and distribution filenames cannot be replaced. If publication
partially succeeds or a defect is found afterward, do not delete and reuse
0.2.0. Document the problem, fix it through the normal review process, and
publish a new patch version. If a workflow gate fails before publication,
correct the repository state through a reviewed change and create a valid new
release; do not bypass the gate or move a public release tag.

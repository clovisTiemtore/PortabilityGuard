# Contributing to PortabilityGuard

## Start with an issue

Search the [open issues](https://github.com/clovisTiemtore/PortabilityGuard/issues)
before opening one. Use the bug report template for incorrect behavior and the
feature request template for new behavior. Agree on the scope and acceptance
criteria with the maintainers before starting work. Keep each branch and pull
request focused on one issue.

## Set up a development environment

Use Python 3.10 or later. Clone the project if you have write access. Otherwise,
fork it on GitHub and clone your fork.

```sh
git clone https://github.com/clovisTiemtore/PortabilityGuard.git
cd PortabilityGuard
python -m venv .venv
```

If you forked the project, use your fork URL in the clone command. Use
`python3 -m venv .venv` if your system exposes Python 3 as `python3`.
Activate the environment on Linux or macOS with:

```sh
source .venv/bin/activate
```

On Windows PowerShell, activate it with:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the editable package and its development tools, then install the Git
hook:

```sh
python -m pip install -e ".[dev]"
python -m pre_commit install
```

## Work on a branch

Start from an up-to-date `main` and give your branch a descriptive name, such
as `feat/detect-example`, `fix/handle-empty-input`, or `docs/clarify-usage`.
For a direct clone, use:

```sh
git switch main
git pull --ff-only origin main
git switch -c feat/detect-example
```

For a fork, add the original repository as `upstream` once. Use
`git pull --ff-only upstream main` to update your local `main` before creating a
branch.

```sh
git remote add upstream https://github.com/clovisTiemtore/PortabilityGuard.git
```

Write small, focused commits with a short, imperative subject. Use a prefix
that describes the intent, for example `feat: detect platform-specific paths`,
`fix: handle empty source`, or `docs: clarify test commands`.

## Run local checks

Add pytest cases in `tests/` for new behavior and regressions. For a detector,
include examples that should be reported and examples that should be ignored.
Use inputs and fixtures that work across operating systems.

Run these commands from the repository root with the environment active:

```sh
python -m pytest
python -m black --check .
python -m ruff check .
python -m pre_commit run --all-files --show-diff-on-failure
```

Pytest reports line and branch coverage with pytest-cov. Black checks
formatting and Ruff checks lint rules, including the NumPy docstring convention.
The pre-commit configuration runs Black, Ruff, and checks for whitespace, file
endings, YAML, and TOML. Run `python -m black .` to apply Black formatting.

Write NumPy-style docstrings for public modules, classes, and functions. Start
with a short summary and add `Parameters`, `Returns`, or `Raises` sections where
they clarify the API. Review the [project configuration](pyproject.toml) for the
current lint and test settings.

## Open a pull request and get a review

Push your branch to your remote and open a pull request targeting `main` in
`clovisTiemtore/PortabilityGuard`.

```sh
git push -u origin feat/detect-example
```

Use the PR template to summarize the change and record the checks you ran and
their results. Use `Closes #123` when the PR resolves an issue.

Ask another contributor to review the PR. Address feedback on the same branch
and resolve conversations once the changes have been reviewed. The `main`
ruleset requires an up-to-date branch, at least one approving review, resolved
review conversations, and ten passing CI checks. These are pytest on Ubuntu,
Windows, and macOS with Python 3.10, 3.11, and 3.12, plus pre-commit. New
commits can dismiss an existing approval, so request another review when
needed.

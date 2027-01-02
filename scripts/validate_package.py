"""Build or validate release distributions in isolated environments."""

import argparse
import configparser
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from email import message_from_bytes
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "0.2.0"
EXPECTED_CORE_RULE_IDS = {"PG001", "PG002", "PG003", "PG004", "PG005", "PG006"}
EXPECTED_PATH_RULE_IDS = {"PG005", "PG100", "PG101", "PG102", "PG103", "PG104"}
EXPECTED_RULE_IDS = EXPECTED_CORE_RULE_IDS | EXPECTED_PATH_RULE_IDS
EXPECTED_SOURCE_RULE_IDS = EXPECTED_CORE_RULE_IDS - {"PG005"}
EXPECTED_PUBLIC_API = {
    "Diagnostic",
    "RuleId",
    "diagnose_absolute_paths",
    "diagnose_case_insensitive_collisions",
    "diagnose_missing_encodings",
    "diagnose_non_portable_paths",
    "diagnose_platform_specific_commands",
    "diagnose_platform_specific_env_vars",
    "diagnose_platform_specific_os_calls",
    "find_absolute_paths",
    "find_case_insensitive_collisions",
    "find_missing_encodings",
    "find_non_portable_paths",
    "find_platform_specific_commands",
    "find_platform_specific_env_vars",
    "find_platform_specific_os_calls",
    "is_absolute_path",
}


def _environment() -> dict[str, str]:
    """Return a deterministic environment without source-tree import shortcuts."""
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["NO_COLOR"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def _run(
    command: list[str],
    *,
    cwd: Path,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a validation command and optionally require a successful exit."""
    result = subprocess.run(
        command,
        cwd=cwd,
        env=_environment(),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if check and result.returncode != 0:
        rendered = " ".join(command)
        raise RuntimeError(
            f"Command failed with exit code {result.returncode}: {rendered}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def _virtual_environment_command(environment: Path, name: str) -> Path:
    """Return a command path inside a POSIX or Windows virtual environment."""
    scripts_directory = environment / ("Scripts" if os.name == "nt" else "bin")
    suffix = ".exe" if os.name == "nt" else ""
    return scripts_directory / f"{name}{suffix}"


def _single_artifact(directory: Path, pattern: str) -> Path:
    """Return the only artifact matching a release filename pattern."""
    artifacts = tuple(directory.glob(pattern))
    if len(artifacts) != 1:
        raise RuntimeError(
            f"Expected one artifact matching {pattern!r}, found {len(artifacts)}."
        )
    return artifacts[0]


def _artifact_state(artifact: Path) -> tuple[str, int, int, int]:
    """Return the content hash, size, modification time, and mode of an artifact."""
    digest = hashlib.sha256()
    with artifact.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    details = artifact.stat()
    return digest.hexdigest(), details.st_size, details.st_mtime_ns, details.st_mode


def _validate_wheel_contents(wheel: Path) -> None:
    """Verify wheel metadata, package discovery, dependencies, and entry point."""
    expected_modules = {
        f"portabilityguard/{path.name}"
        for path in (REPOSITORY_ROOT / "src" / "portabilityguard").glob("*.py")
    }
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        metadata_paths = [
            name for name in names if name.endswith(".dist-info/METADATA")
        ]
        entry_point_paths = [
            name for name in names if name.endswith(".dist-info/entry_points.txt")
        ]
        if len(metadata_paths) != 1 or len(entry_point_paths) != 1:
            raise RuntimeError("Wheel metadata or entry-point metadata is missing.")

        metadata = message_from_bytes(archive.read(metadata_paths[0]))
        if metadata["Name"] != "portabilityguard":
            raise RuntimeError(f"Unexpected project name: {metadata['Name']!r}.")
        if metadata["Version"] != EXPECTED_VERSION:
            raise RuntimeError(f"Unexpected project version: {metadata['Version']!r}.")
        if metadata["License-Expression"] != "MIT":
            raise RuntimeError("The wheel does not contain the expected MIT license.")

        runtime_requirements = [
            requirement
            for requirement in metadata.get_all("Requires-Dist", [])
            if not requirement.endswith('; extra == "dev"')
            and not requirement.endswith("; extra == 'dev'")
        ]
        if runtime_requirements:
            raise RuntimeError(
                f"Unexpected runtime dependencies: {runtime_requirements!r}."
            )

        packaged_modules = {
            name
            for name in names
            if name.startswith("portabilityguard/") and name.endswith(".py")
        }
        if packaged_modules != expected_modules:
            raise RuntimeError(
                "Wheel package discovery mismatch: "
                f"expected {sorted(expected_modules)!r}, "
                f"found {sorted(packaged_modules)!r}."
            )

        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read_string(archive.read(entry_point_paths[0]).decode("utf-8"))
        entry_point = parser.get("console_scripts", "portabilityguard", fallback="")
        if entry_point != "portabilityguard.cli:main":
            raise RuntimeError(f"Unexpected console entry point: {entry_point!r}.")


def _validate_sdist_contents(source_distribution: Path) -> None:
    """Verify that the source distribution contains release and package files."""
    root = f"portabilityguard-{EXPECTED_VERSION}"
    expected = {
        f"{root}/CHANGELOG.md",
        f"{root}/CONTRIBUTING.md",
        f"{root}/LICENSE",
        f"{root}/README.md",
        f"{root}/docs/release.md",
        f"{root}/docs/api.md",
        f"{root}/docs/architecture.md",
        f"{root}/examples/arcane_synthetic_demo.py",
        f"{root}/pyproject.toml",
        f"{root}/scripts/validate_package.py",
    }
    expected.update(
        f"{root}/src/portabilityguard/{path.name}"
        for path in (REPOSITORY_ROOT / "src" / "portabilityguard").glob("*.py")
    )
    with tarfile.open(source_distribution, mode="r:gz") as archive:
        names = set(archive.getnames())
    missing = expected - names
    if missing:
        raise RuntimeError(f"Source distribution is missing: {sorted(missing)!r}.")


def _expect_exit_code(
    command: list[str],
    *,
    cwd: Path,
    expected: int,
) -> subprocess.CompletedProcess[str]:
    """Run a CLI command and require its documented exit code."""
    result = _run(command, cwd=cwd, check=False)
    if result.returncode != expected:
        raise RuntimeError(
            f"Expected exit code {expected}, found {result.returncode}: {command!r}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def _validate_installed_package(
    python: Path,
    console: Path,
    *,
    outside_repository: Path,
) -> None:
    """Exercise an installed artifact outside the source repository."""
    issue_file = outside_repository / "issues.py"
    issue_file.write_text(
        "import os\n"
        "import subprocess\n"
        'settings = "/etc/portabilityguard.ini"\n'
        'open("notes.txt")\n'
        'cache = os.environ["APPDATA"]\n'
        'subprocess.run(["chmod", "+x", "app"])\n'
        "os.fork()\n",
        encoding="utf-8",
    )
    clean_file = outside_repository / "clean.py"
    clean_file.write_text('value = "portable"\n', encoding="utf-8")
    broken_file = outside_repository / "broken.py"
    broken_file.write_text("def broken(:\n", encoding="utf-8")

    console_version = _expect_exit_code(
        [str(console), "--version"], cwd=outside_repository, expected=0
    )
    module_version = _expect_exit_code(
        [str(python), "-m", "portabilityguard", "--version"],
        cwd=outside_repository,
        expected=0,
    )
    expected_version_output = f"portabilityguard {EXPECTED_VERSION}\n"
    if console_version.stdout != expected_version_output:
        raise RuntimeError("The console entry point reports an unexpected version.")
    if module_version.stdout != console_version.stdout:
        raise RuntimeError("The installed entry points report different versions.")

    catalog = _expect_exit_code(
        [str(console), "--list-rules"], cwd=outside_repository, expected=0
    )
    listed_rules = [line.split()[0] for line in catalog.stdout.splitlines()[1:]]
    if listed_rules != sorted(EXPECTED_RULE_IDS) or catalog.stderr:
        raise RuntimeError("The installed catalog must list exactly eleven rules.")

    text_result = _expect_exit_code(
        [str(console), "--no-color", str(issue_file)],
        cwd=outside_repository,
        expected=1,
    )
    missing_rule_ids = EXPECTED_SOURCE_RULE_IDS - set(text_result.stdout.split())
    if missing_rule_ids or text_result.stderr:
        raise RuntimeError(
            f"Text scan did not report every source rule: {sorted(missing_rule_ids)!r}."
        )

    json_result = _expect_exit_code(
        [
            str(python),
            "-m",
            "portabilityguard",
            "--format",
            "json",
            str(issue_file),
        ],
        cwd=outside_repository,
        expected=1,
    )
    payload = json.loads(json_result.stdout)
    json_rule_ids = {item["rule_id"] for item in payload["diagnostics"]}
    if json_rule_ids != EXPECTED_SOURCE_RULE_IDS or json_result.stderr:
        raise RuntimeError(f"Unexpected JSON diagnostics: {json_rule_ids!r}.")

    selected_result = _expect_exit_code(
        [
            str(console),
            "--format",
            "json",
            "--select",
            "PG002",
            str(issue_file),
        ],
        cwd=outside_repository,
        expected=1,
    )
    selected_payload = json.loads(selected_result.stdout)
    if {item["rule_id"] for item in selected_payload["diagnostics"]} != {"PG002"}:
        raise RuntimeError("Rule selection did not restrict execution to PG002.")

    exclusion_root = outside_repository / "exclusion-project"
    generated = exclusion_root / "generated"
    generated.mkdir(parents=True)
    (exclusion_root / "safe.py").write_text("value = 1\n", encoding="utf-8")
    (generated / "issue.py").write_text(
        'settings = "/etc/portabilityguard.ini"\n', encoding="utf-8"
    )
    excluded_result = _expect_exit_code(
        [
            str(python),
            "-m",
            "portabilityguard",
            "--exclude",
            "generated",
            str(exclusion_root),
        ],
        cwd=outside_repository,
        expected=0,
    )
    if "Portability issues:    0" not in excluded_result.stdout:
        raise RuntimeError("The installed CLI did not apply the path exclusion.")

    collision_root = outside_repository / "collision-project"
    collision_root.mkdir()
    (collision_root / "safe.py").write_text("value = 1\n", encoding="utf-8")
    collision_program = """
import sys
from pathlib import Path

from portabilityguard import cli

target = Path(sys.argv[1])

def synthetic_walk(root, *, onerror, followlinks):
    assert Path(root) == target
    assert followlinks is False
    yield str(target), [], ["README.md", "readme.md", "safe.py"]

cli.os.walk = synthetic_walk
raise SystemExit(cli.main(["--format", "json", str(target)]))
"""
    collision_result = _expect_exit_code(
        [str(python), "-c", collision_program, str(collision_root)],
        cwd=outside_repository,
        expected=1,
    )
    collision_payload = json.loads(collision_result.stdout)
    if {item["rule_id"] for item in collision_payload["diagnostics"]} != {"PG005"}:
        raise RuntimeError("The installed scanner did not report synthetic PG005 data.")

    _expect_exit_code(
        [str(console), str(clean_file)], cwd=outside_repository, expected=0
    )
    _expect_exit_code(
        [str(python), "-m", "portabilityguard", str(broken_file)],
        cwd=outside_repository,
        expected=2,
    )

    public_api_program = f"""
import portabilityguard as package
from importlib import metadata

expected_api = {EXPECTED_PUBLIC_API!r}
assert set(package.__all__) == expected_api
assert package.find_absolute_paths('path = "/etc/hosts"')
assert package.find_missing_encodings('open("notes.txt")')
assert package.find_platform_specific_env_vars(
    'import os\\nvalue = os.environ["APPDATA"]'
)
assert package.find_platform_specific_commands(
    'import subprocess\\nsubprocess.run(["chmod", "+x", "app"])'
)
assert package.find_case_insensitive_collisions(["README.md", "readme.md"])
assert package.find_platform_specific_os_calls('import os\\nos.fork()')
assert {{member.value for member in package.RuleId}} == {EXPECTED_CORE_RULE_IDS!r}

from pathlib import Path
from portabilityguard import api, scanner
from portabilityguard.rules import RULES_BY_ID

assert set(api.__all__) == {{
    "ConfigurationError", "ScanError", "ScanResult", "scan_project", "scan_source"
}}
assert set(RULES_BY_ID) == {EXPECTED_RULE_IDS!r}
label = "notebook://session/CON./cell"
source = (
    'import io\\nfrom pathlib import Path as P\\n'
    'io.open("data.txt")\\np = P("data.txt")\\np.open()'
)
result = api.scan_source(source, label, select="PG002")
assert len(result.diagnostics) == 2
assert all(item.paths == (label,) for item in result.diagnostics)
assert api.scan_source('def broken(:', label).errors[0].path == label
path_rule_ids = {EXPECTED_PATH_RULE_IDS!r}
assert api.scan_source(
    'def broken(:', label, select=path_rule_ids
) == api.ScanResult((), (), 0)
assert len(api.scan_project("issues.py").diagnostics) == 5

inventory = ("README.md", "readme.md", "CON.txt", "bad?.json", "folder.", "x" * 256)
def synthetic_discovery(target, **options):
    return scanner.DiscoveryResult((Path("broken.py"),), inventory, ())
scanner.discover_paths = synthetic_discovery
paths = api.scan_project(".", select={EXPECTED_PATH_RULE_IDS!r})
assert {{item.rule_id for item in paths.diagnostics}} == {EXPECTED_PATH_RULE_IDS!r}
assert paths.files_scanned == 0 and not paths.errors
assert all(item.line_number is None for item in paths.diagnostics)
assert len(paths.diagnostics) == len(set(paths.diagnostics))
for rule_id in {EXPECTED_PATH_RULE_IDS!r}:
    selected = api.scan_project(".", select=rule_id)
    assert {{item.rule_id for item in selected.diagnostics}} == {{rule_id}}
    ignored = api.scan_project(".", select={EXPECTED_PATH_RULE_IDS!r}, ignore=rule_id)
    remaining = {{item.rule_id for item in ignored.diagnostics}}
    assert remaining == path_rule_ids - {{rule_id}}

from contextlib import redirect_stdout
from io import StringIO
from portabilityguard import cli
from portabilityguard.json_output import format_json_report
from portabilityguard.presentation import format_report
output = StringIO()
with redirect_stdout(output):
    code = cli.main([
        ".", "--select", ",".join(sorted(path_rule_ids)), "--format", "json"
    ])
assert code == 1
assert output.getvalue().strip() == format_json_report(".", paths)
text = format_report(paths, color=False)
assert "256" in text and "255" in text and "260" in text

distribution = metadata.distribution("portabilityguard")
assert distribution.version == "{EXPECTED_VERSION}"
entry_points = [
    entry_point
    for entry_point in distribution.entry_points
    if entry_point.group == "console_scripts"
    and entry_point.name == "portabilityguard"
]
assert len(entry_points) == 1
assert entry_points[0].value == "portabilityguard.cli:main"
requirements = distribution.metadata.get_all("Requires-Dist", [])
assert all(
    requirement.endswith('; extra == "dev"')
    or requirement.endswith("; extra == 'dev'")
    for requirement in requirements
)
"""
    _run([str(python), "-c", public_api_program], cwd=outside_repository)


def _install_and_validate(
    artifact: Path,
    *,
    temporary_root: Path,
    label: str,
) -> None:
    """Install one artifact in a clean environment and validate its behavior."""
    environment = temporary_root / f"{label}-venv"
    venv.EnvBuilder(with_pip=True).create(environment)
    python = _virtual_environment_command(environment, "python")
    console = _virtual_environment_command(environment, "portabilityguard")

    install_command = [
        str(python),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-deps",
        "--no-index",
    ]
    if artifact.suffix != ".whl":
        # Stage build tools before the offline, isolated sdist installation.
        wheelhouse = temporary_root / "build-wheelhouse"
        wheelhouse.mkdir()
        _run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--dest",
                str(wheelhouse),
                "setuptools>=77.0.0",
                "wheel",
            ],
            cwd=temporary_root,
        )
        install_command.extend(["--no-cache-dir", "--find-links", str(wheelhouse)])
    install_command.append(str(artifact))
    _run(install_command, cwd=temporary_root)

    outside_repository = temporary_root / f"{label}-outside-repository"
    outside_repository.mkdir()
    _validate_installed_package(
        python,
        console,
        outside_repository=outside_repository,
    )


def main(argv: list[str] | None = None) -> int:
    """Build or validate the wheel and source distribution.

    Parameters
    ----------
    argv : list[str] or None, optional
        Command-line arguments. If omitted, use the process arguments.

    Returns
    -------
    int
        Zero after both release artifacts pass metadata, installation, CLI,
        rule, JSON, exit-code, exclusion, and public API checks.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dist-dir",
        type=Path,
        help="Validate existing wheel and sdist files without building.",
    )
    arguments = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="portabilityguard-package-") as temporary:
        temporary_root = Path(temporary)
        if arguments.dist_dir is None:
            distribution_directory = temporary_root / "dist"
            _run(
                [
                    sys.executable,
                    "-m",
                    "build",
                    "--outdir",
                    str(distribution_directory),
                    str(REPOSITORY_ROOT),
                ],
                cwd=temporary_root,
            )
        else:
            distribution_directory = arguments.dist_dir.resolve()
            if not distribution_directory.is_dir():
                raise RuntimeError(
                    f"Distribution directory does not exist: {distribution_directory}."
                )

        wheel = _single_artifact(
            distribution_directory,
            f"portabilityguard-{EXPECTED_VERSION}-*.whl",
        )
        source_distribution = _single_artifact(
            distribution_directory,
            f"portabilityguard-{EXPECTED_VERSION}.tar.gz",
        )
        artifacts = sorted(distribution_directory.iterdir())
        if artifacts != sorted((wheel, source_distribution)):
            raise RuntimeError(
                f"Unexpected release artifacts: {[path.name for path in artifacts]!r}."
            )
        if any(
            artifact.is_symlink() or not artifact.is_file() for artifact in artifacts
        ):
            raise RuntimeError("Release artifacts must be regular files.")
        original_states = {
            artifact: _artifact_state(artifact) for artifact in artifacts
        }

        _run(
            [
                sys.executable,
                "-m",
                "twine",
                "check",
                "--strict",
                *(str(artifact) for artifact in artifacts),
            ],
            cwd=temporary_root,
        )
        _validate_wheel_contents(wheel)
        _validate_sdist_contents(source_distribution)
        _install_and_validate(wheel, temporary_root=temporary_root, label="wheel")
        _install_and_validate(
            source_distribution,
            temporary_root=temporary_root,
            label="sdist",
        )
        if sorted(distribution_directory.iterdir()) != artifacts or any(
            _artifact_state(artifact) != original_states[artifact]
            for artifact in artifacts
        ):
            raise RuntimeError("Release artifacts changed during validation.")

        print(
            "Validated wheel and source distribution: "
            f"{wheel.name}, {source_distribution.name}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

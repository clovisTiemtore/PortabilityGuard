"""Provide portable counterparts for the static analysis demonstrations."""

import getpass
import os
import subprocess
import sys
from pathlib import Path


def read_configuration(base_directory: Path) -> str:
    """Read configuration relative to a caller-provided directory."""
    configuration_path = base_directory / "demo.ini"
    with open(configuration_path, encoding="utf-8") as configuration_file:
        return configuration_file.read()


def cache_directory(default: Path) -> Path:
    """Return a configurable cache directory with a portable fallback."""
    return Path(os.environ.get("PORTABILITYGUARD_CACHE", str(default)))


def run_script(script: Path) -> None:
    """Run a Python script using the active cross-platform interpreter."""
    subprocess.run([sys.executable, str(script)], check=True)


def current_user_name() -> str:
    """Return the current user name through a cross-platform API."""
    return getpass.getuser()

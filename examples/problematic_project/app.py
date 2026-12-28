"""Provide deliberately non-portable source for static analysis demonstrations."""

import os
import subprocess


def read_configuration() -> str:
    """Read configuration while relying on a host-specific path and encoding."""
    configuration_path = "/etc/portabilityguard/demo.ini"
    with open(configuration_path) as configuration_file:
        return configuration_file.read()


def cache_directory() -> str:
    """Return a Windows-specific cache directory."""
    return os.environ["APPDATA"]


def run_script(script: str) -> None:
    """Run a POSIX-specific command to prepare a script."""
    subprocess.run(["chmod", "+x", script], check=True)


def current_user_id() -> int:
    """Return a POSIX-specific user identifier."""
    return os.getuid()

from importlib import import_module, metadata


def test_package_is_importable():
    assert import_module("portabilityguard").__name__ == "portabilityguard"


def test_distribution_metadata_is_release_ready():
    distribution_metadata = metadata.metadata("portabilityguard")
    project_urls = {
        label: url
        for label, url in (
            value.split(", ", maxsplit=1)
            for value in distribution_metadata.get_all("Project-URL", [])
        )
    }

    assert distribution_metadata["Version"] == "0.1.0"
    assert distribution_metadata["Requires-Python"] == ">=3.10"
    assert distribution_metadata["License-Expression"] == "MIT"
    assert {
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    } <= set(distribution_metadata.get_all("Classifier", []))
    assert project_urls == {
        "Changelog": (
            "https://github.com/clovisTiemtore/PortabilityGuard/blob/main/"
            "CHANGELOG.md"
        ),
        "Documentation": "https://github.com/clovisTiemtore/PortabilityGuard#readme",
        "Homepage": "https://github.com/clovisTiemtore/PortabilityGuard",
        "Issues": "https://github.com/clovisTiemtore/PortabilityGuard/issues",
        "Repository": "https://github.com/clovisTiemtore/PortabilityGuard.git",
    }


def test_distribution_has_no_runtime_dependencies():
    requirements = metadata.metadata("portabilityguard").get_all("Requires-Dist", [])

    assert requirements
    assert all(
        requirement.endswith('; extra == "dev"')
        or requirement.endswith("; extra == 'dev'")
        for requirement in requirements
    )


def test_installed_package_exposes_console_script():
    entry_points = metadata.distribution("portabilityguard").entry_points
    matching = [
        entry_point
        for entry_point in entry_points
        if entry_point.group == "console_scripts"
        and entry_point.name == "portabilityguard"
    ]

    assert len(matching) == 1
    assert matching[0].value == "portabilityguard.cli:main"
    assert callable(matching[0].load())

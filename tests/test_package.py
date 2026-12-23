from importlib import import_module, metadata


def test_package_is_importable():
    assert import_module("portabilityguard").__name__ == "portabilityguard"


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

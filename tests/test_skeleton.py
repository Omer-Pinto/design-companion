import importlib

import pytest


@pytest.mark.parametrize("name", ["model", "merge", "store", "runner", "rounds", "server"])
def test_package_imports(name):
    importlib.import_module(f"design_companion.{name}")

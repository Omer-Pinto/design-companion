import shutil

import pytest

from design_companion.store import Design
from helpers import SAMPLE


@pytest.fixture
def design(tmp_path):
    shutil.copytree(SAMPLE, tmp_path / "p", ignore=shutil.ignore_patterns("__pycache__"))
    d = Design.create(tmp_path / "p", "d", "D", "the idea")
    d.update_state(mode="basic", step="zones")
    return d

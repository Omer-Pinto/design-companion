import json
import shutil
from pathlib import Path

import pytest

from design_companion import runner
from design_companion.store import Design

SAMPLE = Path(__file__).parents[1] / "sample_project"
TEST_SKILLS = Path(__file__).parent / "skills"


def zones_map(n: int, **more) -> dict:
    return {"map_id": "t", "title": "T", "phase": "zones", "round": n, "sent_by": "agents",
            "settings": {"agent_runway": 3}, "report": {"summary": "Two zones.", "zones": []},
            "zones": [{"id": "z1", "title": "One", "summary": "First.", "state": "in_process"}],
            "decisions": []} | more


@pytest.fixture
def design(tmp_path):
    shutil.copytree(SAMPLE, tmp_path / "p", ignore=shutil.ignore_patterns("__pycache__"))
    d = Design.create(tmp_path / "p", "d", "D", "the idea")
    d.update_state(mode="basic", step="zones")
    return d


def hand_in_caller(*contents, session="s1"):
    """The seam: one callable per call, writing the next given content (None = writes nothing) as the hand-in file."""
    calls = []

    def call(project, prompt, *, session_id=None, model=None, on_line=None, on_start=None):
        calls.append({"prompt": prompt, "session_id": session_id})
        on_start and on_start(999999)
        content = contents[min(len(calls), len(contents)) - 1]
        if content is not None:
            path = next(l.split(": ", 1)[1] for l in prompt.splitlines() if l.startswith("Hand in: "))
            Path(path).write_text(content if isinstance(content, str) else json.dumps(content))
        return runner.Result(session_id=session, is_error=False, result="ok", models_used=[], stopped=False, exit_code=0)

    call.calls = calls
    return call

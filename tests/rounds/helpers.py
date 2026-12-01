import json
from pathlib import Path

from design_companion import runner

SAMPLE = Path(__file__).parents[1] / "sample_project"
TEST_PLUGIN = Path(__file__).parent / "plugin"  # same name as the real plugin, tiny skills


def zones_map(n: int, **more) -> dict:
    """A zones-phase map. A later round answers a review, so it carries its list of changes (not when `phase` makes it a design map)."""
    points = {"points": [{"text": "Nothing changed."}]} if n > 1 and "phase" not in more else {}
    return {"map_id": "t", "title": "T", "phase": "zones", "round": n, "sent_by": "agents",
            "settings": {"agent_runway": 3}, "report": {"summary": "Two zones.", "zones": []} | points,
            "zones": [{"id": "z1", "title": "One", "summary": "First.", "state": "in_process"}],
            "decisions": []} | more


def hand_in_caller(*contents, session="s1"):
    """The seam: one callable per call, writing the next given content (None = writes nothing) as the hand-in file."""
    calls = []

    def call(project, prompt, *, session_id=None, model=None, on_line=None, on_start=None, **extra):
        calls.append({"prompt": prompt, "session_id": session_id} | extra)
        on_start and on_start(999999)
        content = contents[min(len(calls), len(contents)) - 1]
        if content is not None:
            path = next(l.split(": ", 1)[1] for l in prompt.splitlines() if l.startswith("Hand in: "))
            Path(path).write_text(content if isinstance(content, str) else json.dumps(content))
        return runner.Result(session_id=session, is_error=False, result="ok", models_used=[], stopped=False, exit_code=0)

    call.calls = calls
    return call

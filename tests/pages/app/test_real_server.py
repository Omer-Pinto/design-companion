"""The page against the real server (not the sample one), on a real project folder in a temporary place.

The only thing faked is the agent: in place of a Claude Code session, a function writes the round's hand-in file,
the way the round engine's own tests do it. Everything around it is real: the web links, the round engine, the checks,
the files of the design, and the page. No real Claude session runs, nothing costs anything.
"""
import json
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from design_companion import runner
from design_companion.server.app import create_app

ZONES = [{"id": "reading", "title": "Reading the file", "summary": "How the uploaded file is read.", "state": "in_process"},
         {"id": "storing", "title": "Storing the notes", "summary": "Where each note lands.", "state": "in_process"}]


class FakeAgent:
    """Stands in for the Claude Code session of a round: says a live line, waits until the test lets it go, hands in."""

    def __init__(self):
        self.go, self.prompts = threading.Event(), []

    def __call__(self, project, prompt, *, session_id=None, on_start=None, on_line=None, **kw):
        self.prompts.append(prompt)
        on_line and on_line("Reading the project")
        self.go.wait(20)
        hand_in = next(line.split(": ", 1)[1] for line in prompt.splitlines() if line.startswith("Hand in: "))
        Path(hand_in).write_text(json.dumps({
            "map_id": "bulk-import", "title": "Bulk import", "phase": "zones", "round": 1, "sent_by": "agents",
            "settings": {"agent_runway": 3}, "report": {"summary": "Two zones.", "zones": []}, "zones": ZONES, "decisions": []}))
        return runner.Result(session_id="fake-session-1", is_error=False, result="ok", models_used=[], stopped=False, exit_code=0)


@pytest.fixture
def real_server():
    """The real server on a free port (never the owner's 8765), with the fake agent in place of Claude Code."""
    agent = FakeAgent()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(call=agent), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}", agent
    agent.go.set()
    server.should_exit = True
    thread.join()


def test_a_new_design_on_the_real_server_runs_its_first_round_and_the_zones_appear(page, real_server, tmp_path):
    url, agent = real_server
    project = tmp_path / "project"
    project.mkdir()
    page.goto(f"{url}/app/")
    page.fill("#folder", str(project))
    page.click("#open")
    page.wait_for_selector("#found section")
    page.fill("#name", "Bulk import")
    page.fill("#feature", "Import many notes at once.")
    page.click("#start")
    page.click("#basic")
    page.wait_for_selector("#run")
    assert "design=bulk-import" in page.url and page.locator("tr[data-zone]").count() == 0
    page.click("#run")
    page.wait_for_selector("#stop")  # the round runs: the agent is at work and says what it does
    page.wait_for_function("document.querySelector('#live').textContent === 'Reading the project'")
    assert len(agent.prompts) == 1 and f"Project: {project}" in agent.prompts[0]
    agent.go.set()  # the agent hands in
    page.wait_for_selector("tr[data-zone]")  # the round's zones appear by themselves, no reload
    assert [page.inner_text(f"tr[data-zone={z['id']}] .t") for z in ZONES] == [z["title"] for z in ZONES]
    assert page.locator("#stop").count() == 0 and page.is_visible("#run") and page.inner_text("#accept") == "Accept Zones"
    page.wait_for_selector("#sessions-box")
    assert "claude --resume fake-session-1" in page.text_content("#sessions")
    # the round is a real file of the design, in the project's folder, and a reload shows the same
    kept = json.loads((project / ".design-companion" / "bulk-import" / "zones" / "round-001.json").read_text())
    assert [z["id"] for z in kept["zones"]] == [z["id"] for z in ZONES]
    page.reload()
    page.wait_for_selector("tr[data-zone]")
    assert page.locator("tr[data-zone]").count() == len(ZONES)

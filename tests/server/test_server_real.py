"""One real round through the server's web links: real Claude Code (Opus 5.5), the test-only skills, a temp copy of the sample project."""
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from design_companion import runner
from design_companion.server.app import create_app

pytestmark = pytest.mark.real_claude
TESTS = Path(__file__).parents[1]


def test_run_round_live_status_and_refusals(tmp_path):
    project = tmp_path / "p"
    shutil.copytree(TESTS / "sample_project", project, ignore=shutil.ignore_patterns("__pycache__"))
    client = TestClient(create_app(plugin=TESTS / "rounds" / "plugin", model=runner.OPUS))
    q = {"project": str(project)}
    design = client.post("/api/designs", params=q, json={"name": "Live", "feature": "Import many notes."}).json()["id"]
    client.put(f"/api/designs/{design}/mode", params=q, json={"mode": "basic"})
    changes = client.get(f"/api/designs/{design}/steps/zones/changes", params=q).json()
    client.put(f"/api/designs/{design}/steps/zones/changes", params=q, json={**changes, "comment": "first notes"})
    started = client.post(f"/api/designs/{design}/steps/zones/run", params=q).json()
    assert started["state"] == "running"
    assert client.post(f"/api/designs/{design}/steps/zones/run", params=q).status_code == 409  # one at a time
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        s = client.get(f"/api/designs/{design}/status", params=q).json()
        if s["state"] != "running":
            break
        time.sleep(1)
    assert s["state"] == "idle" and s["latest_round"]["zones"] == 1 and s["faults"] == [] and s["session_id"]
    assert s["reattach_command"] == f"claude --resume {s['session_id']}"
    state = client.get(f"/api/designs/{design}/state", params=q).json()["steps"]["zones"]
    assert state["rounds"] == [1] and state["status"] == "open"
    content = client.get(f"/api/designs/{design}/steps/zones/rounds/1", params=q).json()["content"]
    assert content["phase"] == "zones"
    assert client.put(f"/api/designs/{design}/steps/zones/changes", params=q,
                      json={**changes, "round": 1}).status_code == 200  # free again, on the new round

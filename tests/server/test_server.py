"""The real server through its web links, on real files in temporary folders. No worker runs here."""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from design_companion.server.app import create_app
from design_companion.store import Design

SAMPLE = Path(__file__).parents[1] / "sample_project"


@pytest.fixture
def project(tmp_path):
    shutil.copytree(SAMPLE, tmp_path / "p", ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path / "p"


@pytest.fixture
def client():
    return TestClient(create_app())


def q(project):
    return {"project": str(project)}


def make(client, project, name="Bulk import"):
    r = client.post("/api/designs", params=q(project), json={"name": name, "feature": "Import many notes."})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def on_zones(client, project, name="Bulk import"):
    design = make(client, project, name)
    client.put(f"/api/designs/{design}/mode", params=q(project), json={"mode": "basic"})
    return design


def test_folder_must_be_a_real_folder(client, tmp_path):
    assert client.get("/api/project", params={"path": str(tmp_path / "nope")}).json()["exists"] is False
    assert client.get("/api/project", params={"path": str(tmp_path)}).json()["exists"] is True
    for bad, code in ((tmp_path / "nope", 404), (SAMPLE / "README.md", 400), ("relative/dir", 400)):
        r = client.get("/api/designs", params=q(bad))
        assert r.status_code == code and r.json()["error"], bad


def test_create_list_and_a_second_client(client, project):
    design = make(client, project)
    assert design == "bulk-import"
    second = TestClient(create_app())  # no memory in the server: the folder is the state
    assert second.get("/api/designs", params=q(project)).json()["designs"] == [
        {"id": design, "title": "Bulk import", "step": "mode", "running": False}]
    s = second.get(f"/api/designs/{design}/state", params=q(project)).json()
    assert (s["feature"], s["mode"], s["step"]) == ("Import many notes.", None, "mode")
    assert {k: v["status"] for k, v in s["steps"].items()} == dict.fromkeys(("zones", "map", "tasks"), "not_started")
    assert client.post("/api/designs", params=q(project), json={"name": "bulk  IMPORT", "feature": "x"}).status_code == 409
    assert client.post("/api/designs", params=q(project), json={"name": "../x", "feature": "x"}).status_code == 422
    assert client.get("/api/designs/nope/state", params=q(project)).status_code == 404
    assert client.get("/api/designs/..%2Fx/state", params=q(project)).status_code == 404


def kept(project):
    return sorted(str(p.relative_to(project)) for p in project.rglob("*"))


def test_delete_removes_that_design_and_nothing_else(client, project, tmp_path):
    design, other = make(client, project), make(client, project, "Other")
    (tmp_path / "far.txt").write_text("outside")
    (project / ".design-companion" / design / "link.txt").symlink_to(tmp_path / "far.txt")  # the link goes, not what it points at
    (project / ".design-companion" / design / "notes").symlink_to(project / "notes", target_is_directory=True)
    (project / ".design-companion" / "loose.txt").write_text("not a design")
    before = [p for p in kept(project) if not p.startswith(f".design-companion/{design}")]
    r = client.delete(f"/api/designs/{design}", params=q(project))
    assert r.status_code == 200 and [d["id"] for d in r.json()["designs"]] == [other]
    assert kept(project) == before and not (project / ".design-companion" / design).exists()
    assert (tmp_path / "far.txt").read_text() == "outside"
    assert client.delete(f"/api/designs/{design}", params=q(project)).status_code == 404  # it is gone
    assert make(client, project) == design  # the same name, at once
    assert client.get(f"/api/designs/{design}/state", params=q(project)).json()["step"] == "mode"


def test_delete_is_refused_while_a_round_runs(client, project):
    design = on_zones(client, project)
    Design(project, design).update_step("zones", status="running")
    r = client.delete(f"/api/designs/{design}", params=q(project))
    assert r.status_code == 409 and r.json()["error"] == "A round is running. Stop it first."
    assert (project / ".design-companion" / design / "state.json").is_file()


def test_a_round_cannot_start_on_a_design_while_it_is_being_deleted(project, monkeypatch):
    """Delete and Run Round pressed at the same moment (two tabs): one of them wins, never both. Here the delete is under way
    when Run arrives: the round does not start, no worker is called, and the folder stays gone."""
    import threading
    calls, deleting, removed = [], threading.Event(), []
    client = TestClient(create_app(call=lambda *a, **kw: calls.append(1)))
    design = on_zones(client, project)
    slow = Design.delete

    def delete(self):  # the removal takes a moment, as on a big folder
        deleting.set()
        time.sleep(0.3)
        slow(self)

    monkeypatch.setattr(Design, "delete", delete)
    gone = threading.Thread(target=lambda: removed.append(client.delete(f"/api/designs/{design}", params=q(project)).status_code))
    gone.start()
    assert deleting.wait(5)
    run = TestClient(client.app).post(f"/api/designs/{design}/steps/zones/run", params=q(project))
    gone.join(5)
    time.sleep(0.2)  # a round wrongly started would have called its worker by now
    assert removed == [200] and run.status_code != 200, run.text
    assert calls == [] and not (project / ".design-companion" / design).exists()


def test_delete_never_leaves_the_projects_designs_folder(client, project, tmp_path):
    design = make(client, project)
    home = project / ".design-companion"
    outside = tmp_path / "outside"
    shutil.copytree(home / design, outside)  # looks like a design, but lives elsewhere
    (home / "out").symlink_to(outside, target_is_directory=True)
    (home / "twin").symlink_to(home / design, target_is_directory=True)
    (home / "empty").mkdir()  # a folder that is not a design
    before = kept(tmp_path)
    for name in ("out", "twin", "empty", "nope", "%2e%2e", "%2e", "..%2F..%2Fnotes", f"..%2F.design-companion%2F{design}",
                 quote(str(outside), safe=""), quote(str(home / design), safe="")):
        r = client.delete(f"/api/designs/{name}", params=q(project))
        assert r.status_code == 404 and r.json()["error"], name
    assert kept(tmp_path) == before and (outside / "state.json").is_file()


def test_marks_saved_and_read_by_another_client(client, project):
    design = on_zones(client, project)
    assert client.get(f"/api/designs/{design}/state", params=q(project)).json()["steps"]["zones"]["status"] == "open"
    url = f"/api/designs/{design}/steps/zones/changes"
    empty = client.get(url, params=q(project)).json()
    marks = {**empty, "comment": "more zones", "zones": [{"id": "z1", "delete": True}]}
    assert client.put(url, params=q(project), json=marks).json() == marks
    assert TestClient(create_app()).get(url, params=q(project)).json() == marks
    assert client.put(url, params=q(project), json={**marks, "round": 7}).status_code == 409  # not the latest round
    assert client.put(f"/api/designs/{design}/steps/map/changes", params=q(project), json={"round": 0}).status_code == 409
    tasks = client.get(f"/api/designs/{design}/steps/tasks/changes", params=q(project)).json()
    assert tasks == {"layout": "waves", "comment": ""}


def test_rounds_of_a_step_and_restore(client, project):
    design = on_zones(client, project)
    d = Design(project, design)
    d.write_round("zones", {"round": 1, "zones": []})
    d.write_round("zones", {"round": 2, "zones": []}, faults=["a fault"])
    s = client.get(f"/api/designs/{design}/state", params=q(project)).json()
    assert s["steps"]["zones"]["rounds"] == [1, 2]
    r = client.get(f"/api/designs/{design}/steps/zones/rounds/2", params=q(project)).json()
    assert (r["failed"], r["faults"], r["content"]["round"]) == (True, ["a fault"], 2)
    assert client.get(f"/api/designs/{design}/steps/zones/rounds/9", params=q(project)).status_code == 404
    wall = {"summary": "s", "points": [{"text": "x" * 317, "sub": ["y" * 229] * 9}] * 13}  # a round stored before the list was held short
    d.write_round("map", {"round": 1, "phase": "design", "report": wall})
    assert client.get(f"/api/designs/{design}/steps/map/rounds/1", params=q(project)).json()["content"]["report"] == wall
    new = client.post(f"/api/designs/{design}/steps/zones/rounds/1/restore", params=q(project), json={"note": "back"}).json()
    assert new["round"] == 3 and new["content"]["restored_from"] == {"round": 1, "note": "back"}


def test_a_round_says_whether_the_reply_it_was_made_from_carried_a_general_comment(client, project):
    design = on_zones(client, project)
    d = Design(project, design)
    answers = lambda n: client.get(f"/api/designs/{design}/steps/zones/rounds/{n}", params=q(project)).json()["answers_comment"]
    url = f"/api/designs/{design}/steps/zones/changes"
    d.write_round("zones", {"round": 1, "zones": []})
    client.put(url, params=q(project), json={**client.get(url, params=q(project)).json(), "comment": "Wrap this up."})
    d.send("zones")
    d.write_round("zones", {"round": 2, "zones": []}, faults=["a fault"])  # a failed round: the retry answers the same reply
    d.write_round("zones", {"round": 3, "zones": []})
    d.send("zones")  # nothing marked, no comment
    d.write_round("zones", {"round": 4, "zones": []})
    assert [answers(n) for n in (1, 2, 3, 4)] == [False, False, True, False]
    new = client.post(f"/api/designs/{design}/steps/zones/rounds/3/restore", params=q(project), json={"note": "back"}).json()
    assert new["round"] == 5 and new["answers_comment"] is False  # brought back: it answers nothing


def test_running_round_refuses_everything(client, project):
    design = on_zones(client, project)
    Design(project, design).update_step("zones", status="running", started_at="2026-01-01T00:00:00+00:00")
    base = f"/api/designs/{design}/steps/zones"
    assert client.post(base + "/run", params=q(project)).status_code == 409
    assert client.post(base + "/accept", params=q(project)).status_code == 409
    assert client.put(base + "/changes", params=q(project), json={"round": 0}).status_code == 409
    s = client.get(f"/api/designs/{design}/status", params=q(project)).json()
    assert (s["state"], s["step"], s["started_at"]) == ("running", "zones", "2026-01-01T00:00:00+00:00")
    assert client.post(f"/api/designs/{design}/steps/map/run", params=q(project)).status_code == 409  # not the current step


def test_stop_with_nothing_running_and_run_on_a_wrong_step(client, project):
    design = on_zones(client, project)
    assert client.post(f"/api/designs/{design}/steps/zones/stop", params=q(project)).status_code == 409
    other = make(client, project, "Other")  # still at "mode": no step to run
    assert client.post(f"/api/designs/{other}/steps/zones/run", params=q(project)).status_code == 409


def test_failed_round_status_and_latest_round(client, project):
    design = on_zones(client, project)
    d = Design(project, design)
    d.write_round("zones", {"round": 1}, faults=["bad"])
    d.update_step("zones", status="failed", faults=["bad"], session_id="abc")
    s = client.get(f"/api/designs/{design}/status", params=q(project)).json()
    assert (s["state"], s["faults"], s["latest_round"]) == ("failed", ["bad"], {"zones": 1, "map": 0, "tasks": 0})
    assert s["reattach_command"] == "claude --resume abc" and s["live_line"] is None


def test_after_a_failed_round_changes_sit_on_the_last_good_round_and_saving_is_refused(client, project):
    design = on_zones(client, project)
    d = Design(project, design)
    d.write_round("zones", {"round": 1, "zones": []})
    d.write_round("zones", {"round": 2}, faults=["bad"])
    url = f"/api/designs/{design}/steps/zones/changes"
    marks = client.get(url, params=q(project)).json()
    assert marks["round"] == 1
    assert client.put(url, params=q(project), json=marks).status_code == 200  # state is not failed yet
    d.update_step("zones", status="failed", faults=["bad"])
    r = client.put(url, params=q(project), json=marks)
    assert r.status_code == 409 and "Press Run first" in r.json()["error"]


def test_a_mode_change_is_refused_while_running(client, project):
    design = on_zones(client, project)
    Design(project, design).update_step("zones", status="running", started_at="2026-01-01T00:00:00+00:00")
    assert client.put(f"/api/designs/{design}/mode", params=q(project), json={"mode": "basic"}).status_code == 409


def test_accept_reopen_and_result_pages(client, project):
    design = on_zones(client, project)
    base = f"/api/designs/{design}/steps"
    assert client.post(base + "/zones/accept", params=q(project)).status_code == 409  # no round yet
    d = Design(project, design)
    d.write_round("zones", {"round": 1})
    s = client.post(base + "/zones/accept", params=q(project)).json()
    assert (s["step"], s["steps"]["zones"]["status"], s["steps"]["map"]["status"]) == ("map", "accepted", "open")
    assert client.get(base + "/zones/result", params=q(project)).json()["url"] is None
    d.write_round("map", {"round": 1})
    s = client.post(base + "/map/accept", params=q(project)).json()
    assert s["steps"]["map"]["has_result"] is True
    url = client.get(base + "/map/result", params=q(project)).json()["url"]
    assert url == f"/result-pages/{design}/map.html?project={quote(str(project), safe='')}"
    assert "<title>" in client.get(url).text
    assert client.get(f"/result-pages/{design}/zones.html", params=q(project)).status_code == 404
    s = client.post(base + "/map/reopen", params=q(project)).json()  # the step before the current one
    assert (s["step"], s["steps"]["map"]["status"], s["steps"]["map"]["has_result"]) == ("map", "open", False)
    assert client.post(base + "/tasks/reopen", params=q(project)).status_code == 409  # not the step before the current
    # Back to the zones: the map starts again, and its first new round is round 1
    s = client.post(base + "/zones/reopen", params=q(project)).json()
    assert s["steps"]["map"]["rounds"] == [] and (d.dir / "map" / "before-reopen-1" / "round-001.json").is_file()
    client.post(base + "/zones/accept", params=q(project))
    d.write_round("map", {"round": 1})
    assert client.get(f"/api/designs/{design}/state", params=q(project)).json()["steps"]["map"]["rounds"] == [1]
    assert client.get(f"/api/designs/{design}/status", params=q(project)).json()["latest_round"]["map"] == 1
    # Back to a far step: from Done to the zones, every step after the zones starts again
    client.post(base + "/map/accept", params=q(project))
    d.write_round("tasks", {"round": 1})
    d.update_step("tasks", accepted=True)
    d.update_state(step="done")
    s = client.post(base + "/zones/reopen", params=q(project)).json()
    assert (s["step"], s["steps"]["map"]["rounds"], s["steps"]["tasks"]["rounds"]) == ("zones", [], [])
    assert [s["steps"][k]["status"] for k in ("zones", "map", "tasks")] == ["open", "not_started", "not_started"]
    assert not s["steps"]["map"]["has_result"] and not s["steps"]["tasks"]["has_result"]
    assert (d.dir / "tasks" / "before-reopen-1" / "round-001.json").is_file() and (d.dir / "map" / "before-reopen-2" / "round-001.json").is_file()


def test_help_page_and_home(client):
    assert "<html" in client.get("/help").text.lower()
    assert client.get("/", follow_redirects=False).headers["location"] == "/map/"
    assert client.get("/app/").status_code == 200
    page = client.get("/map/")  # the map page and the sample files it loads
    assert page.status_code == 200 and '<script src="data.js">' in page.text
    for name in ("data.js", "rounds.js", "why-small.js", "data-large.js", "sky.js"):
        assert client.get(f"/map/{name}").status_code == 200, name


def test_recovery_runs_once_in_the_background_before_answering(project):
    d = Design.create(project, "d", "D", "idea")
    d.update_state(mode="basic", step="zones")
    d.update_step("zones", status="running", stop_requested=True)  # a stop before the restart: recovery marks it stopped
    client = TestClient(create_app())
    assert client.get("/api/designs", params=q(project)).status_code == 200
    for _ in range(100):
        state = client.get("/api/designs/d/status", params=q(project)).json()["state"]
        if state != "running":
            break
        time.sleep(0.05)
    assert state == "stopped"


SAMPLES = Path(__file__).parents[2] / "src/design_companion/server/sample"
SAMPLE_MAP, SAMPLE_PLAN = json.loads((SAMPLES / "rounds.json").read_text())[-1], json.loads((SAMPLES / "tasks.json").read_text())


def at_tasks(client, project, tasks_round) -> tuple[Design, str]:
    """A design standing on the tasks step, with the sample map accepted and one tasks round."""
    design = on_zones(client, project)
    d = Design(project, design)
    d.write_round("zones", {"round": 1}), d.write_round("map", SAMPLE_MAP)
    for step in ("zones", "map"):
        client.post(f"/api/designs/{design}/steps/{step}/accept", params=q(project))
    d.write_round("tasks", tasks_round)
    return d, design


OLD_ROUND = {"mode": "flat", "plan": None, "uncovered": [],
             "tasks": [{"id": "T1", "title": "Read the file", "summary": "s", "target": "t", "files": [], "place": None, "covers": [], "waits_on": []}]}


@pytest.mark.parametrize("old", [OLD_ROUND, {"round": 1}, {"tasks": "?", "plan": 5}], ids=["an earlier version's list", "no plan at all", "nonsense"])
def test_a_tasks_round_of_an_earlier_version_still_opens_and_can_be_accepted(client, project, old):
    d, design = at_tasks(client, project, old)
    url = f"/result-pages/{design}/tasks.html"
    before = client.get(url, params={**q(project), "round": "latest"})
    assert before.status_code == 200 and "An earlier version" not in before.text
    assert ("Read the file" in before.text) == (old is OLD_ROUND)
    assert client.get(f"/api/designs/{design}/steps/tasks/rounds/1", params=q(project)).json()["content"] == old
    assert client.post(f"/api/designs/{design}/steps/tasks/accept", params=q(project)).status_code == 200
    assert client.get(url, params=q(project)).status_code == 200
    assert client.get(f"/result-pages/{design}/progress.html", params=q(project)).status_code == 200
    assert not (d.dir / "plan").exists() and not list(project.rglob(".devflow-visual"))  # nothing of it is the wave system's: no plan files


def test_the_plan_can_be_read_as_a_page_before_accept(client, project):
    d, design = at_tasks(client, project, SAMPLE_PLAN)
    url = f"/result-pages/{design}/tasks.html"
    r = client.get(url, params={**q(project), "round": "latest"})
    assert r.status_code == 200 and "Make and hash a token" in r.text and 'id="plan-json"' in r.text
    progress = f"/result-pages/{design}/progress.html"
    r = client.get(progress, params={**q(project), "round": "latest"})  # its other page, as in the wave system
    assert r.status_code == 200 and 'id="v-progress"' in r.text and "Make and hash a token" in r.text
    assert not d.state()["steps"]["tasks"].get("accepted")
    assert client.get(url, params=q(project)).status_code == 404 and client.get(progress, params=q(project)).status_code == 404  # nothing was written
    assert not (d.dir / "plan").exists() and not (d.dir / "task-breakdown.html").exists() and not list(project.rglob(".devflow-visual"))


def tree(root: Path) -> dict:
    """Every file under a folder with its bytes: what "not one byte changed" is checked against."""
    return {str(f.relative_to(root)): f.read_bytes() for f in sorted(root.rglob("*")) if f.is_file()} if root.exists() else {}


def outside(project: Path) -> dict:
    """Every file of the project that is not in the application's own folder: Accept must leave all of it as it was."""
    return {k: v for k, v in tree(project).items() if not k.startswith(".design-companion/")}


def data(html: str) -> dict:
    return json.loads(re.search(r'<script type="application/json" id="plan-json">(.*?)</script>', html, re.S).group(1))


def accepted(client, project) -> tuple[Design, str]:
    """A design whose task breakdown was accepted."""
    d, design = at_tasks(client, project, SAMPLE_PLAN | {"review": None})
    assert client.post(f"/api/designs/{design}/steps/tasks/accept", params=q(project)).status_code == 200
    return d, design


def test_accept_writes_the_plans_files_and_the_two_pages_inside_the_designs_folder_and_nothing_anywhere_else(client, project):
    from design_companion.model import plan as P
    (project / "README.md").write_text("the project's own")
    d, design = at_tasks(client, project, SAMPLE_PLAN | {"review": None})
    theirs, mine = outside(project), set(tree(d.dir))
    assert client.post(f"/api/designs/{design}/steps/tasks/accept", params=q(project)).status_code == 200
    assert outside(project) == theirs  # the project's root is untouched
    assert set(tree(d.dir)) - mine == {"task-breakdown.html", "progress.html", "plan/plan.json", "plan/status.json", "plan/ledger.jsonl", "plan/coverage.json"}
    assert not list(project.rglob(".devflow-visual")) and not list(project.rglob("pipeline.json")) and not list(project.rglob("design-companion.json"))
    files = tree(d.dir / "plan")
    assert json.loads(files["plan.json"]) == SAMPLE_PLAN["plan"]  # the plan file is the builder's plan, nothing added
    status = json.loads(files["status.json"])
    assert status["updatedBy"] == "wave-planner" and all(p["done"] == 0 and len(p["tasks"]) == p["total"] for w in status["waves"] for p in w["parts"])
    ledger = [json.loads(l) for l in files["ledger.jsonl"].decode().splitlines()]
    assert [r["kind"] for r in ledger] == ["test-recon", "test-recon", "note"] and all(r["ts"] for r in ledger)
    assert json.loads(files["coverage.json"])["coverage"] == SAMPLE_PLAN["coverage"]
    assert P.files_faults(d.dir / "plan" / "plan.json", d.dir / "plan" / "status.json", d.dir / "plan" / "ledger.jsonl") == []
    if shutil.which("node") and (validator := Path.home() / ".claude/skills/devflow-visual-state-writer/validate.js").exists():
        laid = project.parent / "as-the-wave-system-lays-them"  # the same three files where its validator looks for them
        for name, to in (("plan.json", "plan"), ("status.json", "progress"), ("ledger.jsonl", "progress")):
            (laid / to).mkdir(parents=True, exist_ok=True)
            shutil.copy(d.dir / "plan" / name, laid / to / name)
        said = subprocess.run(["node", str(validator), str(laid)], capture_output=True, text=True)  # the wave system's own gate
        assert said.returncode == 0 and "plan/plan.json, progress/status.json, progress/ledger.jsonl" in said.stdout, said.stderr
    assert d.read_log()[-1]["text"] == "Task breakdown accepted"
    assert client.get(f"/api/designs/{design}/handover", params=q(project)).status_code == 404  # there is no such address
    assert client.post(f"/api/designs/{design}/handover", params=q(project)).status_code == 404 and outside(project) == theirs


def test_the_served_pages_show_the_progress_as_the_designs_status_file_holds_it_at_each_load(client, project):
    d, design = accepted(client, project)
    tasks, progress = (f"/result-pages/{design}/{name}.html" for name in ("tasks", "progress"))
    first = data(client.get(progress, params=q(project)).text)
    assert first["status"]["waves"][0]["status"] == "pending" and first["links"] == {"tasks": "tasks.html", "progress": "progress.html"}
    status = json.loads((d.dir / "plan" / "status.json").read_text())
    status["waves"][0].update(status="done")
    status["waves"][0]["parts"][0].update(status="done", done=2, tasks=[{"n": 1, "status": "done"}, {"n": 2, "status": "done"}])
    (d.dir / "plan" / "status.json").write_text(json.dumps(status))
    for url in (progress, tasks):
        assert data(client.get(url, params=q(project)).text)["status"]["waves"][0]["status"] == "done"
    for name in ("task-breakdown.html", "progress.html"):  # the saved files are the plan as accepted, each naming the other beside it
        saved = data((d.dir / name).read_text())
        assert saved["status"]["waves"][0]["status"] == "pending" and saved["links"] == {"tasks": "task-breakdown.html", "progress": "progress.html"}
    state = client.get(f"/api/designs/{design}/state", params=q(project)).json()
    assert state["step"] == "done" and state["steps"]["tasks"]["has_result"]


def test_accept_of_a_round_that_cannot_be_read_leaves_the_step_open_with_a_plain_reason(client, project):
    d, design = at_tasks(client, project, SAMPLE_PLAN | {"review": None})
    (d.dir / "tasks" / "round-001.json").write_text("{ not json")
    r = client.post(f"/api/designs/{design}/steps/tasks/accept", params=q(project))
    assert r.status_code == 409 and r.json()["error"].startswith("The step was not accepted: its result page could not be written (")
    assert d.state()["step"] == "tasks" and not d.state()["steps"]["tasks"].get("accepted") and not (d.dir / "plan").exists()
    page = client.get(f"/result-pages/{design}/tasks.html", params={**q(project), "round": "latest"})
    assert page.status_code == 409 and page.json()["error"].startswith("The plan cannot be shown: ")
    (d.dir / "tasks" / "round-001.json").write_text(json.dumps(SAMPLE_PLAN | {"plan": SAMPLE_PLAN["plan"] | {"waves": [{"id": "1", "parts": "?"}]}}))
    # a round that can be read, though its plan is not one the check would pass: the page shows it as far as it goes, and
    # Accept takes it (a step may be accepted at any time, with any result)
    assert client.get(f"/result-pages/{design}/tasks.html", params={**q(project), "round": "latest"}).status_code == 200
    assert client.post(f"/api/designs/{design}/steps/tasks/accept", params=q(project)).status_code == 200
    assert d.state()["step"] == "done" and (d.dir / "plan" / "plan.json").is_file() and (d.dir / "progress.html").is_file()


def test_the_log_link_answers_the_lines_oldest_first(client, project):
    design = on_zones(client, project)
    assert client.get(f"/api/designs/{design}/log", params=q(project)).json() == {"lines": []}
    d = Design(project, design)
    d.log("zones", "Zones round 1 started")
    d.log(None, "second")
    lines = client.get(f"/api/designs/{design}/log", params=q(project)).json()["lines"]
    assert [(l["step"], l["text"]) for l in lines] == [("zones", "Zones round 1 started"), (None, "second")] and lines[0]["at"]


def test_the_stream_link_answers_only_what_is_new(client, project):
    design = on_zones(client, project)
    url = f"/api/designs/{design}/stream"
    assert client.get(url, params=q(project)).json() == {"start": None, "lines": [], "offset": 0, "skipped": False}
    d = Design(project, design)
    head, long = "Zones round 1, started t1", "x" * 100_000
    d.stream([head], new=True)
    d.stream(["> Read", "  | 1", long])
    first = client.get(url, params=q(project)).json()
    assert first == {"start": head, "lines": [head, "> Read", "  | 1", long], "offset": (d.dir / "stream.log").stat().st_size, "skipped": False}
    d.stream(["more"])
    second = TestClient(create_app()).get(url, params={**q(project), "after": first["offset"]}).json()
    assert second == {"start": head, "lines": ["more"], "offset": first["offset"] + 5, "skipped": False}
    d.stream(["Zones round 2, started t2"], new=True)  # the next round: the page sees another start and reads from 0
    assert client.get(url, params={**q(project), "after": second["offset"]}).json()["start"] == "Zones round 2, started t2"
    assert client.get(url, params=q(project)).json()["lines"] == ["Zones round 2, started t2"]


def test_a_zones_round_brought_back_is_what_the_next_round_is_built_on(project):
    """Bring it back on the zones step, then Run Round: the worker is given the brought-back round and the review of it,
    the real merge program takes them, and the round that comes back is checked against the brought-back one."""
    import json

    from design_companion import runner
    from design_companion.merge.__main__ import main as merge_main

    prompts = []

    def call(_project, prompt, *, session_id=None, on_start=None, **kw):
        prompts.append(prompt)
        v = dict(l.split(": ", 1) for l in prompt.splitlines() if ": " in l)
        assert merge_main([v["Last round"], v["Review"], v["Hand in"], v["Open work"]]) == 0  # the worker's first move
        m = json.loads(Path(v["Hand in"]).read_text())
        m["report"] |= {"summary": "As round 1.", "points": [{"text": "Nothing changed: " + json.loads(Path(v["Open work"]).read_text())["general_comment"]}]}
        Path(v["Hand in"]).write_text(json.dumps(m))
        return runner.Result(session_id="s1", is_error=False, result="ok", models_used=[], stopped=False, exit_code=0)

    client = TestClient(create_app(call=call))
    design = on_zones(client, project)
    d, base = Design(project, design), f"/api/designs/{design}/steps/zones"
    zone = lambda id, title: {"id": id, "title": title, "summary": "s", "state": "in_process"}
    zmap = lambda n, zones, **report: {"map_id": design, "title": "T", "phase": "zones", "round": n, "sent_by": "agents", "settings": {"agent_runway": 3},
                                       "report": {"summary": "s"} | report, "zones": zones, "decisions": []}
    first = [zone("a", "A name the worker wrote before names were held short"), zone("b", "B")]
    d.write_round("zones", zmap(1, first))
    d.write_round("zones", zmap(2, [zone("ab", "A and B")], points=[{"text": "Joined A and B, as you asked"}]))
    marks = client.get(base + "/changes", params=q(project)).json() | {"settings": {"agent_runway": 3}, "comment": "not sent"}
    assert client.put(base + "/changes", params=q(project), json=marks).status_code == 200
    new = client.post(base + "/rounds/1/restore", params=q(project), json={"note": ""}).json()
    assert (new["round"], new["failed"], new["content"]["round"], new["content"]["zones"]) == (3, False, 3, first)
    assert new["content"]["restored_from"] == {"round": 1, "note": ""}
    fresh = client.get(base + "/changes", params=q(project)).json()
    assert fresh["round"] == 3 and "comment" not in fresh  # his unsent edits on round 2 are dropped
    assert client.put(base + "/changes", params=q(project), json=marks).status_code == 409  # a stale tab cannot write them onto round 3
    assert client.put(base + "/changes", params=q(project), json=fresh | {"settings": {"agent_runway": 3}, "comment": "keep them apart"}).status_code == 200
    assert client.post(base + "/run", params=q(project)).status_code == 200
    for _ in range(200):
        if client.get(f"/api/designs/{design}/status", params=q(project)).json()["state"] != "running":
            break
        time.sleep(0.02)
    v = dict(l.split(": ", 1) for l in prompts[0].splitlines() if ": " in l)
    assert (v["Last round"], v["Review"], v["Round to write"]) == (str(d.dir / "zones" / "round-003.json"), str(d.dir / "zones" / "review-003.json"), "4")
    assert len(prompts) == 1 and client.get(f"/api/designs/{design}/state", params=q(project)).json()["steps"]["zones"]["rounds"] == [1, 2, 3, 4]
    r = client.get(base + "/rounds/4", params=q(project)).json()
    assert (r["failed"], r["content"]["zones"], r["content"]["restored_from"]) == (False, first, None)  # round 1's long name is not judged again
    assert r["content"]["report"]["points"] == [{"text": "Nothing changed: keep them apart"}]
    # a round is not brought back while one runs
    d.update_step("zones", status="running")
    assert client.post(base + "/rounds/1/restore", params=q(project), json={"note": ""}).status_code == 409


def test_run_is_refused_with_the_reason_when_the_limits_file_cannot_be_used(client, project, tmp_path, monkeypatch):
    from design_companion.model import limits
    design = on_zones(client, project)
    broken = tmp_path / "limits.json"
    broken.write_text("{}")
    monkeypatch.setattr(limits, "FILE", broken)
    r = client.post(f"/api/designs/{design}/steps/zones/run", params=q(project))
    assert r.status_code == 409 and r.json()["error"] == f'the limits file {broken} cannot be read: "points.most_points" is missing'
    assert Design(project, design).state()["steps"]["zones"]["status"] != "running"


def test_the_sites_pages_are_never_served_from_the_browsers_old_copy(client):
    for url in ("/app/app.js", "/app/style.css", "/map/", "/results/task-breakdown.html"):
        assert client.get(url).headers["cache-control"] == "no-cache", url

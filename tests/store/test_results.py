"""The result pages, written to disk from a design built with the store (no browser here: tests/pages/results/ opens them)."""
import json
import re
from pathlib import Path

import pytest

from design_companion.store import Design
from design_companion.model import plan as P
from design_companion.store.results import page_data, page_path, plan_files, plan_page, write_page, write_plan

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_ROUNDS = json.loads((ROOT / "src/design_companion/server/sample/rounds.json").read_text())
VALID_MAP = json.loads((ROOT / "skills/map-structure/examples/valid-map.json").read_text())


@pytest.fixture
def design(tmp_path):
    d = Design.create(tmp_path, "notes", "Notes", "idea")
    d.write_round("map", SAMPLE_ROUNDS[0])
    d.write_round("map", SAMPLE_ROUNDS[3])
    d.write_round("map", {"broken": True}, faults=["a fault"])  # a failed round: never the one the page shows
    return d


def test_the_map_page_holds_the_last_good_round_and_nothing_to_fetch(design):
    path = write_page(design, "map")
    assert path == page_path(design, "map") and path.name == "design-map.html" and path.parent == design.dir
    html = path.read_text()
    found = re.search(r'<script type="application/json" id="map-json">(.*?)</script>', html, re.S)
    assert json.loads(found.group(1)) == SAMPLE_ROUNDS[3]
    assert not re.search(r"<script[^>]*\ssrc=|<link[^>]*href=|https?://[a-z]", html.replace("http://www.w3.org", ""))


def test_a_map_with_script_tags_in_its_text_cannot_break_the_page(design):
    design.write_round("map", {**SAMPLE_ROUNDS[3], "round": 6, "title": "</script><b>x"})
    html = write_page(design, "map").read_text()
    assert "</script><b>x" not in html


SAMPLE_PLAN = json.loads((ROOT / "src/design_companion/server/sample/tasks.json").read_text())
SAMPLE_FLAT = json.loads((ROOT / "src/design_companion/server/sample/tasks-flat.json").read_text())


def old_breakdown(mode="waves"):
    """A tasks round as an earlier version stored it, over valid-map.json: api-ui is left uncovered."""
    tasks = [
        {"id": "T1", "title": "Read the file", "summary": "Flat summary.", "target": "import_csv in notes/service.py reads rows.", "files": ["notes/service.py"],
         "place": {"wave": "1", "part": "1A", "n": 1} if mode == "waves" else None,
         "covers": [{"decision": "api-format", "extent": "full"}, {"decision": "api-bad-rows", "extent": "part"}], "waits_on": []},
        {"id": "T2", "title": "Skip bad rows", "summary": "", "target": "Bad rows are listed.", "files": ["notes/cli.py"],
         "place": {"wave": "2", "part": "2A", "n": 1} if mode == "waves" else None,
         "covers": [{"decision": "api-bad-rows", "extent": "part"}], "waits_on": []},
    ]
    row = lambda k: {"n": 1, "pv": "", "task": k["title"], "target": k["target"]}
    plan = {"project": "notes", "waves": [
        {"id": "1", "name": "Reading", "gives": "rows come in", "parts": [{"id": "1A", "name": "Reader", "tasks": [row(tasks[0])]}]},
        {"id": "2", "name": "Reporting", "gives": "bad rows show", "parts": [{"id": "2A", "name": "Report", "tasks": [row(tasks[1])]}]}]}
    return {"mode": mode, "plan": plan if mode == "waves" else None, "tasks": tasks,
            "uncovered": [{"decision": "api-ui", "why": "Prototype: nothing to build."}]}


def data_of(html: str) -> dict:
    return json.loads(re.search(r'<script type="application/json" id="plan-json">(.*?)</script>', html, re.S).group(1))


def test_the_two_pages_hold_the_plan_its_fresh_status_the_ledger_and_the_coverage_and_nothing_to_fetch(design):
    design.write_round("tasks", SAMPLE_FLAT)
    design.write_round("tasks", SAMPLE_PLAN | {"review": {"verdict": "good", "summary": "s", "decisions": [], "plan_faults": [], "fixed": [], "passes": 0}})
    path = write_page(design, "tasks")
    html, progress = path.read_text(), page_path(design, "progress").read_text()
    assert path.name == "task-breakdown.html" and path.parent == design.dir and page_path(design, "progress") == design.dir / "progress.html"
    for page in (html, progress):  # each opens from disk and asks nobody
        assert not re.search(r"<script[^>]*\ssrc=|<link[^>]*href=|https?://[a-z]|fetch\(|EventSource", page)
    data = data_of(html)
    assert data == data_of(progress)  # two pages of one plan
    assert data["mode"] == "waves" and data["plan"] == SAMPLE_PLAN["plan"] and data["coverage"] == SAMPLE_PLAN["coverage"] and data["note"] is None
    assert [w["status"] for w in data["status"]["waves"]] == ["pending"] * 4 and data["status"]["waves"][1]["parts"][0]["total"] == 2
    assert [r["kind"] for r in data["ledger"]] == ["test-recon", "test-recon", "note"] and all(r["ts"] for r in data["ledger"])
    assert {"id": "sec-token", "title": "One-time token", "zone": "sec", "zoneTitle": "Security", "status": "approved"} in data["decisions"]
    assert data["review"]["verdict"] == "good"
    assert data["links"] == {"tasks": "task-breakdown.html", "progress": "progress.html"}  # each names the other as the file beside it
    assert "<title>Team invitations by email — Task Breakdown</title>" in html and "<title>Team invitations by email — Progress</title>" in progress
    assert 'id="v-plan"' in html and 'id="v-coverage"' in html and 'id="v-progress"' not in html and 'id="v-progress"' in progress


def test_the_plans_files_are_the_wave_systems_own_and_sit_in_the_designs_plan_folder(design, tmp_path):
    design.write_round("tasks", SAMPLE_PLAN | {"review": None})
    write_plan(design, plan_files(design))
    folder = design.dir / "plan"
    assert sorted(p.name for p in folder.iterdir()) == ["coverage.json", "ledger.jsonl", "plan.json", "status.json"]
    assert json.loads((folder / "plan.json").read_text()) == SAMPLE_PLAN["plan"]  # the builder's plan, nothing added
    assert P.files_faults(folder / "plan.json", folder / "status.json", folder / "ledger.jsonl") == []
    assert json.loads((folder / "coverage.json").read_text()) == {"map": "notes", "mode": "waves", "coverage": SAMPLE_PLAN["coverage"]}
    assert not list(design.dir.rglob(".devflow-visual")) and not list(tmp_path.glob(".devflow-visual"))


def test_the_served_progress_is_read_from_the_designs_own_status_file_at_every_load(design):
    design.write_round("tasks", SAMPLE_PLAN | {"review": None})
    write_page(design, "tasks"), write_plan(design, plan_files(design))
    status_file = design.dir / "plan" / "status.json"
    status = json.loads(status_file.read_text())
    status["waves"][0].update(status="done")
    status["waves"][0]["parts"][0].update(status="done", done=2, tasks=[{"n": 1, "status": "done"}, {"n": 2, "status": "done"}])
    status_file.write_text(json.dumps(status))
    served = data_of(plan_page(design, "progress", live=True))
    assert served["status"]["waves"][0]["status"] == "done" and served["links"] == {"tasks": "tasks.html", "progress": "progress.html"}
    assert data_of(page_path(design, "progress").read_text())["status"]["waves"][0]["status"] == "pending"  # the saved file is the plan as accepted
    status_file.write_text("{ half a write")  # a file that cannot be read: the round's own fresh status, never an error
    assert data_of(plan_page(design, "progress", live=True))["status"]["waves"][0]["status"] == "pending"


def earlier_layout(root: Path, plan: dict, done: bool = False, mark: str | None = None) -> None:
    """A plan's files as an earlier version wrote them: `.devflow-visual/` with plan/ and progress/ inside."""
    status = P.fresh_status(plan)
    if done:
        status["waves"][0].update(status="done")
        status["waves"][0]["parts"][0].update(status="done", done=2, tasks=[{"n": 1, "status": "done"}, {"n": 2, "status": "done"}])
    for name, text in (("plan/plan.json", json.dumps(plan)), ("progress/status.json", json.dumps(status)), ("pipeline.json", '{"stage": "done"}'),
                       ("progress/ledger.jsonl", "".join(json.dumps(r) + "\n" for r in P.stamped(SAMPLE_PLAN["ledger"]))),
                       *([("design-companion.json", json.dumps({"design": mark}))] if mark else [])):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


def tree(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_a_design_accepted_by_an_earlier_version_still_opens_from_where_its_plan_is_and_nothing_is_written(design, tmp_path):
    design.write_round("tasks", SAMPLE_PLAN | {"review": None})
    earlier_layout(design.dir / ".devflow-visual", SAMPLE_PLAN["plan"], done=True)
    before = tree(tmp_path)
    for page in ("tasks", "progress"):
        data = data_of(plan_page(design, page, live=True))
        assert data["status"]["waves"][0]["status"] == "done" and data["note"] is None and data["plan"] == SAMPLE_PLAN["plan"]
    assert tree(tmp_path) == before
    # an earlier version could copy the plan into the project's own folder, marked with the design's name: its progress is there
    patched = json.loads(json.dumps(SAMPLE_PLAN["plan"]))
    patched["waves"][0]["name"] = "ground, patched"
    earlier_layout(tmp_path / ".devflow-visual", patched, mark="notes")
    data = data_of(plan_page(design, "tasks", live=True))
    assert data["plan"]["waves"][0]["name"] == "ground, patched" and data["status"]["waves"][0]["status"] == "pending"
    (tmp_path / ".devflow-visual" / "design-companion.json").write_text(json.dumps({"design": "another"}))  # not this design's: left alone
    before = tree(tmp_path)
    assert data_of(plan_page(design, "tasks", live=True))["plan"]["waves"][0]["name"] == "ground"
    assert tree(tmp_path) == before


def test_a_plan_with_script_tags_in_its_text_cannot_break_the_page(design):
    bad = json.loads(json.dumps(SAMPLE_PLAN).replace("Invites table", "</script><b>x {{data}} {{title}}"))
    design.write_round("tasks", bad)
    html = write_page(design, "tasks").read_text()
    assert "</script><b>x" not in html and data_of(html)["plan"]["waves"][0]["parts"][0]["tasks"][0]["task"] == "</script><b>x {{data}} {{title}}"


@pytest.mark.parametrize("mode", ["waves", "flat"])
def test_a_round_of_an_earlier_version_is_shown_as_far_as_it_goes_with_a_note(design, mode):
    design.write_round("map", VALID_MAP)
    design.write_round("tasks", old_breakdown(mode) | {"review": None})
    data = data_of(write_page(design, "tasks").read_text())
    assert "An earlier version" in data["note"] and data["mode"] == mode
    tasks = [t["task"] for w in data["plan"]["waves"] for p in w["parts"] for t in p["tasks"]]
    assert tasks == ["Read the file", "Skip bad rows"]
    by = {c["decision"]: c for c in data["coverage"]}
    assert by["api-format"]["extent"] == "full" and by["api-bad-rows"]["extent"] == "part" and len(by["api-bad-rows"]["tasks"]) == 2
    assert by["api-ui"] == {"decision": "api-ui", "extent": "none", "tasks": [], "why": "Prototype: nothing to build."}
    assert plan_files(design) is None  # nothing of it is the wave system's: no files are written for it


def test_a_round_that_is_no_plan_at_all_is_a_page_with_the_note_alone(design):
    design.write_round("tasks", {"tasks": [{"no": "id"}], "plan": "?"})
    data = data_of(write_page(design, "tasks").read_text())
    assert "An earlier version" in data["note"] and data["plan"]["waves"] == [] and data["coverage"] == []



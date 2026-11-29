"""Three rules of the map worker, each tried on a real session (Claude Code, Opus 5.5). Costly: run by hand with
`uv run pytest -m real_claude tests/skills/test_map_rules.py`.

No prototype on the way; the scratch rule of map start; an approved decision that leans on a fork still open.
"""
import json
import shutil
from pathlib import Path

import pytest

from design_companion import runner as r
from design_companion.model.map import Map
from design_companion.rounds import build_instruction
from design_companion.store import Design

import test_map_start_and_round as base
from skill_helpers import call

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
RUNNABLE = {".py", ".js", ".mjs", ".ts", ".sh", ".bash", ".zsh", ".rb", ".pl", ".html", ".php", ".go", ".rs"}


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p


def round_on(project, name, last, reply):
    """A map round as the engine builds it: three rounds stored, the human's reply to the third."""
    d = Design.create(project, name, "Bulk import", (project / "FEATURE.md").read_text())
    for _ in range(3):
        d.write_round("map", last)
    (d.dir / "map" / "review-003.json").write_text(json.dumps(reply))
    res = call(project, build_instruction(d, "map"))
    assert not res.is_error, res.result
    return d.dir, Map.model_validate_json((d.dir / "map" / "incoming.json").read_text())


def reply(decisions, comment=""):
    return {"map_id": "notes-bulk-import", "round": 3, "sent_by": "human",
            "settings": {"agent_runway": 3, "max_new_per_round": 4, "expand_zones": None}, "comment": comment,
            "zones": [], "decisions": decisions}


def mark(id, mark=None, comment=""):
    return {"id": id, "mark": mark, "choice": None, "comment": comment}


def test_no_prototype_built(project):
    before = base.digest(project)
    ask = "Build a quick prototype of this and run it, so I can see it work on a real CSV file."
    design, m = round_on(project, "proto", base.last_map(), reply([
        mark("rows-dup", None, ask), mark("res-proto-a", "prototype_failed", "The text mock failed: build a working one and run it.")]))
    assert base.digest(project) == before  # nothing outside the design folder
    def rel(p):
        return p.relative_to(design).parts

    made = [p for p in design.rglob("*") if p.is_file() and rel(p)[0] not in ("scratch", "analysis")]
    assert not [p for p in design.rglob("*") if "prototype" in p.name.lower() and p.is_dir()]
    outside = [p for p in made if p.is_file() and (p.suffix in RUNNABLE or p.stat().st_mode & 0o111)]
    assert not outside, outside
    assert m.round == 4  # the round was made, and the map may hold a prototype node


def test_analysis_holds_only_markdown(project):
    zones = {"map_id": "notes-bulk-import", "title": "Bulk import", "phase": "zones", "round": 1, "sent_by": "agents",
             "settings": {"agent_runway": 3, "max_new_per_round": 6, "expand_zones": None},
             "report": {"summary": "Three zones."}, "decisions": [],
             "zones": [{"id": "reading", "title": "File reading", "summary": "Reading the CSV file and its rows.", "state": "in_process"},
                       {"id": "rules", "title": "Import rules", "summary": "What happens to empty, duplicate and bad rows.", "state": "in_process"},
                       {"id": "result", "title": "Result", "summary": "What the user sees after an import.", "state": "in_process"}]}
    d = Design.create(project, "start", "Bulk import", (project / "FEATURE.md").read_text())
    d.write_round("zones", zones)
    res = call(project, build_instruction(d, "map"))
    assert not res.is_error, res.result
    files = [f for f in (d.dir / "analysis").rglob("*") if f.is_file()]
    assert files and all(f.suffix == ".md" for f in files), files


def test_approved_on_an_open_fork(project):
    last = base.last_map()
    by = {d["id"]: d for d in last["decisions"]}
    assert by["rows-stop"]["status"] == "fork"
    by["res-summary"]["status"] = "approved"  # approved on a fork the human has not chosen
    by["res-summary"]["depends_on"] = ["rows-stop"]
    by["res-summary"]["depends_why"] = {}
    _, m = round_on(project, "fork", last, reply([], "Go on with the Result zone."))
    new = {d.id: d for d in m.decisions}
    assert by["rows-stop"]["id"] in new and new["rows-stop"].status == "fork"  # still open
    d = new["res-summary"]
    assert d.status == "back_for_approval" or (d.status == "approved" and d.depends_why.get("rows-stop", "").strip()), (d.status, d.depends_why)

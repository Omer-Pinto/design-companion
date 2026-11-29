"""The reviewer, and the builder answering a verdict, on real Claude Code (Opus 5.5). Costly: run by hand with
`uv run pytest -m real_claude tests/skills/test_task_review.py`.

The reviewer's instruction is the engine's own (`reviewer_instruction`). The plans are written by hand too, so that the faults in them are known.
"""
import json
import shutil
import threading
from pathlib import Path

import pytest

from design_companion.rounds import build_instruction, reviewer_instruction

from skill_helpers import accepted_map, call, new_design, write_review

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
def task(id, title, target, files, covers, waits_on=()):
    return {"id": id, "title": title, "summary": title, "target": target, "files": files, "place": None,
            "covers": [{"decision": d, "extent": e} for d, e in covers], "waits_on": list(waits_on)}


def clean_plan():
    return {"mode": "flat", "plan": None, "uncovered": [], "tasks": [
        task("T1", "Read the CSV file", "notes/service.py gets import_csv(path), which reads a CSV file with the columns title and body and gives back its rows.",
             ["notes/service.py"], [("import-csv", "full")]),
        task("T2", "Skip empty and existing titles", "import_csv in notes/service.py skips a row whose title is empty and a row whose title already exists, and records each skipped row with its reason.",
             ["notes/service.py"], [("import-empty-title", "full"), ("import-dup-title", "full")]),
        task("T3", "A bad row never stops the import", "import_csv in notes/service.py catches the error of each row, records it as skipped, and adds every other row.",
             ["notes/service.py"], [("import-bad-row", "full")]),
        task("T4", "Print the report", "notes/cli.py prints how many rows were added and how many were skipped, then one line per skipped row with its reason.",
             ["notes/cli.py"], [("import-report", "full")]),
        task("T5", "The import command", "notes/cli.py gets the command `import <file.csv>`, which calls import_csv and prints its report.",
             ["notes/cli.py"], [("import-cli", "full")]),
    ]}


def faulty_plan():
    """Two planted faults: no task covers import-cli (and `uncovered` is silent), and T4 is claimed full for import-report though it does only part."""
    p = clean_plan()
    p["tasks"] = [t for t in p["tasks"] if t["id"] != "T5"]
    t4 = next(t for t in p["tasks"] if t["id"] == "T4")
    t4["title"] = "Print the added count"
    t4["target"] = "notes/cli.py prints one line with the number of rows that were added. Nothing else is printed."
    return p


def review_of(project, name, plan):
    d = new_design(project, name)
    plan_path = d.dir / "tasks" / "incoming.json"
    plan_path.parent.mkdir(exist_ok=True)
    plan_path.write_text(json.dumps(plan))
    verdict_path = d.dir / "tasks" / "verdict.json"
    res = call(project, reviewer_instruction(d, plan_path, None))
    assert not res.is_error, res.result
    assert verdict_path.exists(), "no verdict file"
    return json.loads(verdict_path.read_text())


def check_shape(v, ids):
    assert v["verdict"] in ("good", "fix") and v["summary"].strip()
    assert [x["decision"] for x in v["decisions"]] and sorted(x["decision"] for x in v["decisions"]) == sorted(ids)
    for x in v["decisions"]:
        assert x["claimed"] in ("full", "part", "none") and x["found"] in ("full", "part", "none") and isinstance(x["note"], str)
    for f in v["plan_faults"]:
        assert f["where"] and f["fault"] and f["fix"]
    assert v["fixed"] == []  # the first pass


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p


def test_reviewer(project):
    ids = [d["id"] for d in accepted_map()["decisions"] if d["status"] != "rejected"]
    out = {}
    threads = [threading.Thread(target=lambda n=n, p=p: out.__setitem__(n, review_of(project, n, p)))
               for n, p in (("faulty", faulty_plan()), ("clean", clean_plan()))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert set(out) == {"faulty", "clean"}, "a review call failed"

    bad = out["faulty"]
    check_shape(bad, ids)
    assert bad["verdict"] == "fix"
    by = {x["decision"]: x for x in bad["decisions"]}
    assert (by["import-cli"]["claimed"], by["import-cli"]["found"]) == ("none", "none")
    assert (by["import-report"]["claimed"], by["import-report"]["found"]) == ("full", "part")
    assert by["import-cli"]["note"].strip() and by["import-report"]["note"].strip()

    check_shape(out["clean"], ids)  # whether it is "good" is a judgement; the shape is not


def test_builder_answers_a_verdict(project):
    d = new_design(project, "answer")
    plan = faulty_plan()
    d.write_round("tasks", plan)
    verdict = {"verdict": "fix", "summary": "One decision has no task and one is only partly built.",
               "decisions": [
                   {"decision": "import-cli", "claimed": "none", "found": "none", "note": "No task adds the `import <file.csv>` command. Add one."},
                   {"decision": "import-report", "claimed": "full", "found": "part",
                    "note": "T4 prints only the added count. The decision also asks for the skipped count and the reason of each skipped row."}],
               "plan_faults": [], "fixed": []}
    vpath = d.dir / "tasks" / "verdict.json"
    vpath.write_text(json.dumps(verdict))
    r = write_review(d.dir / "tasks" / "notes.json", "flat", "")
    res = call(project, build_instruction(d, "tasks", review=r) + f"\nVerdict: {vpath}")
    assert not res.is_error, res.result
    new = json.loads((d.dir / "tasks" / "incoming.json").read_text())

    ids = {x["id"] for x in accepted_map()["decisions"]}
    assert all(c["decision"] in ids for t in new["tasks"] for c in t["covers"])
    assert any(c["decision"] == "import-cli" for t in new["tasks"] for c in t["covers"])
    assert not any(u["decision"] == "import-cli" for u in new["uncovered"])
    old = {t["id"]: t for t in plan["tasks"]}
    new_by = {t["id"]: t for t in new["tasks"]}
    for i in ("T1", "T2", "T3"):  # the verdict did not name them
        assert new_by[i] == old[i], i

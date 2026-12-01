"""The reviewer, and the builder answering a verdict, on real Claude Code (Opus 5.5). Costly: run by hand with
`uv run pytest -m real_claude tests/skills/test_task_review.py`.

The reviewer's instruction is the engine's own (`reviewer_instruction`). The plans are written by hand, so that the faults in them are known.
"""
import json
import os
import shutil
import threading
from pathlib import Path

import pytest

from design_companion.model import plan as P
from design_companion.rounds import build_instruction, reviewer_instruction

from skill_helpers import accepted_map, build_tasks, call, hand_in, new_design, write_review

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
KEEP = os.environ.get("DC_KEEP")

READ = ("Read the CSV file", "notes/service.py gets import_csv(path), which reads a CSV file with the columns title and body and gives back its rows.", [("import-csv", "full")])
SKIP = ("Skip empty and existing titles", "import_csv in notes/service.py skips a row whose title is empty and a row whose title already exists, and records each skipped row with its reason.",
        [("import-empty-title", "full"), ("import-dup-title", "full")])
BAD = ("A bad row never stops the import", "import_csv in notes/service.py catches the error of each row, records it as skipped, and adds every other row.", [("import-bad-row", "full")])
REPORT = ("Print the report", "notes/cli.py prints how many rows were added and how many were skipped, then one line per skipped row with its reason.", [("import-report", "full")])
CMD = ("The import command", "notes/cli.py gets the command `import <file.csv>`, which calls import_csv and prints its report.", [("import-cli", "full")])


def clean_plan():
    """A flat list that builds every decision: tasks 1 to 3 in the service, 4 and 5 in the command line, one test at the end."""
    return hand_in([("1", [("1A", "notes/service.py, notes/cli.py", [READ, SKIP, BAD, REPORT, CMD])])], mode="flat")


def faulty_plan():
    """Two planted faults, both claimed `full`: no task adds the import command (the coverage points at the report task), and the
    report task prints only the added count."""
    thin = ("Print the added count", "notes/cli.py prints one line with the number of rows that were added. Nothing else is printed.", [("import-report", "full")])
    return hand_in([("1", [("1A", "notes/service.py, notes/cli.py", [READ, SKIP, BAD, thin])])], mode="flat",
                   claims={"import-cli": ("full", [("1", "1A", 4, "full")], "")})


def review_of(project, name, plan):
    d = new_design(project, name)
    plan_path = d.dir / "tasks" / "incoming.json"
    plan_path.parent.mkdir(exist_ok=True)
    plan_path.write_text(json.dumps(plan))
    verdict_path = d.dir / "tasks" / "verdict.json"
    res = call(project, reviewer_instruction(d, plan_path, None))
    assert not res.is_error, res.result
    assert verdict_path.exists(), "no verdict file"
    if KEEP:
        Path(KEEP).mkdir(parents=True, exist_ok=True)
        shutil.copy(verdict_path, Path(KEEP) / f"verdict-{name}.json")
    return verdict_path.read_bytes()


def check_shape(raw: bytes) -> dict:
    """Short and structured, as the engine holds it: the class, the lengths, real decisions, and only what is not whole."""
    assert P.verdict_faults(raw, accepted_map()) == []
    v = json.loads(raw)
    assert v["fixed"] == []  # the first pass
    return v


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p


def test_reviewer(project):
    assert P.hand_in_faults(clean_plan(), accepted_map()) == [] and P.hand_in_faults(faulty_plan(), accepted_map()) == []  # the faults are of judgement, not of shape
    out = {}
    threads = [threading.Thread(target=lambda n=n, p=p: out.__setitem__(n, review_of(project, n, p)))
               for n, p in (("faulty", faulty_plan()), ("clean", clean_plan()))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert set(out) == {"faulty", "clean"}, "a review call failed"

    bad = check_shape(out["faulty"])
    assert bad["verdict"] == "fix"
    by = {x["decision"]: x for x in bad["decisions"]}
    assert by["import-cli"]["claimed"] == "full" and by["import-cli"]["found"] in ("none", "part")
    assert (by["import-report"]["claimed"], by["import-report"]["found"]) == ("full", "part")
    assert by["import-cli"]["note"].strip() and by["import-report"]["note"].strip()

    check_shape(out["clean"])  # whether it is "good" is a judgement; the shape and the lengths are not


def test_builder_answers_a_verdict(project):
    d = new_design(project, "answer")
    plan = faulty_plan()
    d.write_round("tasks", plan | {"review": None})
    verdict = {"verdict": "fix", "summary": "One decision has no task and one is only partly built.",
               "decisions": [
                   {"decision": "import-cli", "claimed": "full", "found": "none", "note": "No task adds the `import <file.csv>` command."},
                   {"decision": "import-report", "claimed": "full", "found": "part", "note": "Task 4 prints only the added count: no skipped count, no reasons."}],
               "plan_faults": [], "fixed": []}
    assert P.verdict_faults(json.dumps(verdict).encode(), accepted_map()) == []
    vpath = d.dir / "tasks" / "verdict.json"
    vpath.write_text(json.dumps(verdict))
    r = write_review(d.dir / "tasks" / "notes.json", "flat", "")
    res = call(project, build_instruction(d, "tasks", review=r) + f"\nVerdict: {vpath}")
    assert not res.is_error, res.result
    new = json.loads((d.dir / "tasks" / "incoming.json").read_text())
    if KEEP:
        (Path(KEEP) / "answer-to-verdict.json").write_text(json.dumps(new, indent=1))

    assert new["mode"] == "flat" and P.hand_in_faults(new, accepted_map()) == []
    cells = {t["task"]: t for _, _, t in build_tasks(new)}
    by = {c["decision"]: c for c in new["coverage"]}
    assert by["import-cli"]["tasks"] and len(cells) > len(build_tasks(plan))  # a task for the command now exists
    for cell, target, _ in (READ, SKIP, BAD):  # the verdict did not name them: the same words
        assert cells[cell]["target"] == target, cell

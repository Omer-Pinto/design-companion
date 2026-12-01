"""Wave-correctness on real Claude Code (Opus 5.5): the reviewer finds planted wave faults and a comment not carried out, and the
builder keeps the wave rules when a verdict adds a task. Costly: run by hand with
`uv run pytest -m real_claude tests/skills/test_task_waves.py`. Assertions are on files and structure, never on wording."""
import json
import os
import shutil
import threading
from pathlib import Path

import pytest

from design_companion.model import plan as P
from design_companion.rounds import build_instruction, reviewer_instruction

from skill_helpers import accepted_map, build_tasks, call, hand_in, new_design, write_review
from test_task_review import clean_plan

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
KEEP = os.environ.get("DC_KEEP")
SERVICE, CLI = "notes/service.py", "notes/cli.py"

READ = ("Read the CSV file", "notes/service.py gets import_csv(path), which reads a CSV file with the columns title and body and returns a dict with the lists added and skipped.",
        [("import-csv", "full")])
SKIP = ("Skip bad rows", "import_csv in notes/service.py skips a row with an empty title or an existing title or an error, and records each skipped row with its reason.",
        [("import-empty-title", "full"), ("import-dup-title", "full"), ("import-bad-row", "full")])
REPORT = ("Print the report", "notes/cli.py prints how many rows were added and skipped, then one line per skipped row with its reason.", [("import-report", "full")])
CMD = ("The import command", "notes/cli.py gets the command `import <file.csv>`, which calls import_csv from notes/service.py and prints its report.", [("import-cli", "full")])


def side_part_fault():
    """The import command (part 1B) calls import_csv, which part 1A builds in the same wave."""
    return hand_in([("1", [("1A", SERVICE, [READ]), ("1B", CLI, [CMD])]), ("2", [("2A", SERVICE, [SKIP])]), ("3", [("3A", CLI, [REPORT])])])


def same_file_fault():
    """Wave 2: parts 2A and 2B both change notes/service.py. Nothing leans on a side part."""
    collect = ("Collect the report data", "notes/service.py gets format_report(result), which turns the dict of import_csv into the report lines: the counts, then a line per skipped row with its reason.",
               [("import-report", "full")])
    return hand_in([("1", [("1A", SERVICE, [READ])]), ("2", [("2A", SERVICE, [SKIP]), ("2B", SERVICE, [collect])]), ("3", [("3A", CLI, [CMD])])])


def good_waves():
    return hand_in([("1", [("1A", SERVICE, [READ])]), ("2", [("2A", SERVICE, [SKIP]), ("2B", CLI, [CMD])]), ("3", [("3A", CLI, [REPORT])])])


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p


def review(project, name, plan, comment=None, before=None):
    """One reviewer pass as the engine makes it. `before` is the stored last good round (Plan before)."""
    d = new_design(project, name)
    if before:
        d.write_round("tasks", before | {"review": None})
    plan_path = d.dir / "tasks" / "incoming.json"
    plan_path.parent.mkdir(exist_ok=True)
    plan_path.write_text(json.dumps(plan))
    rev = write_review(d.dir / "tasks" / "notes.json", plan["mode"], comment) if comment else None
    res = call(project, reviewer_instruction(d, plan_path, None, rev))
    assert not res.is_error, res.result
    raw = (d.dir / "tasks" / "verdict.json").read_bytes()
    if KEEP:
        Path(KEEP).mkdir(parents=True, exist_ok=True)
        (Path(KEEP) / f"verdict-{name}.json").write_bytes(raw)
    assert P.verdict_faults(raw, accepted_map()) == []  # short and structured, also when it lists faults
    return json.loads(raw)


def names(v, *words):
    return [f for f in v["plan_faults"] if any(w in " ".join((f["where"], f["fault"], f["fix"])).lower() for w in words)]


def test_reviewer_wave_faults(project):
    out = {}
    runs = {"side": side_part_fault(), "file": same_file_fault()}
    assert all(P.hand_in_faults(p, accepted_map()) == [] for p in runs.values())  # faults no program sees
    threads = [threading.Thread(target=lambda n=n, p=p: out.__setitem__(n, review(project, n, p))) for n, p in runs.items()]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert set(out) == set(runs), "a review call failed"
    assert out["side"]["verdict"] == "fix" and names(out["side"], "1b"), out["side"]["plan_faults"]
    assert out["file"]["verdict"] == "fix" and names(out["file"], "2a", "2b"), out["file"]["plan_faults"]


def test_reviewer_missed_comment(project):
    plan = clean_plan()
    v = review(project, "missed", plan, "Split task 1 into two tasks, each with a part of its work.", before=plan)
    assert v["verdict"] == "fix" and names(v, "comment", "task 1", "split"), v["plan_faults"]


def test_builder_keeps_waves_under_a_fix(project):
    d = new_design(project, "fixwave")
    plan = good_waves()
    d.write_round("tasks", plan | {"review": None})
    verdict = {"verdict": "fix", "summary": "One piece of work is missing.", "decisions": [], "fixed": [],
               "plan_faults": [{"where": "1A task 1", "fault": "Nothing refuses a file that lacks the title or body column.",
                                "fix": "Add a task: import_csv raises a clear error for such a file."}]}
    assert P.verdict_faults(json.dumps(verdict).encode(), accepted_map()) == []
    vpath = d.dir / "tasks" / "verdict.json"
    vpath.write_text(json.dumps(verdict))
    r = write_review(d.dir / "tasks" / "notes.json", "waves", "")
    res = call(project, build_instruction(d, "tasks", review=r) + f"\nVerdict: {vpath}")
    assert not res.is_error, res.result
    new = json.loads((d.dir / "tasks" / "incoming.json").read_text())
    if KEEP:
        (Path(KEEP) / "fix-keeps-waves.json").write_text(json.dumps(new, indent=1))

    assert new["mode"] == "waves" and P.hand_in_faults(new, accepted_map()) == []
    old = {t["task"] for _, _, t in build_tasks(plan)}
    added = [(w, p) for w, p, t in build_tasks(new) if t["task"] not in old]
    assert added, "no new task"
    # the new work changes import_csv, which 1A task 1 builds: it sits in that part, or in a later wave
    assert all((w, p) == ("1", "1A") or float(w) > 1 for w, p in added), added
    for w in new["plan"]["waves"]:  # file isolation still holds: one part of a wave owns the service
        assert sum(SERVICE in p["scope"] for p in w["parts"]) <= 1, [(p["id"], p["scope"]) for p in w["parts"]]
    kept = {t["task"]: t["target"] for _, _, t in build_tasks(new)}
    for cell, target, _ in (SKIP, CMD, REPORT):  # the verdict did not name them
        assert kept.get(cell) == target, cell

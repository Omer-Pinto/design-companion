"""Wave-correctness on real Claude Code (Opus 5.5): the reviewer finds planted wave faults and a comment not carried out, and the
builder keeps the wave rules when a verdict adds a task. Costly: run by hand with
`uv run pytest -m real_claude tests/skills/test_task_waves.py`. Assertions are on files and structure, never on wording."""
import json
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from design_companion.rounds import build_instruction, reviewer_instruction

from skill_helpers import accepted_map, call, new_design, write_review
from test_task_review import clean_plan, task

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
VALIDATOR = Path.home() / ".claude/skills/devflow-visual-state-writer/validate.js"


def waves_plan(layout):
    """layout: [(wave id, [(part id, [(task id, title, target, files, covers, waits_on)])])]. Gives the hand-in object."""
    tasks, waves = [], []
    for wid, parts in layout:
        ps = []
        for pid, ts in parts:
            pts = []
            for n, (tid, title, target, files, covers, waits) in enumerate(ts, 1):
                t = task(tid, title, target, files, covers, waits)
                t["place"] = {"wave": wid, "part": pid, "n": n}
                tasks.append(t)
                pts.append({"n": n, "pv": f"{title} works.", "task": title, "target": target,
                            "notes": ", ".join(d for d, _ in covers), "test": False})
            ps.append({"id": pid, "name": pid, "type": "general-purpose", "scope": ", ".join(sorted({f for t in ts for f in t[3]})), "tasks": pts})
        waves.append({"id": wid, "name": f"Wave {wid}", "gives": "x", "decides": "x", "leavesOpen": "nothing", "afterWave": "run the tests", "parts": ps})
    plan = {"project": "notes", "branch": None, "created": "2026-01-01", "inputs": "accepted map bulk-import round 3",
            "guidingPrinciple": "Existing commands keep working.", "waves": waves}
    return {"mode": "waves", "plan": plan, "uncovered": [], "tasks": tasks}


READ = ("T1", "Read the CSV file", "notes/service.py gets import_csv(path), which reads a CSV file with the columns title and body and returns a dict with the lists added and skipped.",
        ["notes/service.py"], [("import-csv", "full")], [])
SKIP = ("T2", "Skip bad rows", "import_csv in notes/service.py skips a row with an empty title or an existing title or an error, and records each skipped row with its reason.",
        ["notes/service.py"], [("import-empty-title", "full"), ("import-dup-title", "full"), ("import-bad-row", "full")], [])
REPORT = ("T3", "Print the report", "notes/cli.py prints how many rows were added and skipped, then one line per skipped row with its reason.",
          ["notes/cli.py"], [("import-report", "full")], [])
CMD = ("T4", "The import command", "notes/cli.py gets the command `import <file.csv>`, which calls import_csv from notes/service.py and prints its report.",
       ["notes/cli.py"], [("import-cli", "full")], [])


def side_part_fault():
    """T4 (part 1B) calls import_csv, which T1 (part 1A) builds in the same wave, and its waits_on names the decision of T1."""
    t4 = CMD[:5] + (["import-csv"],)
    return waves_plan([("1", [("1A", [READ]), ("1B", [t4])]), ("2", [("2A", [SKIP]), ("2B", [REPORT])])])


def same_file_fault():
    """Wave 2: T2 and T5 are in two parts and both change notes/service.py. Nothing leans on a side part."""
    t5 = ("T5", "Collect the report data", "notes/service.py gets format_report(result), which turns the dict of import_csv into the report lines: the counts, then a line per skipped row with its reason.",
          ["notes/service.py"], [("import-report", "full")], [])
    return waves_plan([("1", [("1A", [READ])]), ("2", [("2A", [SKIP]), ("2B", [t5])]), ("3", [("3A", [CMD])])])


def good_waves():
    return waves_plan([("1", [("1A", [READ])]), ("2", [("2A", [SKIP]), ("2B", [CMD])]), ("3", [("3A", [REPORT])])])


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p


def review(project, name, plan, comment=None, before=None):
    """One reviewer pass as the engine makes it. `before` is the stored last good round (Plan before)."""
    d = new_design(project, name)
    if before:
        d.write_round("tasks", before)
    plan_path = d.dir / "tasks" / "incoming.json"
    plan_path.parent.mkdir(exist_ok=True)
    plan_path.write_text(json.dumps(plan))
    rev = write_review(d.dir / "tasks" / "notes.json", plan["mode"], comment) if comment else None
    res = call(project, reviewer_instruction(d, plan_path, None, rev))
    assert not res.is_error, res.result
    v = json.loads((d.dir / "tasks" / "verdict.json").read_text())
    assert v["verdict"] in ("good", "fix") and all(f["where"] and f["fault"] and f["fix"] for f in v["plan_faults"])
    return v


def names(v, *words):
    return [f for f in v["plan_faults"] if any(w in (f["where"] + " " + f["fault"]).lower() for w in words)]


def test_reviewer_wave_faults(project):
    out = {}
    runs = {"side": side_part_fault(), "file": same_file_fault()}
    threads = [threading.Thread(target=lambda n=n, p=p: out.__setitem__(n, review(project, n, p))) for n, p in runs.items()]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert set(out) == set(runs), "a review call failed"
    assert out["side"]["verdict"] == "fix" and names(out["side"], "t4"), out["side"]["plan_faults"]
    assert out["file"]["verdict"] == "fix" and names(out["file"], "t5", "t2", "2a", "2b"), out["file"]["plan_faults"]


def test_reviewer_missed_comment(project):
    plan = clean_plan()
    v = review(project, "missed", plan, "Split task T1 into two tasks, each with a part of its work.", before=plan)
    assert v["verdict"] == "fix" and names(v, "comment", "t1", "split"), v["plan_faults"]


def test_builder_keeps_waves_under_a_fix(project, tmp_path):
    d = new_design(project, "fixwave")
    plan = good_waves()
    d.write_round("tasks", plan)
    verdict = {"verdict": "fix", "summary": "One piece of work is missing.", "decisions": [], "fixed": [],
               "plan_faults": [{"where": "T1", "fault": "No task tests that import_csv reads a CSV file as import-csv asks. Such a test needs import_csv, which T1 builds.",
                                "fix": "Add one task that adds a test of import_csv reading a small CSV file in tests/test_import_csv.py."}]}
    vpath = d.dir / "tasks" / "verdict.json"
    vpath.write_text(json.dumps(verdict))
    r = write_review(d.dir / "tasks" / "notes.json", "waves", "")
    res = call(project, build_instruction(d, "tasks", review=r) + f"\nVerdict: {vpath}")
    assert not res.is_error, res.result
    new = json.loads((d.dir / "tasks" / "incoming.json").read_text())

    state = tmp_path / "state" / "plan"
    state.mkdir(parents=True)
    (state / "plan.json").write_text(json.dumps(new["plan"]))
    if shutil.which("node") and VALIDATOR.exists():
        v = subprocess.run(["node", str(VALIDATOR), str(tmp_path / "state")], capture_output=True, text=True)
        assert v.returncode == 0, v.stderr

    by = {t["id"]: t for t in new["tasks"]}
    old = {t["id"] for t in plan["tasks"]}
    added = [t for t in new["tasks"] if t["id"] not in old]
    assert added, "no new task"

    def ok(t, other):  # t needs other: a later wave, or the same part
        a, b = t["place"], other["place"]
        return int(a["wave"]) > int(b["wave"]) or (a["wave"] == b["wave"] and a["part"] == b["part"])

    assert all(ok(t, by["T1"]) for t in added), [t["place"] for t in added]
    owner = lambda dec: [t for t in new["tasks"] if any(c["decision"] == dec for c in t["covers"])]
    for t in new["tasks"]:
        for dec in t["waits_on"]:
            assert all(ok(t, o) for o in owner(dec) if o is not t), (t["id"], dec)

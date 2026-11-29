import json
import shutil
import subprocess
from pathlib import Path

import pytest

from design_companion import rounds, runner
from design_companion.rounds import build_instruction

from skill_helpers import accepted_map, call, new_design, write_review

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
VALIDATOR = Path.home() / ".claude/skills/devflow-visual-state-writer/validate.js"


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    p = tmp_path_factory.mktemp("tasks") / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p, new_design(p, "bulk")


def hand_in(design):
    f = design / "tasks" / "incoming.json"
    assert f.exists(), "no hand-in file"
    data = json.loads(f.read_text())
    f.unlink()  # so the next round must write its own
    return data


def covered(task):
    return {c["decision"] for c in task["covers"]}


def check_tasks(data, ids):
    assert data["tasks"]
    for t in data["tasks"]:
        assert t["covers"], t["id"]
        for c in t["covers"]:
            assert c["decision"] in ids and c["extent"] in ("full", "part")
    assert all(u["decision"] in ids for u in data["uncovered"])
    names = [t["id"] for t in data["tasks"]]
    assert len(names) == len(set(names))


def test_waves_review_and_flat(setup, tmp_path):
    p, d = setup
    design = d.dir
    ids = {d["id"] for d in accepted_map()["decisions"]}

    # round 1, waves
    r1 = write_review(design / "tasks" / "first-notes.json", "waves", "")  # the first round's mode comes from this file
    a = call(p, build_instruction(d, "tasks", review=r1))
    assert not a.is_error, a.result
    one = hand_in(design)
    assert one["mode"] == "waves"
    check_tasks(one, ids)
    assert all(t["place"] for t in one["tasks"])
    plan_dir = tmp_path / "state" / "plan"
    plan_dir.mkdir(parents=True)
    (plan_dir / "plan.json").write_text(json.dumps(one["plan"]))
    if shutil.which("node") and VALIDATOR.exists():
        v = subprocess.run(["node", str(VALIDATOR), str(tmp_path / "state")], capture_output=True, text=True)
        assert v.returncode == 0, v.stderr
    plan_tasks = {(w["id"], pt["id"], t["n"]) for w in one["plan"]["waves"] for pt in w["parts"] for t in pt["tasks"]}
    assert plan_tasks == {(t["place"]["wave"], t["place"]["part"], t["place"]["n"]) for t in one["tasks"]}

    # round 2, a comment on one task
    # a task that builds the rule, not one of the test tasks: splitting a test task is a different ask
    target = next(t for t in one["tasks"] if "import-empty-title" in covered(t) and "test" not in t["title"].lower())
    d.write_round("tasks", one)
    d.update_state(step="tasks")  # the product's own flow: builder with the comment, the reviewer, the builder again on "fix"
    rounds._set(d, "tasks", session_id=a.session_id)
    write_review(design / "tasks" / "review-001.json", "waves",
                 f"Task {target['id']} ({target['title']}): split it into two tasks, each with a "
                 "part of its work. Leave everything else as it is.")
    assert rounds.run_round(p, "bulk", "tasks", model=runner.OPUS) == 2
    two = d.read_round("tasks", 2)
    print("REVIEW PASSES:", two["review"] and two["review"]["passes"], "VERDICT:", two["review"] and two["review"]["verdict"])
    check_tasks(two, ids)
    assert len(two["tasks"]) > len(one["tasks"])
    assert sum("import-empty-title" in covered(t) for t in two["tasks"]) >= 2
    kept = [t for t in one["tasks"] if t["id"] != target["id"]]
    same = {t["id"] for t in two["tasks"]}
    assert sum(t["id"] in same for t in kept) >= len(kept) // 2, "uncommented tasks should mostly stay"

    # a fresh session, flat
    d2 = new_design(p, "flat")
    r3 = write_review(d2.dir / "tasks" / "first-notes.json", "flat", "")
    c = call(p, build_instruction(d2, "tasks", review=r3))
    assert not c.is_error, c.result
    flat = hand_in(d2.dir)
    assert flat["mode"] == "flat" and flat["plan"] is None
    check_tasks(flat, ids)
    assert all(t["place"] is None for t in flat["tasks"])

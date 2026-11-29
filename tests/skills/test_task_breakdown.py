import json
import shutil
import subprocess
from pathlib import Path

import pytest

from design_companion import runner as r

from tasks_helpers import accepted_map, instruction, write_review

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
VALIDATOR = Path.home() / ".claude/skills/devflow-visual-state-writer/validate.js"


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    p = tmp_path_factory.mktemp("tasks") / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    design = p / r.DESIGN_DIR / "bulk"
    (design / "tasks").mkdir(parents=True)
    (design / "map").mkdir()
    accepted = design / "map" / "accepted.json"
    accepted.write_text(json.dumps(accepted_map()))
    return p, design, accepted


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
    p, design, accepted = setup
    ids = {d["id"] for d in accepted_map()["decisions"]}

    # round 1, waves
    r1 = write_review(design / "tasks" / "review-0.json", "waves", "")
    a = r.start(p, instruction(p, design, 1, accepted, None, r1), model=r.OPUS)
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
    target = next(t for t in one["tasks"] if "import-empty-title" in covered(t))
    last = design / "tasks" / "round-1.json"
    last.write_text(json.dumps(one))
    r2 = write_review(design / "tasks" / "review-1.json", "waves",
                      f"Task {target['id']} ({target['title']}): split it into two tasks, one for the rule itself "
                      "and one for its own tests. Leave everything else as it is.")
    b = r.continue_session(p, a.session_id, instruction(p, design, 2, accepted, last, r2), model=r.OPUS)
    assert not b.is_error, b.result
    two = hand_in(design)
    check_tasks(two, ids)
    assert len(two["tasks"]) > len(one["tasks"])
    assert sum("import-empty-title" in covered(t) for t in two["tasks"]) >= 2
    kept = [t for t in one["tasks"] if t["id"] != target["id"]]
    same = {t["id"] for t in two["tasks"]}
    assert sum(t["id"] in same for t in kept) >= len(kept) // 2, "uncommented tasks should mostly stay"

    # a fresh session, flat
    r3 = write_review(design / "tasks" / "review-f.json", "flat", "")
    c = r.start(p, instruction(p, design, 1, accepted, None, r3), model=r.OPUS)
    assert not c.is_error, c.result
    flat = hand_in(design)
    assert flat["mode"] == "flat" and flat["plan"] is None
    check_tasks(flat, ids)
    assert all(t["place"] is None for t in flat["tasks"])

"""The builder on real Claude Code (Opus 5.5): the wave planner fed by the map. Costly: run by hand with
`uv run pytest -m real_claude tests/skills/test_task_breakdown.py`.

What is asserted is what the engine and the wave system hold a plan to, never its wording: the check of a tasks hand-in
(the wave system's validator, every decision accounted for), the real validate.js when it is installed, the flat list,
and the verdict's limits. Each plan and verdict is saved for reading.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from design_companion import rounds, runner
from design_companion.model import plan as P
from design_companion.rounds import build_instruction
from design_companion.store.results import page_path, plan_files, write_page, write_plan

from skill_helpers import accepted_map, build_tasks, call, new_design, write_review

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"
VALIDATOR = Path.home() / ".claude/skills/devflow-visual-state-writer/validate.js"
KEEP = os.environ.get("DC_KEEP")  # a folder to save what the real sessions wrote, to read and to render


def keep(name: str, content) -> None:
    if not KEEP:
        return
    Path(KEEP).mkdir(parents=True, exist_ok=True)
    (Path(KEEP) / name).write_text(content if isinstance(content, str) else json.dumps(content, indent=1))


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    p = tmp_path_factory.mktemp("tasks") / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    return p, new_design(p, "bulk")


def taken(design: Path) -> dict:
    f = design / "tasks" / "incoming.json"
    assert f.exists(), "no hand-in file"
    data = json.loads(f.read_text())
    f.unlink()  # so the next round must write its own
    return data


def sound(h: dict, mode: str) -> None:
    """What every plan must be, whoever wrote it."""
    assert h["mode"] == mode
    assert P.hand_in_faults(h, accepted_map()) == []
    by = {c["decision"]: c for c in h["coverage"]}
    assert set(by) == {d["id"] for d in accepted_map()["decisions"]}  # every decision is accounted for, each once
    assert all(c["extent"] in ("full", "part") and c["tasks"] for c in by.values()), "every decision of this map is approved and small: each is built"
    tests = [t for w in h["plan"]["waves"] for p in w["parts"] for t in p["tasks"] if t.get("test")]
    assert tests and all("technique" in t["target"].lower() for t in tests), "the test plan is patched in, each test with its technique"
    assert any(r["kind"] in ("test-recon", "note") for r in h["ledger"]), "the cross-part verdict is written down"


def test_waves_review_and_flat(setup, tmp_path):
    p, d = setup
    design = d.dir

    # round 1, waves
    r1 = write_review(design / "tasks" / "first-notes.json", "waves", "")  # the first round's mode comes from this file
    a = call(p, build_instruction(d, "tasks", review=r1))
    assert not a.is_error, a.result
    one = taken(design)
    keep("waves-round-1.json", one)
    sound(one, "waves")
    assert all(w["afterWave"] and w["gives"] and w["decides"] for w in one["plan"]["waves"])
    d.write_round("tasks", one | {"review": None})
    d.update_state(step="tasks")
    rounds._set(d, "tasks", session_id=a.session_id)
    keep("waves-round-1.html", write_page(d, "tasks").read_text())
    keep("waves-round-1-progress.html", page_path(d, "progress").read_text())
    write_plan(d, plan_files(d))  # the plan's files, written as on Accept
    files = d.dir / "plan"
    assert P.files_faults(files / "plan.json", files / "status.json", files / "ledger.jsonl") == []
    if shutil.which("node") and VALIDATOR.exists():  # the wave system's own gate, on the same files where it looks for them
        laid = tmp_path / "laid"
        for name, to in (("plan.json", "plan"), ("status.json", "progress"), ("ledger.jsonl", "progress")):
            (laid / to).mkdir(parents=True, exist_ok=True)
            shutil.copy(files / name, laid / to / name)
        v = subprocess.run(["node", str(VALIDATOR), str(laid)], capture_output=True, text=True)
        assert v.returncode == 0, v.stderr
    shutil.rmtree(files)
    assert not list(p.rglob(".devflow-visual"))

    # round 2, the product's own flow: the builder with a comment, the reviewer, the builder again on "fix"
    wave, part, target = next((x for x in build_tasks(one) if "import-empty-title" in x[2]["notes"] or "empty" in x[2]["target"].lower()), build_tasks(one)[0])
    write_review(design / "tasks" / "review-001.json", "waves",
                 f"Task {target['n']} of part {part} ({target['task']}): split it into two tasks, each with a part of its work. Leave everything else as it is.")
    assert rounds.run_round(p, "bulk", "tasks", model=runner.OPUS) == 2
    two = d.read_round("tasks", 2)
    keep("waves-round-2.json", two)
    keep("waves-round-2-log.json", [l["text"] for l in d.read_log()])
    review = two.pop("review")
    print("REVIEW PASSES:", review and review["passes"], "VERDICT:", json.dumps(review, indent=1))
    assert d.read_faults("tasks", 2) == [], "the round failed its checks"
    sound(two, "waves")
    assert len(build_tasks(two)) > len(build_tasks(one))
    kept = [t["task"] for _, _, t in build_tasks(one) if t is not target]
    now = {t["task"] for _, _, t in build_tasks(two)}
    assert sum(c in now for c in kept) >= len(kept) // 2, "uncommented tasks should mostly stay"
    assert review is not None, "the reviewer left no usable verdict (a verdict over its limits is refused)"
    assert P.verdict_faults(json.dumps(review).encode(), accepted_map()) == []
    said = [l["text"] for l in d.read_log()]
    assert max(map(len, said)) < 200, "a log line is one short event"

    # a fresh session, flat
    d2 = new_design(p, "flat")
    r3 = write_review(d2.dir / "tasks" / "first-notes.json", "flat", "")
    c = call(p, build_instruction(d2, "tasks", review=r3))
    assert not c.is_error, c.result
    flat = taken(d2.dir)
    keep("flat-round-1.json", flat)
    sound(flat, "flat")
    only = flat["plan"]["waves"][0]["parts"][0]
    assert len(flat["plan"]["waves"]) == 1 and [t["n"] for t in only["tasks"]] == list(range(1, len(only["tasks"]) + 1))
    d2.write_round("tasks", flat | {"review": None})
    keep("flat-round-1.html", write_page(d2, "tasks").read_text())

"""Brief D6: a tasks round run with no comment keeps the last plan. The builder is not started; only what the reviewer finds can change it."""
import json

import pytest

from design_companion import rounds

from helpers import TEST_PLUGIN, plan, zones_map
from test_engine import go, tasks_design, texts, two_agents, verdict

FIX = verdict("fix", plan_faults=[{"where": "1A task 1", "fault": "f", "fix": "x"}])
OLD_VERDICT = verdict("good", summary="the verdict of round 1") | {"passes": 0}


def with_round(design, review=None, content=None, sessions=True):
    """The tasks step with one good round and its sessions; `review` is what the human typed on it (None: nothing at all)."""
    tasks_design(design)
    design.write_round("tasks", (content or plan(1)) | {"review": OLD_VERDICT})
    if sessions:
        rounds._set(design, "tasks", session_id="b0", reviewer_session_id="r0")
    if review is not None:
        design.save_changes("tasks", review)
    return design


def who(call):
    return [c["who"] for c in call.calls]


@pytest.mark.parametrize("review", [None, {"layout": "waves", "comment": ""}, {"layout": "waves", "comment": "  \n "}, {"comment": ""}])
def test_no_comment_keeps_the_plan_and_only_the_reviewer_runs(design, review):
    with_round(design, review)
    lines, read = [], []
    call = two_agents([plan(9)], [verdict("good")], on_review=lambda: read.append(json.loads((design.dir / "tasks" / "incoming.json").read_text())))
    assert go(design, call, "tasks", on_line=lines.append) == 2 and who(call) == ["reviewer"]
    assert read == [plan(1)]  # what the reviewer reads: the plan alone, without the verdict of the round before
    assert design.read_round("tasks", 2) == plan(1) | {"review": verdict("good") | {"passes": 0}}  # the plan as it was, with this round's verdict
    r = call.calls[0]["v"]
    assert json.loads((design.dir / "tasks" / "round-002.json").read_text())["plan"] == plan(1)["plan"]
    assert r["Plan"] == str(design.dir / "tasks" / "incoming.json") and r["Plan before"] == str(design.dir / "tasks" / "round-001.json")
    assert call.calls[0]["session_id"] == "r0"
    assert texts(design) == ["Task breakdown round 2 started", "The plan is kept: no comment was sent", "The reviewer started",
                             "The reviewer found the plan good", "Task breakdown round 2 arrived"]
    assert lines == ["The plan is kept: no comment was sent", "Reviewer: working"]
    s = design.state()["steps"]["tasks"]
    assert (s["status"], s["session_id"], s["reviewer_session_id"]) == ("idle", "b0", "r1")
    assert sorted(p.name for p in (design.dir / "tasks").iterdir()) == ["review-001.json", "round-001.json", "round-002.json"]


def test_what_the_reviewer_finds_goes_back_to_the_builder_on_its_session(design):
    with_round(design)
    call = two_agents([plan(2)], [FIX, verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["reviewer", "builder", "reviewer"]
    b = call.calls[1]
    assert b["session_id"] == "b0" and b["v"]["Verdict"] == str(design.dir / "tasks" / "verdict.json")
    assert b["v"]["Last round"] == str(design.dir / "tasks" / "round-001.json")
    assert design.read_round("tasks", 2)["plan"]["project"] == "p2" and design.read_round("tasks", 2)["review"]["passes"] == 1
    assert texts(design)[1:5] == ["The plan is kept: no comment was sent", "The reviewer started", "The reviewer found 1 problem", "To fix: 1A task 1: f"]


def test_fixes_go_back_at_most_twice_as_in_any_round(design):
    with_round(design)
    call = two_agents([plan(2), plan(3)], [FIX, FIX, FIX])
    assert go(design, call, "tasks") == 2 and who(call) == ["reviewer", "builder", "reviewer", "builder", "reviewer"]
    assert design.read_round("tasks", 2)["plan"]["project"] == "p3" and design.read_round("tasks", 2)["review"]["passes"] == 2


def test_a_fix_with_no_builder_session_left_starts_a_new_one(design):
    with_round(design, sessions=False)
    call = two_agents([plan(2)], [FIX, verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["reviewer", "builder", "reviewer"]
    assert call.calls[1]["session_id"] is None and design.state()["steps"]["tasks"]["session_id"] == "b1"


@pytest.mark.parametrize("review", [{"layout": "waves", "comment": "split task 1"}, {"layout": "flat", "comment": ""}, "not an object"])
def test_a_comment_or_another_layout_runs_the_builder_as_before(design, review):
    with_round(design)
    if review == "not an object":
        (design.dir / "tasks" / "changes.json").write_text("[1]")
    else:
        design.save_changes("tasks", review)
    call = two_agents([plan(2)], [verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["builder", "reviewer"]
    assert design.read_round("tasks", 2)["plan"]["project"] == "p2"
    assert texts(design)[1:3] == ["The builder started", "The builder's plan: 1 wave, 1 part, 1 task"]


def test_the_same_layout_of_a_flat_plan_keeps_it_and_the_other_one_does_not(design):
    with_round(design, {"layout": "flat", "comment": ""}, content=plan(1, mode="flat"))
    call = two_agents([plan(2)], [verdict("good"), verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["reviewer"]
    design.save_changes("tasks", {"layout": "waves", "comment": ""})
    assert go(design, call, "tasks") == 3 and who(call) == ["reviewer", "builder", "reviewer"]


@pytest.mark.parametrize("old", [{"tasks": [], "uncovered": [], "plan": None}, {k: v for k, v in plan(1).items() if k != "coverage"}, plan(1) | {"plan": None}])
def test_a_last_round_of_an_earlier_shape_runs_the_builder(design, old):
    tasks_design(design)
    design.write_round("tasks", old | {"review": None})
    call = two_agents([plan(2)], [verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["builder", "reviewer"]


def test_a_plan_that_no_longer_fits_the_accepted_map_runs_the_builder(design):
    with_round(design)
    design.write_round("map", zones_map(1, phase="design", report={"summary": "s", "points": [{"text": "p"}], "zones": []}, decisions=[
        {"id": "a", "zone": "z1", "kind": "ordinary", "title": "A", "statement": "S", "details": "D", "depends_on": [], "status": "approved", "from_agents": {}}]))
    covered = plan(2, coverage=[{"decision": "a", "extent": "full", "tasks": [{"wave": "1", "part": "1A", "n": 1, "extent": "full"}], "why": ""}])
    call = two_agents([covered], [verdict("good"), verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["builder", "reviewer"]
    assert go(design, call, "tasks") == 3 and who(call) == ["builder", "reviewer", "reviewer"]  # it fits now, so it is kept
    assert design.read_round("tasks", 3)["coverage"] == covered["coverage"]


def test_no_first_round_runs_the_builder(design):
    tasks_design(design)
    call = two_agents([plan(1)], [verdict("good")])
    assert go(design, call, "tasks") == 1 and who(call) == ["builder", "reviewer"]


def test_a_comment_on_a_failed_round_after_the_good_one_runs_the_builder(design):
    with_round(design, {"layout": "waves", "comment": ""})
    design.send("tasks")
    design.write_round("tasks", plan(5), ["a fault"])
    call = two_agents([plan(2)], [verdict("good"), verdict("good")])
    design.save_changes("tasks", {"layout": "waves", "comment": "do it again"})
    assert go(design, call, "tasks") == 3 and who(call) == ["builder", "reviewer"]


def test_a_failed_round_after_the_good_one_with_no_comment_still_keeps_the_good_plan(design):
    with_round(design, {"layout": "waves", "comment": ""})
    design.send("tasks")
    design.write_round("tasks", plan(5), ["a fault"])
    call = two_agents([plan(2)], [verdict("good")])
    assert go(design, call, "tasks") == 3 and who(call) == ["reviewer"]
    assert design.read_round("tasks", 3)["plan"] == plan(1)["plan"]


def test_stop_during_the_reviewer_then_run_again_still_keeps_the_plan(design):
    with_round(design)
    call = two_agents([plan(9)], [None, verdict("good")], on_review=lambda: rounds._set(design, "tasks", stop_requested=True))
    assert go(design, call, "tasks") is None
    s = design.state()["steps"]["tasks"]
    assert (s["status"], s["pid"], s["session_id"]) == ("stopped", None, "b0") and design.rounds("tasks") == [1]
    call = two_agents([plan(9)], [verdict("good")])
    assert go(design, call, "tasks") == 2 and who(call) == ["reviewer"]
    assert design.read_round("tasks", 2)["plan"] == plan(1)["plan"] and design.state()["steps"]["tasks"]["status"] == "idle"
    assert texts(design) == ["Task breakdown round 2 started", "The plan is kept: no comment was sent", "The reviewer started", "Task breakdown round 2 was stopped",
                             "Task breakdown round 2 run again", "The plan is kept: no comment was sent", "The reviewer started",
                             "The reviewer found the plan good", "Task breakdown round 2 arrived"]


def test_a_reviewer_that_leaves_no_verdict_shows_the_kept_plan_without_a_review(design):
    with_round(design)
    call = two_agents([plan(9)], ["not json", "not json"])
    assert go(design, call, "tasks") == 2 and who(call) == ["reviewer", "reviewer"]
    assert design.read_round("tasks", 2) == plan(1) | {"review": None}


def test_a_restart_during_the_reviewer_of_a_kept_plan_runs_the_round_again_and_keeps_it(design):
    p = design.dir.parents[1]
    with_round(design)
    design.send("tasks")  # the round was started: the review is sent and the kept plan is the hand-in file
    (design.dir / "tasks" / "incoming.json").write_text(json.dumps(plan(1)))
    rounds._set(design, "tasks", status="running", pid=999999)
    call = two_agents([plan(9)], [verdict("good")])
    assert rounds.recover(p, plugin=TEST_PLUGIN, call=call) == {"d/tasks": "reran"} and who(call) == ["reviewer"]
    assert design.rounds("tasks") == [1, 2] and design.read_round("tasks", 2)["plan"] == plan(1)["plan"]
    assert texts(design) == ["The server restarted during Task breakdown round 2: the round runs again", "The plan is kept: no comment was sent",
                             "The reviewer started", "The reviewer found the plan good", "Task breakdown round 2 arrived"]
    # the server died right after storing the kept plan as round 2: it is served, not run a third time
    (design.dir / "tasks" / "incoming.json").write_text(json.dumps(plan(1)))
    rounds._set(design, "tasks", status="running", pid=999999)
    assert rounds.recover(p) == {"d/tasks": "served"} and design.rounds("tasks") == [1, 2]

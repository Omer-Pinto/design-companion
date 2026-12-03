import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

from design_companion import rounds, runner
from design_companion.model import limits
from design_companion.rounds import RoundError, run_round
from design_companion.store import Design

from helpers import TEST_PLUGIN, hand_in_caller, plan, zones_map


def go(d, call, step="zones", **kw):
    return run_round(d.dir.parents[1], "d", step, plugin=TEST_PLUGIN, call=call, **kw)


def fields(prompt):
    return [l.split(": ", 1) for l in prompt.splitlines()[2:] if ": " in l and l.split(": ")[0][:1].isupper()]


def test_the_instruction_gives_the_worker_every_line_the_contract_promises_with_its_value(design):
    text = rounds.build_instruction(design, "zones")
    contract = (Path(__file__).parents[2] / "skills" / "CONTRACT.md").read_text()
    promised = re.findall(r"^- `([A-Z][\w ]+)`: ", contract[:contract.index("- `verdict`:")], re.M)  # the worker's lines, before the verdict's fields
    assert [n for n, _ in fields(text)] == promised  # what the skills are told to read is there, in the contract's order
    v = dict(fields(text))
    assert v["Skill"] == "design-companion:zones-planner"
    assert v["Project"] == str(design.dir.parents[1]) and v["Design folder"] == f"{design.dir}/"
    assert (v["Round to write"], v["Last round"], v["Review"], v["Start from"]) == ("1", "none", "none", "none")
    assert v["Hand in"] == str(design.dir / "zones" / "incoming.json")
    assert v["Check"].endswith("design_companion.model.check") and v["Check"].startswith(sys.executable)
    # the agent learns every limit from the file, whose full path the instruction gives; the reviewer's too
    assert v["Limits"] == str(limits.FILE) == str(Path(rounds.__file__).parents[3] / "skills" / "limits.json") and limits.FILE.is_file()
    assert rounds.reviewer_instruction(design, design.dir / "tasks" / "incoming.json", None).splitlines()[-1] == f"Limits: {limits.FILE}"


def test_no_round_starts_on_a_limits_file_that_cannot_be_used(design, tmp_path, monkeypatch):
    broken = tmp_path / "limits.json"
    broken.write_text('{"points": {"most_points": 0}}')
    monkeypatch.setattr(limits, "FILE", broken)
    call = hand_in_caller(zones_map(1))
    with pytest.raises(RoundError, match=f'the limits file {broken} cannot be read: "points.most_points" is 0; it must be a positive whole number'):
        go(design, call)
    assert call.calls == [] and design.state()["steps"]["zones"]["status"] != "running" and design.rounds("zones") == []


def test_a_limits_file_that_breaks_while_the_round_runs_is_the_rounds_one_fault(design, tmp_path, monkeypatch):
    path = tmp_path / "limits.json"
    path.write_text(limits.FILE.read_text())
    monkeypatch.setattr(limits, "FILE", path)
    inner = hand_in_caller(zones_map(1))

    def call(*a, **kw):
        path.write_text("not json")  # edited badly while the agent worked
        return inner(*a, **kw)

    assert go(design, call) == 1
    faults = design.read_faults("zones", 1)
    assert len(faults) == 1 and faults[0].startswith(f"the limits file {path} cannot be read: it is not JSON")
    assert len(inner.calls) == 1  # shown as failed at once: the worker cannot fix the file, so nothing goes back to it
    assert not any("the agent fixes them" in l["text"] for l in design.read_log())
    assert design.state()["steps"]["zones"]["status"] == "failed"


def test_skill_per_step_and_round(design):
    skill = lambda step: dict(fields(rounds.build_instruction(design, step)))["Skill"].split(":")[-1]
    assert skill("zones") == "zones-planner" and skill("tasks") == "task-breakdown" and skill("map") == "map-start"
    design.write_round("map", zones_map(1))
    assert skill("map") == "map-round"


def test_first_round_hands_first_notes_as_review(design):
    design.save_changes("zones", {"comment": "add a billing zone"})
    call = hand_in_caller(zones_map(1))
    assert go(design, call) == 1
    assert dict(fields(call.calls[0]["prompt"]))["Review"] == str(design.dir / "zones" / "first-notes.json")
    assert (design.dir / "zones" / "first-notes-001.json").exists() and design.read_changes("zones") == {}


def test_good_round_stored_and_state(design):
    call = hand_in_caller(zones_map(1), zones_map(2))
    assert go(design, call, extra="EXTRA") == 1
    assert "EXTRA" in call.calls[0]["prompt"]
    s = design.state()["steps"]["zones"]
    assert (s["status"], s["session_id"], s["pid"], s["faults"]) == ("idle", "s1", None, [])
    assert not (design.dir / "zones" / "incoming.json").exists()
    design.save_changes("zones", {"comment": "more"})
    assert go(design, call) == 2
    p = dict(fields(call.calls[1]["prompt"]))
    assert p["Last round"] == str(design.dir / "zones" / "round-001.json")
    assert p["Review"] == str(design.dir / "zones" / "review-001.json") and p["Round to write"] == "2"
    assert call.calls[1]["session_id"] == "s1"
    assert design.read_review("zones", 1) == {"comment": "more"}


def test_broken_goes_back_twice_then_failed(design):
    call = hand_in_caller(zones_map(1, bogus=1), "not json", zones_map(2))  # the 3rd call has the wrong round number
    assert go(design, call) == 1
    assert len(call.calls) == 3
    assert "bogus" in call.calls[1]["prompt"] and "not JSON" in call.calls[2]["prompt"]
    assert "bogus" not in call.calls[2]["prompt"] and call.calls[2]["session_id"] == "s1"
    assert design.read_faults("zones", 1) and design.state()["steps"]["zones"]["status"] == "failed"
    assert design.state()["steps"]["zones"]["faults"] == design.read_faults("zones", 1)


def test_fixed_on_the_return(design):
    call = hand_in_caller(zones_map(1, bogus=1), zones_map(1))
    assert go(design, call) == 1 and len(call.calls) == 2
    assert design.read_faults("zones", 1) == [] and design.state()["steps"]["zones"]["status"] == "idle"


def test_hidden_change_is_a_fault(design):
    dec = {"id": "d1", "zone": "z1", "kind": "ordinary", "title": "T", "statement": "S", "details": "", "depends_on": [],
           "status": "pending", "from_agents": {}}
    design.update_state(step="map")
    design.write_round("map", zones_map(1, phase="design", decisions=[dec]))
    call = hand_in_caller(zones_map(2, phase="design", decisions=[dec | {"statement": "other"}]))
    assert go(design, call, "map") == 2 and len(call.calls) == 3  # sent back twice with the comparison's faults
    assert "d1 changed" in call.calls[1]["prompt"] and design.read_faults("map", 2)


def test_a_map_round_without_its_list_of_changes_goes_back(design):
    assert go(design, hand_in_caller(zones_map(1))) == 1 and design.read_faults("zones", 1) == []  # a zones round needs no list
    design.update_state(step="map")
    design.write_round("map", zones_map(1, phase="design"))  # stored before the list existed: it still loads for the comparison
    listed = zones_map(2, phase="design", report={"summary": "s", "points": [{"text": "Nothing changed."}]})
    call = hand_in_caller(zones_map(2, phase="design"), listed)
    assert go(design, call, "map") == 2 and len(call.calls) == 2
    assert "- report.points: the list of the round's changes is empty" in call.calls[1]["prompt"]
    assert design.read_faults("map", 2) == []


def test_a_wall_of_a_list_goes_back_and_a_stored_round_with_one_is_left_alone(design):
    wall = {"summary": "s", "points": [{"text": "x" * 317, "sub": ["y" * 229]}]}
    design.update_state(step="map")
    design.write_round("map", zones_map(1, phase="design", report=wall))  # stored before the limits: still the last round
    short = zones_map(2, phase="design", report={"summary": "s", "points": [{"text": "Nothing changed"}]})
    call = hand_in_caller(zones_map(2, phase="design", report=wall), short)
    assert go(design, call, "map") == 2 and len(call.calls) == 2
    assert "- report.points.0.text: 317 characters; a point is one short line, at most 100" in call.calls[1]["prompt"]
    assert "- report.points.0.sub.0: 229 characters" in call.calls[1]["prompt"]
    assert design.read_faults("map", 2) == [] and design.read_round("map", 1)["report"] == wall


def test_a_long_text_goes_back_but_not_one_the_last_round_already_held(design):
    dec = lambda id, details: {"id": id, "zone": "z1", "kind": "ordinary", "title": "T", "statement": "S", "details": details, "depends_on": [],
                               "status": "pending", "from_agents": {}}
    report = lambda *added: {"summary": "s", "points": [{"text": "p"}], "zones": [
        {"zone": "z1", "summary": "", "added": list(added), "changed": [], "back_for_approval": [], "removed": []}]}
    design.update_state(step="map")
    design.write_round("map", zones_map(1, phase="design", decisions=[dec("old", "x" * 608)]))  # stored long: the last good round
    hand_in = lambda details: zones_map(2, phase="design", decisions=[dec("old", "x" * 608), dec("new", details)], report=report("new"))
    call = hand_in_caller(hand_in("y" * 447), hand_in("Short."))
    assert go(design, call, "map") == 2 and len(call.calls) == 2
    assert "- decisions.1.details: 447 characters; the Why is a few lines of one short sentence each and the code line, at most 320" in call.calls[1]["prompt"]
    assert "decisions.0" not in call.calls[1]["prompt"] and design.read_faults("map", 2) == []
    assert design.read_round("map", 2)["decisions"][0]["details"] == "x" * 608


def two_agents(plans, verdicts, on_review=None):
    """The seam for the tasks step: the builder writes the next plan, the reviewer the next verdict (a str is written as it is)."""
    calls, plans, verdicts = [], list(plans), list(verdicts)

    def call(project, prompt, *, session_id=None, on_start=None, on_line=None, **kw):
        v = dict(fields(prompt))
        who = "reviewer" if v["Skill"].endswith("task-review") else "builder"
        calls.append({"who": who, "prompt": prompt, "v": v, "session_id": session_id})
        on_start and on_start(999999)
        on_line and on_line("working")
        if who == "builder":
            Path(v["Hand in"]).write_text(json.dumps(plans.pop(0)))
        else:
            on_review and on_review()
            x = verdicts.pop(0)
            if x is not None:
                Path(v["Hand in"]).write_text(x if isinstance(x, str) else json.dumps(x))
        return runner.Result(session_id=who[0] + "1", is_error=False, result="ok", models_used=[], stopped=False, exit_code=0)

    call.calls = calls
    return call


def verdict(kind, **more):
    return {"verdict": kind, "summary": "s", "decisions": [], "plan_faults": [], "fixed": []} | more


def tasks_design(design):
    design.update_state(step="tasks")
    return design


def test_a_plan_with_faults_goes_back_to_the_builder_like_any_round(design):
    tasks_design(design)
    broken = plan(1)
    del broken["plan"]["waves"][0]["parts"][0]["type"]
    call = two_agents([[1], broken, plan(2)], [verdict("good")])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "builder", "builder", "reviewer"]
    assert "must be a JSON object" in call.calls[1]["prompt"]
    assert '- plan wave 1 part 1A: missing "type"' in call.calls[2]["prompt"]  # the wave system's validator, in its own words
    assert design.read_round("tasks", 1)["plan"]["project"] == "p2"
    assert texts(design)[2:4] == ["Task breakdown round 1 has problems: the agent fixes them (try 1 of 2)",
                                  "Task breakdown round 1 has problems: the agent fixes them (try 2 of 2)"]


def test_a_plan_that_never_passes_is_shown_as_failed_with_its_faults(design):
    tasks_design(design)
    old = {"mode": "flat", "plan": None, "tasks": [], "uncovered": []}  # what an earlier version of the skill wrote
    call = two_agents([old, old, old], [])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder"] * 3
    assert design.state()["steps"]["tasks"]["status"] == "failed" and "earlier version" in design.read_faults("tasks", 1)[0]


def test_the_plan_is_held_to_the_accepted_map(design):
    tasks_design(design)
    design.write_round("map", zones_map(1, phase="design", report={"summary": "s", "points": [{"text": "p"}], "zones": []}, decisions=[
        {"id": "a", "zone": "z1", "kind": "ordinary", "title": "A", "statement": "S", "details": "D", "depends_on": [], "status": "approved", "from_agents": {}}]))
    covered = plan(2, coverage=[{"decision": "a", "extent": "full", "tasks": [{"wave": "1", "part": "1A", "n": 1, "extent": "full"}], "why": ""}])
    call = two_agents([plan(1), covered], [verdict("good")])
    assert go(design, call, "tasks") == 1
    assert "- coverage: decision a of the map is missing; every decision is listed, the ones no task covers too" in call.calls[1]["prompt"]
    assert dict(fields(call.calls[0]["prompt"]))["Check"].endswith("-m design_companion.model.plan")


def test_fix_twice_then_stored_with_the_last_verdict(design):
    tasks_design(design)
    fix = verdict("fix", plan_faults=[{"where": "T1", "fault": "f", "fix": "x"}])
    call = two_agents([plan(1), plan(2), plan(3)], [fix, fix, fix | {"summary": "last"}])
    assert go(design, call, "tasks") == 1
    assert [c["who"] for c in call.calls] == ["builder", "reviewer", "builder", "reviewer", "builder", "reviewer"]
    vf = str(design.dir / "tasks" / "verdict.json")
    b, r = call.calls[0]["v"], call.calls[1]["v"]
    assert b["Skill"] == "design-companion:task-breakdown" and "Verdict" not in b
    assert r["Skill"] == "design-companion:task-review" and r["Plan"] == b["Hand in"] and r["Hand in"] == vf
    assert r["Start from"] == "none" and r["Last verdict"] == "none" and r["Project"] == b["Project"]
    assert list(r) == ["Skill", "Project", "Design folder", "Start from", "Plan", "Last verdict", "Review", "Plan before", "Hand in", "Check", "Limits"]
    assert r["Check"].endswith("-m design_companion.model.plan --verdict")
    assert r["Review"] == "none" and r["Plan before"] == "none"
    assert call.calls[2]["v"]["Verdict"] == vf and call.calls[2]["session_id"] == "b1"
    assert call.calls[3]["v"]["Last verdict"] == str(design.dir / "tasks" / "verdict-last.json") and call.calls[3]["session_id"] == "r1"
    stored = design.read_round("tasks", 1)
    assert stored["plan"]["project"] == "p3" and stored["review"]["passes"] == 2 and stored["review"]["summary"] == "last"
    s = design.state()["steps"]["tasks"]
    assert (s["status"], s["session_id"], s["reviewer_session_id"], s["pid"]) == ("idle", "b1", "r1", None)
    assert sorted(p.name for p in (design.dir / "tasks").iterdir()) == ["round-001.json"]


def test_the_reviewer_is_given_the_comment_and_the_plan_before(design):
    tasks_design(design)
    design.write_round("tasks", plan(0) | {"review": None})
    design.save_changes("tasks", {"layout": "flat", "comment": "split T1"})
    call = two_agents([plan(1)], [verdict("good")])
    assert go(design, call, "tasks") == 2
    b, r = call.calls[0]["v"], call.calls[1]["v"]
    assert b["Review"] == r["Review"] == str(design.dir / "tasks" / "review-001.json")
    assert r["Plan before"] == b["Last round"] == str(design.dir / "tasks" / "round-001.json")


def test_a_good_first_verdict_is_one_call_each(design):
    tasks_design(design)
    call = two_agents([plan(1), plan(2)], [verdict("good"), verdict("good")])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "reviewer"]
    assert design.read_round("tasks", 1)["review"] == verdict("good") | {"passes": 0}
    design.save_changes("tasks", {"layout": "waves", "comment": "split task 1"})
    assert go(design, call, "tasks") == 2  # the next run continues both sessions
    assert [c["session_id"] for c in call.calls[2:]] == ["b1", "r1"]


@pytest.mark.parametrize("bad", [None, "not json", "[1]", json.dumps({"verdict": "maybe"}),
                                 json.dumps({"verdict": "fix", "decisions": "all"}), json.dumps({"verdict": "fix", "plan_faults": ["T1"]}),
                                 json.dumps({"verdict": "good", "summary": 5}),
                                 # the word must agree with the lists
                                 json.dumps({"verdict": "fix", "summary": "s", "decisions": []}),
                                 json.dumps({"verdict": "good", "summary": "s", "decisions": [], "plan_faults": [{"where": "T1", "fault": "f", "fix": "x"}]}),
                                 json.dumps({"verdict": "good", "summary": "s", "decisions": [{"decision": "d", "claimed": "full", "found": "part"}]})])
# each other rule of the verdict (only what is not whole is listed; short by rule) is test_plan.py's
# test_the_verdict_is_short_by_rule_and_names_only_what_is_not_whole; here a verdict that breaks any rule takes this one path
def test_a_broken_verdict_stores_the_plan_without_review(design, bad):
    tasks_design(design)
    assert go(design, two_agents([plan(1)], [bad, bad]), "tasks") == 1
    assert design.read_round("tasks", 1) == plan(1) | {"review": None}
    assert design.state()["steps"]["tasks"]["status"] == "idle"
    assert any("no verdict that can be used" in l["text"] for l in design.read_log())


def test_a_long_verdict_goes_back_to_the_reviewer_with_a_plain_line(design):
    tasks_design(design)
    long = verdict("fix", summary="x" * 300, plan_faults=[{"where": "1A task 1", "fault": "f", "fix": "y" * 200}], fixed=["z" * 200])
    call = two_agents([plan(1)], [long, verdict("good")])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "reviewer", "reviewer"]
    lim, why = limits.read()["tasks"], call.calls[2]["prompt"].splitlines()[-1]
    assert f"summary: 300 characters; the summary is short, at most {lim['verdict_summary']}" in why
    assert f"plan_faults.0.fix: 200 characters; a fix is one short line, at most {lim['verdict_fix']}" in why
    assert f"fixed.0: 200 characters; a fixed thing is one short line, at most {lim['verdict_fixed']}" in why


def test_every_item_that_goes_back_is_one_short_log_line_and_none_is_hidden(design):
    tasks_design(design)
    fix = verdict("fix", plan_faults=[{"where": f"1A task {i}", "fault": "f", "fix": "x"} for i in range(8)])
    go(design, two_agents([plan(1), plan(2)], [fix, verdict("good")]), "tasks")
    fixes = [t for t in texts(design) if t.startswith("To fix")]
    assert len(fixes) == 8 and fixes[-1] == "To fix: 1A task 7: f" and not any("more" in t for t in texts(design))
    assert "The reviewer found 8 problems" in texts(design)


def test_a_decision_whose_claim_holds_is_never_a_line_to_fix():
    v = verdict("fix", decisions=[
        {"decision": "a", "claimed": "full", "found": "full", "note": "A long remark of an earlier version."},  # the nonsense line of before
        {"decision": "b", "claimed": "part", "found": "part", "note": "Honest."},
        {"decision": "c", "claimed": "full", "found": "part", "note": "n"}, {"decision": "d", "claimed": "part", "found": "none", "note": "n"}],
        plan_faults=[{"where": "2A task 3", "fault": "Runs before the task it needs.", "fix": "x"}])
    titles = {"decisions": [{"id": "c", "title": "Where a turn starts"}]}
    assert rounds._to_fix(v, titles) == [
        "To fix: Where a turn starts: in part (plan: in full)",
        "To fix: d: not covered (plan: in part)",
        "To fix: 2A task 3: Runs before the task it needs."]
    assert rounds._found(v) == "The reviewer found 3 problems" and rounds._found(verdict("good")) == "The reviewer found the plan good"
    lim = limits.read()["tasks"]  # a line is short whatever the reviewer wrote: the limits bound what it can hold
    assert max(lim["verdict_where"], 60) + lim["verdict_fault"] < 200


def test_one_bad_verdict_then_a_good_one_is_a_normal_review(design):
    tasks_design(design)
    call = two_agents([plan(1)], ["not json", verdict("good")])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "reviewer", "reviewer"]
    last = call.calls[2]["prompt"].splitlines()[-1]  # the class names what is wrong
    assert call.calls[2]["session_id"] == "r1" and last.startswith("Your verdict file could not be used (the file: Invalid JSON")
    assert last.endswith("Write it again in the form of the skill.")
    assert design.read_round("tasks", 1)["review"] == verdict("good") | {"passes": 0}
    assert "The reviewer's verdict could not be used: it writes it again" in texts(design)


def test_the_verdict_class_names_the_field_that_is_wrong(design):
    tasks_design(design)
    bad = verdict("fix", decisions=[{"decision": "d1", "claimed": "all", "found": "part"}])
    call = two_agents([plan(1)], [bad, verdict("good")])
    assert go(design, call, "tasks") == 1
    assert "decisions.0.claimed" in call.calls[2]["prompt"].splitlines()[-1]


def test_a_field_the_reviewer_adds_on_its_own_is_dropped_not_a_fault(design):
    tasks_design(design)
    extra = verdict("good", confidence="high", decisions=[{"decision": "d1", "claimed": "part", "found": "part", "seen_in": "T1"}])
    call = two_agents([plan(1)], [extra])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "reviewer"]
    assert design.read_round("tasks", 1)["review"] == verdict("good", decisions=[{"decision": "d1", "claimed": "part", "found": "part", "note": ""}]) | {"passes": 0}


def test_two_bad_verdicts_store_the_plan_without_review(design):
    tasks_design(design)
    call = two_agents([plan(1)], [None, "[1]"])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "reviewer", "reviewer"]
    assert "the file is missing" in call.calls[2]["prompt"]
    assert design.read_round("tasks", 1) == plan(1) | {"review": None}
    assert texts(design)[-2:] == ["The reviewer left no verdict that can be used: the plan is shown without a review", "Task breakdown round 1 arrived"]


def test_a_fix_that_fails_its_checks_goes_back_once_then_the_plan_the_reviewer_read_is_kept(design):
    tasks_design(design)
    fix = verdict("fix", plan_faults=[{"where": "T1", "fault": "f", "fix": "x"}])
    call = two_agents([plan(1), [1], {"mode": "waves"}], [fix])
    assert go(design, call, "tasks") == 1 and [c["who"] for c in call.calls] == ["builder", "reviewer", "builder", "builder"]
    assert "Verdict: " in call.calls[3]["prompt"] and "- the hand-in file must be a JSON object" in call.calls[3]["prompt"]
    assert design.read_round("tasks", 1) == plan(1) | {"review": fix | {"passes": 1}}
    assert design.state()["steps"]["tasks"]["status"] == "idle" and not (design.dir / "tasks" / "incoming.json").exists()
    assert texts(design)[-4:-1] == ["The builder fixes them (try 1 of 2)", "The fixed plan has problems: the builder fixes them",
                                    "The fixed plan still has problems: the plan is shown as the reviewer last read it"]
    # a fix that passes on its second try is the plan that goes on to the reviewer
    d2 = Design.create(design.dir.parents[1], "e", "E", "idea")
    d2.update_state(mode="basic", step="tasks")
    call = two_agents([plan(1), [1], plan(2)], [fix, verdict("good")])
    assert run_round(d2.dir.parents[1], "e", "tasks", plugin=TEST_PLUGIN, call=call) == 1
    assert d2.read_round("tasks", 1)["plan"]["project"] == "p2" and d2.read_round("tasks", 1)["review"]["verdict"] == "good"


@pytest.mark.parametrize("breaks_at", ["the reviewer's verdict", "the builder's fix"])
def test_a_limits_file_that_breaks_in_the_middle_of_the_two_agents_fails_the_round_at_once(design, tmp_path, monkeypatch, breaks_at):
    """It is nobody's to fix: not sent back to the reviewer, not sent back to the builder, and never read as "no limit"."""
    tasks_design(design)
    path = tmp_path / "limits.json"
    path.write_text(limits.FILE.read_text())
    monkeypatch.setattr(limits, "FILE", path)
    fix = verdict("fix", plan_faults=[{"where": "1A task 1", "fault": "f", "fix": "x"}])
    inner = two_agents([plan(1), plan(2), plan(3)], [fix, fix, fix])

    def call(*a, **kw):
        result = inner(*a, **kw)
        who = [c["who"] for c in inner.calls]
        if who == (["builder", "reviewer"] if breaks_at == "the reviewer's verdict" else ["builder", "reviewer", "builder"]):
            path.write_text("not json")  # edited badly while the agent worked
        return result

    assert go(design, call, "tasks") == 1
    assert [c["who"] for c in inner.calls] == (["builder", "reviewer"] if breaks_at == "the reviewer's verdict" else ["builder", "reviewer", "builder"])
    faults = design.read_faults("tasks", 1)
    assert len(faults) == 1 and faults[0].startswith(f"the limits file {path} cannot be read: it is not JSON")
    assert design.state()["steps"]["tasks"]["status"] == "failed" and texts(design)[-1] == "Task breakdown round 1 failed"


def test_stop_during_the_reviewer_leaves_the_step_stopped(design):
    tasks_design(design)
    call = two_agents([plan(1)], [None], on_review=lambda: rounds._set(design, "tasks", stop_requested=True))
    assert go(design, call, "tasks") is None
    s = design.state()["steps"]["tasks"]
    assert (s["status"], s["pid"]) == ("stopped", None) and design.rounds("tasks") == []


def test_the_live_line_names_the_agent(design):
    tasks_design(design)
    lines = []
    go(design, two_agents([plan(1)], [verdict("good")]), "tasks", on_line=lines.append)
    assert lines == ["Builder: working", "Reviewer: working"]


def test_reopen_resets_the_reviewer_session_with_the_builders(design):
    design.update_state(step="tasks")
    rounds._set(design, "tasks", session_id="b", reviewer_session_id="r")
    rounds.reopen(design.dir.parents[1], "d", "map")
    t = design.state()["steps"]["tasks"]
    assert (t["session_id"], t["reviewer_session_id"]) == (None, None)


def test_recovery_of_the_tasks_step_serves_a_stored_plan_else_starts_from_the_builder(design):
    p = design.dir.parents[1]
    tasks_design(design)
    design.write_round("tasks", plan(1) | {"review": None})
    (design.dir / "tasks" / "incoming.json").write_text(json.dumps(plan(1)))  # stored, then the server died
    rounds._set(design, "tasks", status="running", pid=999999)
    assert rounds.recover(p) == {"d/tasks": "served"} and design.state()["steps"]["tasks"]["status"] == "idle"
    assert design.rounds("tasks") == [1]
    # a plan that was never reviewed is not served: the builder runs again, then the reviewer
    design.save_changes("tasks", {"layout": "waves", "comment": "split task 1"})
    (design.dir / "tasks" / "incoming.json").write_text(json.dumps(plan(2)))
    rounds._set(design, "tasks", status="running", pid=999999)
    call = two_agents([plan(2)], [verdict("good")])
    assert rounds.recover(p, plugin=TEST_PLUGIN, call=call) == {"d/tasks": "reran"}
    assert [c["who"] for c in call.calls] == ["builder", "reviewer"] and design.rounds("tasks") == [1, 2]


def texts(d):
    return [l["text"] for l in d.read_log()]


def test_the_log_of_a_round_a_failed_round_a_stop_an_accept_and_a_reopen(design):
    p = design.dir.parents[1]
    assert go(design, hand_in_caller(zones_map(1))) == 1
    assert go(design, hand_in_caller(*[zones_map(2, bogus=1)] * 3)) == 2
    assert go(design, hand_in_caller(None)) is None
    assert go(design, hand_in_caller(zones_map(3))) == 3
    rounds.accept(p, "d", "zones")
    rounds.reopen(p, "d", "zones")
    assert texts(design) == [
        "Zones round 1 started", "Zones round 1 arrived",
        "Zones round 2 started", "Zones round 2 has problems: the agent fixes them (try 1 of 2)",
        "Zones round 2 has problems: the agent fixes them (try 2 of 2)", "Zones round 2 failed",
        "Zones round 3 started", "Zones round 3 was stopped",
        "Zones round 3 run again", "Zones round 3 arrived",
        "Zones accepted", "Zones reopened"]
    assert all({"at", "step", "text"} == set(l) and l["step"] == "zones" for l in design.read_log())


def test_the_log_of_the_tasks_step_and_of_a_restart(design):
    p = design.dir.parents[1]
    tasks_design(design)
    fix = verdict("fix", summary="Two are off.", decisions=[{"decision": "a", "claimed": "full", "found": "part", "note": "n"}, {"decision": "b", "claimed": "part", "found": "part", "note": ""}],
                  plan_faults=[{"where": "1A task 1", "fault": "f", "fix": "x"}])
    go(design, two_agents([plan(1), plan(2, mode="flat")], [fix, verdict("good")]), "tasks")
    assert texts(design) == [
        "Task breakdown round 1 started", "The builder started", "The builder's plan: 1 wave, 1 part, 1 task",
        "The reviewer started", "The reviewer found 2 problems",
        "To fix: a: in part (plan: in full)", "To fix: 1A task 1: f",
        "The builder fixes them (try 1 of 2)", "The fixed plan: 1 task in one list",
        "The reviewer reads the fixed plan", "The reviewer found the plan good",
        "Task breakdown round 1 arrived"]
    assert max(map(len, texts(design))) < 80  # one event a line, each short: no summary, no paragraph
    rounds._set(design, "zones", status="running", pid=999999, stop_requested=True)
    design.update_state(step="zones")
    rounds.recover(p)
    assert texts(design)[-1] == "The server restarted during Zones round 1: the round is stopped"


def test_a_round_brought_back_is_in_the_log(design):
    design.write_round("zones", zones_map(1))
    design.restore("zones", 1, "note")
    assert texts(design) == ["Zones round 1 was brought back as round 2"]


def test_no_hand_in_is_stopped_and_review_runs_again(design):
    design.write_round("zones", zones_map(1))
    design.save_changes("zones", {"comment": "c"})
    call = hand_in_caller(None, zones_map(2))
    assert go(design, call) is None
    assert design.state()["steps"]["zones"]["status"] == "stopped" and design.state()["steps"]["zones"]["pid"] is None
    assert design.read_review("zones", 1) == {"comment": "c"}
    assert go(design, call) == 2
    assert dict(fields(call.calls[1]["prompt"]))["Review"] == str(design.dir / "zones" / "review-001.json")
    assert call.calls[1]["session_id"] == "s1"


def test_a_session_that_was_never_saved_is_replaced_by_a_new_one(design):
    rounds._set(design, "zones", session_id="gone")
    seen = []

    def call(project, prompt, *, session_id=None, **kw):
        seen.append(session_id)
        if session_id == "gone":
            return runner.Result(session_id=None, is_error=True, result="No conversation found with session ID: gone\n", models_used=[],
                                 stopped=False, exit_code=1)
        Path(dict(fields(prompt))["Hand in"]).write_text(json.dumps(zones_map(1)))
        return runner.Result(session_id="new", is_error=False, result="ok", models_used=[], stopped=False, exit_code=0)

    assert go(design, call) == 1 and seen == ["gone", None]
    assert design.state()["steps"]["zones"]["session_id"] == "new"
    assert any("a new one is started" in l["text"] for l in design.read_log())


def test_refuses_while_running_and_wrong_step(design):
    with pytest.raises(RoundError):
        go(design, hand_in_caller(None), "map")
    rounds._set(design, "zones", status="running")
    with pytest.raises(RoundError):
        go(design, hand_in_caller(None))
    with pytest.raises(RoundError):
        rounds.accept(design.dir.parents[1], "d", "zones")


def test_state_is_running_with_pid_during_the_call(design):
    seen = {}

    def call(project, prompt, *, on_start, **kw):
        on_start(4242)
        seen.update(design.state()["steps"]["zones"])
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        go(design, call)
    assert seen["status"] == "running" and seen["pid"] == 4242 and seen["started_at"]
    assert design.state()["steps"]["zones"]["status"] == "stopped"


def test_the_session_id_is_in_the_state_while_the_first_call_still_runs(design):
    seen = {}

    def call(project, prompt, *, on_session, **kw):
        on_session("new-session")
        seen.update(design.state()["steps"]["zones"])
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        go(design, call)
    assert seen["status"] == "running" and seen["session_id"] == "new-session"


def test_stop_records_in_state(design, monkeypatch):
    stopped = []
    monkeypatch.setattr(rounds.runner, "stop", stopped.append)
    rounds._set(design, "zones", status="running", pid=77)
    rounds.stop_round(design.dir.parents[1], "d", "zones")
    assert stopped == [77] and design.state()["steps"]["zones"]["stop_requested"] is True


def test_accept_and_reopen(design):
    p = design.dir.parents[1]
    with pytest.raises(RoundError):
        rounds.accept(p, "d", "zones")  # no round yet
    design.write_round("zones", zones_map(1))
    rounds.accept(p, "d", "zones")
    assert design.state()["step"] == "map" and design.state()["steps"]["zones"]["accepted"]
    assert dict(fields(rounds.build_instruction(design, "map")))["Start from"] == str(design.dir / "zones" / "round-001.json")
    # the map step works, then the human reopens zones
    design.write_round("map", zones_map(1)), design.write_round("map", zones_map(2, bogus=1), ["a fault"])
    rounds._set(design, "zones", session_id="zs")
    rounds._set(design, "map", session_id="ms")
    design.save_changes("map", {"comment": "x"})
    kept = {f.name: f.read_bytes() for f in (design.dir / "map").iterdir()}
    assert set(kept) == {"round-001.json", "round-002.json", "fault-002.json", "changes.json"}
    rounds.reopen(p, "d", "zones")
    s = design.state()
    assert s["step"] == "zones" and not s["steps"]["zones"]["accepted"] and s["steps"]["zones"]["session_id"] == "zs"
    m = s["steps"]["map"]
    assert (m["session_id"], m["status"]) == (None, "idle") and "base_round" not in m
    # the old session's files are moved aside as they were, and the step is empty again
    aside = design.dir / "map" / "before-reopen-1"
    assert {f.name: f.read_bytes() for f in aside.iterdir()} == kept and [f.name for f in (design.dir / "map").iterdir()] == [aside.name]
    assert design.rounds("map") == [] and design.read_changes("map") == {} and design.read_faults("map", 2) == []
    # the step after starts again: no last round, map-start, and its rounds count from 1
    rounds.accept(p, "d", "zones")
    v = dict(fields(rounds.build_instruction(design, "map")))
    assert (v["Last round"], v["Round to write"], v["Skill"].split(":")[-1]) == ("none", "1", "map-start")
    assert go(design, hand_in_caller(zones_map(1)), "map") == 1  # the file's own round agrees with the round to write
    assert rounds.step_rounds(design, "map") == [1] and design.state()["steps"]["map"]["status"] == "idle"
    assert texts(design)[-4:] == ["Zones reopened", "Zones accepted", "Map round 1 started", "Map round 1 arrived"]
    # a second Back makes a second folder; the first is as it was
    rounds.reopen(p, "d", "zones")
    assert [f.name for f in (design.dir / "map" / "before-reopen-2").iterdir()] == ["round-001.json"]
    assert {f.name: f.read_bytes() for f in aside.iterdir()} == kept and design.rounds("map") == []
    rounds.accept(p, "d", "zones")
    with pytest.raises(RoundError):
        rounds.reopen(p, "d", "map")  # only the step before the current one


def _three_steps(design, upto):
    """Zones, map and tasks each with rounds and a session, accepted up to `upto`; returns each later step's files as they were."""
    p = design.dir.parents[1]
    for step in ("zones", "map", "tasks"):
        design.write_round(step, zones_map(1)), design.write_round(step, zones_map(2))
        design.save_changes(step, {"comment": step})
        rounds._set(design, step, session_id=step + "-s")
        if step == upto:
            break
        rounds.accept(p, "d", step)
    return {step: {f.name: f.read_bytes() for f in (design.dir / step).iterdir()} for step in ("map", "tasks") if (design.dir / step).is_dir()}


def _once_per_step(design, presses):
    """The same design after Back pressed once per step: what a far Back must equal."""
    for step in presses:
        rounds.reopen(design.dir.parents[1], "d", step)
    return design.state(), sorted(str(f.relative_to(design.dir)) for f in design.dir.rglob("*") if f.name != "log.jsonl"), texts(design)


@pytest.mark.parametrize("upto, to, presses", [("tasks", "zones", ["map", "zones"]), ("done", "map", ["tasks", "map"]),
                                               ("done", "zones", ["tasks", "map", "zones"])])
def test_back_to_a_far_step_is_back_pressed_once_per_step(design, tmp_path, upto, to, presses):
    p, kept = design.dir.parents[1], _three_steps(design, upto)
    twin = shutil.copytree(design.dir, tmp_path / "twin" / design.dir.parent.name / "d")  # the same design, for the one-by-one presses
    rounds.reopen(p, "d", to)
    s = design.state()
    assert s["step"] == to and not s["steps"][to]["accepted"] and s["steps"][to]["session_id"] == to + "-s"  # its session goes on
    assert design.rounds(to) == [1, 2]  # the reopened step keeps its rounds
    later = ["map", "tasks"][["zones", "map"].index(to):]
    for step in later:  # every step after it: files set aside as they were, a fresh session, rounds from 1 again
        aside = design.dir / step / "before-reopen-1"
        assert {f.name: f.read_bytes() for f in aside.iterdir()} == kept[step] and [f.name for f in (design.dir / step).iterdir()] == [aside.name]
        st = s["steps"][step]
        assert (st["session_id"], st["status"], st["accepted"]) == (None, "idle", False) and design.rounds(step) == [] and design.read_changes(step) == {}
    assert texts(design)[-len(presses):] == [f"{rounds.NAMES[x]} reopened" for x in presses]  # one line per reopened step, the nearest first
    one = _once_per_step(Design(twin.parents[1], "d"), presses)
    assert (s, sorted(str(f.relative_to(design.dir)) for f in design.dir.rglob("*") if f.name != "log.jsonl"), texts(design)) == one
    # the steps after start again from 1
    rounds.accept(p, "d", to)
    nxt = later[0]
    assert dict(fields(rounds.build_instruction(design, nxt)))["Round to write"] == "1"


def test_back_to_a_far_step_is_refused_while_a_round_runs_and_never_goes_forward(design):
    p = design.dir.parents[1]
    _three_steps(design, "tasks")
    rounds._set(design, "tasks", status="running")
    with pytest.raises(RoundError):
        rounds.reopen(p, "d", "zones")
    assert design.state()["step"] == "tasks" and design.rounds("tasks") == [1, 2] and design.rounds("map") == [1, 2]
    rounds._set(design, "tasks", status="idle")
    with pytest.raises(RoundError):
        rounds.reopen(p, "d", "tasks")  # the current step itself is not a step back
    rounds.reopen(p, "d", "zones")
    with pytest.raises(RoundError):
        rounds.reopen(p, "d", "map")  # a step ahead


def test_reopen_takes_the_next_free_folder_and_writes_the_state_only_after_the_move(design, monkeypatch):
    p = design.dir.parents[1]
    design.write_round("zones", zones_map(1))
    rounds.accept(p, "d", "zones")
    design.write_round("map", zones_map(1))
    rounds._set(design, "map", session_id="ms")
    (design.dir / "map" / "before-reopen-2").mkdir()  # number 1 was removed by hand
    real = os.replace
    monkeypatch.setattr(rounds.os, "replace", lambda a, b: real(a, b) if "before-reopen" not in str(b) else (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        rounds.reopen(p, "d", "zones")
    s = design.state()  # the move failed: nothing of the state changed, the map is still the current step on its own session
    assert (s["step"], s["steps"]["zones"]["accepted"], s["steps"]["map"]["session_id"], design.rounds("map")) == ("map", True, "ms", [1])
    monkeypatch.undo()
    rounds.reopen(p, "d", "zones")  # folder 1 was made by the try that failed, 2 was there: the next free one is 3
    assert [f.name for f in (design.dir / "map" / "before-reopen-3").iterdir()] == ["round-001.json"] and design.rounds("map") == []
    assert design.state()["step"] == "zones"

def test_a_design_reopened_before_files_were_moved_aside_keeps_its_numbers(design):
    p = design.dir.parents[1]
    design.write_round("zones", zones_map(1))
    rounds.accept(p, "d", "zones")
    rounds._set(design, "map", base_round=design.write_round("map", zones_map(1)))  # as the old reopen left it
    assert rounds.step_rounds(design, "map") == [] and dict(fields(rounds.build_instruction(design, "map")))["Round to write"] == "2"
    assert go(design, hand_in_caller(zones_map(2)), "map") == 2 and rounds.step_rounds(design, "map") == [2]
    # its next Back moves both rounds aside, and the old mark must not hide the new round 1
    rounds.reopen(p, "d", "zones")
    rounds.accept(p, "d", "zones")
    assert go(design, hand_in_caller(zones_map(1)), "map") == 1 and rounds.step_rounds(design, "map") == [1]


def test_recovery_serves_a_finished_hand_in(design):
    p = design.dir.parents[1]
    rounds._set(design, "zones", status="running", pid=999999, session_id="s1")
    (design.dir / "zones" / "incoming.json").write_text(json.dumps(zones_map(1)))
    assert rounds.recover(p) == {"d/zones": "served"}
    assert design.rounds("zones") == [1] and design.state()["steps"]["zones"]["status"] == "idle"
    assert not (design.dir / "zones" / "incoming.json").exists()


def test_recovery_reruns_once_then_stops(design):
    p = design.dir.parents[1]
    rounds._set(design, "zones", status="running", pid=999999, session_id="s1")
    call = hand_in_caller(zones_map(1))
    assert rounds.recover(p, plugin=TEST_PLUGIN, call=call) == {"d/zones": "reran"}
    assert len(call.calls) == 1 and "cut off" in call.calls[0]["prompt"] and call.calls[0]["session_id"] == "s1"
    assert design.rounds("zones") == [1]
    # a second death: the state says running and that it already ran again
    rounds._set(design, "zones", status="running", pid=999999, recovered=True)
    assert rounds.recover(p, call=call) == {"d/zones": "stopped"}
    assert design.state()["steps"]["zones"]["status"] == "stopped" and len(call.calls) == 1


def test_recovery_after_our_stop_does_not_rerun(design):
    rounds._set(design, "zones", status="running", pid=999999, stop_requested=True)
    assert rounds.recover(design.dir.parents[1]) == {"d/zones": "stopped"}


def test_worker_gets_the_plugin_folder(design):
    call = hand_in_caller(zones_map(1))
    go(design, call)
    assert call.calls[0]["plugin"] == TEST_PLUGIN


def test_failed_last_round_faults_go_in_the_next_instruction(design):
    go(design, hand_in_caller(zones_map(1, bogus=1), zones_map(1, bogus=1), zones_map(1, bogus=1)))
    assert design.state()["steps"]["zones"]["status"] == "failed"
    text = rounds.build_instruction(design, "zones")
    assert "The last round failed these checks; fix them in this round:\n- " in text and "bogus" in text
    design.write_round("zones", zones_map(2))
    assert "failed these checks" not in rounds.build_instruction(design, "zones")


def test_stop_between_attempts_does_not_retry(design):
    base = hand_in_caller(zones_map(1, bogus=1), zones_map(1))

    def call(*a, **kw):
        result = base(*a, **kw)
        rounds._set(design, "zones", stop_requested=True)
        return result

    call.calls = base.calls
    assert go(design, call) is None and len(call.calls) == 1
    s = design.state()["steps"]["zones"]
    assert s["status"] == "stopped" and s["pid"] is None


def test_pid_is_cleared_when_the_call_returns(design):
    seen = []
    base = hand_in_caller(zones_map(1, bogus=1), zones_map(1))

    def call(*a, **kw):
        seen.append(design.state()["steps"]["zones"]["pid"])
        return base(*a, **kw)

    call.calls = base.calls
    go(design, call)
    assert seen == [None, None]


def test_stop_before_the_pid_is_stored_stops_the_call(design, monkeypatch):
    stopped = []
    monkeypatch.setattr(rounds.runner, "stop", stopped.append)

    def call(project, prompt, *, on_start, **kw):
        rounds._set(design, "zones", stop_requested=True)
        on_start(88)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        go(design, call)
    assert stopped == [88]


def _hidden(n):
    dec = {"id": "d1", "zone": "z1", "kind": "ordinary", "title": "T", "statement": "S", "details": "", "depends_on": [],
           "status": "pending", "from_agents": {}}
    return zones_map(n, phase="design", decisions=[dec | {"statement": "other"}]), dec


def test_hidden_change_is_still_a_fault_after_a_failed_round(design):
    bad, dec = _hidden(2)
    design.update_state(step="map")
    design.write_round("map", zones_map(1, phase="design", decisions=[dec]))
    assert go(design, hand_in_caller(bad), "map") == 2 and design.read_faults("map", 2)
    bad3, _ = _hidden(3)
    call = hand_in_caller(bad3)
    assert go(design, call, "map") == 3
    assert design.read_faults("map", 3) and design.state()["steps"]["map"]["status"] == "failed"
    v = dict(fields(call.calls[0]["prompt"]))  # the worker is told to build on the same round the check compares with
    assert v["Last round"] == str(design.dir / "map" / "round-001.json")


def test_recovery_does_not_store_a_round_twice(design):
    p = design.dir.parents[1]
    design.write_round("zones", zones_map(1))
    rounds._set(design, "zones", status="running", pid=999999, session_id="s1")
    (design.dir / "zones" / "incoming.json").write_text(json.dumps(zones_map(1)))  # stored, then the server died
    assert rounds.recover(p, call=hand_in_caller(None)) == {"d/zones": "served"}
    assert design.rounds("zones") == [1] and design.state()["steps"]["zones"]["status"] == "idle"
    assert not (design.dir / "zones" / "incoming.json").exists() and not (design.dir / "zones" / "review-001.json").exists()


def test_hand_in_not_utf8_is_a_fault_not_a_crash(design):
    p = design.dir.parents[1]
    rounds._set(design, "zones", status="running", pid=999999, session_id="s1")
    (design.dir / "zones" / "incoming.json").write_bytes(b"\xff\xfe\x00{")
    assert rounds.recover(p, plugin=TEST_PLUGIN, call=hand_in_caller(None)) == {"d/zones": "reran"}
    assert design.state()["steps"]["zones"]["status"] == "stopped"
    base = hand_in_caller(None)

    def bad(project, prompt, **kw):
        (design.dir / "zones" / "incoming.json").write_bytes(b"\xff\xfe")
        return base(project, prompt, **kw)

    assert go(design, bad) == 1 and design.read_faults("zones", 1)  # judged as a fault and sent back, no exception


def test_accept_needs_a_good_round(design):
    design.write_round("zones", zones_map(1, bogus=1), ["bad"])
    with pytest.raises(RoundError, match="no round has passed its checks"):
        rounds.accept(design.dir.parents[1], "d", "zones")


def test_start_from_is_the_last_good_round_of_the_step_before(design):
    design.write_round("zones", zones_map(1)), design.write_round("zones", zones_map(2), ["bad"])
    assert dict(fields(rounds.build_instruction(design, "map")))["Start from"] == str(design.dir / "zones" / "round-001.json")


def test_recovery_of_one_step_that_raises_does_not_stop_the_others(design):
    p = design.dir.parents[1]
    rounds._set(design, "zones", status="running", pid=999999)
    rounds._set(design, "map", status="running", pid=999999)
    (design.dir / "zones" / "incoming.json").write_text("{")  # reran: the call below raises
    (design.dir / "map" / "incoming.json").write_text(json.dumps(zones_map(1)))

    def boom(*a, **kw):
        raise OSError("no claude")

    assert rounds.recover(p, plugin=TEST_PLUGIN, call=boom) == {"d/zones": "stopped", "d/map": "served"}
    z = design.state()["steps"]["zones"]
    assert (z["status"], z["pid"], z["error"]) == ("stopped", None, "no claude")


def test_failed_first_map_round_is_still_a_first_round_and_keeps_the_first_notes(design):
    design.update_state(step="map")
    design.save_changes("map", {"comment": "hello"})
    bad = hand_in_caller(*[zones_map(1, bogus=1)] * 3)
    assert go(design, bad, step="map") == 1 and design.read_faults("map", 1)
    notes = design.dir / "map" / "first-notes.json"
    assert notes.exists()
    ok = hand_in_caller(zones_map(2))
    go(design, ok, step="map")
    v = dict(fields(ok.calls[0]["prompt"]))
    assert (v["Skill"].split(":")[-1], v["Last round"], v["Review"]) == ("map-start", "none", str(notes))


def talking(base, *said):
    """A worker that also says these lines on the stream."""
    def call(*a, on_stream=None, **kw):
        on_stream(list(said))
        return base(*a, **kw)
    return call


def test_the_stream_file_holds_the_running_round_and_starts_over_with_the_next(design):
    go(design, talking(hand_in_caller(zones_map(1)), "> Read: a.py", "  | 1"))
    s = design.read_stream()
    assert s["lines"][1:] == ["> Read: a.py", "  | 1"] and s["start"].startswith("Zones round 1, started 20")
    go(design, talking(hand_in_caller(zones_map(2)), "second"))
    assert design.read_stream()["lines"][1:] == ["second"] and design.read_stream()["start"].startswith("Zones round 2, started 20")


def test_every_line_of_the_stream_names_the_agent_in_the_task_breakdown(design):
    tasks_design(design)
    go(design, talking(two_agents([plan(1)], [verdict("good")]), "> Read: a.py", "  | 1"), "tasks")
    assert design.read_stream()["lines"][1:] == ["Builder: > Read: a.py", "Builder:   | 1", "Reviewer: > Read: a.py", "Reviewer:   | 1"]


def test_a_stream_that_cannot_be_written_does_not_fail_the_round(design):
    (design.dir / "stream.log").mkdir()
    assert go(design, talking(hand_in_caller(zones_map(1)), "lost")) == 1 and design.state()["steps"]["zones"]["status"] == "idle"


def test_after_a_restart_the_stream_keeps_its_lines_and_says_the_rest_is_not_shown(design, monkeypatch):
    p = design.dir.parents[1]
    design.stream(["Zones round 1, started t", "> Read: a.py"], new=True)
    rounds._set(design, "zones", status="running", pid=999999, session_id="s1")
    alive = iter([True])  # the worker lives on at the first look, then ends with nothing handed in
    monkeypatch.setattr(runner, "is_alive", lambda pid: next(alive, False))
    assert rounds.recover(p, plugin=TEST_PLUGIN, call=talking(hand_in_caller(zones_map(1)), "again")) == {"d/zones": "reran"}
    assert design.read_stream()["lines"] == ["Zones round 1, started t", "> Read: a.py", "The server restarted: the rest of this round cannot be shown.",
                                             "The server restarted: the round runs again.", "again"]


LONG = "A description the length of a paragraph, " * 4


def test_a_later_zones_round_without_its_list_of_changes_goes_back(design):
    assert go(design, hand_in_caller(zones_map(1))) == 1  # the first round has no list: its zones are the whole news
    bare = zones_map(2, report={"summary": "Two zones.", "zones": []})
    call = hand_in_caller(bare, zones_map(2))
    assert go(design, call) == 2 and len(call.calls) == 2 and design.read_faults("zones", 2) == []
    assert "- report.points: the list of the round's changes is empty" in call.calls[1]["prompt"]


def test_the_workers_long_zone_text_goes_back_and_the_humans_is_left_alone(design):
    mine = {"id": "z2", "title": "Two", "summary": LONG}
    design.save_changes("zones", {"new_zones": [mine]})  # before the first round: his first notes
    with_his = zones_map(1, zones=zones_map(1)["zones"] + [mine | {"state": "in_process"}])
    wordy = zones_map(1, zones=with_his["zones"] + [{"id": "z3", "title": "Three", "summary": LONG + "more", "state": "in_process"}])
    call = hand_in_caller(wordy, with_his)
    assert go(design, call) == 1 and len(call.calls) == 2 and design.read_faults("zones", 1) == []
    assert "- zones.2.summary: 168 characters; a zone's description is one short line under its name, at most 90" in call.calls[1]["prompt"]
    assert "zones.1." not in call.calls[1]["prompt"]
    # a later round: what he edits arrives in the review, and what did not change is not judged again
    design.save_changes("zones", {"zones": [{"id": "z1", "rename": "A name much longer than a planet can carry"}]})
    edited = zones_map(2, zones=[with_his["zones"][0] | {"title": "A name much longer than a planet can carry"}, with_his["zones"][1]])
    assert go(design, hand_in_caller(edited)) == 2 and design.read_faults("zones", 2) == []

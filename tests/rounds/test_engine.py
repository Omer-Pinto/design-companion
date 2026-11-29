import json
import os
import sys

import pytest

from design_companion import rounds
from design_companion.rounds import RoundError, run_round
from design_companion.store import Design

from helpers import TEST_PLUGIN, hand_in_caller, zones_map


def go(d, call, step="zones", **kw):
    return run_round(d.dir.parents[1], "d", step, plugin=TEST_PLUGIN, call=call, **kw)


def fields(prompt):
    return [l.split(": ", 1) for l in prompt.splitlines()[2:] if ": " in l and l.split(": ")[0][:1].isupper()]


def test_instruction_lines_in_contract_order(design):
    text = rounds.build_instruction(design, "zones")
    names = [n for n, _ in fields(text)]
    assert names == ["Skill", "Project", "Design folder", "Feature", "Round to write", "Last round", "Review",
                     "Start from", "Hand in", "Open work", "Check", "Merge"]
    v = dict(fields(text))
    assert v["Skill"] == "design-companion:zones-planner"
    opening = text.splitlines()[0]
    assert opening.startswith("You are running with all permissions") and opening.endswith("Write only inside the design folder.")
    assert "Use them only for this job" in opening and text.count("all permissions") == 1
    assert v["Project"] == str(design.dir.parents[1]) and v["Design folder"] == f"{design.dir}/"
    assert (v["Round to write"], v["Last round"], v["Review"], v["Start from"]) == ("1", "none", "none", "none")
    assert v["Hand in"] == str(design.dir / "zones" / "incoming.json")
    assert v["Check"].endswith("design_companion.model.check") and v["Check"].startswith(sys.executable)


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


def test_tasks_need_an_object(design):
    design.update_state(step="tasks")
    call = hand_in_caller([1], {"waves": []})
    assert go(design, call, "tasks") == 1 and len(call.calls) == 2
    assert design.read_round("tasks", 1) == {"waves": []}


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
    design.write_round("map", zones_map(1)), design.write_round("map", zones_map(2))
    rounds._set(design, "zones", session_id="zs")
    rounds._set(design, "map", session_id="ms")
    design.save_changes("map", {"comment": "x"})
    rounds.reopen(p, "d", "zones")
    s = design.state()
    assert s["step"] == "zones" and not s["steps"]["zones"]["accepted"] and s["steps"]["zones"]["session_id"] == "zs"
    m = s["steps"]["map"]
    assert (m["session_id"], m["base_round"], m["status"]) == (None, 2, "idle")
    assert design.rounds("map") == [1, 2] and design.read_changes("map") == {}
    # the step after starts again: no last round, map-start, numbers keep climbing
    rounds.accept(p, "d", "zones")
    v = dict(fields(rounds.build_instruction(design, "map")))
    assert (v["Last round"], v["Round to write"], v["Skill"].split(":")[-1]) == ("none", "3", "map-start")
    with pytest.raises(RoundError):
        rounds.reopen(p, "d", "map")  # only the step before the current one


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


def test_second_run_round_on_a_running_step_is_refused(design):
    inner = []

    def call(project, prompt, *, on_start, **kw):
        on_start(5)
        with pytest.raises(RoundError):
            go(design, hand_in_caller(None))
        inner.append(1)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        go(design, call)
    assert inner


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
    with pytest.raises(RoundError, match="no good round"):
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

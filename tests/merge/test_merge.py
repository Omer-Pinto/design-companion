import json

import pytest

from design_companion.merge.__main__ import main
from design_companion.merge.merge import MergeError, merge
from design_companion.model.compare import compare_rounds
from design_companion.model.map import Map
from design_companion.model.reply import Reply
from test_rules import FORK, dec, make, report

ZONES = [{"id": "a", "title": "A", "summary": "", "state": "in_process"},
         {"id": "b", "title": "B", "summary": "", "state": "in_process"}]


def reply(decisions=(), **kw):
    return Reply.model_validate({"map_id": "m", "round": 1, "sent_by": "human", "settings": {"agent_runway": 3},
                                 "decisions": list(decisions)} | kw)


def run(decisions, marks=(), zones=ZONES, **kw):
    last = Map.model_validate(make(decisions, zones=zones))
    new, work = merge(last, reply(marks, **kw))
    return last, new, work


def by_id(new, id):
    return next(d for d in new["decisions"] if d["id"] == id)


def ok(new, last):
    """The new map passes the map's check, and says everything that differs from the last round."""
    m = Map.model_validate(new)
    assert compare_rounds(last, m) == []
    return m


def test_approve():
    last, new, work = run([dec("x", status="pending")], [{"id": "x", "mark": "approve"}])
    assert by_id(new, "x")["status"] == "approved"
    assert new["round"] == 2 and new["sent_by"] == "agents"
    ok(new, last)
    assert work["comments_to_answer"] == work["needs_details"] == []


def test_needs_details_stays_open_and_is_listed():
    last, new, work = run([dec("x", status="pending")], [{"id": "x", "mark": "needs_details", "comment": "why?"}])
    assert by_id(new, "x")["status"] == "pending"
    assert work["needs_details"] == [{"id": "x", "comment": "why?"}]
    ok(new, last)


def test_reject_removes_and_flags_dependents_in_another_zone_without_removing_them():
    ds = [dec("x"), dec("y", "b", depends_on=["x"]), dec("z", "b", depends_on=["y"]), dec("w")]
    last, new, work = run(ds, [{"id": "x", "mark": "reject"}])
    assert [d["id"] for d in new["decisions"]] == ["y", "z", "w"]
    assert work["candidates_for_removal"] == ["y", "z"]
    assert work["dangling_links"] == [{"id": "y", "removed": ["x"]}]
    assert new["report"]["zones"][0]["removed"] == [{"id": "x", "statement": "x.", "why": "Rejected by the human."}]
    with pytest.raises(Exception, match="does not exist"):  # the worker must still cut the link: not a valid Map yet
        Map.model_validate(new)


def test_reject_in_a_done_zone_makes_it_open_again():
    done = [{"id": "a", "title": "A", "summary": "", "state": "complete"}]
    last, new, work = run([dec("x")], [{"id": "x", "mark": "reject"}], zones=done)
    assert new["zones"][0]["state"] == "in_process"
    ok(new, last)


def test_keep_keeps_what_hangs_only_under_it():
    ds = [dec("x"), dec("y", "b", depends_on=["x"]), dec("z", "b", depends_on=["y"]), dec("v", "b", depends_on=["x", "z"])]
    last, new, work = run(ds, [{"id": "x", "mark": "reject"}, {"id": "y", "mark": "keep"}])
    assert work["candidates_for_removal"] == ["v"]  # z hangs only under y; v also hangs under x


def test_a_leftover_keep_is_ignored():
    last, new, work = run([dec("x")], [{"id": "x", "mark": "keep"}])
    assert work["candidates_for_removal"] == []


def test_same_id_twice_is_refused():
    with pytest.raises(MergeError, match="twice"):
        run([dec("x")], [{"id": "x", "mark": "approve"}, {"id": "x", "comment": "c"}])
    with pytest.raises(MergeError, match="twice"):
        merge(Map.model_validate(make([dec("x")], zones=ZONES)), reply(zones=[{"id": "a"}, {"id": "a"}]))


def test_needs_details_with_a_choice_is_refused():
    with pytest.raises(MergeError, match="needs_details"):
        run([dec("x", **FORK)], [{"id": "x", "mark": "needs_details", "choice": "o1"}])


def test_fork_choice_becomes_the_decision():
    last, new, work = run([dec("x", **FORK, recommended="o1")], [{"id": "x", "choice": "o2"}])
    d = by_id(new, "x")
    assert (d["statement"], d["status"], d["options"], d["recommended"]) == ("two", "approved", [], None)
    ok(new, last)
    with pytest.raises(MergeError, match="no fork option"):
        run([dec("x", **FORK)], [{"id": "x", "choice": "o9"}])


@pytest.mark.parametrize("mark", ["prototype_worked", "prototype_failed"])
def test_finished_prototype_is_left_for_the_worker(mark):
    last, new, work = run([dec("p", kind="prototype", status="pending")], [{"id": "p", "mark": mark, "comment": "at /mock"}])
    assert by_id(new, "p")["kind"] == "prototype"
    assert work["finished_prototypes"] == [{"id": "p", "outcome": mark.removeprefix("prototype_"), "comment": "at /mock"}]
    ok(new, last)


def test_dont_prototype_removes_the_node():
    last, new, work = run([dec("p", kind="prototype", status="pending")], [{"id": "p", "mark": "reject", "comment": "no"}])
    assert new["decisions"] == []
    assert new["report"]["zones"][0]["removed"][0]["why"] == "Not prototyped, as the human asked."
    ok(new, last)


def test_comment_only_changes_no_state_and_is_listed():
    last, new, work = run([dec("x")], [{"id": "x", "comment": "hm"}])
    assert work["comments_to_answer"] == [{"id": "x", "comment": "hm"}]
    assert by_id(new, "x") == last.decisions[0].model_dump(mode="json")
    ok(new, last)


def test_zone_rename_reopen_and_comment():
    done = [{"id": "a", "title": "A", "summary": "", "state": "complete"}, ZONES[1]]
    last = Map.model_validate(make([dec("x")], zones=done))
    new, work = merge(last, reply(zones=[{"id": "a", "mark": "reopen", "comment": "more", "rename": "Alpha"},
                                         {"id": "b", "comment": "note"}]))
    assert (new["zones"][0]["title"], new["zones"][0]["state"]) == ("Alpha", "in_process")
    assert work["reopened_zones"] == [{"zone": "a", "comment": "more"}]
    assert work["zone_comments"] == [{"zone": "a", "comment": "more"}, {"zone": "b", "comment": "note"}]
    ok(new, last)


def test_zones_phase_delete_edit_add():
    last = Map.model_validate(make([], phase="zones", zones=ZONES))
    new, work = merge(last, reply(zones=[{"id": "a", "delete": True}, {"id": "b", "summary": "New text."}],
                                  new_zones=[{"id": "c", "title": "C", "summary": "Fresh."}]))
    assert [(z["id"], z["summary"], z["state"]) for z in new["zones"]] == [("b", "New text.", "in_process"), ("c", "Fresh.", "in_process")]
    Map.model_validate(new)
    with pytest.raises(MergeError, match="zones phase"):
        merge(Map.model_validate(make()), reply(zones=[{"id": "a", "delete": True}]))


def test_settings_round_and_per_round_fields_are_renewed():
    last = Map.model_validate(make([dec("x", from_agents={"change": "new", "change_note": "n", "reply": "r"})],
                                   report=report(added=["x"]) | {"points": [{"text": "Added x.", "sub": ["Because."]}]}))
    new, _ = merge(last, reply(settings={"agent_runway": 5, "max_new_per_round": 2},
                               restored_from={"round": 1, "note": "back"}))
    assert new["settings"] == {"agent_runway": 5, "max_new_per_round": 2, "expand_zones": None}
    assert new["restored_from"] is None
    assert new["report"] == {"summary": "", "progress": None, "points": [], "zones": []}  # the last round's list is not carried
    assert by_id(new, "x")["from_agents"] == {"change": None, "change_note": "", "reply": ""}
    ok(new, last)


def test_untouched_decisions_come_out_letter_for_letter():
    ds = [dec("x", details="Ünï \"quoted\"\n", status="pending", depends_why={}), dec("y", "b", depends_on=["x"], depends_why={"x": "w"}),
          dec("z", **FORK, recommended="o1"), dec("t")]
    last, new, _ = run(ds, [{"id": "t", "mark": "approve", "comment": "c"}])
    for before in last.decisions[:3]:
        assert json.dumps(by_id(new, before.id)) == json.dumps(before.model_dump(mode="json"))


@pytest.mark.parametrize("marks,zones,msg", [
    ([{"id": "nope", "mark": "approve"}], [], "nope"),
    ([], [{"id": "nope"}], "nope"),
    ([{"id": "x", "mark": "prototype_worked"}], [], "cannot take"),
    ([{"id": "x", "mark": "needs_details"}, {"id": "p", "mark": "approve"}], [], "cannot take"),
])
def test_unknown_names_and_wrong_marks_are_refused(marks, zones, msg):
    ds = [dec("x"), dec("p", kind="prototype")]
    with pytest.raises(MergeError, match=msg):
        merge(Map.model_validate(make(ds)), reply(marks, zones=zones))


def test_reply_for_another_map_or_round_is_refused():
    last = Map.model_validate(make())
    for kw in ({"round": 2}, {"map_id": "other"}):
        with pytest.raises(MergeError, match="the reply is for"):
            merge(last, reply(**kw))


def test_program(tmp_path, capsys):
    paths = [tmp_path / n for n in ("map.json", "reply.json", "new.json", "work.json")]
    paths[0].write_text(json.dumps(make([dec("x", status="pending")])))
    paths[1].write_text(reply([{"id": "x", "mark": "approve"}]).model_dump_json())
    assert main([str(p) for p in paths]) == 0
    assert json.loads(paths[2].read_text())["decisions"][0]["status"] == "approved"
    assert "report" in json.loads(paths[3].read_text())
    paths[1].write_text(reply([{"id": "nope"}]).model_dump_json())
    assert main([str(p) for p in paths]) == 1
    assert "nope" in capsys.readouterr().err


def test_approve_with_a_choice_on_a_fork_applies_the_choice():
    _, new, _ = run([dec("x", **FORK)], [{"id": "x", "mark": "approve", "choice": "o2"}])
    assert (by_id(new, "x")["statement"], by_id(new, "x")["status"]) == ("two", "approved")


def test_settings_the_reply_does_not_carry_are_kept():
    last = Map.model_validate(make([], settings={"agent_runway": 2, "max_new_per_round": 4}))
    new, _ = merge(last, reply(settings={"agent_runway": 5}))
    assert new["settings"] == {"agent_runway": 5, "max_new_per_round": 4, "expand_zones": None}


def test_general_comment_reaches_the_worker():
    assert run([], comment="hello")[2]["general_comment"] == "hello"
    assert "general_comment" not in run([])[2]

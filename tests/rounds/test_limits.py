"""The round's two limits (most new decisions, zones open for new decisions) are part of the round check."""
import json

import pytest

from design_companion import rounds
from design_companion.rounds import run_round

from helpers import TEST_PLUGIN, hand_in_caller, zones_map

OVER = "decisions: 3 new decisions, but the most allowed in this round is 2"
SHUT = "decisions.2.zone: n1 is new in zone z2, which was not open for new decisions in this round"


def dec(id, zone="z1", **more):
    return {"id": id, "zone": zone, "kind": "ordinary", "title": "T", "statement": "S", "details": "", "depends_on": [],
            "status": "pending", "from_agents": {}} | more


OLD = [dec("a"), dec("b", "z2")]


def a_map(n, decisions, added=(), changed=(), **settings):
    zones = [{"id": z, "title": z, "summary": "s", "state": "in_process"} for z in ("z1", "z2", "z3")]
    report = {"summary": "s", "points": [{"text": "p"}], "zones": [{"zone": "z1", "summary": "s", "added": list(added), "changed": list(changed),
                                         "back_for_approval": [], "removed": []}]}
    return zones_map(n, phase="design", zones=zones, decisions=decisions, report=report, settings={"agent_runway": 3} | settings)


def grown(n, *new, **settings):
    """Round n: the old decisions and these new ones, `id` or `(id, zone)`."""
    new = [dec(*x) if isinstance(x, tuple) else dec(x) for x in new]
    return a_map(n, OLD + new, added=[d["id"] for d in new], **settings)


def start(design, review=None, **settings):
    """The map step with round 1 stored and the human's review of it waiting to be sent."""
    design.update_state(step="map")
    design.write_round("map", a_map(1, OLD, **settings))
    if review is not None:
        design.save_changes("map", review)
    return design


def go(d, *hand_ins):
    call = hand_in_caller(*hand_ins)
    n = run_round(d.dir.parents[1], "d", "map", plugin=TEST_PLUGIN, call=call)
    return call, d.read_faults("map", n)


def limits(most=None, only=None, **more):
    """A review with the two limits, and whatever else the human sent."""
    return {"settings": {"agent_runway": 3, "max_new_per_round": most, "expand_zones": only}} | more


def test_over_the_limit_goes_back_twice_then_is_shown_failed(design):
    call, faults = go(start(design, limits(2)), grown(2, "n1", "n2", "n3", max_new_per_round=9))  # what the worker echoes does not count
    assert faults == [OVER] and len(call.calls) == 3 and f"- {OVER}" in call.calls[1]["prompt"]
    assert design.state()["steps"]["map"]["status"] == "failed"
    # the retry is judged the same: against the last good round, by the review of that round
    assert go(design, grown(3, "n1", "n2", "n3"))[1] == [OVER]
    assert go(design, grown(4, "n1", "n2"))[1] == []


def test_over_the_limit_fixed_on_the_return(design):
    call, faults = go(start(design, limits(2)), grown(2, "n1", "n2", "n3"), grown(2, "n1", "n2"))
    assert faults == [] and len(call.calls) == 2


def test_a_replacement_of_a_rejected_decision_counts(design):
    review = limits(1, decisions=[{"id": "a", "mark": "reject"}])
    m = a_map(2, [OLD[1], dec("n1"), dec("n2")], added=["n1", "n2"])
    m["report"]["zones"][0]["removed"] = [{"id": "a", "statement": "S", "why": "rejected"}]
    assert go(start(design, review), m)[1] == ["decisions: 2 new decisions, but the most allowed in this round is 1"]


def test_a_new_decision_in_a_zone_that_is_not_open_is_refused(design):
    call, faults = go(start(design, limits(only=["z1"])), grown(2, ("n1", "z2"), ("n2", "z1")))
    assert faults == [SHUT] and len(call.calls) == 3 and f"- {SHUT}" in call.calls[2]["prompt"]


@pytest.mark.parametrize("review", [
    limits(only=["z1", "z2"]),
    limits(only=["z1"], zones=[{"id": "z2", "mark": "reopen"}]),
    limits(only=["z1"], zones=[{"id": "z2", "comment": "what about x?"}]),
    limits(only=["z1"], decisions=[{"id": "b", "comment": "not sure"}]),  # b is in z2
    limits(only=["z1"], decisions=[{"id": "b", "mark": "approve"}]),
    limits(),  # no zones named: all
    limits(only=[]),  # an empty list is all zones too
])
def test_a_new_decision_where_the_human_opened_or_spoke_passes(design, review):
    assert go(start(design, review), grown(2, ("n1", "z2"), ("n2", "z1")))[1] == []


def test_changing_an_existing_decision_in_a_shut_zone_is_no_fault(design):
    m = a_map(2, [OLD[0], OLD[1] | {"statement": "reworded"}], changed=["b"])
    assert go(start(design, limits(0, ["z1"])), m)[1] == []


def test_a_setting_the_review_leaves_out_is_the_last_rounds(design):
    assert go(start(design, {"settings": {"agent_runway": 5}}, max_new_per_round=2), grown(2, "n1", "n2", "n3"))[1] == [OVER]


def test_a_limit_the_review_takes_away_is_gone(design):
    assert go(start(design, limits(), max_new_per_round=2, expand_zones=["z1"]), grown(2, "n1", "n2", ("n3", "z2")))[1] == []


def test_the_first_map_round_has_no_review_and_no_limit(design):
    design.update_state(step="map")
    rounds._set(design, "map", base_round=design.write_round("map", a_map(1, OLD)))  # an older session's round: not the last round
    assert go(design, grown(2, "n1", "n2", ("n3", "z2"), max_new_per_round=1, expand_zones=["z3"]))[1] == []


def test_new_is_counted_against_a_round_that_was_brought_back(design):
    start(design)
    design.write_round("map", grown(2, "n1"))
    design.restore("map", 1, "back")  # round 3 is round 1 again
    design.save_changes("map", limits(1))
    assert go(design, grown(4, "n1", "n2"))[1] == ["decisions: 2 new decisions, but the most allowed in this round is 1"]


def test_a_rejected_decision_that_comes_back_under_its_id_is_new(design):
    review = limits(1, ["z1"], decisions=[{"id": "b", "mark": "reject"}])  # b was in z2, which his mark opens
    m = a_map(2, [OLD[0], dec("n1"), dec("b", "z3")], added=["n1"], changed=["b"])
    assert go(start(design, review), m)[1] == ["decisions: 2 new decisions, but the most allowed in this round is 1",
                                               "decisions.2.zone: b is new in zone z3, which was not open for new decisions in this round"]


# one of each way it breaks: a part of the wrong kind (AttributeError), a number of the wrong kind (TypeError), not JSON
@pytest.mark.parametrize("review", ['{"settings": {"expand_zones": ["z1"]}, "zones": ["x"]}',
                                    '{"settings": {"max_new_per_round": "4"}}', "{"])
def test_a_review_that_cannot_be_read_does_not_fail_the_round(design, review):
    start(design)
    (design.dir / "map" / "review-001.json").write_text(review)
    call, faults = go(design, grown(2, "n1", "n2", "n3"))
    assert faults == [] and len(call.calls) == 1 and design.state()["steps"]["map"]["status"] == "idle"
    assert "Your changes on Map round 1 could not be read: the limits you set for the round were not checked" in [l["text"] for l in design.read_log()]


def test_recovery_does_not_serve_a_hand_in_over_the_limit(design):
    start(design)
    (design.dir / "map" / "review-001.json").write_text(json.dumps(limits(2)))
    (design.dir / "map" / "incoming.json").write_text(json.dumps(grown(2, "n1", "n2", "n3")))
    rounds._set(design, "map", status="running", pid=999999)
    call = hand_in_caller(grown(2, "n1", "n2"))
    assert rounds.recover(design.dir.parents[1], plugin=TEST_PLUGIN, call=call) == {"d/map": "reran"}
    assert len(call.calls) == 1 and design.read_faults("map", 2) == []


def _first(title):
    """A first map round over one zone with this name."""
    zones = [{"id": "z1", "title": title, "summary": "First.", "state": "in_process"}]
    return zones_map(1, phase="design", zones=zones, report={"summary": "s", "points": [{"text": "p"}], "zones": []})


def test_a_first_map_round_keeps_the_humans_long_zone_name(design):
    """The accepted zones tell the check whose words a zone's name is: his stand, whatever their length."""
    his = "A zone name he wrote himself, as long as he liked"
    design.write_round("zones", zones_map(1, zones=_first(his)["zones"]))
    design.update_state(step="map")
    call, faults = go(design, _first(his))
    assert faults == [] and len(call.calls) == 1


def test_a_first_map_round_that_renames_a_zone_too_long_goes_back(design):
    design.write_round("zones", zones_map(1, zones=_first("One")["zones"]))
    design.update_state(step="map")
    call, faults = go(design, _first("A zone name the agent made up, far too long"), _first("One"))
    assert faults == [] and len(call.calls) == 2 and "- zones.0.title: " in call.calls[1]["prompt"]

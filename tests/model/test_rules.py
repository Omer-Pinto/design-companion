import copy

import pytest
from pydantic import ValidationError

from design_companion.model.map import Map


def dec(id, zone="a", **kw):
    d = {"id": id, "zone": zone, "kind": "ordinary", "title": id, "statement": id + ".", "details": "",
         "depends_on": [], "status": "approved", "from_agents": {}}
    return d | kw


def make(decisions=None, zones=None, **kw):
    m = {"map_id": "m", "title": "M", "phase": "design", "round": 1, "sent_by": "agents",
         "settings": {"agent_runway": 3}, "report": {"summary": "s"},
         "zones": zones or [{"id": "a", "title": "A", "summary": "", "state": "in_process"}],
         "decisions": decisions if decisions is not None else [dec("x"), dec("y", depends_on=["x"])]}
    return m | kw


def faults(m):
    """Every fault as 'place: message', read from the refusal of the class."""
    try:
        Map.model_validate(m)
    except ValidationError as e:
        return [".".join(map(str, x["loc"])) + ": " + x["msg"] for x in e.errors()]
    return []


def report(**zone):
    return {"summary": "s", "zones": [{"zone": "a", "summary": "", "added": [], "changed": [],
                                       "back_for_approval": [], "removed": []} | zone]}


FORK = {"status": "fork", "options": [{"id": "o1", "text": "one"}, {"id": "o2", "text": "two"}]}
COMPLETE = [{"id": "a", "title": "A", "summary": "", "state": "complete"}]

# rule number: (good map, broken map, the one fault)
RULES = {
    1: (make(), make([dec("x", depends_on=["db-cache"])]),
        "decisions.0.depends_on.0: depends on db-cache, which does not exist"),
    2: (make([dec("x"), dec("y", depends_on=["x"])]),
        make([dec("x", kind="prototype"), dec("y", depends_on=["x"])]),
        "decisions.1.depends_on.0: depends on x, which is a prototype"),
    3: (make(), make([dec("x", depends_on=["y"]), dec("y", depends_on=["x"])]),
        "decisions.1.depends_on: closes a circle: x -> y -> x"),
    4: (make([dec("x", **FORK, recommended="o1")]), make([dec("x", **FORK, recommended="o3")]),
        "decisions.0.recommended: o3 is not one of its options"),
    5: (make([dec("x", **FORK)]), make([dec("x", status="pending", options=[{"id": "o", "text": "t"}])]),
        "decisions.0.options: has options but is pending, not a fork"),
    6: (make(), make([dec("x", zone="nope")]), "decisions.0.zone: is in nope, which does not exist"),
    7: (make(), make([dec("x"), dec("x")]), "decisions.1.id: x is also the id of decisions.0"),
    8: (make([dec("x"), dec("y", depends_on=["x"], depends_why={"x": "why"})]),
        make([dec("x"), dec("y", depends_on=["x"], depends_why={"z": "why"})]),
        "decisions.1.depends_why.z: explains z, which is not in its depends_on"),
    9: (make(zones=COMPLETE), make([dec("x", status="pending")], zones=COMPLETE),
        "zones.0.state: is complete, but x is pending"),
    10: (make(report=report(added=["x"], removed=[{"id": "gone", "statement": "s", "why": "w"}])),
         make(report=report(added=["nope"])), "report.zones.0.added.0: names nope, which is not in the map"),
    11: (make([], phase="zones"), make(phase="zones"), "decisions: the zones phase holds no decisions"),
}


@pytest.mark.parametrize("n", RULES)
def test_good_map_passes(n):
    assert faults(RULES[n][0]) == []


@pytest.mark.parametrize("n", RULES)
def test_broken_map_names_the_place(n):
    assert faults(RULES[n][1]) == [RULES[n][2]]


def test_removed_in_report_but_still_in_map():
    m = make(report=report(removed=[{"id": "x", "statement": "s", "why": "w"}]))
    assert faults(m) == ["report.zones.0.removed.0.id: names x as removed, but it is in the map"]


def test_a_map_breaking_three_rules_reports_all_three_in_the_order_found():
    m = make([dec("x", zone="nope", depends_on=["gone"]), dec("x")])
    assert faults(m) == [
        "decisions.1.id: x is also the id of decisions.0",
        "decisions.0.depends_on.0: depends on gone, which does not exist",
        "decisions.0.zone: is in nope, which does not exist",
    ]


def test_a_long_chain_does_not_hit_the_recursion_limit():
    n = 5000
    chain = [dec("d0")] + [dec(f"d{i}", depends_on=[f"d{i - 1}"]) for i in range(1, n)]
    assert faults(make(chain)) == []
    chain[0]["depends_on"] = [f"d{n - 1}"]  # close it into one big circle
    (fault,) = faults(make(chain))
    assert fault.startswith("decisions.1.depends_on: closes a circle: d0 -> d4999 -> d4998")


def test_unknown_field_and_wrong_word_are_refused():
    assert faults(make() | {"extra": 1}) == ["extra: Extra inputs are not permitted"]
    bad = copy.deepcopy(make())
    bad["decisions"][0]["status"] = "done"
    assert faults(bad)[0].startswith("decisions.0.status:")

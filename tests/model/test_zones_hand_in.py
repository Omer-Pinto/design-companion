"""What a zones-phase hand-in is held to: its list of changes from the second round on, and short names and descriptions of the worker's own."""
import json

from design_companion.merge.merge import merge
from design_companion.model import limits
from design_companion.model.check import hand_in_faults, main
from design_companion.model.map import Map
from design_companion.model.reply import Reply

LONG_TITLE = "/scratch commands and command line"  # 34 characters, from a real run
LONG_SUMMARY = ("The script that reads a Claude Code session's transcript: today it returns only the last reply; here it must "
                "return the last few turns, each with what the user wrote and what Claude answered, with no model call.")
POINTS = [{"text": "Kept 'Local site' and 'Review page' apart: one is the server, the other the browser page"}]


def zone(id, title="Short", summary="One short line."):
    return {"id": id, "title": title, "summary": summary, "state": "in_process"}


def zmap(n, zones, **report):
    return {"map_id": "m", "title": "M", "phase": "zones", "round": n, "sent_by": "agents", "settings": {"agent_runway": 3},
            "report": {"summary": "s"} | report, "zones": zones, "decisions": []}


def faults(new, last=None, review=None):
    return hand_in_faults(Map.model_validate(new), last and Map.model_validate(last), review)


def test_the_first_round_needs_no_list_and_every_later_one_does():
    one = zmap(1, [zone("a")])
    assert faults(one) == []  # its zones are the whole news
    assert faults(zmap(2, [zone("a")]), one) == ["report.points: the list of the round's changes is empty; write at least one point"]
    assert faults(zmap(2, [zone("a")], points=POINTS), one) == []


def test_the_list_of_a_zones_round_is_held_short_like_the_maps():
    wall = [{"text": "p", "sub": ["s"] * 7}, {"text": "x" * 317}] + [{"text": "p"}] * 11
    assert faults(zmap(2, [zone("a")], points=wall), zmap(1, [zone("a")])) == [
        "report.points: 13 points; the list is at most 12",
        "report.points.0.sub: 7 sub-points; a point holds at most 6",
        "report.points.1.text: 317 characters; a point is one short line, at most 100"]


def test_the_summary_of_a_zones_round_is_held_as_short_as_the_maps_with_the_same_line():
    most = limits.read()["map"]["summary"]
    line = f"report.summary: {most + 1} characters; the round's summary is one or two short sentences, at most {most}"
    assert faults(zmap(1, [zone("a")], summary="x" * (most + 1))) == [line]  # the first round too
    assert faults(zmap(2, [zone("a")], summary="x" * (most + 1), points=POINTS), zmap(1, [zone("a")])) == [line]
    assert faults(zmap(1, [zone("a")], summary="x" * most)) == []
    design = zmap(2, [zone("a")], summary="x" * (most + 1), points=POINTS) | {"phase": "design"}
    assert faults(design) == [line]


def test_the_workers_own_long_name_and_description_go_back():
    most = limits.read()["zones"]  # one character over the file's numbers goes back; as long as them passes
    said = faults(zmap(1, [zone("a"), zone("b", "x" * (most["title"] + 1), "y" * (most["summary"] + 1))]))
    assert [(f.split(": ")[0], f.endswith(f"at most {most[k]}")) for f, k in zip(said, ("title", "summary"))] == [
        ("zones.1.title", True), ("zones.1.summary", True)] and len(said) == 2
    assert faults(zmap(1, [zone("a", "x" * most["title"], "y" * most["summary"])])) == []


def test_what_the_human_wrote_is_never_judged():
    one = zmap(1, [zone("a"), zone("b")])
    new = zmap(2, [zone("a", LONG_TITLE, LONG_SUMMARY), zone("b", summary=LONG_SUMMARY), zone("c", LONG_TITLE, LONG_SUMMARY)], points=POINTS)
    review = {"sent_by": "human", "zones": [{"id": "a", "rename": LONG_TITLE, "summary": LONG_SUMMARY}, {"id": "b", "summary": LONG_SUMMARY}],
              "new_zones": [{"id": "c", "title": LONG_TITLE, "summary": LONG_SUMMARY}]}
    assert faults(new, one, review) == []
    assert len(faults(new, one, {})) == 5  # the same texts with no review that holds them are the worker's
    # he renamed a only: the description the worker then made long is the worker's
    assert faults(new, one, review | {"zones": [{"id": "a", "rename": LONG_TITLE}]}) == [
        f"zones.0.summary: {len(LONG_SUMMARY)} characters; a zone's description is one short line under its name, at most 90",
        f"zones.1.summary: {len(LONG_SUMMARY)} characters; a zone's description is one short line under its name, at most 90"]
    # before the first round: the zones of his first notes
    assert faults(zmap(1, [zone("c", LONG_TITLE, LONG_SUMMARY)]), None, {"new_zones": review["new_zones"]}) == []
    # a review saved broken exempts nothing and never raises, whatever stands where a list or a text should
    for broken in ({"zones": "broken", "new_zones": [7]}, {"zones": 7, "new_zones": 3.5}, {"zones": {"a": 1}, "new_zones": None},
                   {"zones": [{"id": "a", "rename": [LONG_TITLE], "summary": {"x": 1}}, {"id": ["a"], "summary": LONG_SUMMARY}, [], None],
                    "new_zones": [{"id": {}, "title": LONG_TITLE}, {"id": "c", "title": 5, "summary": [LONG_SUMMARY]}]}, [], "text", 7):
        assert len(faults(new, one, broken)) == 5, broken


def test_a_zone_that_did_not_change_is_not_judged_for_the_text_it_had():
    one = zmap(1, [zone("a", LONG_TITLE, LONG_SUMMARY), zone("b")])
    assert faults(zmap(2, [zone("a", LONG_TITLE, LONG_SUMMARY), zone("b")], points=POINTS), one) == []
    longer = zmap(2, [zone("a", LONG_TITLE, LONG_SUMMARY + " And more."), zone("b")], points=POINTS)
    assert [f.split(":")[0] for f in faults(longer, one)] == ["zones.0.summary"]  # reworded by the worker: his again


def test_the_check_program_takes_the_last_round_and_the_review_in_any_order(tmp_path, capsys):
    def write(name, data):
        (tmp_path / name).write_text(json.dumps(data))
        return str(tmp_path / name)
    one = write("one.json", zmap(1, [zone("a")]))
    review = write("review.json", {"map_id": "m", "round": 1, "sent_by": "human", "settings": {"agent_runway": 3},
                                   "zones": [{"id": "a", "rename": LONG_TITLE}]})
    two = write("two.json", zmap(2, [zone("a", LONG_TITLE)], points=POINTS))
    assert main([two, one, review]) == 0 and main([two, review, one]) == 0 and capsys.readouterr().out == ""
    assert main([two, one]) == 1
    assert capsys.readouterr().out == "zones.0.title: 34 characters; a zone's name sits under its planet, two or three words, at most 24\n"
    first = write("first.json", zmap(1, [zone("a", LONG_TITLE)]))
    assert main([first, review]) == 0  # the first round, with his first notes and no last round
    assert main([two, one, one]) == 2 and main([]) == 2


def test_the_merge_gives_a_zones_round_a_fresh_empty_list():
    last = Map.model_validate(zmap(2, [zone("a"), zone("b")], points=POINTS, summary="What round 2 said."))
    reply = Reply.model_validate({"map_id": "m", "round": 2, "sent_by": "human", "settings": {"agent_runway": 3}, "comment": "merge a and b",
                                  "zones": [{"id": "b", "summary": LONG_SUMMARY}]})
    new, work = merge(last, reply)
    assert new["report"]["points"] == [] and new["report"]["summary"] == "" and new["round"] == 3 and new["phase"] == "zones"
    assert work["general_comment"] == "merge a and b"
    # as it leaves the merge it is not a hand-in yet: the list is asked for, and his long description is left alone
    assert hand_in_faults(Map.model_validate(new), last, reply.model_dump()) == ["report.points: the list of the round's changes is empty; write at least one point"]


# ---------- the map's title, a decision's title, and the zones of a map ----------

def dmap(n=1, zones=None, decisions=(), removed=(), title="Notes import"):
    """A design-phase map with one point, so only the texts under test can be at fault."""
    zones = zones or [{"id": "a", "title": "Store", "summary": "The stored notes.", "state": "in_process"}]
    report = {"summary": "s", "points": [{"text": "p"}], "zones": [{"zone": "a", "summary": "s", "added": [], "changed": [], "back_for_approval": [],
                                                                    "removed": list(removed)}]}
    return Map.model_validate({"map_id": "m", "title": title, "phase": "design", "round": n, "sent_by": "agents", "settings": {"agent_runway": 3},
                               "report": report, "zones": zones, "decisions": list(decisions)})


def dec(id="a-one", title="One row at a time", statement="Rows are read one at a time."):
    return {"id": id, "zone": "a", "kind": "ordinary", "title": title, "statement": statement, "details": "", "depends_on": [],
            "status": "pending", "from_agents": {}}


LIM = limits.read()
LONG_DEC = "x" * (LIM["map"]["title"] + 1)


def test_a_decisions_title_is_a_few_words_and_one_that_stands_is_not_judged_again():
    line = f"decisions.0.title: {len(LONG_DEC)} characters; a decision's title is a few words that name it, not a sentence, at most {LIM['map']['title']}"
    assert hand_in_faults(dmap(decisions=[dec(title=LONG_DEC)])) == [line]
    assert hand_in_faults(dmap(decisions=[dec(title="x" * LIM["map"]["title"])])) == []
    old = dmap(decisions=[dec(title=LONG_DEC)])  # a stored round loads whatever its title, and the next round keeps it
    assert hand_in_faults(dmap(2, decisions=[dec(title=LONG_DEC)]), old, {}) == []


def test_the_maps_own_title_is_short_in_both_phases_and_is_judged_once():
    long = "y" * (LIM["map"]["map_title"] + 1)
    line = f"title: {len(long)} characters; the map's title is the feature's short name, a few words, at most {LIM['map']['map_title']}"
    zones = Map.model_validate(dmap(title=long).model_dump() | {"phase": "zones", "report": {"summary": "s"}})
    assert hand_in_faults(zones) == [line] and hand_in_faults(dmap(title=long)) == [line]
    assert hand_in_faults(dmap(title=long), start=zones) == []  # the first map round keeps the title the zones had
    assert hand_in_faults(dmap(2, title=long), dmap(title=long), {}) == []


def test_a_removed_decision_keeps_its_statement_and_a_new_wording_is_held_as_a_statement():
    said = "z" * (LIM["map"]["statement"] + 1)
    old = dmap(decisions=[dec(statement=said)])
    gone = lambda statement: dmap(2, removed=[{"id": "a-one", "statement": statement, "why": "You rejected it."}])
    assert hand_in_faults(gone(said), old, {}) == []
    assert hand_in_faults(gone(said + "!"), old, {}) == [
        f"report.zones.0.removed.0.statement: {len(said) + 1} characters; the statement is one short sentence, at most {LIM['map']['statement']}"]


def test_on_the_map_a_zone_name_the_agent_changed_is_held_short_and_the_humans_never_is():
    long = "Storage of the notes and of everything else"
    zone = lambda title: [{"id": "a", "title": title, "summary": "The stored notes.", "state": "in_process"}]
    line = f"zones.0.title: {len(long)} characters; a zone's name sits under its planet, two or three words, at most {LIM['zones']['title']}"
    accepted = Map.model_validate(dmap(zones=zone("Store")).model_dump() | {"phase": "zones", "report": {"summary": "s"}})
    his = Map.model_validate(accepted.model_dump() | {"zones": zone(long)})
    # the first map round: the accepted zones say whose words they are
    assert hand_in_faults(dmap(zones=zone(long)), start=accepted) == [line]
    assert hand_in_faults(dmap(zones=zone(long)), start=his) == []
    assert hand_in_faults(dmap(zones=zone(long))) == []  # with nothing to tell his words from the agent's, nothing is judged
    # a later round: the round before and the review say it
    last = dmap(zones=zone("Store"))
    assert hand_in_faults(dmap(2, zones=zone(long)), last, {}) == [line]
    assert hand_in_faults(dmap(2, zones=zone(long)), last, {"zones": [{"id": "a", "rename": long}]}) == []
    assert hand_in_faults(dmap(2, zones=zone(long)), last) == []  # no review given: his rename cannot be told apart
    assert hand_in_faults(dmap(2, zones=zone(long)), dmap(zones=zone(long)), {}) == []


def test_the_check_program_takes_the_accepted_zones_after_a_first_map_round(tmp_path, capsys):
    zone = lambda title: [{"id": "a", "title": title, "summary": "The stored notes.", "state": "in_process"}]
    accepted = Map.model_validate(dmap().model_dump() | {"phase": "zones", "report": {"summary": "s"}})
    (tmp_path / "zones.json").write_text(accepted.model_dump_json())
    (tmp_path / "map.json").write_text(dmap(zones=zone("A zone name the agent made far too long")).model_dump_json())
    assert main([str(tmp_path / "map.json"), str(tmp_path / "zones.json")]) == 1
    assert capsys.readouterr().out.startswith("zones.0.title: ")  # and no comparison with the zones round: a first round has none
    (tmp_path / "map.json").write_text(dmap(decisions=[dec()]).model_dump_json())
    assert main([str(tmp_path / "map.json"), str(tmp_path / "zones.json")]) == 0

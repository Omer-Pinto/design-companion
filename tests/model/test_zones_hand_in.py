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
    line = "report.summary: 301 characters; the round's summary is two or three short sentences, at most 300"
    assert limits.read()["map"]["summary"] == 300
    assert faults(zmap(1, [zone("a")], summary="x" * 301)) == [line]  # the first round too
    assert faults(zmap(2, [zone("a")], summary="x" * 301, points=POINTS), zmap(1, [zone("a")])) == [line]
    assert faults(zmap(1, [zone("a")], summary="x" * 300)) == []
    design = zmap(2, [zone("a")], summary="x" * 301, points=POINTS) | {"phase": "design"}
    assert faults(design) == [line]


def test_the_workers_own_long_name_and_description_go_back():
    assert (len(LONG_TITLE), limits.read()["zones"]) == (34, {"title": 24, "summary": 90})
    assert faults(zmap(1, [zone("a"), zone("b", LONG_TITLE, LONG_SUMMARY)])) == [
        "zones.1.title: 34 characters; a zone's name sits under its planet, two or three words, at most 24",
        f"zones.1.summary: {len(LONG_SUMMARY)} characters; a zone's description is one short line under its name, at most 90"]
    assert faults(zmap(1, [zone("a", "x" * 24, "y" * 90)])) == []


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

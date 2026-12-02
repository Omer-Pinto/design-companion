"""Brief B25: the comment on the whole design, typed on the map's sun, reaches the map worker the way a zone comment does.

The page saves it as the reply's general `comment`. From there nothing is new: the saved changes become the worker's
`Review`, and the merge program names it in the open-work list beside the zone comments.
"""
import json
from pathlib import Path

from design_companion.merge.__main__ import main as merge_main

from helpers import hand_in_caller, zones_map
from test_engine import fields, go

LISTED = {"summary": "s", "points": [{"text": "Nothing changed."}], "zones": []}
BARE = {"map_id": "t", "round": 1, "sent_by": "human", "settings": {"agent_runway": 3}, "restored_from": None, "zones": [], "decisions": []}


def map_round(design, reply):
    """The map step with one round, the reply saved as the map page saves it, and the next round run; the worker's lines."""
    design.update_state(step="map")
    design.write_round("map", zones_map(1, phase="design", report=LISTED))
    design.save_changes("map", reply)
    call = hand_in_caller(zones_map(2, phase="design", report=LISTED))
    assert go(design, call, "map") == 2
    return dict(fields(call.calls[0]["prompt"]))


def open_work(v, tmp_path):
    """The worker's first move: the merge program, on the paths of its instruction."""
    work = tmp_path / "open-work.json"
    assert merge_main([v["Last round"], v["Review"], str(tmp_path / "new.json"), str(work)]) == 0
    return json.loads(work.read_text())


def test_a_comment_on_the_whole_design_reaches_the_map_worker_as_a_zone_comment_does(design, tmp_path):
    zones_own = {"map_id": "t", "round": 1, "sent_by": "human", "settings": {"agent_runway": 3},
                 "comment": "the zones screen's own words", "zones": [], "new_zones": [], "decisions": []}
    design.write_round("zones", zones_map(1))
    design.save_changes("zones", zones_own)
    reply = BARE | {"comment": "We need to start wrapping this up.",
                    "zones": [{"id": "z1", "mark": None, "comment": "Think about abuse.", "rename": None}]}
    v = map_round(design, reply)
    assert v["Skill"].split(":")[-1] == "map-round" and json.loads(Path(v["Review"]).read_text()) == reply  # his words, whole
    work = open_work(v, tmp_path)
    assert work["general_comment"] == "We need to start wrapping this up."
    assert work["zone_comments"] == [{"zone": "z1", "comment": "Think about abuse."}]
    # each step keeps its own changes: the zones screen's comment is as it was, and the map's sent one is gone
    assert design.read_changes("zones") == zones_own and design.read_changes("map") == {}


def test_a_map_reply_without_one_names_none_for_the_worker(design, tmp_path):
    v = map_round(design, BARE)
    assert json.loads(Path(v["Review"]).read_text()) == BARE
    assert "general_comment" not in open_work(v, tmp_path)

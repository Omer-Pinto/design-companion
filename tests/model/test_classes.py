import json

import pytest
from pydantic import ValidationError

from design_companion.model import limits
from design_companion.model.check import main
from design_companion.model.compare import compare_rounds
from design_companion.model.map import Map
from design_companion.model.reply import Reply
from mock_samples import NODE, load_rounds
from test_rules import dec, make, report

# The decision document's sample, as a whole map (the sample there shows one decision of each part).
BRIEF = make(
    [dec("db-choice"), dec("api-run-shape"),
     dec("db-tables", zone="db", kind="pivotal", depends_on=["db-choice", "api-run-shape"],
         depends_why={"api-run-shape": "The tables follow the shape the API returns."},
         from_agents={"change": "changed", "change_note": "...", "reply": "..."})],
    zones=[{"id": z, "title": z, "summary": "One line.", "state": "in_process"} for z in ("a", "db")],
    round=4, restored_from=None,
    settings={"agent_runway": 3, "max_new_per_round": 8, "expand_zones": ["db", "api"]},
    report=report(changed=["db-tables"]) | {"progress": "Settling."},
)
BRIEF["report"]["zones"][0]["removed"] = [{"id": "db-cache", "statement": "Cache runs in Redis.", "why": "Trimmed."}]

needs_node = pytest.mark.skipif(NODE is None, reason="the mock's samples are read with node")


def test_the_decision_documents_map_loads():
    Map.model_validate(BRIEF)


@needs_node
def test_the_mocks_small_sample_loads():
    # rounds 1 and 2 of the mock break rule 9 (a complete zone holding pending decisions), so only 3 and 4 load
    rounds = load_rounds()["small"]
    for m in rounds[2:]:
        Map.model_validate(m)
    for m in rounds[:2]:
        with pytest.raises(ValidationError, match="is complete, but"):
            Map.model_validate(m)


@needs_node
def test_the_mocks_large_sample_loads():
    for m in load_rounds()["large"]:
        Map.model_validate(m)


@needs_node
def test_the_mock_only_extras_are_refused_unless_stripped():
    raw = load_rounds()["small"][3] | {"removed": []}
    with pytest.raises(ValidationError, match="Extra inputs"):
        Map.model_validate(raw)


def test_a_wrong_status_word_and_an_unknown_field_are_refused():
    bad = make([dec("x", status="done")])
    with pytest.raises(ValidationError, match="decisions.0.status"):
        Map.model_validate(bad)
    with pytest.raises(ValidationError, match="Extra inputs"):
        Map.model_validate(make() | {"mood": "good"})


REPLY = {
    "map_id": "m", "round": 4, "sent_by": "human", "settings": {"agent_runway": 3}, "restored_from": None,
    "zones": [{"id": "mail", "mark": "reopen", "comment": "No.", "rename": None},
              {"id": "old", "delete": True},
              {"id": "db", "summary": "What is stored, and for how long."}],
    "new_zones": [{"id": "audit", "title": "Audit", "summary": "Who did what."}],
    "decisions": [{"id": "api-accept", "mark": "approve", "choice": None, "comment": ""},
                  {"id": "api-bulk", "mark": None, "choice": "fifty", "comment": ""}],
}


def test_the_reply_with_the_three_zone_actions_loads():
    r = Reply.model_validate(REPLY)
    assert r.zones[1].delete and r.zones[2].summary and r.new_zones[0].id == "audit"


def test_a_reply_with_an_unknown_mark_is_refused():
    bad = REPLY | {"decisions": [{"id": "x", "mark": "love"}]}
    with pytest.raises(ValidationError):
        Reply.model_validate(bad)


def two_rounds():
    before = make([dec("x"), dec("gone"), dec("keep", status="approved")], round=1)
    after = make([dec("x"), dec("keep", status="approved")], round=2,
                 report=report(removed=[{"id": "gone", "statement": "s", "why": "w"}]) | {"points": [{"text": "Removed gone."}]})
    return before, after


def compare(before, after):
    return [str(f) for f in compare_rounds(Map.model_validate(before), Map.model_validate(after))]


def test_an_honest_round_has_no_faults():
    assert compare(*two_rounds()) == []


def test_a_changed_decision_the_report_does_not_name_is_caught():
    before, after = two_rounds()
    after["decisions"][0]["statement"] = "Quietly different."
    assert compare(before, after) == ["decisions.0: x changed, but the report does not list it as changed"]
    after["report"]["zones"][0]["changed"] = ["x"]
    assert compare(before, after) == []


def test_a_report_naming_a_change_that_did_not_happen_is_caught():
    before, after = two_rounds()
    after["report"]["zones"][0]["changed"] = ["keep"]
    assert compare(before, after) == ["report.zones.0.changed.0: names keep as changed, but it did not change"]


def test_added_removed_and_sent_back_must_be_named():
    before, after = two_rounds()
    after["decisions"] += [dec("fresh")]
    after["decisions"][1]["status"] = "back_for_approval"
    after["report"]["zones"][0]["removed"] = []
    assert compare(before, after) == [
        "decisions.1: keep went back for approval, but the report does not list it",
        "decisions.2: fresh is new, but the report does not list it as added",
        "decisions: gone is gone, but the report does not list it as removed",
    ]


def test_an_approved_decision_that_quietly_loses_its_approval_is_caught():
    before, after = two_rounds()
    after["decisions"][1]["status"] = "pending"
    assert compare(before, after) == ["decisions.1: keep was approved and is now pending, but the report does not list it as changed"]
    after["report"]["zones"][0]["changed"] = ["keep"]
    assert compare(before, after) == []


def test_a_rewrite_hidden_under_back_for_approval_is_caught():
    before, after = two_rounds()
    after["decisions"][1] |= {"status": "back_for_approval", "statement": "Quietly different."}
    after["report"]["zones"][0]["back_for_approval"] = ["keep"]
    assert compare(before, after) == ["decisions.1: keep changed, but the report does not list it as changed"]


def test_the_human_choosing_on_a_fork_is_not_a_change():
    fork = dec("x", status="fork", options=[{"id": "a", "text": "A"}, {"id": "b", "text": "B"}], recommended="a")
    before = make([fork], round=1)
    after = make([dec("x", status="approved")], round=2, report=report())
    assert compare(before, after) == []


def test_the_human_approving_is_not_a_change():
    before, after = two_rounds()
    before["decisions"][0]["status"] = "pending"
    assert compare(before, after) == []


@needs_node
def test_the_mocks_round_3_to_4_compares_clean():
    a, b = (Map.model_validate(m) for m in load_rounds()["small"][2:])
    assert compare_rounds(a, b) == []


def write(tmp_path, name, data):
    p = tmp_path / name
    p.write_text(json.dumps(data))
    return str(p)


def test_check_program_exit_codes(tmp_path, capsys):
    before, after = two_rounds()
    good, prev = write(tmp_path, "good.json", after), write(tmp_path, "prev.json", before)
    assert main([good, prev]) == 0
    assert capsys.readouterr().out == ""
    after["decisions"][0]["depends_on"] = ["nowhere"]
    bad = write(tmp_path, "bad.json", after)
    assert main([bad]) == 1
    assert capsys.readouterr().out == "decisions.0.depends_on.0: depends on nowhere, which does not exist\n"
    after["decisions"][0]["depends_on"] = []
    after["decisions"][0]["statement"] = "Quietly different."
    assert main([write(tmp_path, "sly.json", after), prev]) == 1
    assert "x changed" in capsys.readouterr().out
    assert main([str(tmp_path / "none.json")]) == 1
    capsys.readouterr()
    # a hand-in of the design phase needs its list of changes; the last round's file, and a zones round, do not
    after["decisions"][0]["statement"] = "x."
    after["report"]["points"] = [{"text": "  "}]
    assert main([write(tmp_path, "bare.json", after), prev]) == 1
    assert capsys.readouterr().out == "report.points: the list of the round's changes is empty; write at least one point\n"
    assert main([write(tmp_path, "zones.json", make([], phase="zones"))]) == 0


def test_a_list_of_changes_that_reads_like_a_wall_is_a_fault_and_one_at_the_limits_is_not(tmp_path, capsys):
    hand_in = lambda points: write(tmp_path, "m.json", make(report={"summary": "s", "points": points}))
    most_points, most_sub, most_chars = limits.read()["points"].values()
    full = [{"text": "x" * most_chars, "sub": ["y" * most_chars] * most_sub}] * most_points
    assert main([hand_in(full)]) == 0
    wall = [{"text": "p", "sub": ["s"] * (most_sub + 1)}, {"text": "p", "sub": ["y" * 229]}, {"text": "x" * 317}] + [{"text": "p"}] * 10
    assert main([hand_in(wall)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "report.points: 13 points; the list is at most 12",
        "report.points.0.sub: 7 sub-points; a point holds at most 6",
        "report.points.1.sub.0: 229 characters; a sub-point is a few words, at most 100",
        "report.points.2.text: 317 characters; a point is one short line, at most 100"]
    Map.model_validate(make(report={"summary": "s", "points": wall}))  # only a hand-in is held to it: a stored round still loads


def test_the_list_of_changes_has_one_shape_and_an_old_round_loads_without_it():
    m = Map.model_validate(make(report={"summary": "s", "points": [{"text": "One."}, {"text": "Two.", "sub": ["a", "b"]}]}))
    assert [(p.text, p.sub) for p in m.report.points] == [("One.", []), ("Two.", ["a", "b"])]
    assert Map.model_validate(make()).report.points == []  # a round stored before the list existed
    for bad in (["One."], [{"sub": ["a"]}], [{"text": "One.", "sub": [{"text": "deeper"}]}], [{"text": "One.", "more": 1}]):
        with pytest.raises(ValidationError, match="report.points"):
            Map.model_validate(make(report={"summary": "s", "points": bad}))


def texts(n=0):
    """A design-phase map with every text the human reads at its most, plus n characters."""
    t = {k: "x" * (most + n) for k, most in limits.read()["map"].items()}
    t["details"] = "".join("\n" if i % 107 == 106 else "x" for i in range(len(t["details"])))  # the Why is lines, each within its most
    fork = dec("y", depends_on=["x"], depends_why={"x": t["link_reason"]}, status="fork", recommended="o1",
               options=[{"id": "o1", "text": t["option"]}, {"id": "o2", "text": "b"}])
    one = dec("x", statement=t["statement"], details=t["details"], from_agents={"change": "new", "change_note": t["change_note"], "reply": t["reply"]})
    zone = {"zone": "a", "summary": t["zone_sentence"], "added": ["x", "y"], "changed": [], "back_for_approval": [],
            "removed": [{"id": "gone", "statement": "s", "why": t["removed_why"]}]}
    return make([one, fork], report={"summary": t["summary"], "progress": t["progress"], "points": [{"text": "p"}], "zones": [zone]})


def test_a_text_longer_than_its_most_is_a_fault_only_where_it_was_written_in_this_round(tmp_path, capsys):
    assert main([write(tmp_path, "full.json", texts())]) == 0  # every text exactly at its most
    long = texts(1)
    assert main([write(tmp_path, "long.json", long)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "decisions.0.statement: 141 characters; the statement is one short sentence, at most 140",
        "decisions.0.details: 321 characters; the Why is a few lines of one short sentence each and the code line, at most 320",
        "decisions.0.from_agents.change_note: 121 characters; the note says what changed in one line, at most 120",
        "decisions.0.from_agents.reply: 201 characters; the reply is one or two short sentences, at most 200",
        "decisions.1.options.0.text: 141 characters; an option is one short sentence, at most 140",
        "decisions.1.depends_why.x: 81 characters; a link's reason is a few words, at most 80",
        "report.summary: 161 characters; the round's summary is one or two short sentences, at most 160",
        "report.progress: 161 characters; the progress line is one line, at most 160",
        "report.zones.0.summary: 141 characters; a zone's sentence is one or two short sentences, at most 140",
        "report.zones.0.removed.0.why: 201 characters; why it was removed is one or two short sentences, at most 200"]
    Map.model_validate(long)  # only a hand-in is held to it: a stored round still loads
    capsys.readouterr()
    assert main([write(tmp_path, "zones.json", long | {"phase": "zones", "decisions": [], "report": {"summary": "x" * 999}})]) == 1
    assert capsys.readouterr().out == "report.summary: 999 characters; the round's summary is one or two short sentences, at most 160\n"  # a zones round too
    # the same long decisions, copied from the last round: not a fault; the report is written fresh, so it is short here
    short = {"summary": "s", "points": [{"text": "p"}]}
    prev = write(tmp_path, "prev.json", long | {"report": short})
    same = long | {"round": 2, "report": short}
    assert main([write(tmp_path, "same.json", same), prev]) == 0
    # the human chose an option: the merge made its long text the statement, which is text the last round held
    chosen = json.loads(json.dumps(same))
    chosen["decisions"][1] |= {"statement": long["decisions"][1]["options"][0]["text"], "status": "approved", "options": [], "recommended": None}
    chosen["report"]["zones"] = [{"zone": "a", "summary": "", "added": [], "changed": ["y"], "back_for_approval": [], "removed": []}]
    assert main([write(tmp_path, "chosen.json", chosen), prev]) == 0
    # one of them reworded and still long: that one alone
    reworded = json.loads(json.dumps(same))
    reworded["decisions"][0] |= {"details": "y" * 608}
    reworded["report"]["zones"] = [{"zone": "a", "summary": "", "added": [], "changed": ["x"], "back_for_approval": [], "removed": []}]
    assert main([write(tmp_path, "reworded.json", reworded), prev]) == 1
    assert capsys.readouterr().out == ("decisions.0.details: 608 characters; the Why is a few lines of one short sentence each and the code line, at most 320\n"
                                       "decisions.0.details.0: 608 characters; a line of the Why is one short sentence, at most 110\n")


def test_the_why_is_a_few_lines_of_one_sentence_each_and_the_code_line_is_not_counted(tmp_path, capsys):
    most = limits.read()["map"]
    why = lambda *lines: make([dec("x", details="\n".join(lines))], report={"summary": "s", "points": [{"text": "p"}]})
    code = "In the code: notes/service.py, add() stores a tag as typed."
    assert main([write(tmp_path, "ok.json", why(*["One short sentence."] * most["why_lines"], code))]) == 0
    assert main([write(tmp_path, "empty.json", why())]) == 0 and main([write(tmp_path, "one.json", why("One."))]) == 0
    assert main([write(tmp_path, "many.json", why(*["One."] * (most["why_lines"] + 1), code))]) == 1
    assert capsys.readouterr().out == (f"decisions.0.details: {most['why_lines'] + 1} lines; the Why is a few lines beside the code line, "
                                       f"each a bullet on the card, at most {most['why_lines']}\n")
    assert main([write(tmp_path, "wide.json", why("One.", "x" * (most["why_line"] + 1)))]) == 1
    assert capsys.readouterr().out == (f"decisions.0.details.1: {most['why_line'] + 1} characters; a line of the Why is one short sentence, "
                                       f"at most {most['why_line']}\n")

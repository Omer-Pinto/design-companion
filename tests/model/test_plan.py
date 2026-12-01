"""The check of a tasks hand-in: the wave system's validator rule by rule (a Python port) and nothing of ours on the plan
itself; then what this application adds: the flat list, the coverage of the map's decisions, and the reviewer's verdict."""
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from design_companion.model import limits, plan as P

REPO = Path(__file__).parents[2]
SAMPLE = REPO / "src/design_companion/server/sample"
MAP = json.loads((SAMPLE / "rounds.json").read_text())[-1]
VALIDATOR = Path.home() / ".claude/skills/devflow-visual-state-writer/validate.js"  # the wave system's own, when it is installed
OWNERS = REPO / ".devflow-visual"  # the plan the wave system made for this very project, when the checkout has it


def good(name="tasks") -> dict:
    return json.loads((SAMPLE / f"{name}.json").read_text())


def faults(change, name="tasks", map_=MAP) -> list[str]:
    h = good(name)
    change(h)
    return P.hand_in_faults(h, map_)


def test_the_sample_plans_pass_waves_and_flat():
    assert P.hand_in_faults(good(), MAP) == [] and P.hand_in_faults(good("tasks-flat"), MAP) == []
    assert P.counts(good()["plan"]) == {"waves": 4, "parts": 7, "tasks": 14, "tests": 6}


W, PT = lambda h, i=1: h["plan"]["waves"][i], lambda h, i=1, j=0: h["plan"]["waves"][i]["parts"][j]
RULES = [  # (what is broken, the validator's line)
    (lambda h: h["plan"].pop("guidingPrinciple"), 'plan.json: missing "guidingPrinciple"'),
    (lambda h: h["plan"].pop("project"), 'plan.json: missing "project"'),
    (lambda h: h["plan"].pop("created"), 'plan.json: missing "created"'),
    (lambda h: W(h).update(id="0"), "plan wave 0: duplicate wave id"),
    (lambda h: W(h).pop("gives"), 'plan wave 1: missing "gives"'),
    (lambda h: W(h).pop("decides"), 'plan wave 1: missing "decides"'),
    (lambda h: W(h).pop("name"), 'plan wave 1: missing "name"'),
    (lambda h: W(h, 2).update(heaviest=True), "plan.json: more than one wave marked heaviest"),
    (lambda h: PT(h, 1, 1).update(id="1A"), "plan wave 1 part 1A: duplicate part id"),
    (lambda h: PT(h).pop("type"), 'plan wave 1 part 1A: missing "type"'),
    (lambda h: PT(h).pop("scope"), 'plan wave 1 part 1A: missing "scope"'),
    (lambda h: PT(h)["adrLegend"][0].pop("line"), 'plan wave 1 part 1A: adrLegend entry missing "line"'),
    (lambda h: PT(h)["tasks"][1].update(n=1), "plan wave 1 part 1A: duplicate task n=1"),
    (lambda h: PT(h, 2)["tasks"][0].pop("pv"), 'plan wave 2 part 2A task 1: missing "pv"'),
    (lambda h: PT(h, 2)["tasks"][0].pop("target"), 'plan wave 2 part 2A task 1: missing "target"'),
    (lambda h: PT(h, 2)["tasks"][0].pop("task"), 'plan wave 2 part 2A task 1: missing "task"'),
]


@pytest.mark.parametrize("change, line", RULES, ids=[line for _, line in RULES])
def test_each_rule_of_the_wave_systems_validator(change, line, tmp_path):
    h = good()
    change(h)
    assert line in P.hand_in_faults(h, None)
    if shutil.which("node") and VALIDATOR.exists():  # the real validator says the same line of the same file
        (tmp_path / "plan").mkdir()
        (tmp_path / "plan" / "plan.json").write_text(json.dumps(h["plan"]))
        said = subprocess.run(["node", str(VALIDATOR), str(tmp_path)], capture_output=True, text=True)
        assert said.returncode == 1 and line in said.stderr


def test_what_javascript_would_crash_on_is_a_plain_line():
    assert P.hand_in_faults({"mode": "waves", "plan": [], "coverage": []}, None) == ["plan: must be an object (the wave system's plan.json)"]
    assert '"waves" must be a list with at least one wave' in faults(lambda h: h["plan"].update(waves=[]))[0]
    assert 'plan wave 1 part 1A: "tasks" must be a list with at least one task' in faults(lambda h: PT(h).update(tasks=[]))
    assert "plan wave 1 part 1A task one: n must be a whole number" in faults(lambda h: PT(h)["tasks"][0].update(n="one"))
    assert faults(lambda h: h.update(mode="list"))[0] == 'mode: must be "waves" or "flat"'
    assert "earlier version" in P.hand_in_faults({"mode": "flat", "plan": None, "tasks": [], "uncovered": []}, MAP)[0]


def roomy(h: dict) -> dict:
    """The sample plan made long and wide, in every way this application once limited: every text of it many times the
    length, a wave of nine parts, wave 0 in two parts, a product view of six sentences, a product view beside a pvRef, an
    empty product view, a test task with no [TEST] in its cell, and a long ledger line."""
    long = lambda text: " ".join([text or "x"] * 12)
    p = h["plan"]
    p.update(project=long(p["project"]), inputs=long(p["inputs"]), guidingPrinciple=long(p["guidingPrinciple"]))
    for w in p["waves"]:
        w.update({k: long(w.get(k)) for k in ("name", "gives", "decides", "leavesOpen", "afterWave")})
        for part in w["parts"]:
            part.update(name=long(part["name"]), scope=long(part["scope"]))
            for a in part.get("adrLegend", []):
                a["line"] = long(a["line"])
            for t in part["tasks"]:
                t.update(pv=long(t["pv"]), task=long(t["task"]), target=long(t["target"]), notes=long(t.get("notes")))
    W(h)["parts"] += [{**copy.deepcopy(PT(h)), "id": f"1{c}"} for c in "DEFGHI"]
    W(h, 0)["parts"].append({**copy.deepcopy(PT(h, 0)), "id": "0B"})
    one, two, three = PT(h, 2)["tasks"][0], PT(h, 2, 1)["tasks"][0], PT(h, 3)["tasks"][0]
    one["pv"] = " ".join(f"Thing {i} works." for i in range(6))
    two.update(pv="It shows with the list.", pvRef="Not standalone - see 2A task 1.")
    three["pv"] = ""
    PT(h)["tasks"][1].update(task="Token and hash, tested")
    for r in h["ledger"]:
        r["text"] = long(r["text"])
    return h


def test_a_long_and_wide_plan_that_the_wave_systems_validator_accepts_is_accepted(tmp_path):
    """No limit of this application is on the plan: not on a text's length, not on how many parts a wave has."""
    h = roomy(good())
    assert len(W(h)["parts"]) == 9 and len(PT(h)["tasks"][0]["target"]) > 1000
    assert P.hand_in_faults(h, MAP) == []
    for name, text in (("plan/plan.json", json.dumps(h["plan"])), ("progress/status.json", json.dumps(P.fresh_status(h["plan"]))),
                       ("progress/ledger.jsonl", "".join(json.dumps(r) + "\n" for r in P.stamped(h["ledger"])))):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text)
    assert P.state_faults(tmp_path) == []
    if shutil.which("node") and VALIDATOR.exists():  # the wave system's own gate says the same
        assert subprocess.run(["node", str(VALIDATOR), str(tmp_path)], capture_output=True).returncode == 0


def test_a_flat_list_is_one_wave_with_one_part_and_runs_as_a_plain_ordered_list():
    flat = good("tasks-flat")
    ws = flat["plan"]["waves"]
    assert len(ws) == 1 and len(ws[0]["parts"]) == 1 and [t["n"] for t in ws[0]["parts"][0]["tasks"]] == list(range(1, 15))
    line = "plan: a flat list is one wave with one part that holds every task in order"
    assert line in P.hand_in_faults(good() | {"mode": "flat"}, None)
    assert line in faults(lambda h: h["plan"]["waves"][0]["parts"].append({**copy.deepcopy(h["plan"]["waves"][0]["parts"][0]), "id": "1B"}), "tasks-flat", None)
    # what the wave executor picks next, by its own rule: the first wave not done, its first part not done, the lowest pending n
    st = P.fresh_status(flat["plan"])
    first = st["waves"][0]["parts"][0]["tasks"][0]
    assert (st["waves"][0]["status"], first) == ("pending", {"n": 1, "status": "pending"})


def test_every_decision_of_the_map_is_accounted_for():
    C = lambda h, i: h["coverage"][i]
    assert "coverage: decision sec-token of the map is missing; every decision is listed, the ones no task covers too" in faults(lambda h: h["coverage"].pop(0))
    assert "coverage ghost: no such decision in the map" in faults(lambda h: C(h, 0).update(decision="ghost"))
    assert "coverage sec-token: listed twice" in faults(lambda h: h["coverage"].append(copy.deepcopy(C(h, 0))))
    assert "coverage sec-token: names 9Z task 1 of wave 9, which is not a task of the plan" in faults(lambda h: C(h, 0)["tasks"][0].update(wave="9", part="9Z"))
    assert 'coverage sec-token: 1A task 1 must say "full" or "part"' in faults(lambda h: C(h, 0)["tasks"][0].update(extent="all"))
    assert "coverage sec-token: says not covered, but names tasks" in faults(lambda h: C(h, 0).update(extent="none", why="w"))
    assert "coverage sec-token: says covered, but names no task" in faults(lambda h: C(h, 0).update(tasks=[]))
    assert "coverage sec-lifetime: not fully covered, so it needs a why: one short line that says what is missing" in faults(lambda h: C(h, 1).update(why=" "))
    assert 'coverage sec-token: extent must be "full", "part" or "none"' in faults(lambda h: C(h, 0).update(extent="mostly"))
    assert faults(lambda h: h.update(coverage={})) == ["coverage: must be a list, one entry per decision of the map"]
    rejected = copy.deepcopy(MAP)
    rejected["decisions"][0]["status"] = "rejected"
    assert faults(lambda h: None, map_=rejected) == ["coverage sec-token: the decision is rejected; it needs no task and no entry"]
    assert faults(lambda h: h["coverage"].pop(0), map_=rejected) == []  # a rejected decision needs no mention


def test_of_the_hand_in_only_the_coverages_why_is_held_to_the_limits_file(tmp_path):
    lim = limits.read()["tasks"]
    assert set(lim) == {"coverage_why", "verdict_summary", "verdict_sentences", "verdict_note", "verdict_where", "verdict_fault", "verdict_fix", "verdict_fixed"}
    assert faults(lambda h: h["coverage"][1].update(why="w" * 300)) == [
        f"coverage sec-lifetime why: 300 characters; why a decision is not fully covered is one short line, at most {lim['coverage_why']}"]
    content = json.loads(limits.FILE.read_text())
    content["tasks"]["coverage_why"] = 5  # a changed number holds at the next check
    (tmp_path / "limits.json").write_text(json.dumps(content))
    assert any("one short line, at most 5" in f for f in P.hand_in_faults(good(), MAP, tmp_path / "limits.json"))
    del content["tasks"]["coverage_why"]  # a file that cannot be used is never "no limit", and is not the builder's fault
    (tmp_path / "limits.json").write_text(json.dumps(content))
    only = P.hand_in_faults(good(), MAP, tmp_path / "limits.json")
    assert len(only) == 1 and isinstance(only[0], limits.LimitsFault) and '"tasks.coverage_why" is missing' in only[0]


def test_the_ledger_lines():
    assert 'ledger line 1: illegal kind "todo"' in faults(lambda h: h["ledger"][0].update(kind="todo"))
    assert "ledger line 2: empty text" in faults(lambda h: h["ledger"][1].update(text=""))
    assert P.ledger_faults(good()["ledger"]) == [f"ledger line {i}: missing ts" for i in (1, 2, 3)]  # the file's lines carry their time
    assert P.ledger_faults(P.stamped(good()["ledger"])) == []


def test_a_fresh_status_follows_from_the_plan_and_the_whole_folder_passes_the_real_validator(tmp_path):
    h = good()
    st = P.fresh_status(h["plan"])
    assert P.status_faults(h["plan"], st) == [] and st["updatedBy"] == "wave-planner"
    assert all(p["done"] == 0 and p["total"] == len(p["tasks"]) and {t["status"] for t in p["tasks"]} == {"pending"} for w in st["waves"] for p in w["parts"])
    broken = copy.deepcopy(st)
    broken["waves"][1]["parts"][0].update(done=1, status="finished")
    broken["waves"].pop()
    assert P.status_faults(h["plan"], broken) == ["status.json: 3 waves vs 4 in plan.json", 'status wave 1 part 1A: illegal status "finished"',
                                                  "status wave 1 part 1A: done 1 != 0 tasks marked done"]
    for name, text in (("plan/plan.json", json.dumps(h["plan"])), ("progress/status.json", json.dumps(st)),
                       ("progress/ledger.jsonl", "".join(json.dumps(r) + "\n" for r in P.stamped(h["ledger"])))):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text)
    assert P.state_faults(tmp_path) == []
    flat = tmp_path / "flat"  # the same three files side by side, as a design's folder holds them
    flat.mkdir()
    for name in ("plan/plan.json", "progress/status.json", "progress/ledger.jsonl"):
        shutil.copy(tmp_path / name, flat / Path(name).name)
    assert P.files_faults(flat / "plan.json", flat / "status.json", flat / "ledger.jsonl") == []
    (flat / "status.json").write_text(json.dumps(broken))
    assert P.files_faults(flat / "plan.json", flat / "status.json", flat / "ledger.jsonl")[0] == "status.json: 3 waves vs 4 in plan.json"
    if shutil.which("node") and VALIDATOR.exists():
        said = subprocess.run(["node", str(VALIDATOR), str(tmp_path)], capture_output=True, text=True)
        assert said.returncode == 0 and "plan/plan.json, progress/status.json, progress/ledger.jsonl" in said.stdout, said.stderr


@pytest.mark.skipif(not (OWNERS / "plan" / "plan.json").exists(), reason="this checkout has no plan of the wave system")
def test_the_port_accepts_the_plan_the_wave_system_made_for_this_project():
    assert P.state_faults(OWNERS) == []


def verdict(**more) -> bytes:
    return json.dumps({"verdict": "good", "summary": "All is covered. The order is right.", "decisions": [], "plan_faults": [], "fixed": []} | more).encode()


def test_the_verdict_is_short_by_rule_and_names_only_what_is_not_whole():
    lim = limits.read()["tasks"]
    assert P.verdict_faults(verdict(), MAP) == []
    honest = [{"decision": "site-pending-list", "claimed": "part", "found": "part", "note": "Cancelling has no task."}]
    assert P.verdict_faults(verdict(decisions=honest), MAP) == []
    whole = [{"decision": "sec-token", "claimed": "full", "found": "full", "note": "T1 builds it."}]
    assert P.verdict_faults(verdict(decisions=whole), MAP) == [
        "the file: decisions lists only what is wrong or partial; these are claimed full and found full, leave them out: sec-token"]
    assert P.verdict_faults(verdict(decisions=[{"decision": "ghost", "claimed": "part", "found": "part"}]), MAP) == ["decisions.0.decision: no decision ghost in the map"]
    assert P.verdict_faults(verdict(summary="One. Two. Three."), MAP) == [f"summary: 3 sentences; the summary is at most {lim['verdict_sentences']} short sentences"]
    assert P.verdict_faults(verdict(summary="The file cli.py is right, e.g. its report. All is covered."), MAP) == []  # a dot inside a line is not a sentence
    long = verdict(verdict="fix", summary="s" * 300, decisions=[{"decision": "api-rate", "claimed": "full", "found": "none", "note": "n" * 400}],
                   plan_faults=[{"where": "w" * 50, "fault": "f" * 600, "fix": "x" * 300}], fixed=["d" * 300])
    assert P.verdict_faults(long, MAP) == [
        f"summary: 300 characters; the summary is short, at most {lim['verdict_summary']}",
        f"decisions.0.note: 400 characters; a note is one short line, at most {lim['verdict_note']}",
        f"plan_faults.0.where: 50 characters; the place is a task (2A task 3), a part, a wave or a decision's title, at most {lim['verdict_where']}",
        f"plan_faults.0.fault: 600 characters; a fault is one short line, at most {lim['verdict_fault']}",
        f"plan_faults.0.fix: 300 characters; a fix is one short line, at most {lim['verdict_fix']}",
        f"fixed.0: 300 characters; a fixed thing is one short line, at most {lim['verdict_fixed']}"]
    assert P.verdict_faults(b"not json", None)[0].startswith("the file: Invalid JSON")


def test_the_check_program(tmp_path, capsys):
    (tmp_path / "plan.json").write_text(json.dumps(good()))
    (tmp_path / "map.json").write_text(json.dumps(MAP))
    assert P.main([str(tmp_path / "plan.json"), str(tmp_path / "map.json")]) == 0 and capsys.readouterr().out == ""
    h = good()
    h["coverage"].pop(0)
    (tmp_path / "plan.json").write_text(json.dumps(h))
    assert P.main([str(tmp_path / "plan.json"), str(tmp_path / "map.json")]) == 1
    assert capsys.readouterr().out == "coverage: decision sec-token of the map is missing; every decision is listed, the ones no task covers too\n"
    (tmp_path / "v.json").write_bytes(verdict(summary="One. Two. Three."))
    assert P.main(["--verdict", str(tmp_path / "v.json"), str(tmp_path / "map.json")]) == 1 and "3 sentences" in capsys.readouterr().out
    assert P.main([str(tmp_path / "nowhere.json")]) == 1 and "nowhere.json" in capsys.readouterr().out


WRONG = [[1], {"a": 1}, None, 1.5, True]  # what an agent may put where an id belongs


@pytest.mark.parametrize("bad", WRONG, ids=repr)
def test_an_id_of_the_wrong_kind_is_a_plain_fault_never_a_crash(bad):
    """A list or an object as a part id, a task number, a coverage place or a status key used to end the round with no message."""
    places = [lambda h: PT(h).update(id=bad), lambda h: PT(h)["tasks"][0].update(n=bad), lambda h: W(h).update(id=bad),
              lambda h: h["coverage"][0]["tasks"][0].update(part=bad), lambda h: h["coverage"][0]["tasks"][0].update(n=bad),
              lambda h: h["coverage"][0]["tasks"][0].update(wave=bad), lambda h: h["coverage"][0].update(decision=bad),
              lambda h: h["coverage"][0].update(extent=bad), lambda h: h["ledger"][0].update(kind=bad), lambda h: PT(h)["tasks"][0].update(pv=bad, task=bad)]
    for change in places:
        said = faults(change)
        assert (said or bad is None) and all(isinstance(f, str) for f in said)  # an empty cell is the validator's to allow, and it does
    h = good()
    st = P.fresh_status(h["plan"])
    st["waves"][1]["parts"][0].update(id=bad)
    st["waves"][1]["parts"][1]["tasks"][0].update(n=bad, status=bad)
    st["waves"][2].update(id=bad, status=bad)
    assert P.status_faults(h["plan"], st) and P.hand_in_faults(h | {"status": st}, MAP)
    PT(h).update(id=bad)
    assert P.fresh_status(h["plan"]) and P.counts(h["plan"])["tasks"] == 14  # what follows from a plan does not crash on it either

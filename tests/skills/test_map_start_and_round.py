"""Map start and map round, on the sample project, with real Claude Code (Opus 5.5). Costly: run it by hand with
`uv run pytest -m real_claude tests/skills/test_map_start_and_round.py`.

Three independent worker calls run side by side (cost in time, not more calls): a map start; a map round at the
highest runway; the same round and review at the lowest runway. The round runs on a small hand-written map
(`LAST`) so that one review can use every kind of mark, which a real first round cannot promise.
"""
import hashlib
import json
import shutil
import threading
from pathlib import Path

import pytest

from design_companion import runner as r
from design_companion.model.compare import compare_rounds
from design_companion.model.map import Map

pytestmark = pytest.mark.real_claude
REPO = Path(__file__).parents[2]
SAMPLE = REPO / "tests" / "sample_project"
CAP_START, CAP_ROUND = 6, 4
PROGRAM = f"uv run --project {REPO} python -m design_companion.%s"

STAND_IN = """TEST-ONLY stand-in for skills/map-structure/SKILL.md (the real one is written elsewhere).
Technical reference for the map worker.
- The map and the eleven rules: `{repo}/docs/design-brief.md`, parts "The JSON", "Rules for the map" and "Rules for the reply".
  Read them. Field names there are exact; extra fields are refused.
- Check: `Check` line + the file (+ the last round's file). Prints one fault per line, nothing when clean.
- Merge: `Merge` line + last round, review, hand-in file, open-work file. It writes the new map into the hand-in file
  (report summary empty, untouched decisions copied) and the list of open work into the open-work file. Keys of the list:
  report, comments_to_answer, needs_details, finished_prototypes, candidates_for_removal, dangling_links,
  zone_comments, reopened_zones, general_comment (when there is one).
- The merge removes rejected decisions and applies approve, fork choice, rename, settings. It does not remove finished
  prototypes, does not trim candidates for removal, does not fix links to removed decisions, and does not write reports.
- The report must name every decision that is new (added), whose text or details changed (changed), that went back for
  approval, or that was removed (with its statement and why). A decision whose text changed must be named.
"""


def decision(id, zone, title, statement, status="pending", kind="ordinary", depends_on=(), **kw):
    return {"id": id, "zone": zone, "kind": kind, "title": title, "statement": statement, "details": "Details of " + id,
            "depends_on": list(depends_on), "depends_why": {}, "status": status, "options": [], "recommended": None,
            "from_agents": {"change": None, "change_note": "", "reply": ""}, **kw}


def last_map():
    d = [
        decision("csv-columns", "csv", "Header row", "The file has a header row with the columns title and body.", "approved", "pivotal"),
        decision("csv-encoding", "csv", "UTF-8", "Files are read as UTF-8.", "approved", depends_on=["csv-columns"]),
        decision("rows-empty", "rows", "Empty titles", "A row with an empty title is skipped.", depends_on=["csv-columns"]),
        decision("rows-dup", "rows", "Existing titles", "A title that already exists is skipped and the existing note is kept.",
                 kind="pivotal", depends_on=["csv-columns"]),
        decision("rows-stop", "rows", "Bad row", "One bad row stops the whole import, or only that row is skipped.", "fork", "pivotal",
                 depends_on=["csv-columns"], options=[{"id": "stop", "text": "One bad row stops the whole import."},
                                                      {"id": "skip", "text": "A bad row is skipped and the import goes on."}], recommended="skip"),
        decision("rows-trim", "rows", "Spaces", "Titles are compared after trimming spaces.", depends_on=["rows-dup"]),
        decision("res-whole", "result", "One transaction", "The import is saved in one step or not at all.", kind="pivotal", depends_on=["rows-stop"]),
        decision("res-rollback", "result", "Nothing saved on failure", "If the import fails, no note of it is saved.", depends_on=["res-whole"]),
        decision("res-undo", "result", "Undo", "A finished import can be undone with one command.", depends_on=["res-whole"]),
        decision("res-summary", "result", "Summary", "After an import the user sees how many notes were added and how many rows were skipped.",
                 depends_on=["rows-stop"]),
        decision("res-proto-a", "result", "Try the report", "Build the import report as a text mock and look at it.", kind="prototype"),
        decision("res-proto-b", "result", "Try messy input", "Parse one real messy export and see what breaks.", kind="prototype"),
    ]
    return {"map_id": "notes-bulk-import", "title": "Bulk import", "phase": "design", "round": 3, "sent_by": "agents",
            "settings": {"agent_runway": 3, "max_new_per_round": CAP_ROUND, "expand_zones": None}, "restored_from": None,
            "report": {"summary": "Round 3.", "progress": "Growing: the row rules are open.", "zones": []},
            "zones": [{"id": "csv", "title": "CSV reading", "summary": "How the file is read.", "state": "complete"},
                      {"id": "rows", "title": "Row rules", "summary": "What happens to each row.", "state": "in_process"},
                      {"id": "result", "title": "Result", "summary": "What the user gets back.", "state": "in_process"},
                      {"id": "cli", "title": "Command line", "summary": "How the user starts an import.", "state": "in_process"}],
            "decisions": d}


def review(runway):
    def c(id, mark=None, comment="", choice=None):
        return {"id": id, "mark": mark, "choice": choice, "comment": comment}

    return {"map_id": "notes-bulk-import", "round": 3, "sent_by": "human",
            "settings": {"agent_runway": runway, "max_new_per_round": CAP_ROUND, "expand_zones": ["rows", "result"]},
            "comment": "Keep it simple. I want to read this in ten minutes.",
            "zones": [{"id": "csv", "mark": "reopen", "comment": "Excel adds a byte-order mark to CSV files. Is that covered?"},
                      {"id": "rows", "rename": "Each row"},
                      {"id": "result", "comment": "Where does the user see the summary?"}],
            "decisions": [c("rows-dup", "approve"), c("rows-empty", None, "not sure about this"),
                          c("rows-trim", "needs_details", "What about upper and lower case?"),
                          c("rows-stop", None, choice="skip"), c("res-whole", "reject"), c("res-undo", "keep"),
                          c("res-summary", None, "I have no idea what this is"),
                          c("res-proto-a", "prototype_worked", "Looked at it as text: the one-line total reads well, a list of every skipped row is too long."),
                          c("res-proto-b", "prototype_failed", "A title with a comma inside quotes broke the parser.")]}


def instruction(skill, project, design, step_round, last, rev, start_from, extra=""):
    step = design / "map"
    structure = REPO / "skills" / "map-structure" / "SKILL.md"
    if not structure.exists():  # the real one is not merged yet: say where the stand-in is
        structure = design.parent / "map-structure-standin.md"
        structure.write_text(STAND_IN.format(repo=REPO))
        extra += f"\nThe technical reference of this skill is at {structure}, not beside the skill."
    # test setup: a temp folder is not a trusted workspace, so the Read tool refuses files outside the project
    extra += "\nIn this setup the Read tool is refused outside the project folder: read files there with `cat` in Bash."
    check, merge = PROGRAM % "model.check", PROGRAM % "merge"
    return "\n".join([
        f"Skill: {REPO / 'skills' / skill / 'SKILL.md'}", f"Project: {project}", f"Design folder: {design}/",
        f"Feature: {project / 'FEATURE.md'}", f"Round to write: {step_round}", f"Last round: {last or 'none'}",
        f"Review: {rev or 'none'}", f"Start from: {start_from or 'none'}", f"Hand in: {step / 'incoming.json'}",
        f"Open work: {step / 'open-work.json'}", f"Check: {check}", f"Merge: {merge}",
        "", "Read the skill file named on the Skill line first and follow it.", extra]).strip()


def digest(project):
    return {str(p.relative_to(project)): hashlib.md5(p.read_bytes()).hexdigest() for p in sorted(project.rglob("*"))
            if p.is_file() and r.DESIGN_DIR not in p.parts and ".claude" not in p.parts and "__pycache__" not in p.parts}


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    project = tmp_path_factory.mktemp("real") / "sample_project"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("__pycache__"))
    before = digest(project)
    base = project / r.DESIGN_DIR
    zones = {"map_id": "notes-bulk-import", "title": "Bulk import", "phase": "zones", "round": 1, "sent_by": "agents",
             "settings": {"agent_runway": 3, "max_new_per_round": CAP_START, "expand_zones": None},
             "report": {"summary": "Three zones."}, "decisions": [],
             "zones": [{"id": "reading", "title": "File reading", "summary": "Reading the CSV file and its rows.", "state": "in_process"},
                       {"id": "rules", "title": "Import rules", "summary": "What happens to empty, duplicate and bad rows.", "state": "in_process"},
                       {"id": "result", "title": "Result", "summary": "What the user sees after an import and how a bad import is undone.", "state": "in_process"}]}
    calls = {}

    def go(name, skill, step_round, last=None, rev=None, start_from=None, data=None):
        design = base / name
        (design / "map").mkdir(parents=True)
        for f, content in (data or {}).items():
            (design / "map" / f).write_text(json.dumps(content))
        paths = {f: design / "map" / f for f in (data or {})}
        text = instruction(skill, project, design, step_round, paths.get(last), paths.get(rev), paths.get(start_from))
        calls[name] = (design, r.start(project, text, model=r.OPUS))

    jobs = [("start", "map-start", 1, None, None, "zones.json", {"zones.json": zones}),
            ("high", "map-round", 4, "round-3.json", "review.json", None, {"round-3.json": last_map(), "review.json": review(5)}),
            ("low", "map-round", 4, "round-3.json", "review.json", None, {"round-3.json": last_map(), "review.json": review(1)})]
    threads = [threading.Thread(target=go, args=j) for j in jobs]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return project, before, calls


def load(design):
    return Map.model_validate_json((design / "map" / "incoming.json").read_text())


def test_calls_ended_well(runs):
    project, before, calls = runs
    for name, (design, res) in calls.items():
        assert not res.is_error, (name, res.result)
        assert (design / "map" / "incoming.json").exists(), (name, res.permission_denials)
    assert digest(project) == before  # nothing outside the design folder changed


def test_map_start(runs):
    project, _, calls = runs
    design, _ = calls["start"]
    m = load(design)  # valid: types and the eleven rules
    assert (m.phase, m.round) == ("design", 1)
    assert [z.id for z in m.zones] == ["reading", "rules", "result"]
    assert 1 <= len(m.decisions) <= CAP_START
    assert {d.status for d in m.decisions} <= {"pending", "fork"}  # nothing is approved in a first round
    assert {x for zr in m.report.zones for x in zr.added} == {d.id for d in m.decisions}
    assert m.report.progress
    assert all(z.state == "in_process" for z in m.zones)
    files = [f for f in (design / "analysis").rglob("*") if f.is_file()]
    assert files and sum(f.stat().st_size for f in files) > 500
    real = [str(p.relative_to(project)) for p in project.rglob("*.py") if r.DESIGN_DIR not in p.parts]
    assert any(path in d.details for d in m.decisions for path in real), "no decision names an existing file"


@pytest.mark.parametrize("name,runway", [("high", 5), ("low", 1)])
def test_map_round_every_mark(runs, name, runway):
    _, _, calls = runs
    design, _ = calls[name]
    last = Map.model_validate(last_map())
    new = load(design)
    assert not [str(f) for f in compare_rounds(last, new)]  # the report says every change
    assert new.round == 4 and new.settings.agent_runway == runway and new.report.progress
    by = {d.id: d for d in new.decisions}
    added = [d for d in new.decisions if d.id not in {x.id for x in last.decisions}]
    assert len(added) <= CAP_ROUND  # the cap holds at this runway
    assert all(d.zone in ("rows", "result", "csv") for d in added)  # only the zones he allowed, and the one he reopened
    assert by["rows-dup"].status in ("approved", "back_for_approval")  # approve
    assert "res-whole" not in by  # reject
    assert "res-undo" in by  # keep
    assert not {"res-proto-a", "res-proto-b"} & by.keys()  # finished prototypes are closed
    assert "rows-stop" in by and by["rows-stop"].status == "approved" and not by["rows-stop"].options  # fork choice
    changed = {x for zr in new.report.zones for x in zr.changed}
    assert "rows-trim" in by and by["rows-trim"].details != "Details of rows-trim" and "rows-trim" in changed  # needs details
    title = {z.id: z for z in new.zones}
    assert title["rows"].title == "Each row" and title["csv"].state == "in_process"  # rename, reopen
    for i in ("rows-empty", "rows-trim", "res-summary"):  # every comment on a decision still there has an answer
        assert by[i].from_agents.reply.strip(), i
    zone_summary = {zr.zone: zr.summary for zr in new.report.zones}
    assert zone_summary.get("csv", "").strip() and zone_summary.get("result", "").strip()  # the zone comments
    assert new.report.summary.strip()  # the general comment is answered here
    for d in new.decisions:  # the candidate res-rollback leaned on a rejected decision: trimmed, or no link left to it
        assert "res-whole" not in d.depends_on

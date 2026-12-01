"""Shared by the skills tests: one worker call as the engine makes it, and the task-breakdown test's small accepted map."""
import re
import json
from pathlib import Path

from design_companion.model.map import Map
from design_companion import runner
from design_companion.store import Design


def _d(id, title, statement, deps=(), status="approved"):
    return {"id": id, "zone": "import", "kind": "ordinary", "title": title, "statement": statement,
            "details": statement, "depends_on": list(deps), "depends_why": {}, "status": status,
            "options": [], "recommended": None, "from_agents": {}}


def accepted_map() -> dict:
    m = {
        "map_id": "bulk-import", "title": "Bulk import of notes", "phase": "design", "round": 3,
        "sent_by": "agents", "settings": {"agent_runway": 3}, "restored_from": None,
        "report": {"summary": "Accepted.", "zones": []},
        "zones": [{"id": "import", "title": "Import", "summary": "CSV import", "state": "complete"}],
        "decisions": [
            _d("import-csv", "CSV format", "The import reads a CSV file with the columns title and body."),
            _d("import-empty-title", "Empty titles", "A row with an empty title is skipped.", ["import-csv"]),
            _d("import-dup-title", "Existing titles", "A row whose title already exists is skipped.", ["import-csv"]),
            _d("import-bad-row", "Bad rows", "A bad row never stops the import; the rest is added.",
               ["import-empty-title", "import-dup-title"]),
            _d("import-report", "Report", "The command prints how many rows were added and skipped, with the reason for each skipped row.",
               ["import-bad-row"]),
            _d("import-cli", "Command", "A new command `import <file.csv>` in the command line runs the import.",
               ["import-csv"]),
        ],
    }
    Map.model_validate(m)  # the test's own map must be a legal one
    return m


def new_design(project: Path, name: str) -> Design:
    """A design as the engine holds it, with the accepted map stored as the map step's round 1."""
    d = Design.create(project, name, "Bulk import of notes", (project / "FEATURE.md").read_text())
    d.write_round("map", accepted_map())
    return d


def write_review(path: Path, layout: str, comment: str) -> Path:
    path.write_text(json.dumps({"layout": layout, "comment": comment}))
    return path


TEST_ROW = ("[TEST] The part's behaviour", "Each thing the part's tasks build is covered: the good case and one bad case. Technique: direct calls, a temporary notes file.", [])


def hand_in(layout, mode="waves", claims=None) -> dict:
    """A tasks hand-in written by hand, so that its faults are known.

    layout: [(wave id, [(part id, scope, [(task cell, target, [(decision, extent)])])])]. Every part gets one [TEST] task
    at its end. The coverage follows from the tasks; `claims` overrides it per decision: {decision: (extent, [(wave, part, n, extent)], why)}.
    """
    waves, built = [], {}
    for wid, parts in layout:
        ps = []
        for pid, scope, rows in parts:
            tasks = []
            for n, (cell, target, covers) in enumerate([*rows, TEST_ROW], 1):
                test = cell.startswith("[TEST]")
                tasks.append({"n": n, "pv": "Proved by test: the part does what its tasks say." if test else f"{cell} works.",
                              "task": cell, "target": target, "notes": ", ".join(d for d, _ in covers) or "-", "test": test})
                for d, e in covers:
                    built.setdefault(d, []).append({"wave": wid, "part": pid, "n": n, "extent": e})
            ps.append({"id": pid, "name": f"Part {pid}", "type": "general-purpose", "scope": scope,
                       "adrLegend": [{"ref": d, "line": d} for d in sorted({d for _, _, c in rows for d, _ in c})], "tasks": tasks})
        waves.append({"id": wid, "name": f"step {wid}", "gives": "A piece of the import works.", "decides": "What its tasks build.",
                      "leavesOpen": "Nothing.", "afterWave": "Run the tests.", "parts": ps})
    coverage = []
    for d in accepted_map()["decisions"]:
        named = built.get(d["id"], [])
        full = any(x["extent"] == "full" for x in named)
        entry = {"decision": d["id"], "extent": "full" if full else "part" if named else "none", "tasks": named, "why": "" if full else "Not all of it is built."}
        if claims and d["id"] in claims:
            extent, tasks, why = claims[d["id"]]
            entry = {"decision": d["id"], "extent": extent, "tasks": [dict(zip(("wave", "part", "n", "extent"), t)) for t in tasks], "why": why}
        coverage.append(entry)
    plan = {"project": "notes", "branch": None, "created": "2026-12-01", "inputs": "design map bulk-import, round 3",
            "guidingPrinciple": "Existing commands keep working.", "waves": waves}
    ledger = [{"kind": "note", "wave": None, "part": None, "text": "Test plan: every part ends with one [TEST] task; no flow crosses parts untested."}]
    return {"mode": mode, "plan": plan, "ledger": ledger, "coverage": coverage}


def build_tasks(h: dict) -> list[tuple[str, str, dict]]:
    """Every task that is not a test, with its wave and part."""
    return [(w["id"], p["id"], t) for w in h["plan"]["waves"] for p in w["parts"] for t in p["tasks"] if not t.get("test")]


def call(project: Path, text: str, session_id: str | None = None) -> runner.Result:
    """One worker call as the engine makes it: the real plugin folder is the default."""
    r = runner.run(project, text, session_id=session_id, model=runner.OPUS)
    assert not r.permission_denials, r.permission_denials
    assert not r.is_error, r.result  # a session that never ran (the usage limit, no login) says why here, not as a missing skill
    if session_id is None:  # a fresh session must load its skills as real skills, through the Skill tool
        skill = re.search(r"^Skill: (.+)$", text, re.M).group(1)
        needed = {skill} if skill.endswith(("task-breakdown", "task-review")) else {skill, "design-companion:map-structure"}
        assert needed <= set(r.skills_used), (needed, r.skills_used)
    return r

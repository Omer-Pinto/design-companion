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


def call(project: Path, text: str, session_id: str | None = None) -> runner.Result:
    """One worker call as the engine makes it: the real plugin folder is the default."""
    r = runner.run(project, text, session_id=session_id, model=runner.OPUS)
    assert not r.permission_denials, r.permission_denials
    if session_id is None:  # a fresh session must load its skills as real skills, through the Skill tool
        skill = re.search(r"^Skill: (.+)$", text, re.M).group(1)
        needed = {skill} if skill.endswith(("task-breakdown", "task-review")) else {skill, "design-companion:map-structure"}
        assert needed <= set(r.skills_used), (needed, r.skills_used)
    return r

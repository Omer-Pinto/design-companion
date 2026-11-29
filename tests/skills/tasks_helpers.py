"""Shared by the task-breakdown test: a small accepted map and the instruction as CONTRACT.md lays it out."""
import json
from pathlib import Path

from design_companion.model.map import Map
from design_companion import runner
from design_companion.rounds import SKILLS, _programs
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
    for d in m["decisions"]:
        d["from_agents"] = {}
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
    """One worker call with what the engine's run adds: the skills folder to read, and the check and merge commands."""
    return runner.run(project, text, session_id=session_id, model=runner.OPUS, add_dirs=(str(SKILLS),),
                      allowed_tools=tuple(f"Bash({c}:*)" for c in _programs()))

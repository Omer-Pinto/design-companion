"""Shared by the task-breakdown test: a small accepted map and the instruction as CONTRACT.md lays it out."""
import json
from pathlib import Path

from design_companion.model.map import Map

SKILL = Path(__file__).parents[2] / "skills" / "task-breakdown" / "SKILL.md"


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


def instruction(project: Path, design: Path, round_no: int, accepted: Path, last: Path | None,
                review: Path | None, extra: str = "") -> str:
    step = design / "tasks"
    lines = [
        f"Skill: {SKILL}",
        f"Project: {project}",
        f"Design folder: {design}/",
        f"Feature: {project / 'FEATURE.md'}",
        f"Round to write: {round_no}",
        f"Last round: {last or 'none'}",
        f"Review: {review or 'none'}",
        f"Start from: {accepted}",
        f"Hand in: {step / 'incoming.json'}",
        f"Open work: {step / 'open-work.json'}",
        "Check: none",
        "Merge: none",
    ]
    return "Read the skill file named on the first line below and follow it.\n\n" + "\n".join(lines) + (
        "\n\n" + extra if extra else "")


def write_review(path: Path, layout: str, comment: str) -> Path:
    path.write_text(json.dumps({"layout": layout, "comment": comment}))
    return path

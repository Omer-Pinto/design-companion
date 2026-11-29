"""zones-planner skill with real Claude Code (Opus 5.5) on a copy of the sample project: two calls, one session."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from design_companion import runner as r
from design_companion.model.map import Map

pytestmark = pytest.mark.real_claude
REPO = Path(__file__).parents[2]
SAMPLE = REPO / "tests" / "sample_project"
DESIGN = "notes-import"
MARK = "Marker text the human wrote: rows are read once, in order."


def instruction(project: Path, **lines: str) -> str:
    """The lines of skills/CONTRACT.md, in its order, with real paths."""
    zones = project / r.DESIGN_DIR / DESIGN / "zones"
    check = f"uv run --project {REPO} python -m design_companion.model.check"
    merge = f"uv run --project {REPO} python -m design_companion.merge"
    values = {
        "Skill": str(REPO / "skills" / "zones-planner" / "SKILL.md"), "Project": str(project),
        "Design folder": f"{project / r.DESIGN_DIR / DESIGN}/", "Feature": str(project / "FEATURE.md"),
        "Round to write": "1", "Last round": "none", "Review": "none", "Start from": "none",
        "Hand-in": str(zones / "incoming.json"), "Open work": str(zones / "open-work.json"),
        "Check": check, "Merge": merge,
    } | lines
    return "Read the skill first, then do the round.\n" + "\n".join(f"{k}: {v}" for k, v in values.items())


def check(path: Path, *previous: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "design_companion.model.check", str(path), *map(str, previous)],
                       capture_output=True, text=True)
    return p.returncode, p.stdout


def test_first_round_then_review(tmp_path, monkeypatch):
    project = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("__pycache__"))
    zones = project / r.DESIGN_DIR / DESIGN / "zones"
    zones.mkdir(parents=True)
    # No terminal means no questions, and a temp folder is not a trusted workspace (its settings file would be
    # ignored), so the permissions the round needs are given on the command line, as the real engine must.
    build = r.build_command
    monkeypatch.setattr(r, "build_command", lambda *a, **k: build(*a, **k) + [
        "--add-dir", str(REPO), "--permission-mode", "acceptEdits", "--allowedTools", "Bash(uv run:*)"])

    # round 1
    a = r.start(project, instruction(project), model=r.OPUS)
    assert not a.is_error and a.models_used == [r.OPUS], a
    assert not a.permission_denials, a.permission_denials
    hand_in = zones / "incoming.json"
    assert check(hand_in) == (0, "")
    m1 = Map.model_validate_json(hand_in.read_text())
    assert m1.phase == "zones" and m1.round == 1 and m1.decisions == [] and len(m1.zones) >= 2
    assert all(z.state == "in_process" for z in m1.zones)
    round1 = zones / "round-1.json"  # the engine's job: store the accepted hand-in as round 1
    hand_in.rename(round1)

    # the human deletes one zone, edits one, adds one
    gone, edited = m1.zones[0], m1.zones[1]
    review = zones / "review-1.json"
    review.write_text(json.dumps({
        "map_id": m1.map_id, "round": 1, "sent_by": "human", "settings": {"agent_runway": 3},
        "zones": [{"id": gone.id, "delete": True}, {"id": edited.id, "summary": MARK}],
        "new_zones": [{"id": "audit-trail", "title": "Audit trail", "summary": "Who imported what, and when."}]}))

    # round 2, same session
    b = r.continue_session(project, a.session_id, instruction(
        project, **{"Round to write": "2", "Last round": str(round1), "Review": str(review)}), model=r.OPUS)
    assert b.session_id == a.session_id and not b.is_error, b
    assert check(hand_in, round1) == (0, "")
    m2 = Map.model_validate_json(hand_in.read_text())
    assert m2.round == 2 and m2.phase == "zones" and m2.decisions == []
    by_id = {z.id: z for z in m2.zones}
    assert gone.id not in by_id
    assert by_id[edited.id].summary == MARK and by_id[edited.id].title == edited.title
    assert by_id["audit-trail"].title == "Audit trail" and by_id["audit-trail"].summary == "Who imported what, and when."
    assert set(by_id) == ({z.id for z in m1.zones} - {gone.id}) | {"audit-trail"}  # nothing else added or lost
    assert (zones / "open-work.json").exists()  # the merge program was run

"""zones-planner skill with real Claude Code (Opus 5.5) on a copy of the sample project: two calls, one session."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from design_companion import runner as r
from design_companion.model import limits
from design_companion.model.map import Map
from design_companion.rounds import build_instruction
from design_companion.store import Design

from skill_helpers import call

pytestmark = pytest.mark.real_claude
REPO = Path(__file__).parents[2]
SAMPLE = REPO / "tests" / "sample_project"
DESIGN = "notes-import"
MARK = ("Marker text the human wrote, longer than the worker may write: rows are read once, in order, and a row that cannot "
        "be read is counted and skipped.")
ASK = "Why is there no zone for the tests? I am only asking: do not add one unless you think the design needs it."


LIMITS = limits.read()
MAX_POINTS, MAX_SUB, MAX_CHARS = LIMITS["points"].values()
ZONE_TITLE, ZONE_SUMMARY, SUMMARY = LIMITS["zones"]["title"], LIMITS["zones"]["summary"], LIMITS["map"]["summary"]


def show(m: Map) -> None:
    """The hand-in, for whoever reads the run (pytest -s)."""
    print(f"\n--- round {m.round} ---\nsummary ({len(m.report.summary)}): {m.report.summary}")
    for z in m.zones:
        print(f"zone {z.id}: {z.title!r} ({len(z.title)}) | {z.summary!r} ({len(z.summary)})")
    for p in m.report.points:
        print(f"point: {p.text!r} sub={p.sub!r}")


def check(path: Path, *previous: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "design_companion.model.check", str(path), *map(str, previous)],
                       capture_output=True, text=True)
    return p.returncode, p.stdout


def test_first_round_then_review(tmp_path):
    project = tmp_path / "sample_project"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("__pycache__"))
    d = Design.create(project, DESIGN, "Notes import", (project / "FEATURE.md").read_text())
    zones = d.dir / "zones"

    # round 1
    a = call(project, build_instruction(d, "zones"))
    assert not a.is_error and a.models_used == [r.OPUS], a
    assert not a.permission_denials, a.permission_denials
    hand_in = zones / "incoming.json"
    assert check(hand_in) == (0, "")
    m1 = Map.model_validate_json(hand_in.read_text())
    assert m1.phase == "zones" and m1.round == 1 and m1.decisions == [] and len(m1.zones) >= 2
    assert all(z.state == "in_process" for z in m1.zones)
    show(m1)
    # its own names sit under a planet and its descriptions are one short line; the first round has no list
    assert all(len(z.title) <= ZONE_TITLE and len(z.summary) <= ZONE_SUMMARY for z in m1.zones), [(z.title, z.summary) for z in m1.zones]
    assert m1.report.points == [] and 0 < len(m1.report.summary) <= SUMMARY
    d.write_round("zones", json.loads(hand_in.read_text()))  # the engine's job: store the hand-in as round 1
    hand_in.unlink()
    round1 = zones / "round-001.json"

    # the human deletes one zone, edits one, adds one
    gone, edited = m1.zones[0], m1.zones[1]
    review = zones / "review-001.json"  # the engine finds the review of the last round by its name
    review.write_text(json.dumps({
        "map_id": m1.map_id, "round": 1, "sent_by": "human", "settings": {"agent_runway": 3}, "comment": ASK,
        "zones": [{"id": gone.id, "delete": True}, {"id": edited.id, "summary": MARK}],
        "new_zones": [{"id": "audit-trail", "title": "Audit trail", "summary": "Who imported what, and when."}]}))

    # round 2, same session
    b = call(project, build_instruction(d, "zones"), a.session_id)
    assert b.session_id == a.session_id and not b.is_error, b
    m2 = Map.model_validate_json(hand_in.read_text())
    show(m2)
    assert check(hand_in, round1, review) == (0, "")  # with the review: his long description is his, and is not judged
    assert m2.round == 2 and m2.phase == "zones" and m2.decisions == []
    # the list of what was done with his review: there, short, and it speaks of what he asked
    points = m2.report.points
    assert 1 <= len(points) <= MAX_POINTS and all(len(p.text) <= MAX_CHARS and len(p.sub) <= MAX_SUB and all(len(s) <= MAX_CHARS for s in p.sub) for p in points), points
    said = " ".join(" ".join([p.text, *p.sub]) for p in points).lower()
    assert "test" in said, said  # his question has its answer in the list, whatever the answer is
    assert len(m2.report.summary) <= SUMMARY
    mine = {edited.id, "audit-trail"}
    assert all(len(z.title) <= ZONE_TITLE and len(z.summary) <= ZONE_SUMMARY for z in m2.zones if z.id not in mine)
    by_id = {z.id: z for z in m2.zones}
    assert gone.id not in by_id
    assert by_id[edited.id].summary == MARK and by_id[edited.id].title == edited.title
    assert by_id["audit-trail"].title == "Audit trail" and by_id["audit-trail"].summary == "Who imported what, and when."
    assert set(by_id) == ({z.id for z in m1.zones} - {gone.id}) | {"audit-trail"}  # nothing else added or lost
    assert (zones / "open-work.json").exists()  # the merge program was run

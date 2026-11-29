"""The result pages, written to disk from a design built with the store (no browser here: tests/pages/results/ opens them)."""
import json
import re
from pathlib import Path

import pytest

from design_companion.store import Design
from design_companion.store.results import page_path, write_page

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_ROUNDS = json.loads((ROOT / "src/design_companion/server/sample/rounds.json").read_text())
VALID_MAP = json.loads((ROOT / "skills/map-structure/examples/valid-map.json").read_text())


def breakdown(mode="waves"):
    """The hand-in of the task-breakdown skill, over valid-map.json: api-ui is left uncovered."""
    tasks = [
        {"id": "T1", "title": "Read the file", "summary": "Flat summary.", "target": "import_csv in notes/service.py reads rows.", "files": ["notes/service.py"],
         "place": {"wave": "1", "part": "1A", "n": 1} if mode == "waves" else None,
         "covers": [{"decision": "api-format", "extent": "full"}, {"decision": "api-bad-rows", "extent": "part"}], "waits_on": []},
        {"id": "T2", "title": "Skip bad rows", "summary": "", "target": "Bad rows are listed.", "files": ["notes/cli.py"],
         "place": {"wave": "2", "part": "2A", "n": 1} if mode == "waves" else None,
         "covers": [{"decision": "api-bad-rows", "extent": "part"}], "waits_on": []},
    ]
    plan = {"project": "notes", "waves": [
        {"id": "1", "name": "Reading", "gives": "rows come in", "parts": [{"id": "1A", "name": "Reader", "tasks": []}]},
        {"id": "2", "name": "Reporting", "gives": "bad rows show", "parts": [{"id": "2A", "name": "Report", "tasks": []}]}]}
    return {"mode": mode, "plan": plan if mode == "waves" else None, "tasks": tasks,
            "uncovered": [{"decision": "api-ui", "why": "Prototype: nothing to build."}]}


@pytest.fixture
def design(tmp_path):
    d = Design.create(tmp_path, "notes", "Notes", "idea")
    d.write_round("map", SAMPLE_ROUNDS[0])
    d.write_round("map", SAMPLE_ROUNDS[3])
    d.write_round("map", {"broken": True}, faults=["a fault"])  # a failed round: never the one the page shows
    return d


def test_the_map_page_holds_the_last_good_round_and_nothing_to_fetch(design):
    path = write_page(design, "map")
    assert path == page_path(design, "map") and path.name == "design-map.html" and path.parent == design.dir
    html = path.read_text()
    found = re.search(r'<script type="application/json" id="map-json">(.*?)</script>', html, re.S)
    assert json.loads(found.group(1)) == SAMPLE_ROUNDS[3]
    assert not re.search(r"<script[^>]*\ssrc=|<link[^>]*href=|https?://[a-z]", html.replace("http://www.w3.org", ""))


def test_a_map_with_script_tags_in_its_text_cannot_break_the_page(design):
    design.write_round("map", {**SAMPLE_ROUNDS[3], "round": 6, "title": "</script><b>x"})
    html = write_page(design, "map").read_text()
    assert "</script><b>x" not in html


def test_the_task_page_lists_each_decision_of_each_task_and_the_uncovered_first(design):
    design.write_round("map", VALID_MAP)
    design.write_round("tasks", breakdown())
    html = write_page(design, "tasks").read_text()
    assert page_path(design, "tasks").name == "task-breakdown.html"
    assert html.index("Prototype: nothing to build.") < html.index("Wave 1")
    for text in ("Wave 1: Reading", "Part 2A: Report", "T1: Read the file", "Api Format", "in full", "in part"):
        assert text in html


def test_flat_layout_is_a_plain_list(design):
    design.write_round("map", VALID_MAP)
    design.write_round("tasks", breakdown("flat"))
    html = write_page(design, "tasks").read_text()
    assert "Wave" not in html and "Flat summary." in html and html.index("T1:") < html.index("T2:")


def test_a_decision_the_worker_forgot_to_list_is_still_listed(design):
    design.write_round("map", VALID_MAP)
    t = breakdown() | {"uncovered": []}
    design.write_round("tasks", t)
    html = write_page(design, "tasks").read_text()
    assert 'data-decision="api-ui"' in html and "No task covers it." in html


def test_a_task_in_no_real_part_is_listed_last(design):
    design.write_round("map", VALID_MAP)
    t = breakdown()
    t["tasks"][0]["place"] = None
    t["tasks"][1]["place"] = {"wave": "9", "part": "9Z", "n": 1}
    design.write_round("tasks", t)
    html = write_page(design, "tasks").read_text()
    assert html.index("Tasks not placed in a part") > html.index("Part 2A")
    assert "T1: Read the file" in html and "T2: Skip bad rows" in html


def test_a_title_holding_the_body_marker_is_not_filled_twice(design):
    design.write_round("map", {**VALID_MAP, "title": "x {{body}} y"})
    design.write_round("tasks", breakdown())
    html = write_page(design, "tasks").read_text()
    assert html.count("T1: Read the file") == 1 and "x {{body}} y" in html


def test_the_task_page_shows_the_reviewers_verdict_at_the_top_escaped(design):
    design.write_round("map", VALID_MAP)
    review = {"verdict": "fix", "summary": "Not <b>yet</b>.", "passes": 2, "fixed": [],
              "decisions": [{"decision": "api-format", "claimed": "full", "found": "full", "note": ""},
                            {"decision": "api-bad-rows", "claimed": "full", "found": "part", "note": "No <i>count</i>."}],
              "plan_faults": [{"where": "T2", "fault": "Runs <early>.", "fix": "Move it."}]}
    design.write_round("tasks", breakdown() | {"review": review})
    html = write_page(design, "tasks").read_text()
    assert html.index('class="review"') < html.index("No task covers these decisions")
    assert "Not &lt;b&gt;yet&lt;/b&gt;." in html and "No &lt;i&gt;count&lt;/i&gt;." in html and "Runs &lt;early&gt;." in html
    assert html.count("the reviewer found") == 1  # the agreeing decision is left out
    design.write_round("tasks", breakdown() | {"review": None})
    assert 'class="review"' not in write_page(design, "tasks").read_text()

"""The written result pages, opened from disk (file://) in a headless browser: no server runs in these tests."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "store"))
from test_results import SAMPLE_ROUNDS, VALID_MAP, breakdown  # noqa: E402  the same real-shaped data

from design_companion.store import Design  # noqa: E402
from design_companion.store.results import write_page  # noqa: E402

SHOTS = Path("/private/tmp/claude-501/-Users-omerpinto-code-dynamic-design-map/7dcb9d85-8c54-48f6-b2d5-99c7e3c05a0d/scratchpad/4B")


def shot(page, name):
    if SHOTS.is_dir():
        page.screenshot(path=str(SHOTS / f"{name}.png"))


def test_the_design_map_page_opens_from_disk_frozen_with_its_json(tmp_path, page):
    d = Design.create(tmp_path, "notes", "Notes", "idea")
    d.write_round("map", SAMPLE_ROUNDS[2])
    d.write_round("map", SAMPLE_ROUNDS[3])
    d.write_round("map", {"broken": True}, faults=["a fault"])
    path = write_page(d, "map")
    seen, errors = [], []
    page.on("request", lambda r: seen.append(r.url))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(path.as_uri() + "#key=0&sel=api-accept")
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    page.wait_for_timeout(900)
    assert page.inner_text("#ttl") == "Team invitations by email" and page.title() == "Team invitations by email"
    assert json.loads(page.evaluate("document.getElementById('map-json').textContent")) == SAMPLE_ROUNDS[3]
    assert page.locator("#rounds .stop").count() == 1 and "4" in page.inner_text("#rounds")
    assert page.locator("[data-mark]:not([disabled])").count() == 0
    assert not any(page.is_visible(s) for s in ("#pad", "#save", "#undo"))
    assert not any(w in page.inner_text("body") for w in ("Bring it back", "Back to current changes"))
    assert "Mark it in current changes" not in page.inner_text("body")
    assert errors == [] and all(u.startswith("file:") or u.startswith("data:") for u in seen), seen
    shot(page, "design-map")


def test_the_task_page_shows_each_tasks_decisions_and_the_uncovered_at_the_top(tmp_path, page):
    d = Design.create(tmp_path, "notes", "Notes", "idea")
    d.write_round("map", VALID_MAP)
    d.write_round("tasks", breakdown("flat"))
    d.write_round("tasks", breakdown())
    page.goto(write_page(d, "tasks").as_uri())
    top = page.locator("h2").first
    assert top.inner_text() == "No task covers these decisions"
    assert page.locator(".uncovered").count() == 1 and "Api Ui" in page.inner_text(".uncovered")
    assert page.locator(".uncovered").bounding_box()["y"] < page.locator(".task").first.bounding_box()["y"]
    t1 = page.locator("[data-task=T1]").inner_text()
    assert "Api Format" in t1 and "in full" in t1 and "Api Bad Rows" in t1 and "in part" in t1
    assert page.locator("h2:has-text('Wave 2: Reporting')").count() == 1
    shot(page, "task-breakdown")

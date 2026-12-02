"""The written result pages, opened from disk (file://) in a headless browser: no server runs in these tests."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "store"))
from test_results import SAMPLE_FLAT, SAMPLE_PLAN, SAMPLE_ROUNDS, VALID_MAP, old_breakdown  # noqa: E402  the same real-shaped data

from design_companion.store import Design  # noqa: E402
from design_companion.store.results import page_path, write_page  # noqa: E402

SHOTS = Path("/private/tmp/claude-501/-Users-omerpinto-code-dynamic-design-map/c87028e2-c838-4067-9ee8-8df4a565caec/scratchpad/wave-tb/shots")  # screenshots land here when the folder exists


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
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")  # drawn: what follows reads the page, not the moving sky
    assert page.inner_text("#ttl") == "Team invitations by email" and page.title() == "Team invitations by email"
    assert json.loads(page.evaluate("document.getElementById('map-json').textContent")) == SAMPLE_ROUNDS[3]
    assert page.locator("#rounds .stop").count() == 1 and "4" in page.inner_text("#rounds")
    assert page.locator("[data-mark]:not([disabled])").count() == 0
    assert not any(page.is_visible(s) for s in ("#pad", "#save", "#undo"))
    assert not any(w in page.inner_text("body") for w in ("Bring it back", "Back to current changes"))
    assert "Mark it in current changes" not in page.inner_text("body")
    assert errors == [] and all(u.startswith("file:") or u.startswith("data:") for u in seen), seen
    shot(page, "design-map")


def opened(tmp_path, page, tasks, map_=SAMPLE_ROUNDS[3], view=""):
    """The task breakdown page of a design, written (with the progress page beside it) and opened from disk; returns the requests and the page errors."""
    d = Design.create(tmp_path, "notes", "Notes", "idea")
    d.write_round("map", map_)
    d.write_round("tasks", tasks)
    seen, errors = [], []
    page.on("request", lambda r: seen.append(r.url))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(write_page(d, "tasks").as_uri() + view)
    return seen, errors


REVIEW = {"verdict": "fix", "summary": "s", "passes": 1, "plan_faults": [], "fixed": [],
          "decisions": [{"decision": "api-rate", "claimed": "full", "found": "part", "note": "It counts per caller, not per team."}]}


def test_the_task_breakdown_page_is_the_wave_systems_page_and_opens_from_disk(tmp_path, page):
    seen, errors = opened(tmp_path, page, SAMPLE_PLAN | {"review": REVIEW})
    assert errors == [] and all(u.startswith("file:") for u in seen), seen
    assert page.title() == "Team invitations by email — Task Breakdown"
    assert page.inner_text("#v-plan h1") == "Team invitations by email — Task Breakdown"
    assert page.inner_text(".principle").startswith("Guiding principle: A person joins a team only through a token")
    # waves, each with its block; parts with type, scope and legend; the table of five columns
    assert [h.split(" (")[0] for h in page.locator("#v-plan h2").all_inner_texts()] == [
        "Wave 0 — ground", "Wave 1 — an invitation can be made", "Wave 2 — the owner's side of the site", "Wave 3 — the whole thing, tested"]
    assert "(3 parts, 7 tasks)" in page.locator("#v-plan h2").nth(1).inner_text() and "heaviest" in page.locator("#v-plan h2").nth(1).inner_text()
    block = page.locator(".waveblock").nth(1).inner_text()
    assert "This wave decides: How a token is made" in block and "Deliberately leaves open:" in block and "Parts: 1A — Tokens · 1B — Create route · 1C — Mail" in block
    assert page.locator("#v-plan h3").count() == 7 and page.locator("#v-plan h3").nth(1).inner_text() == "Part 1A: Tokens"
    assert page.locator(".scopeline").nth(1).inner_text() == "Type: python-pro · Scope: invites/tokens.py"
    assert "sec-token — A token is random, used once" in page.locator(".legend").nth(1).inner_text()
    assert page.locator("#v-plan table").first.locator("th").all_inner_texts() == ["#", "PRODUCT IMPROVEMENT VIEW", "FILE / TASK", "TARGET", "NOTES"]
    assert page.locator("#v-plan tr:has(td)").count() == 14 and page.locator("#v-plan .testtag").count() == 6
    row = page.locator("#t-1-1A-2")
    assert row.locator("td").nth(2).inner_text() == "TEST[TEST] Token and hash" and "Technique: direct calls" in row.inner_text()
    assert page.locator(".after").nth(1).inner_text().startswith("After Wave 1 — The orchestrator merges the three parts")
    assert page.is_visible("#v-plan") and not page.is_visible("#v-coverage")
    assert page.locator("#views a").all_inner_texts() == ["Task breakdown", "Coverage of the map", "Progress"] and page.locator("#views a.on").inner_text() == "Task breakdown"
    shot(page, "task-breakdown")

    page.click("#views a[data-view=coverage]")  # every decision of the map, by zone: this application's one addition, a view of this page
    assert page.inner_text("#sum") == "19 decisions: 9 in full, 1 partially, 9 not covered"
    assert page.locator("#v-coverage tr[data-decision]").count() == 19 and page.locator("#v-coverage h2").all_inner_texts() == ["SECURITY", "EMAIL", "DATABASE", "API", "SITE"]
    assert [page.locator(f"#v-coverage tr[data-extent={k}]").count() for k in ("full", "part", "none")] == [9, 1, 9]
    open_one = page.locator("tr[data-decision=sec-lifetime]").inner_text()
    assert "Valid 72 hours" in open_one and "pending" in open_one and "not covered" in open_one and "Open in the map: the lifetime is not approved yet." in open_one
    queue = page.locator("tr[data-decision=mail-queue] .part").all_inner_texts()
    assert queue == ["1C · 1 ◐", "1B · 1 ◐"]  # two tasks, each a part, together the whole
    assert "The reviewer found: partially. It counts per caller, not per team." in page.locator("tr[data-decision=api-rate]").inner_text()
    shot(page, "task-coverage")
    page.click("tr[data-decision=api-rate] .part")  # a task named in the coverage leads to its row in the plan
    assert page.is_visible("#v-plan") and page.locator("#t-1-1B-2.flash").count() == 1
    assert errors == [] and all(u.startswith("file:") for u in seen), seen


def test_the_progress_page_is_a_page_of_its_own_as_in_the_wave_system_and_the_two_lead_to_each_other(tmp_path, page):
    seen, errors = opened(tmp_path, page, SAMPLE_PLAN | {"review": REVIEW})
    here = page.url
    assert here.endswith("/notes/task-breakdown.html")
    page.click("#views a[data-page=progress]")  # the other file, beside this one
    page.wait_for_selector("#v-progress h1")
    assert page.url == here.replace("task-breakdown.html", "progress.html") and page.title() == "Team invitations by email — Progress"
    assert page.locator("#views a").all_inner_texts() == ["Task breakdown", "Coverage of the map", "Progress"] and page.locator("#views a.on").inner_text() == "Progress"
    # the progress of a fresh plan: everything pending, drawn as the wave system draws it
    assert page.inner_text("#v-progress h1") == "Team invitations by email — Progress" and "by wave-planner" in page.inner_text("#v-progress .meta")
    tiles = [t.replace("\n", " ") for t in page.locator("#v-progress .tile").all_inner_texts()]
    assert tiles[0].startswith("0% OVERALL") and "0 / 14 tasks done" in tiles[0] and tiles[1].startswith("0 / 4 WAVES DONE")
    assert page.locator(".node").count() == 4 and "3 parts · 7 tasks ⚑" in page.locator(".node").nth(1).inner_text()
    assert page.locator(".wrow").count() == 4 and page.locator(".wrow .c-pending").count() == 4
    assert page.locator(".wrow").nth(1).locator(".part").all_inner_texts() == ["1A", "1B", "1C"] and "0 / 7" in page.locator(".wrow").nth(1).inner_text()
    assert page.locator("#v-plan").count() == 0 and page.locator("#v-coverage").count() == 0  # the tasks and the coverage are the other page's
    shot(page, "task-progress")
    page.click("#views a[data-view=coverage]")  # the coverage is one click away from here too
    page.wait_for_selector("#v-coverage tr[data-decision]")
    assert page.url == here + "#coverage" and page.is_visible("#v-coverage") and not page.is_visible("#v-plan")
    page.go_back()
    page.wait_for_selector("#v-progress h1")
    page.click("#views a[data-page=tasks]:not([data-view])")
    page.wait_for_selector("#v-plan h1")
    assert page.url == here and page.is_visible("#v-plan")
    assert errors == [] and all(u.startswith("file:") for u in seen), seen


def test_the_progress_page_opens_from_disk_by_itself(tmp_path, page):
    d = Design.create(tmp_path, "notes", "Notes", "idea")
    d.write_round("map", SAMPLE_ROUNDS[3])
    d.write_round("tasks", SAMPLE_PLAN)
    write_page(d, "tasks")
    seen, errors = [], []
    page.on("request", lambda r: seen.append(r.url))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(page_path(d, "progress").as_uri())
    assert page.locator(".wrow").count() == 4 and "0 / 14 tasks done" in page.inner_text("#v-progress")
    assert errors == [] and seen == [page_path(d, "progress").as_uri()]  # one file, nothing else asked for


def test_a_flat_list_is_one_table_with_no_waves_no_parts_and_no_agent(tmp_path, page):
    seen, errors = opened(tmp_path, page, SAMPLE_FLAT)
    assert errors == [] and page.locator("#v-plan table").count() == 1
    assert page.locator("#v-plan h2").all_inner_texts() == ["All tasks, in order (14 tasks)"] and page.locator("#v-plan h3").count() == 0
    body = page.inner_text("#v-plan")
    assert not any(w in body for w in ("Wave", "Part ", "Type:", "general-purpose", "This wave decides"))
    assert page.locator("#v-plan td.num").all_inner_texts() == [str(i) for i in range(1, 15)] and page.locator("#v-plan .testtag").count() == 6
    assert page.locator("#v-plan table").locator("th").all_inner_texts() == ["#", "PRODUCT IMPROVEMENT VIEW", "FILE / TASK", "TARGET", "NOTES"]  # the same fields
    shot(page, "task-flat")
    page.click("#views a[data-view=coverage]")
    assert page.locator("tr[data-decision=sec-token] .part").inner_text() == "task 3 ✓"
    page.click("#views a[data-page=progress]")
    page.wait_for_selector("#v-progress h1")
    assert "Wave" not in page.inner_text("#v-progress") and page.locator("#v-progress .wrow").count() == 14
    assert "0 / 14" in page.locator("#v-progress .tile").nth(1).inner_text() and errors == []


def test_a_page_opened_at_a_view_shows_that_view(tmp_path, page):
    opened(tmp_path, page, SAMPLE_PLAN, view="#coverage")
    assert page.is_visible("#v-coverage") and not page.is_visible("#v-plan") and page.locator("#views a.on").inner_text() == "Coverage of the map"


def test_a_round_of_an_earlier_version_opens_with_no_word_about_it_and_never_an_error(tmp_path, page):
    seen, errors = opened(tmp_path, page, old_breakdown() | {"review": None}, VALID_MAP)
    assert errors == [] and "earlier version" not in page.inner_text("body").lower()
    assert "Read the file" in page.inner_text("#v-plan") and page.locator("#v-plan h2").count() == 2
    page.click("#views a[data-view=coverage]")
    assert "Prototype: nothing to build." in page.locator("tr[data-decision=api-ui]").inner_text()
    page.click("#views a[data-page=progress]")  # its progress page opens too
    page.wait_for_selector("#v-progress h1")
    assert "earlier version" not in page.inner_text("body").lower() and page.locator(".wrow").count() == 2 and errors == []

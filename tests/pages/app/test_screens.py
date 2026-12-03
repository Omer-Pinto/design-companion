"""Each screen of the app page, opened headless against the skeleton server; each button's call is watched."""
import json
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

import pytest

from design_companion.server.skeleton import ROUND_SECONDS

SHOTS = Path("/private/tmp/claude-501/-Users-omerpinto-code-dynamic-design-map/8906b7cd-84a9-4f98-a5c3-9cb32b86e5dd/scratchpad")
PROJECT = "/tmp"


def open_design(page, server_url, design):
    page.goto(f"{server_url}/app/?project={quote(PROJECT, safe='')}&design={design}")
    page.wait_for_selector("#strip:not([hidden])")


def api(server_url, path):
    return json.load(urllib.request.urlopen(f"{server_url}/api{path}?project={quote(PROJECT, safe='')}"))


def until(get, enough=bool, wait=5.0):
    """What `get` answers, once `enough` says it holds what was just done (a save takes a moment)."""
    end = time.monotonic() + wait
    while True:
        got = get()
        if enough(got) or time.monotonic() > end:
            return got
        time.sleep(0.05)


def still(page):
    """Every animation that ends has ended (a panel rising into place), and two frames are drawn: boxes can be measured."""
    page.evaluate("""Promise.all(document.getAnimations().filter(a => a.effect.getComputedTiming().iterations !== Infinity).map(a => a.finished.catch(() => {})))
        .then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))))""")


def next_look(page, what="/status"):
    """Waits for the page's next look at the server (it looks about once a second) and the frame drawn after it."""
    with page.expect_response(lambda r: what in r.url and "/api/" in r.url, timeout=5000):
        pass
    still(page)


def shot(page, name):
    if SHOTS.is_dir():
        page.screenshot(path=str(SHOTS / f"2D-{name}.png"))


def calls(page):
    seen = []
    page.on("request", lambda r: seen.append((r.method, r.url.split("?")[0].split("/api")[-1])) if "/api/" in r.url and r.method != "GET" else None)
    return seen


def test_first_screen_lists_designs_and_starts_a_new_one(page, server_url):
    page.goto(f"{server_url}/app/")
    page.fill("#folder", PROJECT)
    page.click("#open")
    page.wait_for_selector("#found a")
    assert "Team invitations by email" in page.inner_text("#found")
    shot(page, "first")
    page.fill("#name", "My feature")
    page.fill("#feature", "Do a thing")
    page.click("#start")
    page.wait_for_selector("#basic")
    assert "design=my-feature" in page.url
    assert api(server_url, "/designs/my-feature/state")["feature"] == "Do a thing"


def test_missing_folder_is_said(page, server_url):
    page.goto(f"{server_url}/app/")
    page.fill("#folder", "/nope/not/here")
    page.click("#open")
    page.wait_for_selector("#found .bad")


def test_mode_screen_basic_picks_advanced_is_off(page, server_url):
    page.goto(f"{server_url}/app/")
    page.fill("#folder", PROJECT)
    page.click("#open")
    page.fill("#name", "Mode one")
    page.click("#start")
    page.wait_for_selector("#basic")
    assert page.is_disabled("#advanced")
    assert "Not available yet" in page.inner_text("#main")
    assert page.inner_text(".step.now") == "Running mode"
    shot(page, "mode")
    seen = calls(page)
    page.click("#basic")
    page.wait_for_selector("#add-zone")
    assert ("PUT", "/designs/mode-one/mode") in seen
    assert api(server_url, "/designs/mode-one/state")["mode"] == "basic"


def test_zones_table_actions_save_the_whole_changes(page, server_url):
    open_design(page, server_url, "zones-sample")
    rows = page.locator("tr[data-zone]")
    assert rows.count() == 5
    assert page.inner_text(".step.now") == "Zones"
    assert page.locator("#run").is_visible() and page.inner_text("#accept") == "Accept Zones"
    shot(page, "zones")
    # delete
    page.locator("tr[data-zone=sec] .delete").click()
    assert rows.count() == 4
    # edit
    page.locator("tr[data-zone=mail] .edit").click()
    page.fill(".et", "Mailing")
    page.fill(".es", "How mail goes")
    page.click(".ok-edit")
    assert "Mailing" in page.inner_text("tr[data-zone=mail]")
    # add
    page.click("#add-zone")
    page.fill("#new-title", "Billing")
    page.fill("#new-summary", "Who pays")
    page.click("#add")
    assert page.locator("tr[data-zone=billing]").count() == 1
    page.fill("#comments", "Looks good")
    page.locator("#comments").blur()
    saved = until(lambda: api(server_url, "/designs/zones-sample/steps/zones/changes"), lambda c: c.get("comment") == "Looks good")
    zc = {z["id"]: z for z in saved["zones"]}
    assert zc["sec"]["delete"] is True
    assert zc["mail"]["rename"] == "Mailing" and zc["mail"]["summary"] == "How mail goes"
    assert "general" not in zc and saved["comment"] == "Looks good"
    assert saved["new_zones"] == [{"id": "billing", "title": "Billing", "summary": "Who pays"}]
    # a reload shows the same
    page.reload()
    page.wait_for_selector("tr[data-zone]")
    assert page.locator("tr[data-zone=sec]").count() == 0
    assert "Mailing" in page.inner_text("tr[data-zone=mail]")
    assert page.locator("tr[data-zone=billing]").count() == 1
    assert page.input_value("#comments") == "Looks good"


def test_the_running_row_before_the_session_is_known_shows_no_null(page, server_url):
    def no_session(route):
        body = route.fetch().json()
        route.fulfill(json={**body, "state": "running", "session_id": None, "reattach_command": None, "live_line": None, "started_at": None})
    page.route("**/designs/zones-sample/status*", no_session)
    open_design(page, server_url, "zones-sample")
    page.wait_for_selector("#stop")
    assert "null" not in page.inner_text("#strip") and page.inner_text("#elapsed") == ""


@pytest.mark.quick_rounds
def test_run_round_shows_running_then_the_new_round_without_reload(page, server_url):
    open_design(page, server_url, "zones-sample")
    seen = calls(page)
    page.click("#run")
    page.wait_for_selector("#stop")
    assert ("POST", "/designs/zones-sample/steps/zones/run") in seen
    assert re.fullmatch(r"Round 2 running \d:\d\d", page.inner_text("#status")) and page.inner_text("#live") == "Reading the project"
    assert page.locator("#run, #accept").count() == 0  # while a round runs Stop stands in their place
    assert "claude --resume 00000000-0000-4000-8000-000000000001" in page.text_content("#sessions")  # the command is under Sessions
    shot(page, "running")
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)
    assert api(server_url, "/designs/zones-sample/status")["latest_round"]["zones"] == 2
    assert page.locator("tr[data-zone]").count() == 5


def test_stop_calls_the_server(page, server_url):
    open_design(page, server_url, "zones-sample")
    seen = calls(page)
    page.click("#run")
    page.click("#stop")
    page.wait_for_selector("#status:has-text('stopped')")
    assert ("POST", "/designs/zones-sample/steps/zones/stop") in seen


def test_accept_and_back(page, server_url):
    open_design(page, server_url, "zones-sample")
    seen = calls(page)
    page.click("#accept")
    page.wait_for_selector("#no-map")  # this sample has no map round yet
    assert ("POST", "/designs/zones-sample/steps/zones/accept") in seen
    page.click("#back")
    page.click("#back-yes")
    page.wait_for_selector("tr[data-zone]")
    assert ("POST", "/designs/zones-sample/steps/zones/reopen") in seen
    assert api(server_url, "/designs/zones-sample/state")["step"] == "zones"


def test_back_from_done_asks_and_says_nothing_is_lost(page, server_url):
    open_design(page, server_url, "done-sample")
    page.wait_for_selector("#back")
    page.click("#back")
    assert page.get_attribute("#back-to [aria-pressed=true]", "data-step") == "tasks"  # the step just before is chosen already
    assert page.inner_text("#back-says") == ""  # nothing is dropped: nothing is said
    page.click("#back-yes")
    page.wait_for_function("document.querySelector('.step.now').dataset.step === 'tasks'")
    assert api(server_url, "/designs/done-sample/state")["step"] == "tasks"


def test_back_asks_first(page, server_url):
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#verdict")
    seen = calls(page)
    page.click("#back")
    assert page.inner_text("#back-says") == "You lose: Task breakdown."
    assert seen == [] and page.locator("#back-yes").count() == 1
    page.click("#back-no")
    assert page.locator("#back-box").count() == 0 and seen == [] and page.locator("#verdict").count() == 1
    page.click("#back")
    page.keyboard.press("Escape")
    assert page.locator("#back-box").count() == 0
    page.click("#back")
    page.click("#verdict")
    assert page.locator("#back-box").count() == 0 and seen == []
    page.click("#back")
    page.click("#back-yes")
    page.wait_for_selector("iframe#map")
    assert ("POST", "/designs/tasks-good/steps/map/reopen") in seen


def test_back_is_words_and_looks_like_neither_run_nor_accept(page, server_url):
    for design in ("team-invitations", "tasks-good", "done-sample", "failed-sample"):
        open_design(page, server_url, design)
        back = page.locator("#back")
        back.wait_for()
        assert back.inner_text() == "Back" and back.locator("svg").count() == 0  # the word, not an icon-only button
        box = back.bounding_box()
        assert box["width"] > box["height"] * 1.4  # wide as its word, not a round button
        look = "e => { const c = getComputedStyle(e); return [c.backgroundColor, c.borderColor, c.color].join(' ') }"
        mine = back.evaluate(look)
        assert "255, 93, 93" not in mine and "255, 123, 123" not in mine  # not red
        for other in ("#run", "#accept"):
            assert page.locator(other).count() == 0 or page.locator(other).evaluate(look) != mine


def test_back_asks_which_earlier_step_and_says_what_each_costs(page, server_url):
    steps = "els => els.map(e => e.dataset.step)"
    # from the design map there is one step to go back to: no choice, the question alone
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    page.click("#back")
    assert page.locator("#back-to").count() == 0
    n = len(api(server_url, "/designs/team-invitations/state")["steps"]["map"]["rounds"])
    assert page.inner_text("#back-box").startswith("Go back to Zones?")
    assert page.inner_text("#back-says") == "You lose: Design map."
    page.click("#back-no")
    # from the task breakdown: the design map (chosen already) or the zones; the words follow the chosen step
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#verdict")
    seen = calls(page)
    page.click("#back")
    assert page.locator("#back-to button").evaluate_all(steps) == ["zones", "map"]
    assert page.locator("#back-to [aria-pressed=true]").evaluate_all(steps) == ["map"]
    assert page.inner_text("#back-says") == "You lose: Task breakdown."
    page.click("#back-to [data-step=zones]")
    assert page.locator("#back-to [aria-pressed=true]").evaluate_all(steps) == ["zones"] and seen == []  # choosing sends nothing
    assert page.inner_text("#back-says") == "You lose: Design map, Task breakdown."
    page.click("#back-yes")
    page.wait_for_selector("tr[data-zone]")
    assert seen == [("POST", "/designs/tasks-good/steps/zones/reopen")]
    s = api(server_url, "/designs/tasks-good/state")
    assert (s["step"], s["steps"]["map"]["rounds"], s["steps"]["tasks"]["rounds"]) == ("zones", [], [])
    assert (s["steps"]["zones"]["status"], s["steps"]["map"]["status"], s["steps"]["tasks"]["status"]) == ("open", "not_started", "not_started")
    # from Done: any of the three, the task breakdown chosen already; a far one goes there
    open_design(page, server_url, "done-sample")
    page.click("#back")
    assert page.locator("#back-to button").evaluate_all(steps) == ["zones", "map", "tasks"]
    assert page.locator("#back-to [aria-pressed=true]").evaluate_all(steps) == ["tasks"]
    page.click("#back-to [data-step=map]")
    assert page.inner_text("#back-says")== "You lose: Task breakdown."
    page.click("#back-yes")
    page.wait_for_selector("iframe#map")
    s = api(server_url, "/designs/done-sample/state")
    assert (s["step"], s["steps"]["tasks"]["rounds"], s["steps"]["map"]["status"]) == ("map", [], "open") and s["steps"]["map"]["rounds"]


def test_the_back_question_keeps_the_bar_one_row_at_both_widths(browser, server_url):
    for width, height in ((1600, 1000), (1280, 800)):
        page = browser.new_page(viewport={"width": width, "height": height})
        for design in ("team-invitations", "tasks-good", "done-sample"):
            open_design(page, server_url, design)
            page.click("#back")
            _one_row_and_nothing_cut(page)
            box = page.locator("#back-box").bounding_box()
            assert box["x"] + box["width"] <= width and page.locator("#back-box *").evaluate_all("els => els.every(e => e.scrollWidth <= e.clientWidth + 1 || !e.clientWidth)")
            assert page.locator("#back-yes").is_visible() and page.locator("#back-no").is_visible()
        page.close()


def test_map_step_strip_and_iframe(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    assert page.locator("#run").count() == 0
    assert page.inner_text("#accept") == "Accept map"
    assert "design=team-invitations" in page.get_attribute("iframe#map", "src")
    shot(page, "map-fixed")
    # the sessions place lists the open and the closed steps with their commands
    page.click("#sessions-box")
    text = page.inner_text("#sessions")
    assert "claude --resume 00000000-0000-4000-8000-000000000001" in text
    assert "claude --resume 00000000-0000-4000-8000-000000000002" in text
    assert "No session yet." in text
    shot(page, "map")


def test_tasks_screen(page, server_url):
    open_design(page, server_url, "tasks-sample")
    assert page.inner_text(".step.now") == "Task breakdown"
    seen = calls(page)
    page.check("input[value=flat]")
    page.fill("#comments", "fewer tasks")
    page.locator("#comments").blur()
    assert until(lambda: api(server_url, "/designs/tasks-sample/steps/tasks/changes"), lambda c: c.get("comment")) == {"layout": "flat", "comment": "fewer tasks"}
    assert ("PUT", "/designs/tasks-sample/steps/tasks/changes") in seen
    shot(page, "tasks")
    page.click("#run")
    page.wait_for_selector("#stop")
    assert ("POST", "/designs/tasks-sample/steps/tasks/run") in seen


ACCEPTED = [{"at": f"2026-11-{day}T{at}:00+00:00", "step": step, "text": text} for day, at, step, text in (
    ("27", "09:20", "zones", "Zones accepted"), ("28", "14:03", "map", "Map round 4 arrived"), ("28", "16:41", "map", "Map accepted"),
    ("29", "10:05", "tasks", "Task breakdown round 1 arrived"), ("29", "10:32", "tasks", "Task breakdown accepted"))]


def test_a_decision_found_more_covered_than_the_plan_says_is_not_shown_as_a_fault(page, server_url):
    def more(route):
        body = route.fetch().json()
        body["content"]["review"] = {"verdict": "good", "summary": "All is covered.", "passes": 0, "plan_faults": [], "fixed": [],
                                     "decisions": [{"decision": "site-pending-list", "claimed": "part", "found": "full", "note": "2B task 1 builds all of it."}]}
        route.fulfill(json=body)
    page.route("**/designs/tasks-good/steps/tasks/rounds/1*", more)
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#v-decisions tr[data-decision]")
    row = page.locator("#v-decisions tr[data-decision]")
    said = row.locator("td").nth(1)  # the row says it in a short line under what was found, and not in the colour of a fault
    assert said.inner_text().startswith("In full") and "More than the plan says" in said.inner_text() and "partially" in said.inner_text()
    bad = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--bad').trim()")
    assert row.get_attribute("data-short") is None and said.locator("small").evaluate("(e, bad) => { const p = document.createElement('i'); p.style.color = bad; e.append(p); const same = getComputedStyle(p).color === getComputedStyle(e).color; p.remove(); return !same; }", bad)


def test_done_says_what_was_made_with_counts_from_the_accepted_map_and_plan(page, server_url):
    m = api(server_url, "/designs/done-sample/steps/map/rounds/4")["content"]
    approved = sum(d["status"] == "approved" for d in m["decisions"])
    assert 0 < approved < len(m["decisions"])
    open_design(page, server_url, "done-sample")
    page.wait_for_selector(".done")
    assert page.inner_text("#done-title") == "Done sample" and "the design is done" in page.inner_text(".done .hero").lower()
    count = lambda k: page.locator(f"#n-{k}").inner_text().lower().split("\n")
    assert count("zones") == [str(len(m["zones"])), "zones"]
    assert count("decisions") == [str(len(m["decisions"])), "decisions", f"{approved} approved"]
    assert count("tasks") == ["14", "tasks"] and count("waves") == ["4", "waves"]  # the sample plan: the wave system's own shape
    # the log has no "accepted" line in this sample: the steps are named, and no time is made up
    assert [t.replace("\n", " ") for t in page.locator("#accepted li").all_inner_texts()] == ["Zones accepted", "Design map accepted", "Task breakdown accepted"]
    cards = page.locator("#results a.result")
    assert cards.count() == 3 and page.locator("a.result").count() == 3
    assert [c.split("\n")[0] for c in cards.all_inner_texts()] == ["Design map", "Task breakdown", "Progress"]
    assert "three results" in page.inner_text(".done .hero")
    assert f"{len(m['zones'])} zones, {len(m['decisions'])} decisions" in cards.nth(0).inner_text() and "design-map.html" in cards.nth(0).inner_text()
    assert "14 tasks in 4 waves" in cards.nth(1).inner_text() and "task-breakdown.html" in cards.nth(1).inner_text()
    assert "wave by wave" in cards.nth(2).inner_text() and "progress.html" in cards.nth(2).inner_text()
    kept = page.inner_text("#kept")  # where the three files are, and the plan's own files beside them
    assert "/tmp/.design-companion/done-sample/" in kept and "plan/" in kept
    # nothing is handed over any more: no button, nothing to copy, no word of it
    assert page.locator(".done button, .done .copy, #handover").count() == 0
    assert not any(w in page.inner_text(".done").lower() for w in ("hand over", "handed", "devflow", "wave system", "cp -r"))
    a, b, c = (cards.nth(i).bounding_box() for i in range(3))
    assert a["y"] == b["y"] == c["y"] and a["width"] == b["width"] == c["width"] > 300 and a["height"] == b["height"] == c["height"]  # three doors, side by side
    assert a["x"] + a["width"] < b["x"] and b["x"] + b["width"] < c["x"]
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight && document.querySelector('#main').scrollHeight <= document.querySelector('#main').clientHeight")
    shot(page, "done")
    # the times are the log's own lines; a plan of the real shape (tasks, and waves under plan) is counted too; a flat plan has no waves
    plan = {"mode": "waves", "tasks": [{"id": f"T{i}"} for i in range(1, 8)], "plan": {"waves": [{"id": "1"}, {"id": "2"}, {"id": "3"}]}}
    page.route("**/designs/done-sample/log*", lambda r: r.fulfill(json={"lines": ACCEPTED}))
    page.route("**/designs/done-sample/steps/tasks/rounds/*", lambda r: r.fulfill(json={**r.fetch().json(), "content": plan}))
    page.reload()
    page.wait_for_selector(".done")
    times = page.locator("#accepted li span").all_inner_texts()
    assert len(times) == 3 and all(re.fullmatch(r"accepted .*\d.*\d\d:\d\d.*", t) for t in times) and "27" in times[0] and "28" in times[1] and "29" in times[2]
    assert count("tasks") == ["7", "tasks"] and count("waves") == ["3", "waves"] and "7 tasks in 3 waves" in page.locator("#results a.result").nth(1).inner_text()
    page.route("**/designs/done-sample/steps/tasks/rounds/*", lambda r: r.fulfill(json={**r.fetch().json(), "content": {**plan, "mode": "flat", "plan": None}}))
    page.reload()
    page.wait_for_selector(".done")
    assert page.locator("#n-waves").count() == 0 and "The plan to build it: 7 tasks." in page.locator("#results a.result").nth(1).inner_text()
    assert "task by task" in page.locator("#results a.result").nth(2).inner_text()  # a flat list has no waves to go by


PAGE = "<!doctype html><title>A result</title><h1>A result page</h1>"


def test_a_result_opens_inside_the_site_under_the_bar_and_back_returns_to_done(page, server_url):
    page.route("**/results/done-sample/*.html", lambda r: r.fulfill(content_type="text/html", body=PAGE))  # the sample server has no result pages
    open_design(page, server_url, "done-sample")
    page.wait_for_selector(".done")
    start = page.url
    seen = []
    page.on("request", lambda r: seen.append(r.url) if "/result" in r.url and "/api/" in r.url else None)
    page.click("a.result[data-step=tasks]")
    page.wait_for_selector("iframe#result")
    assert page.url == start + "#result=tasks" and any("/steps/tasks/result" in u for u in seen)
    assert page.get_attribute("iframe#result", "src") == "/results/done-sample/tasks.html"  # the result's own page, as the server names it
    assert page.get_attribute("#result-alone", "href") == "/results/done-sample/tasks.html" and page.get_attribute("#result-alone", "target") == "_blank"
    bar, head, frame = (page.locator(x).bounding_box() for x in ("#strip", "#result-view header", "iframe#result"))
    assert bar["y"] == 0 and page.locator("#strip .row").is_visible() and page.inner_text(".step.now") == "Done"  # the bar stays
    assert head["y"] >= bar["height"] - 1 and frame["y"] >= head["y"] + head["height"] - 1 and frame["width"] == 1600
    assert abs(frame["y"] + frame["height"] - 1000) <= 1 and frame["height"] > 850  # the rest of the window is the result
    assert page.inner_text("#result-view h2") == "Task breakdown result" and "Back to Done" in page.inner_text("#result-back")
    shot(page, "done-result")
    page.evaluate("document.querySelector('#result').dataset.same = '1'")
    next_look(page)  # the polling draws nothing again: the page he reads is not loaded again
    page.evaluate("render()")
    assert page.get_attribute("iframe#result", "data-same") == "1"
    assert page.frame_locator("#result").locator("h1").inner_text() == "A result page" and page.locator("#result-none").count() == 0
    steps = page.evaluate("history.length")
    page.click("#result-back")  # the way back on the page is one step back: the browser's Back does not open the result again
    page.wait_for_selector(".done")
    assert page.url == start and page.locator("iframe#result").count() == 0 and page.evaluate("history.length") == steps
    page.go_forward()  # it is the step he came from: Forward opens the result, Back leaves it
    page.wait_for_selector("iframe#result")
    assert page.url.endswith("#result=tasks")
    page.go_back()
    page.wait_for_selector(".done")
    assert page.url == start
    page.goto("about:blank")  # Back from Done leaves the site's page as before the result was ever opened
    page.goto(start)
    page.wait_for_selector(".done")
    page.click("a.result[data-step=map]")
    page.wait_for_selector("iframe#result")
    assert page.inner_text("#result-view h2") == "Design map result" and page.get_attribute("iframe#result", "src") == "/results/done-sample/map.html"
    page.click("#result-back")
    page.wait_for_selector(".done")
    page.go_back()
    page.wait_for_url("about:blank")
    page.goto(start + "#result=map")  # the address is the result's: a bookmark, or a reload, opens it again
    page.wait_for_selector("iframe#result[src='/results/done-sample/map.html']")
    page.reload()
    page.wait_for_selector("iframe#result[src='/results/done-sample/map.html']")
    page.click("#strip button.step.now")  # the current step in the bar is a way back too; opened by its address, there is no step to go back
    page.wait_for_selector(".done")
    assert page.url == start
    page.click("a.result[data-step=tasks]")
    page.wait_for_selector("iframe#result[src='/results/done-sample/tasks.html']")
    page.go_back()
    page.wait_for_selector(".done")
    assert page.url == start


def test_done_opens_each_of_the_three_results_inside_the_site(page, server_url):
    page.route("**/results/done-sample/*.html", lambda r: r.fulfill(content_type="text/html", body=PAGE))  # the sample server has no saved result pages
    open_design(page, server_url, "done-sample")
    page.wait_for_selector(".done")
    start = page.url
    # the design map and the task breakdown: test_a_result_opens_inside_the_site_under_the_bar_and_back_returns_to_done
    # the progress is the plan's own second page, drawn as the wave system draws it, from the server
    page.click("#results a.result[data-step=progress]")
    page.wait_for_selector("iframe#result")
    assert page.url == start + "#result=progress" and page.inner_text("#result-view h2") == "Progress"
    assert page.locator("#strip .row").is_visible() and "Back to Done" in page.inner_text("#result-back")  # the bar stays
    assert page.get_attribute("iframe#result", "src") == f"/result-pages/done-sample/progress.html?project={quote(PROJECT, safe='')}"
    assert page.get_attribute("#result-alone", "href") == page.get_attribute("iframe#result", "src")
    frame = page.frame_locator("#result")
    assert frame.locator("#v-progress h1").inner_text() == "Team invitations by email — Progress" and frame.locator(".wrow").count() == 4
    shot(page, "done-progress")
    page.reload()  # its address is its own: a reload, or a bookmark, opens it again
    page.wait_for_selector("iframe#result")
    assert page.inner_text("#result-view h2") == "Progress"
    page.click("#result-back")
    page.wait_for_selector(".done")
    assert page.url == start


def test_the_plans_two_pages_lead_to_each_other_inside_the_site_and_leaving_is_one_step(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#plan-link")
    start, steps = page.url, page.evaluate("history.length")
    page.click("#plan-link")
    page.wait_for_selector("iframe#result")
    frame = page.frame_locator("#result")
    frame.locator("#v-plan h1").wait_for()
    assert frame.locator("#views a").all_inner_texts() == ["Task breakdown", "Coverage of the map", "Progress"]
    frame.locator("#views a[data-page=progress]").click()  # the other page opens here, in place of this one
    page.wait_for_function("location.hash === '#result=plan-progress' && document.querySelector('#result-view h2').textContent === \"Task breakdown: the plan's progress\"")
    frame.locator("#v-progress h1").wait_for()
    assert page.inner_text("#result-view h2") == "Task breakdown: the plan's progress" and len(page.context.pages) == 1
    assert page.get_attribute("iframe#result", "src") == f"/result-pages/tasks-sample/progress.html?project={quote(PROJECT, safe='')}&round=latest"
    assert page.get_attribute("#result-alone", "href") == page.get_attribute("iframe#result", "src")
    assert frame.locator(".wrow").count() == 4 and page.locator("#accept").is_visible()
    frame.locator("#views a[data-view=coverage]").click()  # the coverage is a view of the task breakdown: one click from the progress too
    page.wait_for_function("location.hash === '#result=plan&view=coverage' && document.querySelector('#result-view h2').textContent === \"Task breakdown: the whole plan\"")
    frame.locator("#v-coverage tr[data-decision]").first.wait_for()
    assert page.inner_text("#result-view h2") == "Task breakdown: the whole plan" and frame.locator("#v-coverage").is_visible() and not frame.locator("#v-plan").is_visible()
    assert page.get_attribute("iframe#result", "src").endswith("&round=latest#coverage")
    frame.locator("#views a[data-view=plan]").click()  # a view of the same page: nothing is loaded
    assert frame.locator("#v-plan").is_visible()
    assert page.evaluate("history.length") == steps + 1  # however many pages he read, it was one step in
    page.click("#result-back")
    page.wait_for_selector("#verdict")
    assert page.url == start
    page.goto(start + "#result=progress")  # a result that does not exist yet is not opened by its address
    page.wait_for_selector("#verdict")
    assert page.locator("iframe#result").count() == 0
    # after Accept the same two pages, by their own addresses
    open_design(page, server_url, "done-sample")
    page.wait_for_selector(".done")
    done = page.url
    page.click("#results a.result[data-step=progress]")
    page.wait_for_selector("iframe#result")
    frame = page.frame_locator("#result")
    frame.locator("#views a[data-page=tasks]:not([data-view])").click()
    page.wait_for_function("location.hash === '#result=tasks' && document.querySelector('#result-view h2').textContent === 'Task breakdown result'")
    page.click("#result-back")
    page.wait_for_selector(".done")
    assert page.url == done


def test_a_result_that_cannot_be_shown_says_so_in_one_plain_line(page, server_url):
    open_design(page, server_url, "done-sample")  # the sample server has no result page: it answers a line of JSON
    page.wait_for_selector(".done")
    page.click("a.result[data-step=tasks]")
    page.wait_for_selector("#result-none")
    assert page.inner_text("#result-none") == "This page could not be shown." and page.locator("iframe#result").count() == 0
    assert "Back to Done" in page.inner_text("#result-back") and page.get_attribute("#result-alone", "href") == "/results/done-sample/tasks.html"
    page.click("#result-back")
    page.wait_for_selector(".done")
    page.route("**/results/done-sample/map.html", lambda r: r.fulfill(status=409, json={"error": "The plan cannot be shown: it has no 'tasks'."}))
    page.click("a.result[data-step=map]")
    page.wait_for_selector("#result-none")
    assert page.inner_text("#result-none") == "This page could not be shown. The plan cannot be shown: it has no 'tasks'."
    page.click("#result-back")
    page.wait_for_selector(".done")
    page.route("**/results/done-sample/map.html", lambda r: r.fulfill(status=500, content_type="text/plain", body="boom"))  # no reason given: the one line alone
    page.click("a.result[data-step=map]")
    page.wait_for_selector("#result-none")
    assert page.inner_text("#result-none") == "This page could not be shown."


WAVE = lambda i, n: {"id": str(i), "name": f"wave {i}", "parts": [{"id": f"{i}A", "tasks": [{"n": k} for k in range(1, n + 1)]}, {"id": f"{i}B", "tasks": [{"n": 1}]}]}
PLANS = [  # the plan as stored, and what Done says of it: the tasks count, the waves count (None: no such number on the page)
    ({"layout": "waves", "waves": [{"id": "1", "tasks": [{"n": 1}, {"n": 2}]}, {"id": "2", "tasks": [{"n": 1}]}]}, "3", "2"),  # the old shape: tasks in waves
    ({"waves": [WAVE(1, 2), WAVE(2, 3), WAVE(3, 1)]}, "9", "3"),  # the wave system: waves hold parts, parts hold tasks
    ({"mode": "waves", "plan": {"waves": [WAVE(1, 2), WAVE(2, 1)]}}, "5", "2"),  # the same, under "plan"
    ({"mode": "waves", "tasks": [{"id": "T1"}, {"id": "T2"}], "plan": {"waves": [{"id": "1", "parts": [{"id": "1A", "tasks": []}]}]}}, "2", "1"),  # the tasks as one list beside the waves
    ({"mode": "flat", "plan": None, "tasks": [{"id": "T1"}, {"id": "T2"}, {"id": "T3"}]}, "3", None),  # flat: no waves
    ({"layout": "flat", "tasks": []}, "0", None),
    ({"waves": "three", "tasks": 7}, None, None),  # garbage: no number, no crash
    ({"waves": [None, 3, {"id": "1", "tasks": "many", "parts": [None, {"tasks": None}, {"tasks": [{"n": 1}, None]}]}]}, "1", "1"),
    ({"plan": {"waves": {"a": 1}}, "tasks": {"T1": {}}}, None, None),
    ({}, None, None),
]


def test_done_counts_tasks_and_waves_in_every_shape_of_plan_and_never_breaks_on_one_it_does_not_know(page, server_url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    for plan, tasks, waves in PLANS:
        page.route("**/designs/done-sample/steps/tasks/rounds/*", (lambda plan: lambda r: r.fulfill(json={**r.fetch().json(), "content": plan}))(plan))
        open_design(page, server_url, "done-sample")
        page.wait_for_selector("#results .result.tasks")
        shown = [page.locator(f"#n-{k} b").inner_text() if page.locator(f"#n-{k}").count() else None for k in ("tasks", "waves")]
        assert shown == [tasks, waves], plan
        card = page.inner_text("#results .result.tasks")
        assert "undefined" not in page.inner_text(".done") and "NaN" not in page.inner_text(".done"), plan
        assert (f"{tasks} task" in card) if tasks else ("The plan to build it." in card and not re.search(r"\d", card.split("task-breakdown")[0])), (plan, card)
        assert (f"in {waves} wave" in card) == bool(waves), (plan, card)
        assert page.locator("#n-zones b").inner_text() == "5" and page.locator("#results a.result").count() == 3  # the rest of the screen stands
        page.unroute("**/designs/done-sample/steps/tasks/rounds/*")
    assert errors == []


def test_the_whole_plan_opens_inside_the_site_from_the_task_breakdown_and_returns(page, server_url):
    page.route("**/result-pages/tasks-sample/*", lambda r: r.fulfill(content_type="text/html", body=PAGE))  # the sample server has no plan page
    open_design(page, server_url, "tasks-sample")
    page.fill("#comments", "fewer tasks")
    start = page.url
    page.click("#plan-link")
    page.wait_for_selector("iframe#result")
    assert len(page.context.pages) == 1 and page.url == start + "#result=plan"  # no tab of its own any more
    assert page.get_attribute("iframe#result", "src") == f"/result-pages/tasks-sample/tasks.html?project={quote(PROJECT, safe='')}&round=latest"
    assert "Back to the summary" in page.inner_text("#result-back") and page.locator("#strip .row").is_visible()
    assert page.locator("#accept").is_visible()  # the bar still moves the design
    page.click("#result-back")
    page.wait_for_selector("#verdict")
    assert page.url == start and page.input_value("#comments") == "fewer tasks"  # what he typed is still there
    page.goto(start + "#result=tasks")  # a result that does not exist yet is not opened by its address: the step's own screen shows
    page.wait_for_selector("#verdict")
    assert page.locator("iframe#result").count() == 0


def test_edit_sends_only_what_changed(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.locator("tr[data-zone=mail] .edit").click()
    page.fill(".et", "Mailing")
    page.click(".ok-edit")
    zc = {z["id"]: z for z in until(lambda: api(server_url, "/designs/zones-sample/steps/zones/changes"), lambda c: c["zones"])["zones"]}
    assert zc["mail"]["rename"] == "Mailing" and zc["mail"]["summary"] is None


def test_new_zone_id_never_clashes(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.click("#add-zone")
    for _ in range(2):
        page.fill("#new-title", "Mail")  # "mail" is already a zone id
        page.click("#add")
    ids = [z["id"] for z in api(server_url, "/designs/zones-sample/steps/zones/changes")["new_zones"]]
    assert ids == ["mail-2", "mail-3"]


def test_zones_without_a_round_can_still_add_and_comment(page, server_url):
    page.goto(f"{server_url}/app/")
    page.fill("#folder", PROJECT)
    page.click("#open")
    page.fill("#name", "Empty zones")
    page.click("#start")
    page.click("#basic")
    page.wait_for_selector("#add-zone")
    assert page.locator("tr[data-zone]").count() == 0 and page.locator("#run").is_visible()
    page.click("#add-zone")
    page.fill("#new-title", "Billing")
    page.click("#add")
    page.fill("#comments", "start here")
    page.locator("#comments").blur()
    saved = until(lambda: api(server_url, "/designs/empty-zones/steps/zones/changes"), lambda c: c.get("comment"))
    assert [z["id"] for z in saved["new_zones"]] == ["billing"] and saved["comment"] == "start here"
    shot(page, "zones-empty")


def test_sessions_closed_by_default_and_closes_on_outside_click(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    assert not page.locator("#sessions").is_visible()
    page.click("#sessions-box")
    assert page.locator("#sessions").is_visible()
    page.click("#strip b")
    assert not page.locator("#sessions").is_visible()
    page.click("#sessions-box")
    page.locator("iframe#map").click(position={"x": 800, "y": 500})  # focus moves into the map
    assert not page.locator("#sessions").is_visible()


def _put_bodies(page):
    bodies = []
    page.on("request", lambda r: bodies.append(r.post_data_json) if r.method == "PUT" and r.url.endswith(("/changes", "/changes?project=" + quote(PROJECT, safe=""))) else None)
    return bodies


def test_saved_zones_changes_pass_the_real_reply_class(page, server_url):
    from design_companion.model.reply import Reply

    open_design(page, server_url, "zones-sample")
    bodies = _put_bodies(page)
    page.locator("tr[data-zone=sec] .delete").click()
    saved = Reply.model_validate(until(lambda: bodies)[-1])
    assert saved.round == 1 and saved.sent_by == "human"


def test_saved_zones_changes_pass_the_real_reply_class_with_no_round(page, server_url):
    from design_companion.model.reply import Reply

    page.goto(f"{server_url}/app/")
    page.fill("#folder", PROJECT)
    page.click("#open")
    page.fill("#name", "No round reply")
    page.click("#start")
    page.click("#basic")
    page.wait_for_selector("#add-zone")
    bodies = _put_bodies(page)
    page.click("#add-zone")
    page.fill("#new-title", "Billing")
    page.click("#add")
    saved = Reply.model_validate(until(lambda: bodies)[-1])
    assert saved.round == 0 and saved.map_id == "no-round-reply" and saved.settings.agent_runway == 3


@pytest.mark.quick_rounds
def test_screen_is_read_only_while_running(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.click("#run")
    page.wait_for_selector("#stop")
    for sel in ("#comments", "#add-zone", "#add", "#new-title", "tr[data-zone=mail] .edit", "tr[data-zone=mail] .delete"):
        assert page.is_disabled(sel)
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)
    assert page.is_enabled("#comments") and page.is_enabled("#add-zone")  # a comment cannot be typed while running, so none is lost


def test_zone_name_without_latin_letters_is_still_added(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.click("#add-zone")
    page.fill("#new-title", "חיוב")
    page.click("#add")
    page.fill("#new-title", "請求")
    page.click("#add")
    ids = [z["id"] for z in api(server_url, "/designs/zones-sample/steps/zones/changes")["new_zones"]]
    assert ids == ["zone", "zone-2"]


def test_a_failed_round_allows_only_run_round_on_every_screen(page, server_url):
    for design in ("zones-failed", "tasks-failed", "failed-sample"):
        open_design(page, server_url, design)
        page.wait_for_selector("#why-off")
        word = page.inner_text("#run") if page.locator("#run").count() else "Run"  # the sentence names the button by the word on it
        assert f"Press {word} to try again." in page.inner_text("#why-off") and page.locator("#why-off").is_visible()
        assert page.locator("#back:not([disabled]), #accept:not([disabled])").count() == 0
        if design != "failed-sample":  # the map step has its own Run Round, inside the map page
            assert page.is_enabled("#run")
            assert page.locator("#main input:not([disabled]), #main textarea:not([disabled]), #main button:not([disabled])").count() == 0
        shot(page, design)


def test_zones_screen_after_a_failed_round_shows_the_last_good_round(page, server_url):
    open_design(page, server_url, "zones-failed")
    page.wait_for_selector("#why-off")
    assert "a zone's name sits under its planet" in page.inner_text("#faults")
    assert page.locator("#main tr[data-zone]").count() == len(api(server_url, "/designs/zones-failed/steps/zones/rounds/1")["content"]["zones"]) > 0


def test_the_map_page_is_read_only_in_a_failed_round_and_says_why(page, server_url):
    open_design(page, server_url, "failed-sample")
    frame = page.frame_locator("#map")
    frame.locator("#draft:has-text('the last round failed: press Run to try again')").wait_for()
    assert frame.locator("[data-mark]:not([disabled])").count() == 0


def test_tasks_screen_sends_exactly_layout_and_comment(page, server_url):
    open_design(page, server_url, "tasks-sample")
    sent = []
    page.on("request", lambda r: sent.append(json.loads(r.post_data)) if r.method == "PUT" and "/changes" in r.url else None)
    page.fill("#comments", "fewer")
    page.locator("#comments").blur()
    until(lambda: sent)
    page.check("input[value=flat]")
    until(lambda: sent, lambda x: len(x) == 2)
    assert sent == [{"layout": "waves", "comment": "fewer"}, {"layout": "flat", "comment": "fewer"}]


def test_help_opens_over_the_page_and_closing_it_leaves_the_page_as_it_was(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    tabs, src = len(page.context.pages), page.get_attribute("iframe#map", "src")
    page.evaluate("document.querySelector('#map').mark = 1")  # the very same iframe must still be there afterwards
    for close in (lambda: page.click("#help"), lambda: page.click("#help-x"), lambda: page.keyboard.press("Escape"),
                  lambda: page.frame_locator("#help-page").locator("body").press("Escape")):  # Escape typed inside the help page too
        page.click("#help")
        assert page.get_attribute("#help", "aria-expanded") == "true" and page.locator("#help-box").is_visible()
        assert "explained" in page.frame_locator("#help-page").locator("body").inner_text().lower()
        box, bar = page.locator("#help-box").bounding_box(), page.locator("#strip").bounding_box()
        assert box["y"] >= bar["y"] + bar["height"] - 1  # under the bar: its toggle stays in reach
        close()
        assert page.locator("#help-box").is_hidden() and page.get_attribute("#help", "aria-expanded") == "false"
        assert page.evaluate("document.activeElement.id") == "help"  # the focus is back on the toggle
    assert len(page.context.pages) == tabs and page.url.endswith("design=team-invitations")  # no new tab, no other page
    assert page.evaluate("document.querySelector('#map').mark") == 1 and page.get_attribute("iframe#map", "src") == src


def test_help_leaves_a_typed_comment_as_it_was(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.locator("#comments").press_sequentially("split the mail zone")  # typed, not yet saved by a blur
    page.click("#help")
    page.wait_for_selector("#help-box:not([hidden])")
    page.keyboard.press("Escape")
    assert page.locator("#help-box").is_hidden() and page.input_value("#comments") == "split the mail zone"


@pytest.mark.quick_rounds
def test_map_step_with_no_map_round_shows_a_box_and_run_round(page, server_url):
    open_design(page, server_url, "map-first")
    page.wait_for_selector("#no-map")
    assert page.locator("iframe#map").count() == 0 and page.locator("#accept").count() == 0
    assert "No map yet" in page.inner_text("#no-map")
    seen = calls(page)
    page.click("#run")
    page.wait_for_selector("#stop")
    assert ("POST", "/designs/map-first/steps/map/run") in seen
    assert page.locator("#run").count() == 0
    page.wait_for_selector("iframe#map", timeout=8000)
    assert page.locator("#run").count() == 0 and page.locator("#no-map").count() == 0
    assert page.inner_text("#accept") == "Accept map"


# ---------- sub-wave 5B: Run Round after a stop, the verdict, the log, one-line running row ----------

def test_the_map_step_shows_run_round_in_the_bar_when_stopped_or_failed(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    assert page.locator("#run").count() == 0  # idle: the bar is as before
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.wait_for_selector("#stop")
    assert page.locator("#run").count() == 0  # running: only Stop
    page.click("#stop")
    page.wait_for_selector("#status:has-text('stopped')")
    assert page.is_enabled("#run")
    shot(page, "5B-stopped-bar")
    seen = calls(page)
    page.click("#run")
    page.wait_for_selector("#stop")
    assert ("POST", "/designs/team-invitations/steps/map/run") in seen
    open_design(page, server_url, "failed-sample")
    page.wait_for_selector("#why-off")
    assert page.is_enabled("#run")


def test_send_changes_is_not_shown_while_the_bar_offers_run_after_a_stopped_or_failed_round(page, server_url):
    open_design(page, server_url, "team-invitations")
    frame = page.frame_locator("#map")
    frame.locator("#save:not([disabled])").wait_for()  # idle: Send changes is the one way to a round, no Run in the bar
    assert page.locator("#run").count() == 0
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.wait_for_selector("#stop")
    page.click("#stop")
    page.wait_for_selector("#status:has-text('stopped')")
    frame.locator("#draft:has-text('stopped: press Run to continue')").wait_for()
    assert page.is_visible("#run") and not frame.locator("#save").is_visible()  # one way on, not two
    frame.locator("#rounds .stop[data-round='1']").click()  # nor from an old round
    frame.locator("#old:has-text('frozen')").wait_for()
    assert not frame.locator("#save").is_visible()
    page.click("#run")
    page.wait_for_selector("#stop")
    frame.locator("#save:has-text('Changes sent')").wait_for()  # the round runs: it is back, as after any send
    assert page.locator("#run").count() == 0
    open_design(page, server_url, "failed-sample")
    page.wait_for_selector("#why-off")
    frame.locator("#draft:has-text('the last round failed')").wait_for()
    assert page.is_visible("#run") and not frame.locator("#save").is_visible()


def test_the_running_row_stays_on_one_line_and_cuts_a_long_live_line(page, server_url):
    long_line = "Reading the project: " + "a very long thing the worker does now " * 12

    def long_status(route):
        route.fulfill(json={**route.fetch().json(), "live_line": long_line})
    page.route("**/designs/zones-sample/status*", long_status)
    open_design(page, server_url, "zones-sample")
    page.click("#run")
    page.wait_for_selector("#stop")
    page.wait_for_function("document.querySelector('#live').textContent.length > 100")
    _one_row_and_nothing_cut(page)  # the running state stays in the bar's one row, Stop in reach
    assert page.locator("#live").evaluate("e => e.scrollWidth > e.clientWidth") and page.get_attribute("#live", "title") == long_line  # cut, and whole on hover


def api_post(server_url, path):
    urllib.request.urlopen(urllib.request.Request(f"{server_url}/api{path}?project={quote(PROJECT, safe='')}", method="POST", data=b""))


def test_the_tasks_screen_shows_the_reviewers_verdict_in_plain_lines(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#verdict")
    text = page.inner_text(".tb")
    assert "null" not in text and "undefined" not in text
    # one heading for the screen, and it carries the round
    assert page.locator(".tb h2, .tb h3").count() == 1 and "round 1" in page.inner_text(".tb h2").lower()
    # the plan in one line: its shape, with the whole plan one click away
    plan = page.inner_text("#v-plan")
    for fact in ["4 waves, 7 parts, 14 tasks", "6 of them tests", "Read the whole plan"]:
        assert fact in plan
    assert page.locator("#v-old").count() == 0  # today's round has no notice
    # the verdict opens with numbers, each over its short label, a percentage first; no word Good or Fix
    assert page.locator("#verdict > *").first.get_attribute("id") == "v-numbers"
    assert [n.replace("\n", " | ") for n in page.locator("#v-numbers .num").all_inner_texts()] == [
        "47% | 9 of 19 | covered in full", "1 | partially covered", "9 | not covered", "1 | problem in the plan"]
    assert states(page) == {"full": "bad", "part": "gap", "none": "gap", "faults": "bad"}  # the plan claims more than the reviewer found
    assert page.locator("#verdict b").count() == 4 and not {"Fix", "Good"} & set(page.inner_text("#v-numbers").split() + page.inner_text("#v-summary").split())
    # under them a small header, then the reviewer's two sentences
    assert page.locator("#v-summary p").all_inner_texts() == ["Reviewer's verdict", "Two decisions are covered less than the plan says. One task runs before the task it needs."]
    # one row per decision that is not whole: its title and zone (not its id), what was found, and what is missing
    rows = page.locator("#v-decisions tr[data-decision]")
    assert rows.count() == 3 and page.locator("#v-decisions th").count() == 3
    cells = lambda i: [c.replace("\n", " | ") for c in rows.nth(i).locator("td").all_inner_texts()]  # noqa: E731
    assert cells(0)[0] == "100 per hour | API" and cells(0)[1].startswith("Not covered") and cells(0)[2] == "1B task 2 counts per caller, not per team."
    assert cells(1)[0] == "Send from a queue | Email" and cells(1)[1].startswith("Partially") and cells(1)[2] == "Nothing retries a mail the service refused."
    # found less than the plan claims: the row says what the plan says; a row that is as the plan says adds nothing
    assert "in full" in cells(0)[1] and "in full" in cells(1)[1]
    assert cells(2) == ["Pending list | Site", "Partially", "Cancelling from the list has no task."]
    assert page.locator("#v-decisions tr[data-short]").count() == 2 and "api-rate" not in text
    # each table under its own header; the first says in one line what it leaves out
    assert page.locator("section:has(#v-decisions) p").all_inner_texts() == ["Decisions the plan does not fully cover", "Fully covered decisions are not listed."]
    assert page.locator("section:has(#v-faults) p").all_inner_texts() == ["Problems in the plan"]
    assert page.locator("#v-faults tr").nth(1).locator("td").all_inner_texts() == [
        "2B task 1", "Needs the route that 2A task 1 posts to, in the same wave.", "Move it into 2A, after task 1."]
    # what the agents fixed between them is not on this screen at all (owner, 2026-12-02): the only fold is how the round went
    assert page.locator("#v-fixed, #v-passes").count() == 0 and page.locator(".tb details").count() == 1 and page.locator("details#how").count() == 1
    assert "Fixed before" not in page.text_content(".tb") and "now stores only the hash" not in page.text_content(".tb") and "2 times" not in page.text_content("#verdict")
    # a compact block, not a page of text; the waves picture is counted apart: it grows with the plan's waves, 55 px a wave
    assert page.locator("#verdict").bounding_box()["height"] - page.locator("#v-waves").bounding_box()["height"] < 690
    assert page.evaluate("document.querySelector('#main').scrollWidth <= document.querySelector('#main').clientWidth")  # nothing runs off sideways
    href = page.get_attribute("#plan-link", "href")
    assert page.inner_text("#plan-link") == "Read the whole plan"
    assert href.startswith("/result-pages/tasks-sample/tasks.html?project=") and href.endswith("&round=latest")
    assert page.get_attribute("#run", "aria-label") == "Send back for fixes" and page.inner_text("#accept") == "Accept"
    assert page.locator("input[value=waves]").is_visible() and page.locator("#comments").is_visible()
    shot(page, "5B-tasks-verdict")
    seen = calls(page)
    # a good plan and nothing asked: the green button is off, so one click cannot throw the plan away (owner, 2026-12-02)
    assert page.is_disabled("#run") and page.is_enabled("#accept")
    page.check("input[value=flat]")  # the other layout is a change to ask for
    assert page.is_enabled("#run")
    page.check("input[value=waves]")
    assert page.is_disabled("#run")
    page.fill("#comments", "   ")
    assert page.is_disabled("#run")
    page.fill("#comments", "split task 2")
    assert page.is_enabled("#run")
    page.click("#run")
    page.wait_for_selector("#stop")
    assert ("POST", "/designs/tasks-sample/steps/tasks/run") in seen


def test_a_good_verdict_and_a_missing_review_and_no_round_yet(page, server_url):
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#verdict")
    assert "Every approved decision is covered" in page.inner_text("#v-summary") and "Good" not in page.inner_text(".tb").split()
    assert numbers(page) == {"full": "47%", "part": "1", "none": "9"} and states(page) == {"full": "gap", "part": "gap", "none": "gap"}  # gaps, and no faults: no fourth number
    row = page.locator("#v-decisions tr[data-decision]")
    assert row.count() == 1 and page.locator("#v-decisions tr[data-short]").count() == 0  # an honest "partially"
    assert row.locator("td").nth(1).inner_text() == "Partially"  # as the plan says: nothing more is said
    assert page.locator("#v-faults").count() == 0 and page.locator("#v-fixed").count() == 0  # nothing to list leaves nothing on the screen
    open_design(page, server_url, "tasks-failed")  # its round has no `review`
    page.wait_for_selector("#no-review")
    assert page.locator("#no-review p").all_inner_texts() == ["Reviewer's verdict", "The reviewer's verdict could not be used. Send the plan back to get one."]
    assert page.locator("#plan-link").count() == 1 and page.locator("#v-summary").count() == 0
    assert numbers(page) == {"full": "47%", "part": "1", "none": "9"}  # the coverage is the builder's: its numbers stand without a review
    open_design(page, server_url, "tasks-flat")  # a flat list says so, and counts no waves
    page.wait_for_selector("#verdict")
    assert "Flat list: 14 tasks" in page.inner_text("#v-plan") and "wave" not in page.inner_text("#v-plan")
    # before the first round: as it was, and the button says Run Round
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#verdict")
    page.click("#back")
    page.click("#back-yes")
    page.wait_for_selector("iframe#map")
    page.click("#accept")
    page.wait_for_selector("input[value=waves]")
    assert page.locator("#verdict").count() == 0 and page.get_attribute("#run", "aria-label") == "Run Round"


def numbers(page):
    """The verdict's numbers as they are read, by what each counts."""
    return {n.get_attribute("data-n"): n.locator("b").inner_text() for n in page.locator("#v-numbers .num").all()}


def states(page):
    """What each number's colour says: ok, gap, bad, or zero."""
    return {n.get_attribute("data-n"): n.get_attribute("data-state") for n in page.locator("#v-numbers .num").all()}


def round_as(page, design, step, change):
    """The design's rounds of `step` arrive as `change` leaves their content."""
    def answer(route):
        body = route.fetch().json()
        change(body["content"])
        route.fulfill(json=body)
    page.route(f"**/designs/{design}/steps/{step}/rounds/*", answer)


def approved_map(content):
    """A map with no holes: no prototype, no fork, every decision approved."""
    content["decisions"] = [{**d, "status": "approved"} for d in content["decisions"] if d.get("kind") != "prototype"]


def test_the_numbers_are_the_coverage_of_the_maps_decisions_and_the_whole_plans_page_says_the_same(page, server_url):
    for design in ("tasks-sample", "tasks-flat", "tasks-old"):
        open_design(page, server_url, design)
        page.wait_for_selector("#v-numbers")
        got, of = numbers(page), page.inner_text("#v-numbers [data-n=full] small")
        if design != "tasks-old":  # counted here from what the server holds: the round's coverage, over the map's decisions that are not rejected
            cov = {c["decision"]: c["extent"] for c in api(server_url, f"/designs/{design}/steps/tasks/rounds/1")["content"]["coverage"]}
            ids = [d["id"] for d in api(server_url, f"/designs/{design}/steps/map/rounds/4")["content"]["decisions"] if d["status"] != "rejected"]
            n = {k: sum(cov.get(i, "none") == k for i in ids) for k in ("full", "part", "none")}
            assert (got["full"], of, got["part"], got["none"]) == (f"{round(n['full'] / len(ids) * 100)}%", f"{n['full']} of {len(ids)}", str(n["part"]), str(n["none"]))
        page.goto(server_url + page.get_attribute("#plan-link", "href"))
        page.click("#views a[data-view=coverage]")
        total = of.split(" of ")[1]
        assert page.text_content("#sum") == f"{total} decisions: {of.split(' of ')[0]} in full, {got['part']} partially, {got['none']} not covered"


def test_all_covered_is_green_and_a_round_that_says_nothing_of_coverage_shows_no_number(page, server_url):
    def whole(content):
        for c in content["coverage"]:
            c["extent"] = "full"
        content["review"] = {"verdict": "good", "summary": "Every decision is covered.", "passes": 0, "plan_faults": [], "fixed": [], "decisions": []}
    round_as(page, "tasks-good", "tasks", whole)
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#v-numbers")
    assert numbers(page) == {"full": "100%", "part": "0", "none": "0"} and states(page) == {"full": "ok", "part": "zero", "none": "zero"}
    assert page.locator("#v-decisions, #v-faults").count() == 0
    page.unroute("**/designs/tasks-good/steps/tasks/rounds/*")
    round_as(page, "tasks-good", "tasks", lambda content: [content.pop(k) for k in ("coverage", "review")])  # nothing to count from: no number is made up
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#no-review")
    assert page.locator("#v-numbers").count() == 0 and "%" not in page.inner_text("#verdict")


def test_a_row_the_reviewer_left_without_a_note_shows_the_builders_reason(page, server_url):
    def quiet(content):
        content["review"]["decisions"] = [{"decision": "sec-lifetime", "claimed": "none", "found": "none", "note": ""},
                                          {"decision": "db-expiry", "claimed": "none", "found": "none", "note": "The reviewer's own words."}]
    round_as(page, "tasks-good", "tasks", quiet)
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#v-decisions")
    why = {c["decision"]: c["why"] for c in api(server_url, "/designs/tasks-good/steps/tasks/rounds/1")["content"]["coverage"]}
    missing = lambda d: page.locator(f"#v-decisions tr[data-decision={d}] td").nth(2).inner_text()  # noqa: E731
    assert why["sec-lifetime"] and missing("sec-lifetime") == why["sec-lifetime"]
    assert why["db-expiry"] and missing("db-expiry") == "The reviewer's own words."  # the reviewer's note wins
    # a round that names what it leaves out in `uncovered`: the reason is taken from there
    round_as(page, "tasks-old", "tasks", lambda content: content["review"]["decisions"][1].update(note=""))
    open_design(page, server_url, "tasks-old")
    page.wait_for_selector("#v-decisions")
    assert page.locator("#v-decisions tr[data-decision=api-rate] td").nth(2).inner_text() == "No task yet."


def test_a_map_with_holes_is_warned_of_before_accept_and_a_clean_map_has_no_such_line(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#v-warning")
    ds = [d for d in api(server_url, "/designs/tasks-sample/steps/map/rounds/4")["content"]["decisions"] if d["status"] != "rejected"]
    protos = sum(d["kind"] == "prototype" for d in ds)
    forks = sum(d["status"] == "fork" for d in ds if d["kind"] != "prototype")
    waiting = sum(d["status"] in ("pending", "back_for_approval") for d in ds if d["kind"] != "prototype")
    assert (protos, forks, waiting) == (1, 1, 7)
    assert page.inner_text("#v-warning") == "The map still has 1 open prototype, 1 unsolved fork and 7 decisions you have not approved. A plan built on them will most probably be built wrong."
    # read before Accept is pressed: right under the numbers, over everything else; and Accept stays one plain press
    assert page.locator("#verdict > *").nth(1).get_attribute("id") == "v-warning" and page.locator("#accept").is_enabled() and page.locator("dialog[open]").count() == 0
    # only the kinds the map has are named
    def one_fork(content):
        approved_map(content)
        content["decisions"][0]["status"] = "fork"
    round_as(page, "tasks-sample", "map", one_fork)
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#v-warning")
    assert page.inner_text("#v-warning") == "The map still has 1 unsolved fork. A plan built on them will most probably be built wrong."
    page.unroute("**/designs/tasks-sample/steps/map/rounds/*")
    round_as(page, "tasks-sample", "map", approved_map)
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#v-numbers")
    assert page.locator("#v-warning").count() == 0 and "The map still has" not in page.inner_text("#main")
    seen = calls(page)
    page.click("#accept")
    page.wait_for_selector(".done")
    assert ("POST", "/designs/tasks-sample/steps/tasks/accept") in seen


def test_the_plan_link_of_the_verdict_screen_leads_to_the_wave_systems_page(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#plan-link")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server_url + page.get_attribute("#plan-link", "href"))  # the address the link holds, whoever opens it
    page.wait_for_selector("#v-plan h1")
    assert page.inner_text("#v-plan h1") == "Team invitations by email — Task Breakdown" and page.locator("#v-plan h2").count() == 4
    page.click("#views a[data-view=coverage]")
    assert "The reviewer found: not covered. 1B task 2 counts per caller, not per team." in page.locator("tr[data-decision=api-rate]").inner_text()
    assert errors == []


def waves_seen(page):
    """The waves picture as it is read: per wave its number, its bars (the part and how wide it is drawn), and the count at the right."""
    return page.evaluate("""[...document.querySelectorAll('#v-waves .wrow')].map(r => ({ id: r.querySelector('.id').textContent, name: r.querySelector('.nm').textContent,
        right: r.querySelector('.t').textContent, wide: r.querySelector('.bar').getBoundingClientRect().width,
        bars: [...r.querySelectorAll('.seg')].map(b => ({ part: b.textContent, wide: b.getBoundingClientRect().width, tip: b.title, hatched: getComputedStyle(b).backgroundImage.includes('gradient'), color: getComputedStyle(b).backgroundColor })) }))""")


def test_the_waves_picture_has_a_row_per_wave_and_a_bar_per_part_as_long_as_its_tasks(page, server_url):
    plan = api(server_url, "/designs/tasks-sample/steps/tasks/rounds/1")["content"]["plan"]
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#v-waves")
    shot(page, "waves")
    # where it stands: after the numbers and the warning, before the reviewer's verdict
    assert page.evaluate("[...document.querySelectorAll('#verdict > *')].map(e => e.id)")[:4] == ["v-numbers", "v-warning", "v-waves", "v-summary"]
    assert page.inner_text("#v-waves .v-head") == "Waves"
    seen = waves_seen(page)
    assert [w["id"] for w in seen] == [str(w["id"]) for w in plan["waves"]]
    assert [[b["part"] for b in w["bars"]] for w in seen] == [[p["id"] for p in w["parts"]] for w in plan["waves"]]
    totals = [sum(len(p["tasks"]) for p in w["parts"]) for w in plan["waves"]]
    for w, drawn, total in zip(plan["waves"], seen, totals):
        tests = sum(t.get("test", False) for p in w["parts"] for t in p["tasks"])
        assert drawn["right"] == f"{total}" + (f" + {tests} test{'' if tests == 1 else 's'}" if tests else "")  # the counts at the right are the plan's
        assert drawn["name"] == w["name"] + (" ⚑ heaviest" if w.get("heaviest") else "")
        # a wave's row is as long as its tasks are many, and inside it each part's bar the same
        assert abs(drawn["wide"] / max(x["wide"] for x in seen) - total / max(totals)) < 0.02
        counts = [len(p["tasks"]) for p in w["parts"]]
        for bar, n in zip(drawn["bars"], counts):
            assert abs(bar["wide"] / sum(b["wide"] for b in drawn["bars"]) - n / sum(counts)) < 0.03
    # hovering a bar gives the part's line
    assert seen[1]["bars"][0]["tip"] == "1A · python-pro · Tokens · 2 tasks"
    p1b = plan["waves"][1]["parts"][1]
    assert seen[1]["bars"][1]["tip"] == f"{p1b['id']} · {p1b['type']} · {p1b['name']} · {len(p1b['tasks'])} tasks"
    # one colour per agent type: two parts of one type share it, another type has another; the legend names each type once
    assert seen[1]["bars"][1]["color"] == seen[1]["bars"][2]["color"] != seen[1]["bars"][0]["color"]
    types = list(dict.fromkeys(p["type"] for w in plan["waves"] for p in w["parts"]))
    assert page.locator("#v-waves .legend").inner_text().split() == [*types, "test-only", "part", "⚑", "heaviest"]
    # a part that is tests only is hatched; the others are not
    only_tests = {p["id"] for w in plan["waves"] for p in w["parts"] if all(t.get("test") for t in p["tasks"])}
    assert only_tests and {b["part"] for w in seen for b in w["bars"] if b["hatched"]} == only_tests


def test_the_waves_picture_holds_a_large_plan_at_1280_and_a_flat_plan_has_none(page, server_url):
    types = ["general-purpose", "python-pro", "backend-developer", "frontend-developer", "typescript-pro", "postgres-pro", "websocket-engineer", "test-automator"]
    def large(content):
        content["plan"]["waves"] = [{"id": w, "name": f"wave {w}", "heaviest": w == 2, "parts": [
            {"id": f"{w}{'ABCDE'[i]}", "type": types[(w + i) % 8], "name": f"Part {i}", "tasks": [{"n": n, "task": "t", "test": n > k or w == 6} for n in range(1, k + 2)]}
            for i, k in enumerate([1, 1, 1, 1, 1] if w == 3 else [6, 5, 7, 4, 5] if w == 2 else [3, 2][: 1 + w % 2])]} for w in range(7)]
    page.set_viewport_size({"width": 1280, "height": 900})
    round_as(page, "tasks-sample", "tasks", large)
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#v-waves")
    shot(page, "waves-large-1280")
    seen = waves_seen(page)
    assert len(seen) == 7 and [len(w["bars"]) for w in seen] == [1, 2, 5, 5, 1, 2, 1]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('.tb').scrollWidth <= document.querySelector('.tb').clientWidth")  # no sideways scroll
    assert page.evaluate("[...document.querySelectorAll('#v-waves .seg')].every(b => b.scrollWidth <= b.clientWidth)")  # every part's name is read whole, the small wave's five too
    assert seen[2]["right"] == "32 + 5 tests" and seen[6]["right"] == "4 + 4 tests" and all(b["hatched"] for b in seen[6]["bars"])
    assert page.locator("#v-waves .legend [data-type]").count() == 8 and len({b["color"] for w in seen[:6] for b in w["bars"]}) == 8
    assert page.locator("#v-waves .id.heavy").inner_text() == "2" and page.locator("#v-waves .nm .heavy").count() == 1
    for design in ("tasks-flat", "tasks-old"):  # a flat list has no waves: no picture
        open_design(page, server_url, design)
        page.wait_for_selector("#verdict")
        assert page.locator("#v-waves").count() == 0


def test_a_bar_of_the_waves_picture_opens_the_whole_plan_at_its_part_and_back_returns(page, server_url):
    page.set_viewport_size({"width": 1600, "height": 600})
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#v-waves")
    start = page.url
    page.click("#v-waves .seg[data-part='2B']")
    page.wait_for_selector("iframe#result")
    assert len(page.context.pages) == 1 and page.url == start + "#result=plan&part=2B"
    assert page.get_attribute("iframe#result", "src") == f"/result-pages/tasks-sample/tasks.html?project={quote(PROJECT, safe='')}&round=latest"  # the same page "Read the whole plan" opens
    plan = page.frame_locator("iframe#result")
    plan.locator("#v-plan h3").first.wait_for()
    at = until(lambda: plan.locator("#v-plan h3", has_text="Part 2B:").evaluate("e => [e.getBoundingClientRect().top, innerHeight, scrollY]"), lambda v: v[2] > 0)
    assert at[2] > 0 and -1 <= at[0] < at[1] / 2  # the plan stands at that part, not at its top
    assert plan.locator("#v-plan.on").count() == 1  # the task breakdown, not the coverage
    page.click("#result-back")
    page.wait_for_selector("#v-waves")
    assert page.url == start


def test_a_tasks_round_of_an_earlier_version_still_opens_on_the_verdict_screen(page, server_url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    open_design(page, server_url, "tasks-old")
    page.wait_for_selector("#verdict")
    # no word about where the round came from (owner, 2026-12-02); the plan's counts are not known
    assert "earlier version" not in page.inner_text("#main").lower() and page.locator("#v-plan .fact").count() == 0
    assert page.locator("#v-summary b").count() == 0
    # its numbers are the ones its tasks give, as the whole plan's page counts them: one decision has a task, the others none
    assert [n.replace("\n", " | ") for n in page.locator("#v-numbers .num").all_inner_texts()] == ["5% | 1 of 19 | covered in full", "0 | partially covered", "18 | not covered"]
    assert states(page) == {"full": "gap", "part": "zero", "none": "gap"}
    # that version listed every decision: only the one that is not whole shows
    assert page.locator("#v-decisions tr[data-decision]").count() == 1 and page.locator("#v-decisions tr[data-decision]").get_attribute("data-decision") == "api-rate"
    page.goto(server_url + page.get_attribute("#plan-link", "href"))
    page.wait_for_selector("#v-plan h2")
    assert "earlier version" not in page.inner_text("body").lower() and "One-time token" in page.inner_text("#v-plan") and errors == []


def test_the_log_is_closed_newest_first_and_follows_the_polling(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    assert page.inner_text("#log-box .cap").lower() == "log" and not page.locator("#log").is_visible() and page.get_attribute("#log-box", "aria-expanded") == "false"
    assert re.fullmatch(r"Round 4 arrived \d\d:\d\d", page.inner_text("#status"))  # what the design is doing now, in whole words, on the log's toggle
    page.click("#log-box")
    page.wait_for_selector("#log", state="visible")
    rows = page.locator("#log div")
    assert rows.count() == 2 and "Map round 4 arrived" in rows.nth(0).inner_text() and "Map round 4 started" in rows.nth(1).inner_text()
    assert re.match(r"\d\d:\d\d:\d\d ", rows.nth(0).inner_text())
    shot(page, "5B-log-open")
    # it drops from its toggle over the page: the map is not pushed down, and the log is as tall as its two lines
    still(page)
    bar, m, log = (page.locator(x).bounding_box() for x in ("#strip", "iframe#map", "#log"))
    assert m["y"] == bar["height"] and m["y"] + m["height"] == 1000 and log["y"] >= bar["height"] and log["height"] < 120
    api_post(server_url, "/designs/team-invitations/steps/map/run")  # no reload: the polling brings the new lines
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('Round 5 running')")
    assert page.locator("#log").is_visible() and "Map round 5 started" in page.locator("#log div").nth(0).inner_text()
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('Round 5 arrived')", timeout=8000)
    assert page.locator("#log div").count() == 4 and page.locator("#log").is_visible()
    page.click("#strip b")  # a click elsewhere closes it, like Sessions
    page.wait_for_selector("#log", state="hidden")


def open_with_a_long_newest_log_line(page, server_url):
    def long_log(route):
        route.fulfill(json={"lines": [{"at": "2026-11-29T10:00:00+00:00", "step": "map", "text": "Map round 9 has problems: the agent fixes them (try 1 of 2) " * 6}]})
    page.route("**/designs/team-invitations/log*", long_log)
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("#status:not(:empty)")


def test_a_long_newest_log_line_is_shortened_by_design_and_whole_on_hover(page, server_url):
    open_with_a_long_newest_log_line(page, server_url)
    assert page.locator("#status").evaluate("e => e.scrollWidth > e.clientWidth && e.title === e.textContent")  # cut, and whole on hover


def test_a_long_newest_log_line_leaves_every_control_of_the_bar_inside_the_window(page, server_url):
    open_with_a_long_newest_log_line(page, server_url)
    _one_row_and_nothing_cut(page)


TIME = r"\d\d:\d\d:\d\d\s+"


def test_the_now_box_grows_while_the_two_agents_work(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#verdict")
    assert page.locator("#now").count() == 0
    page.fill("#comments", "keep me")  # the polling must not draw the screen again: the typed text stays
    page.click("#run")
    page.wait_for_selector("#now-lines .cur")
    rows = lambda: page.locator("#now-lines .run-lines > div").all_inner_texts()  # noqa: E731
    assert re.match(TIME + "Round 2 started", rows()[0])  # this run only, not the lines of round 1; the screen already says which step it is
    page.wait_for_function("document.querySelectorAll('#now-lines .run-lines > div').length >= 4")
    shot(page, "5B-now-box")
    got = rows()
    assert all(re.match(TIME, r) for r in got) and "The reviewer started" in "".join(got)
    assert page.locator("#now-lines .cur").count() == 1 and "cur" in page.locator("#now-lines .run-lines > div").last.get_attribute("class")
    page.wait_for_function("document.querySelectorAll('#now-lines .run-lines > div').length >= 6")
    assert page.input_value("#comments") == "keep me" and page.locator("#now-lines").count() == 1
    page.wait_for_selector("#now", state="detached", timeout=8000)  # the round arrived: the box goes, the verdict stays
    page.wait_for_selector("#how")


def test_how_this_round_went_is_closed_and_tells_the_run_with_times(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#how")
    assert page.locator("#how").get_attribute("open") is None and page.locator("#how .run-lines").is_hidden()
    assert page.locator("#verdict").evaluate("v => v.compareDocumentPosition(document.getElementById('how')) & Node.DOCUMENT_POSITION_FOLLOWING")
    page.click("#how summary")
    rows = page.locator("#how .run-lines > div").all_inner_texts()
    assert len(rows) == 22 and all(re.match(TIME, r) for r in rows)  # the run of round 1 only, not the zones and map lines
    text = "\n".join(rows)
    for part in ["Round 1 started", "The builder started", "The builder's plan: 4 waves, 7 parts, 14 tasks", "The reviewer found 4 problems",
                 "100 per hour: not covered (plan: in full)", "The builder fixes them (try 1 of 2)", "The reviewer reads the fixed plan", "(try 2 of 2)",
                 "No more tries: shown with these problems open"]:
        assert part in text
    assert rows[-1].endswith("Round 1 arrived") and "Zones" not in text
    # one event a line and each line short; the step's name is not repeated; an item that went back is set in under its count
    assert "Task breakdown" not in text and "To fix" not in text and max(len(r) for r in rows) < 95
    assert page.locator("#how .run-lines > div.item").count() == 7 and page.locator("#how .run-lines > div").nth(5).get_attribute("class") == "item"
    shot(page, "5B-how-this-round-went")
    open_design(page, server_url, "tasks-good")
    page.wait_for_selector("#how")
    page.click("#how summary")
    assert "The reviewer found the plan good" in page.inner_text("#how")
    open_design(page, server_url, "map-first")  # a screen with no round has no such box
    assert page.locator("#how").count() == 0


def test_the_log_shows_time_on_every_line_and_the_lines_of_all_steps(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#verdict")
    assert re.fullmatch(r"Round 1 arrived \d\d:\d\d", page.inner_text("#status"))
    page.click("#log-box")
    rows = page.locator("#log div").all_inner_texts()
    assert all(re.match(TIME, r) for r in rows)
    text = "\n".join(rows)
    assert "Zones round 1 arrived" in text and "Map accepted" in text and "round 1 arrived" in text  # every step, not only the tasks
    assert "Zones: Zones" not in text and "Map: Map" not in text  # the step is not said twice
    assert any(re.match(TIME + "The reviewer started$", r) for r in rows) and not any("Task breakdown: " in r for r in rows)  # the two agents name themselves


# ---------- issue #3: the round shows by itself, the new session, Copy, looking at an earlier step ----------

@pytest.mark.quick_rounds
def test_the_first_map_shows_by_itself_when_one_call_fails_as_the_round_arrives(page, server_url):
    open_design(page, server_url, "map-first")
    page.click("#run")
    page.wait_for_selector("#stop")
    arrived, failed = [], []

    def status(route):
        body = route.fetch().json()
        if body["state"] == "idle" and body["latest_round"]["map"] == 1:
            arrived.append(1)
        route.fulfill(json=body)
    page.route("**/designs/map-first/status*", status)
    # only the call made once the status says the round arrived: an earlier one (the session naming itself) must not use it up
    page.route("**/designs/map-first/state*", lambda route: route.continue_() if failed or not arrived else (failed.append(1), route.abort())[1])
    page.wait_for_selector("iframe#map", timeout=10000)  # the next look draws what the failed one could not
    assert failed and page.locator("#strip:not([data-state=idle])").count() == 0


@pytest.mark.quick_rounds
def test_a_call_that_never_answers_does_not_stop_the_page_from_following(page, server_url):
    page.clock.install()  # the page's own clock: its ten seconds of patience are run on, not waited for
    open_design(page, server_url, "map-first")
    page.click("#run")
    page.wait_for_selector("#stop")
    hung = []
    page.route("**/designs/map-first/status*", lambda route: route.continue_() if hung else hung.append(1))  # the first one is never answered
    until(lambda: page.clock.run_for(1000) or hung)  # the next look is the one that hangs
    page.clock.run_for(10_000)  # the page gives up on it
    # the round arrives on the server after a few real seconds; the page's looks go on, one a second of its clock
    until(lambda: page.clock.run_for(1000) or page.locator("iframe#map").count(), wait=ROUND_SECONDS + 10)
    page.wait_for_selector("iframe#map")


@pytest.mark.quick_rounds
def test_coming_back_to_the_tab_shows_the_round_at_once(page, server_url):
    page.clock.install()
    open_design(page, server_url, "map-first")
    page.click("#run")
    page.wait_for_selector("#stop")
    page.clock.pause_at(page.evaluate("Date.now() + 100"))  # a tab in the background: its timers do not fire
    until(lambda: api(server_url, "/designs/map-first/status"), lambda s: s["latest_round"]["map"] == 1, wait=ROUND_SECONDS + 5)  # the round arrived
    assert page.locator("#no-map").count() == 1
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_selector("iframe#map")


def test_the_new_session_shows_under_sessions_while_its_first_round_runs(page, server_url):
    named = []
    map_session = "00000000-0000-4000-8000-000000000002"

    def status(route):
        body = route.fetch().json()
        route.fulfill(json=body if named else {**body, "session_id": None, "reattach_command": None})

    def state(route):
        body = route.fetch().json()
        if not named:
            body["steps"]["map"].update(session_id=None, reattach_command=None)
        route.fulfill(json=body)
    page.route("**/designs/map-first/status*", status)
    page.route("**/designs/map-first/state*", state)
    open_design(page, server_url, "map-first")
    page.click("#run")
    page.wait_for_selector("#stop")
    assert map_session not in page.text_content("#sessions")
    named.append(1)  # the session names itself a moment after the round starts
    page.wait_for_function(f"document.querySelector('#sessions').textContent.includes('claude --resume {map_session}')", timeout=2500)
    assert page.locator("#strip:not([data-state=idle])").count() == 1  # still in its first round


def test_copy_works_without_navigator_clipboard_and_says_it_copied(page, server_url):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.add_init_script("window.realClipboard = navigator.clipboard; Object.defineProperty(navigator, 'clipboard', { value: undefined });")  # as on plain http from another machine
    open_design(page, server_url, "team-invitations")
    page.evaluate("realClipboard.writeText('something else')")
    page.click("#sessions-box")
    button = page.locator("#sessions .copy").first
    button.click()
    assert button.inner_text() == "Copied" and page.locator("#sessions").is_visible()
    assert page.evaluate("realClipboard.readText()") == "claude --resume 00000000-0000-4000-8000-000000000001"
    page.wait_for_function("document.querySelector('#sessions .copy').textContent === 'Copy'")
    assert page.locator("textarea").count() == 0  # the helper box is gone


def test_copy_with_navigator_clipboard_says_it_copied(page, server_url):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_design(page, server_url, "team-invitations")
    page.click("#sessions-box")
    page.locator("#sessions .copy").nth(1).click()
    page.wait_for_function("document.querySelectorAll('#sessions .copy')[1].textContent === 'Copied'")
    assert page.evaluate("navigator.clipboard.readText()") == "claude --resume 00000000-0000-4000-8000-000000000002"


def test_only_passed_steps_are_links(page, server_url):
    open_design(page, server_url, "team-invitations")  # on the map step
    links = page.locator("#strip button.step").evaluate_all("els => els.map(e => e.dataset.step)")
    assert links == ["idea", "mode", "zones"]
    assert page.locator("#looking").count() == 0


def test_looking_at_an_earlier_step_in_the_middle_of_a_round_changes_nothing(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    before = api(server_url, "/designs/team-invitations/state")
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.wait_for_selector("#stop")
    seen = calls(page)
    page.frame(url=re.compile("/map/")).evaluate("window.mine = 1")
    page.click("#strip button[data-step=zones]")
    page.wait_for_selector("#main tr[data-zone]")
    assert page.locator("#main tr[data-zone]").count() == 5 and page.locator("iframe#map").is_hidden()
    assert page.locator("#main button, #main input, #main textarea").count() == 0  # the table without its controls
    said = page.inner_text("#looking")
    assert "Zones" in said and "To read only" in said and page.inner_text("#look-back") == "Return to Design map"
    assert page.inner_text(".step.now") == "Design map" and page.locator("#strip button.step.now").count() == 1  # the current step is a link now
    assert page.locator("#back, #run, #accept").count() == 0 and page.locator("#stop").is_enabled()
    first = page.inner_text("#elapsed")
    page.wait_for_function(f"document.querySelector('#elapsed').textContent !== '{first}'")  # the running row keeps updating
    page.click("#strip button[data-step=idea]")
    assert "Let a team owner invite people by email." in page.inner_text("#main") and "Idea" in page.inner_text("#looking")
    page.click("#strip button[data-step=mode]")
    assert "Basic" in page.inner_text("#main") and page.locator("#main button").count() == 0
    page.click("#strip button[data-step=zones]")
    page.wait_for_selector("#main tr[data-zone]")
    page.evaluate("document.querySelector('#main table').dataset.mine = '1'")
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)  # the round arrived
    next_look(page)  # and a look after it
    assert page.locator("#looking").count() == 1  # not thrown back to the current step
    assert page.get_attribute("#main table", "data-mine") == "1"  # and the screen he reads was not drawn again
    assert seen == []
    page.click("#look-back")
    page.wait_for_selector("iframe#map")
    assert page.locator("#looking").count() == 0 and page.inner_text("#accept") == "Accept map"
    assert page.frame(url=re.compile("/map/")).evaluate("window.mine") == 1  # the same map, not loaded again: his place on it is kept
    assert page.locator("iframe#map").bounding_box()["height"] > 800 and page.locator("#main > *").count() == 1
    assert seen == []
    after = api(server_url, "/designs/team-invitations/state")
    assert after["step"] == before["step"] == "map" and after["steps"]["zones"] == before["steps"]["zones"]
    assert after["steps"]["map"]["rounds"] == before["steps"]["map"]["rounds"] + [5]  # only the round that ran


def test_the_accepted_map_does_not_take_a_later_steps_round_for_its_own(page, server_url):
    open_design(page, server_url, "tasks-sample")
    page.fill("#comments", "fewer tasks")  # the button is off until a comment is typed
    page.click("#run")
    page.wait_for_selector("#stop")
    page.click("#strip button[data-step=map]")
    frame = page.frame_locator("#map")
    frame.locator("#draft:has-text('the map was accepted')").wait_for()
    assert "Changes sent" not in frame.locator("body").inner_text()
    assert page.locator("#stop").is_enabled()


def test_looking_at_the_map_and_the_task_breakdown_after_they_were_accepted(page, server_url):
    open_design(page, server_url, "done-sample")
    seen = calls(page)
    page.click("#strip button[data-step=map]")
    frame = page.frame_locator("#map")
    frame.locator("#ttl").wait_for()
    assert "Design map" in page.inner_text("#looking") and page.inner_text("#look-back") == "Return to Done"
    frame.locator("#draft:has-text('the map was accepted')").wait_for()
    assert frame.locator("[data-mark]:not([disabled])").count() == 0  # the map's own read-only state
    assert frame.locator("#save").is_disabled()  # nothing to send from here
    frame.locator("#rounds .stop[data-round='1']").click()
    assert frame.locator("#old [data-act=ask]").is_disabled()  # and no round to bring back
    page.click("#strip button[data-step=tasks]")
    page.wait_for_selector("#verdict")
    assert page.locator("#plan-link").count() == 1
    assert page.locator("#main button, #main input, #main textarea").count() == 0
    page.click("#strip button[data-step=done]")
    page.wait_for_selector("a.result")
    assert page.locator("#looking").count() == 0 and page.locator("#back").count() == 1
    assert seen == [] and api(server_url, "/designs/done-sample/state")["step"] == "done"


def test_a_map_looked_at_is_loaded_again_when_its_step_is_reopened_elsewhere(page, server_url):
    open_design(page, server_url, "tasks-good")
    page.click("#strip button[data-step=map]")
    frame = page.frame_locator("#map")
    frame.locator("#draft:has-text('the map was accepted')").wait_for()
    assert frame.locator("#save").is_disabled()
    api_post(server_url, "/designs/tasks-good/steps/map/reopen")  # Back, in another tab
    page.wait_for_selector("#accept:has-text('Accept map')")
    assert page.locator("#looking").count() == 0
    frame.locator("#save:not([disabled])").wait_for()  # the map he can work on, not the read-only one left under the bar
    assert "the map was accepted" not in frame.locator("#draft").inner_text()


def test_a_save_or_a_click_that_does_not_reach_the_server_says_so(page, server_url):
    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.clock.install()  # the page's own clock: its ten seconds of patience are run on, not waited for
    open_design(page, server_url, "zones-sample")
    page.route("**/designs/zones-sample/steps/zones/run*", lambda route: route.abort())
    page.click("#run")
    page.wait_for_selector("#toast:has-text('The server cannot be reached')")
    page.route("**/designs/zones-sample/steps/zones/changes*", lambda route: None if route.request.method == "PUT" else route.continue_())  # never answered
    page.fill("#comments", "do not lose me")
    with page.expect_request(lambda r: r.method == "PUT" and "/changes" in r.url):
        page.locator("#comments").blur()
    page.clock.run_for(9000)
    assert page.locator("#toast:has-text('The server did not answer')").count() == 0  # not before its time
    page.clock.run_for(2000)
    page.wait_for_selector("#toast:has-text('The server did not answer')")
    assert errors == [] and page.input_value("#comments") == "do not lose me"


def test_the_page_follows_even_when_its_first_look_fails(page, server_url):
    failed = []
    page.route("**/designs/zones-sample/status*", lambda route: route.continue_() if failed else (failed.append(1), route.abort())[1])
    page.goto(f"{server_url}/app/?project={quote(PROJECT, safe='')}&design=zones-sample")
    page.wait_for_selector("tr[data-zone]")


# ---------- the agent terminal ----------
LINES = "document.querySelectorAll('#glimpse div').length"
TEXT = "[...document.querySelectorAll('#glimpse .blk > *')].map(e => e.textContent).join('\\n')"  # what the panel shows, line by line
FIRST = "#glimpse .blk:nth-child(2)"  # the panel's head is its first child
GLIMPSE_SHOTS = SHOTS.parent.parent / "c87028e2-c838-4067-9ee8-8df4a565caec" / "scratchpad" / "glimpse"


def test_the_agent_working_opens_grows_stays_open_and_keeps_the_last_round(page, server_url):
    open_design(page, server_url, "zones-sample")
    assert page.locator("#glimpse").is_hidden() and page.get_attribute("#glimpse-btn", "aria-expanded") == "false"
    page.click("#run")
    page.wait_for_selector("#glimpse-btn")
    assert page.locator("#glimpse").is_hidden()  # closed until he asks
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse div")
    assert page.get_attribute("#glimpse-btn", "aria-expanded") == "true"
    assert page.inner_text(FIRST).startswith("Zones round 2, started ")
    n = page.evaluate(LINES)
    page.wait_for_function(f"{LINES} > {n} + 20")  # it grows with the polling, and the polling leaves it open
    assert page.locator("#glimpse .tool").count() and page.locator("#glimpse .out").count() and page.locator("#glimpse .bad").count()
    box, bar = page.locator("#glimpse").bounding_box(), page.locator("#strip").bounding_box()
    assert box["y"] >= bar["y"] + bar["height"] - 1 and page.locator("#main").bounding_box()["y"] >= box["y"] + box["height"] - 1  # it pushes the screen down
    assert page.evaluate("(() => { const b = document.querySelector('#glimpse'); return b.scrollHeight - b.scrollTop - b.clientHeight; })()") < 30  # at the newest line
    shot(page, "glimpse-running")
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)  # the round arrived: the bar was drawn again
    assert page.locator("#glimpse").is_visible() and page.locator("#strip .row #glimpse-btn").is_visible()
    assert page.locator("#glimpse .tool .hd").first.inner_text() == "> Read: /tmp/notes/service.py"  # a tool call is one line until he clicks
    page.click("#glimpse-all")  # the whole last round stays to read: unfolded, it is the file's text
    lines = api(server_url, "/designs/zones-sample/stream")["lines"]
    assert page.evaluate(TEXT) == "\n".join(lines) and len(lines) > 50
    page.click("#glimpse-all")
    shot(page, "glimpse-after")
    page.click("#glimpse-btn")
    assert page.locator("#glimpse").is_hidden() and page.get_attribute("#glimpse-btn", "aria-expanded") == "false"


def test_the_agent_working_stays_where_he_scrolled(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.click("#run")
    page.click("#glimpse-btn")
    page.wait_for_function(f"{LINES} > 30")
    page.evaluate("document.querySelector('#glimpse').scrollTop = 40")
    n = page.evaluate(LINES)
    page.wait_for_function(f"{LINES} > {n} + 10")
    assert page.evaluate("document.querySelector('#glimpse').scrollTop") == 40
    page.evaluate("(() => { const b = document.querySelector('#glimpse'); b.scrollTop = b.scrollHeight; })()")  # back at the end: it follows again
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)
    page.wait_for_function("(() => { const b = document.querySelector('#glimpse'); return b.scrollHeight - b.scrollTop - b.clientHeight < 2; })()")


def test_a_reload_in_the_middle_of_a_round_shows_the_lines_so_far(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.click("#run")
    page.click("#glimpse-btn")
    page.wait_for_function(f"{LINES} > 20")
    page.reload()
    page.wait_for_selector("#glimpse div")  # still open, and from the round's first line
    assert page.inner_text(FIRST).startswith("Zones round 2, started ") and page.evaluate(LINES) > 20
    assert page.locator("#stop").is_visible() and page.get_attribute("#glimpse-btn", "aria-expanded") == "true"


def test_the_agent_working_names_the_two_agents_and_starts_over_with_the_next_round(page, server_url):
    open_design(page, server_url, "tasks-good")
    page.fill("#comments", "fewer tasks")  # the button is off until a comment is typed
    page.click("#run")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse div:has-text('Reviewer: ')")
    assert page.locator("#glimpse div:has-text('Builder: ')").count() and page.locator("#glimpse .tool:has-text('Reviewer: > ')").count()
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)
    page.fill("#comments", "fewer still")
    page.click("#run")
    page.wait_for_selector(FIRST + ":has-text('Task breakdown round 3')")
    assert page.locator("#glimpse div:has-text('Task breakdown round 2')").count() == 0


def test_the_agent_working_stays_under_the_bar_while_an_earlier_step_is_looked_at(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse div")
    box = page.locator("#glimpse").bounding_box()
    assert page.locator("iframe#map").bounding_box()["y"] >= box["y"] + box["height"] - 1  # the map is under it, not behind it
    shot(page, "glimpse-map")
    page.click("#strip button[data-step=zones]")
    page.wait_for_selector("#main tr[data-zone]")
    n = page.evaluate(LINES)
    page.wait_for_function(f"{LINES} > {n}")
    assert page.locator("#glimpse").is_visible() and page.locator("#glimpse-btn").is_visible()


# ---------- the round's list of changes, in the bar ----------

@pytest.mark.quick_rounds
def test_the_first_round_of_a_map_that_started_again_is_not_read_although_round_1_was(page, server_url):
    def first_round():
        api_post(server_url, "/designs/map-first/steps/map/run")
        open_design(page, server_url, "map-first")
        page.wait_for_selector("#changes-box[title='Round 1: what changed']", timeout=8000)
    first_round()
    page.click("#changes-box.unread")
    page.wait_for_selector("#changes-box:not(.unread)")
    page.reload()
    page.wait_for_selector("#changes-box:not(.unread)")  # round 1 is read, and stays read
    api_post(server_url, "/designs/map-first/steps/zones/reopen")  # Back: the map starts again
    api_post(server_url, "/designs/map-first/steps/zones/accept")
    first_round()
    assert page.locator("#changes-box.unread").count() == 1


@pytest.mark.quick_rounds
def test_the_rounds_list_of_changes_opens_from_the_bar_and_its_mark_clears(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    assert page.get_attribute("#changes-box", "title") == "Round 4: what changed"
    assert page.locator("#changes-box.unread").count() == 1 and not page.locator("#changes").is_visible()  # marked, never opened by itself
    page.click("#changes-box")
    page.wait_for_selector("#changes", state="visible")
    assert page.locator("#changes-box.unread").count() == 0
    points = page.locator("#changes > ul > li")
    assert points.count() == 6 and points.nth(0).inner_text() == "Removed: 'Passwordless sign-in' (your rejection)"
    assert points.nth(4).locator("li").all_inner_texts() == ["Expiry on the row", "Accept page"]
    # nothing of the map is covered, and working on the map does not shut the list
    still(page)
    box = page.frame_locator("#map").locator("#save").bounding_box()
    assert page.evaluate("([x, y]) => document.elementFromPoint(x, y).tagName", [box["x"] + 20, box["y"] + 10]) == "IFRAME"
    page.frame_locator("#map").locator("#ttl").click()
    page.click("#strip b")
    next_look(page)  # the polling too
    assert page.locator("#changes").is_visible()
    # a round that arrives while the list is open is shown in it, and is read
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.wait_for_selector("#changes-box[title='Round 5: what changed']", timeout=8000)
    assert page.locator("#changes").is_visible() and page.locator("#changes-box.unread").count() == 0
    # shut, the next round is marked; the mark is still there after a reload, and gone for good once he opened it
    page.click("#changes-box")
    page.wait_for_selector("#changes", state="hidden")
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.wait_for_selector("#changes-box.unread[title='Round 6: what changed']", timeout=8000)
    assert not page.locator("#changes").is_visible()
    page.reload()
    page.wait_for_selector("#changes-box.unread")
    page.click("#changes-box")
    page.wait_for_selector("#changes-box:not(.unread)")
    page.reload()
    page.wait_for_selector("#changes-box")
    assert page.locator("#changes-box.unread").count() == 0


def test_the_list_has_no_button_for_a_round_without_one_and_shows_only_with_the_map(page, server_url):
    def bare(route):  # a round stored before the list existed
        body = route.fetch().json()
        body["content"]["report"].pop("points", None)
        route.fulfill(json=body)
    page.route("**/designs/team-invitations/steps/map/rounds/*", bare)
    open_design(page, server_url, "team-invitations")
    page.frame_locator("#map").locator("#ttl").wait_for()
    assert page.locator("#changes-box").count() == 0
    open_design(page, server_url, "tasks-sample")
    page.wait_for_selector("#verdict")
    assert page.locator("#changes-box").count() == 0  # the task breakdown has its own "How this round went"
    page.click("#strip button[data-step=map]")
    assert page.get_attribute("#changes-box", "title") == "Round 4: what changed"  # the accepted map, looked at
    page.click("#look-back")
    page.wait_for_selector("#verdict")
    assert page.locator("#changes-box").count() == 0


def test_the_agent_working_has_no_panel_on_the_running_mode_step_whatever_was_remembered(page, server_url):
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse:not([hidden])")
    page.goto(f"{server_url}/app/?project={quote(PROJECT, safe='')}")
    page.fill("#name", "No round here")
    page.fill("#feature", "x")
    page.click("#start")
    page.wait_for_selector("#basic")
    next_look(page)  # a look of the polling
    assert page.locator("#glimpse").is_hidden() and page.locator("#glimpse-btn").count() == 0
    page.click("#basic")  # the zones step: a round can run, so the remembered panel and its button are back
    page.wait_for_selector("#glimpse:not([hidden])")
    assert page.get_attribute("#glimpse-btn", "aria-expanded") == "true"


def test_the_agent_working_stands_at_the_newest_line_when_shown_again_and_after_a_reload(page, server_url):
    at_end = "(() => { const b = document.querySelector('#glimpse'); return b.scrollHeight > b.clientHeight && b.scrollHeight - b.scrollTop - b.clientHeight < 2; })()"
    open_design(page, server_url, "zones-sample")
    page.click("#run")
    page.click("#glimpse-btn")
    page.wait_for_function(f"{LINES} > 30")
    page.click("#glimpse-btn")
    page.click("#glimpse-btn")  # hidden and shown again, in the middle of the round
    page.wait_for_function(at_end)
    n = page.evaluate(LINES)
    page.wait_for_function(f"{LINES} > {n}")
    page.wait_for_function(at_end)  # and it follows
    page.reload()
    page.wait_for_function(at_end)
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)
    page.wait_for_function(at_end)
    page.reload()  # the last round, read after it ended
    page.wait_for_function(at_end)


def test_the_agent_working_and_what_changed_open_together_leave_the_map_reachable(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    page.click("#changes-box")
    page.click("#glimpse-btn")
    api_post(server_url, "/designs/team-invitations/steps/map/run")
    page.wait_for_selector("#glimpse div")
    page.wait_for_selector("#stop")
    assert page.locator("#changes").is_visible() and page.get_attribute("#glimpse-btn", "aria-expanded") == "true"
    bar, ch, gl, m = (page.locator(x).bounding_box() for x in ("#strip", "#changes", "#glimpse", "iframe#map"))
    assert abs(gl["y"] - bar["height"]) <= 1 and gl["y"] + gl["height"] <= m["y"] + 1 and m["height"] > 300  # the terminal pushes the map down; the list pushes nothing
    assert ch["y"] > m["y"] + 40 and ch["x"] < 40  # the list floats over the map, lower with it: still under the map's title
    if GLIMPSE_SHOTS.is_dir():
        page.screenshot(path=str(GLIMPSE_SHOTS / "both.png"))
    page.frame(url=re.compile("/map/")).click("[placeholder*=Search]", trial=True)  # the map's own controls still take a click


def feed(page, design, *answers):
    """The stream link answers these line lists one after the other, then nothing new; more can be appended to the list it returns."""
    todo, sent = list(answers), [0]

    def stream(route):
        lines = todo.pop(0) if todo else []
        sent[0] += len(lines)
        route.fulfill(json={"start": "Zones round 9", "lines": lines, "offset": sent[0], "skipped": False})
    page.route(f"**/designs/{design}/stream*", stream)
    return todo


def test_the_agent_working_shows_a_huge_round_whole_and_stays_quick(page, server_url):
    """A 5,000-line result and one line of 100,000 characters: folded they cost almost nothing, unfolded nothing is cut."""
    long, many = "y" * 100_000, [f"  | {i}\tline" for i in range(5000)]
    lines = ["Zones round 9", "> Read", ">   file_path: /p/a.py", *many, "  | " + long, "the last line"]
    feed(page, "zones-sample", lines)
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk:has-text('the last line')")
    box = page.locator("#glimpse")
    assert box.evaluate("b => b.querySelectorAll('*').length") < 30  # no DOM for what is folded
    assert page.inner_text("#glimpse .out") == "\n".join(many[:3]) + "\n    … 4998 more lines" and page.inner_text("#glimpse-note") == ""
    assert box.evaluate("b => b.scrollHeight - b.scrollTop - b.clientHeight < 2") and page.inner_text("#glimpse .blk:last-child") == "the last line"
    page.click("#glimpse-all")
    assert page.evaluate(TEXT) == "\n".join(lines) and box.evaluate("b => b.scrollWidth <= b.clientWidth")  # whole, and the long line wrapped
    assert box.evaluate("b => b.scrollHeight - b.scrollTop - b.clientHeight < 2")  # he was at the newest line: he still is
    took = page.evaluate("new Promise(done => { const t = performance.now(); document.querySelector('#glimpse').scrollTop = 0; requestAnimationFrame(() => requestAnimationFrame(() => done(performance.now() - t))); })")
    assert took < 500, took  # a scroll to the top is drawn at once
    page.click("#add-zone")  # and the screen under it still takes a click
    page.wait_for_selector("#new-title")


def test_the_agent_working_says_so_when_earlier_lines_are_not_on_the_page(page, server_url):
    said = "The first lines are not shown. The whole round is in /tmp/.design-companion/zones-sample/stream.log"
    more = feed(page, "zones-sample", [str(i) for i in range(20_050)])
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk")
    assert page.inner_text("#glimpse-note") == said and page.locator("#glimpse-note").is_visible()
    text = page.evaluate(TEXT)
    assert text.startswith("50\n51\n") and text.endswith("\n20049") and text.count("\n") == 19_999
    page.unroute("**/designs/zones-sample/stream*")
    page.route("**/designs/zones-sample/stream*", lambda r: r.fulfill(json={"start": "Zones round 9", "lines": more.pop(0) if more else [], "offset": 2, "skipped": True}))
    more.append(["new"])  # the server skipped: said the same way
    page.wait_for_function(TEXT + ".endsWith('\\nnew')")
    assert page.inner_text("#glimpse-note") == said and page.evaluate(TEXT).startswith("51\n52\n")


SKILL = ["<< Base directory for this skill: /repo/skills/map-round", "<< ", "<< # Map round", "<< ", "<< Do the round.", "<< Then stop."]
KINDS = [
    "Zones round 9",
    ":: session started", "::   model: claude-fable-5-2", "::   claude_code_version: 2.1.332", "::   cwd: /p",
    ":: hook_response", "::   hook_name: SessionStart", "::   output: Be short.", "::     Be kind.",
    "I will load the skill first.", "", "Then read the notes.",
    "> Skill", ">   skill: design-companion:map-round",
    "  | Launching skill: design-companion:map-round",
    *SKILL,
    "  ~ First the list.", "  ~ Then the file.", "  ~ Then the rest.", "  ~ And the end.", "  ~ Really.",
    "> Bash", ">   command: cat > scratch/a.py <<'EOF'", ">     import os", ">     print(os.getcwd())", ">     EOF", ">   description: Write a script",
    *(f"  | out {i}" for i in range(10)),
    "> Read", ">   file_path: /p/notes/missing.py",
    *(f"  ! short error {i}" for i in range(5)),
    "> Grep", ">   pattern: def save", ">   path: /p/notes",
    *(f"  ! long error {i}" for i in range(20)),
    "> Agent", ">   description: Check the store", ">   prompt: Find where a note is saved.", ">     Report the line.", ">   subagent_type: general-purpose",
    "    > Bash", "    >   command: grep -n save notes/store.py",
    *(f"      | {i}: save" for i in range(6)),
    "    I found it.",
    "<< one line for the agent",
    "A word between.",
    "<< two lines for the agent", "<< the second",
    "Builder: > Write", "Builder: >   file_path: /p/plan.json", "Builder: >   content: {", "Builder: >     }",
    "Reviewer:   | read 1", "Reviewer:   | read 2",
    "> TodoWrite", ">   todos: [", ">     ]",
    "Done: two zones.",
    ":: the call ended", "::   Done: two zones.",
]


def test_the_agent_working_folds_each_kind_and_a_click_unfolds_it(page, server_url):
    feed(page, "zones-sample", KINDS)
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk:has-text('the call ended')")
    blocks = page.locator("#glimpse .blk")
    shown = blocks.evaluate_all("els => els.map(e => [...e.children].map(c => c.textContent).join('\\n'))")
    assert shown == [
        "Zones round 9",
        ":: session started: claude-fable-5-2  + 2 lines",
        ":: hook_response  + 3 lines",
        "I will load the skill first.\n\nThen read the notes.",  # the agent's own words: whole, always
        "> Skill: design-companion:map-round",
        "  | Launching skill: design-companion:map-round",
        "<< Skill text: map-round  6 lines",
        "  ~ First the list.\n  ~ Then the file.\n  ~ Then the rest.\n    … 2 more lines",
        "> Bash: cat > scratch/a.py <<'EOF'  + 4 lines",
        "  | out 0\n  | out 1\n  | out 2\n    … 7 more lines",
        "> Read: /p/notes/missing.py",
        "\n".join(f"  ! short error {i}" for i in range(5)),  # an error: whole up to 15 lines
        "> Grep: def save  + 1 line",
        "\n".join(f"  ! long error {i}" for i in range(15)) + "\n    … 5 more lines",
        "> Agent: Check the store  + 3 lines",
        "    > Bash: grep -n save notes/store.py",  # the helper's own lines keep their indent
        "      | 0: save\n      | 1: save\n      | 2: save\n        … 3 more lines",
        "    I found it.",
        "<< one line for the agent",
        "A word between.",
        "<< Text given to the agent: two lines for the agent  2 lines",
        "Builder: > Write: /p/plan.json  + 2 lines",
        "Reviewer:   | read 1\nReviewer:   | read 2",
        "> TodoWrite: todos: [  + 1 line",
        "Done: two zones.",
        ":: the call ended  + 1 line",
    ]
    kinds = blocks.evaluate_all("els => els.map(e => e.className.split(' ')[1])")
    assert kinds[:10] == ["text", "notice", "notice", "text", "tool", "out", "given", "think", "tool", "out"] and kinds[13] == "bad"
    # the agent's words stand out: the page's own ink, and nothing else in the panel has it
    colour = lambda sel: page.locator(sel).first.evaluate("e => getComputedStyle(e).color")
    ink = page.evaluate("(() => { const e = document.body.appendChild(document.createElement('i')); e.style.color = 'var(--ink)'; const c = getComputedStyle(e).color; e.remove(); return c; })()")
    assert colour("#glimpse .text") == ink and all(colour(f"#glimpse .{k}") != ink for k in ("tool", "out", "given", "notice", "think", "bad"))
    raw = lambda *marks: "\n".join(l for l in KINDS if l.startswith(marks))
    for i, whole in ((1, raw(":: session", "::   model", "::   claude", "::   cwd")), (6, "\n".join(SKILL)), (7, raw("  ~ ")), (8, "\n".join(KINDS[26:32])),
                     (9, raw("  | out")), (13, raw("  ! long")), (16, raw("      | ")), (21, raw("Builder: "))):
        block = blocks.nth(i)
        block.locator(".hd").click()
        assert block.evaluate("e => [...e.children].map(c => c.textContent).join('\\n')") == whole, i  # unfolded: its own lines, as the file has them
        block.locator(".hd").click()
        assert block.evaluate("e => [...e.children].map(c => c.textContent).join('\\n')") == shown[i], i  # and folded again
    assert page.locator("#glimpse .text .hd").count() == 0 and blocks.nth(11).locator(".hd").count() == 0  # nothing to fold there
    shot_dir = GLIMPSE_SHOTS / "folded.png"
    if GLIMPSE_SHOTS.is_dir():
        page.screenshot(path=str(shot_dir))


def test_unfold_all_shows_the_file_whole_and_is_remembered(page, server_url):
    more = feed(page, "zones-sample", KINDS)
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk:has-text('the call ended')")
    assert page.inner_text("#glimpse-all") == "Unfold all" and page.evaluate(TEXT) != "\n".join(KINDS)
    page.click("#glimpse-all")
    assert page.inner_text("#glimpse-all") == "Fold all" and page.evaluate(TEXT) == "\n".join(KINDS)  # nothing is missing
    more.append(["  | a late result", "> Bash", ">   command: ls", ">   timeout: 5"])
    page.wait_for_function(TEXT + ".endsWith('timeout: 5')")
    assert page.evaluate(TEXT) == "\n".join(KINDS + ["  | a late result", "> Bash", ">   command: ls", ">   timeout: 5"])  # what arrives is unfolded too
    page.unroute("**/designs/zones-sample/stream*")
    feed(page, "zones-sample", KINDS)
    page.reload()
    page.wait_for_selector("#glimpse .blk:has-text('the call ended')")
    assert page.inner_text("#glimpse-all") == "Fold all" and page.evaluate(TEXT) == "\n".join(KINDS)  # the browser remembers
    page.locator("#glimpse .tool .hd").first.click()  # one block folded by hand, the rest stay open
    assert page.locator("#glimpse .tool").first.inner_text() == "> Skill: design-companion:map-round" and "::   cwd: /p" in page.evaluate(TEXT)
    page.click("#glimpse-all")
    assert page.inner_text("#glimpse-all") == "Unfold all" and page.locator("#glimpse .blk").nth(8).evaluate("e => e.textContent") == "> Bash: cat > scratch/a.py <<'EOF'  + 4 lines"


def test_an_unfolded_block_stays_unfolded_while_lines_arrive_and_nothing_jumps(page, server_url):
    start = ["Zones round 9", "> Bash", ">   command: cat a.py", ">   description: Read it", *(f"  | line {i}" for i in range(40)), *(f"word {i}" for i in range(30))]
    more = feed(page, "zones-sample", start)
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk:has-text('word 29')")
    box = page.locator("#glimpse")
    gap = "b => b.scrollHeight - b.scrollTop - b.clientHeight"
    assert box.evaluate(gap) < 2  # at the newest line
    more.append(["word 30", "> Read", ">   file_path: /p/b.py", *(f"  | b {i}" for i in range(9))])
    page.wait_for_selector("#glimpse .out:has-text('6 more lines')")
    assert box.evaluate(gap) < 2  # folded blocks arrive and it still follows
    page.locator("#glimpse .out").nth(1).locator(".hd").click()  # the last block, still growing, unfolded
    box.evaluate("b => b.scrollTop = 0")
    page.locator("#glimpse .tool .hd").first.click()
    page.locator("#glimpse .out .hd").first.click()
    assert box.evaluate("b => b.scrollTop") == 0  # the line he clicked stays under his hand
    assert page.locator("#glimpse .out").first.inner_text() == "\n".join(f"  | line {i}" for i in range(40))
    more.append(["  | b 9", "  | b 10", "the newest word"])  # the polling brings more: the open block grows, a new one comes
    page.wait_for_selector("#glimpse .blk:has-text('the newest word')")
    next_look(page, "/stream")  # and a look with nothing new
    assert page.locator("#glimpse .tool").first.inner_text() == "> Bash\n>   command: cat a.py\n>   description: Read it"
    assert page.locator("#glimpse .out").first.inner_text() == "\n".join(f"  | line {i}" for i in range(40))
    assert page.locator("#glimpse .out").nth(1).inner_text() == "\n".join(f"  | b {i}" for i in range(11))
    assert page.locator("#glimpse .tool").nth(1).evaluate("e => e.textContent") == "> Read: /p/b.py"  # what he did not touch stays folded
    assert box.evaluate("b => b.scrollTop") == 0 and box.evaluate(gap) > 100  # he is reading up there: it did not follow
    box.evaluate("b => b.scrollTop = b.scrollHeight")  # back at the end: it follows again
    more.append(["the very last"])
    page.wait_for_selector("#glimpse .blk:has-text('the very last')")
    page.wait_for_function(f"(() => {{ const b = document.querySelector('#glimpse'); return b.scrollHeight - b.scrollTop - b.clientHeight < 2; }})()")


def test_a_fold_is_a_button_the_keyboard_opens_and_the_clicked_row_stays_put(page, server_url):
    feed(page, "zones-sample", ["Zones round 9", *(f"word {i}" for i in range(12)), "> Bash", ">   command: ls", ">   timeout: 5",
                               *(f"  | out {i}" for i in range(30)), *(f"word {i}" for i in range(40))])
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk:has-text('word 39')")
    tool, out = page.locator("#glimpse .tool .hd"), page.locator("#glimpse .out .hd")
    assert tool.evaluate("e => [e.tagName, e.type, e.getAttribute('aria-expanded')]") == ["BUTTON", "button", "false"]
    look = tool.evaluate("e => { const s = getComputedStyle(e); return [s.borderTopWidth, s.backgroundColor, s.textAlign, s.fontFamily === getComputedStyle(e.parentNode).fontFamily, e.offsetWidth === e.parentNode.clientWidth]; }")
    assert look == ["0px", "rgba(0, 0, 0, 0)", "start", True, True]  # none of a button's look
    tool.focus()
    page.keyboard.press("Enter")
    assert page.locator("#glimpse .tool").inner_text() == "> Bash\n>   command: ls\n>   timeout: 5" and tool.get_attribute("aria-expanded") == "true"
    assert page.evaluate("document.activeElement.className") == "hd"  # the keyboard stays on it
    page.keyboard.press("Enter")
    assert page.locator("#glimpse .tool").evaluate("e => e.textContent") == "> Bash: ls  + 1 line"
    # the "... more" row of a result sits under its first lines: opened, the row under the pointer is still under the pointer
    page.locator("#glimpse").evaluate("b => b.scrollTop = 150")
    top = lambda: out.evaluate("e => e.getBoundingClientRect().top")
    before = top()
    out.evaluate("e => e.click()")  # a plain click: playwright's own would scroll the row first
    assert out.get_attribute("aria-expanded") == "true" and abs(top() - before) < 1
    assert page.locator("#glimpse .out").inner_text() == "\n".join(f"  | out {i}" for i in range(30))
    out.evaluate("e => e.click()")
    assert out.get_attribute("aria-expanded") == "false" and abs(top() - before) < 1


def test_a_block_whose_first_line_left_the_page_is_shown_as_it_is(page, server_url):
    tool = ["> Write", ">   file_path: /p/a.py", ">   content: a = 1", *(f">     line {i}" for i in range(60))]
    more = feed(page, "zones-sample", [*(str(i) for i in range(19_950)), *tool, "the end"])  # 20,014 lines: the page drops the 14 oldest
    open_design(page, server_url, "zones-sample")
    page.click("#glimpse-btn")
    page.wait_for_selector("#glimpse .blk:has-text('the end')")
    assert page.locator("#glimpse .tool").evaluate("e => e.textContent") == "> Write: /p/a.py  + 61 lines"  # whole: one line names it
    more.append([str(i) for i in range(19_960)])  # now the page's oldest line falls inside the tool call
    page.wait_for_function("document.querySelector('#glimpse .tool').textContent.startsWith('>     line')")
    block = page.locator("#glimpse .tool")
    assert block.locator(".hd").count() == 0 and block.inner_text().split("\n")[-1] == ">     line 59" and block.inner_text().count("\n") < 60


# ---------- the top bar: three kinds of controls, one row ----------
TOGGLES = (("#log-box", "#log"), ("#changes-box", "#changes"), ("#glimpse-btn", "#glimpse"), ("#sessions-box", "#sessions"), ("#help", "#help-box"))
LONG_POINTS = [{"text": "Your comment 'I think this is bad' on 'a review you sent counts as your message': it is now a choice for you, not my decision.",
                "sub": ["I could not tell whether you object to a review being a turn at all, or to showing the raw text Claude received. So I laid three ways: a turn shown in a clean readable form, a turn shown as one line that opens, or not a turn at all."]},
               {"text": "3 decisions added in Turns view", "sub": ["A folded turn is one line", "An open turn shows your message first", "A comment opens its turn"]},
               {"text": "Mail moved out of Invitations into its own zone", "sub": []},
               {"text": "2 decisions removed with the rejected 'invite by link'", "sub": ["Link expiry", "Who may create a link"]}]


def test_no_control_of_the_bar_is_a_link_and_the_two_kinds_stand_apart(page, server_url):
    for design in ("zones-sample", "team-invitations", "tasks-sample", "done-sample", "failed-sample"):
        open_design(page, server_url, design)
        assert page.locator("#strip a").evaluate_all("els => els.map(e => e.id)") == ["home"]  # the logo, back to the designs
        assert page.locator("#strip summary").count() == 0
    open_design(page, server_url, "team-invitations")
    # what opens and closes is all toggles, each naming the panel it opens; what moves the design is none of them
    assert page.locator(".views > *").count() and page.locator(".views > :not(button.tog[aria-expanded][aria-controls])").count() == 0
    assert page.locator(".views > *").evaluate_all("els => els.every(e => document.getElementById(e.getAttribute('aria-controls')))")
    assert page.locator(".acts #accept, .acts #back").count() == 2 and page.locator(".acts [aria-expanded]").count() == 0
    acts, views = page.locator(".acts").bounding_box(), page.locator(".views").bounding_box()
    assert acts["x"] + acts["width"] <= views["x"]


def test_each_toggle_shows_that_it_is_open_and_closes_again(page, server_url):
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    lit = "e => getComputedStyle(e).backgroundColor"
    for toggle, panel in TOGGLES:
        assert page.get_attribute(toggle, "aria-expanded") == "false" and page.locator(panel).is_hidden()
        assert page.get_attribute(toggle, "aria-controls") == panel[1:]
        page.mouse.move(5, 500)  # away, so the look is not the hovered one
        shut = page.locator(toggle).evaluate(lit)
        page.click(toggle)
        assert page.get_attribute(toggle, "aria-expanded") == "true" and page.locator(panel).is_visible()
        page.mouse.move(5, 500)
        page.wait_for_function("([e, shut]) => getComputedStyle(e).backgroundColor !== shut", arg=[page.locator(toggle).element_handle(), shut])  # an open toggle is lit
        page.click(toggle)
        assert page.get_attribute(toggle, "aria-expanded") == "false" and page.locator(panel).is_hidden()
    page.click("#changes-box")
    page.keyboard.press("Escape")  # Escape closes the drawer too
    assert page.locator("#changes").is_hidden() and page.get_attribute("#changes-box", "aria-expanded") == "false"


def _one_row_and_nothing_cut(page):
    """The bar's row is one line inside the window, every control in it is big enough to hit, and no text in it is cut
    unless by design, with the whole text on hover."""
    width = page.viewport_size["width"]
    hit = page.locator("#strip .act, #strip .tog, #strip button.step").evaluate_all("els => els.filter(e => e.offsetWidth).map(e => e.getBoundingClientRect().height)")
    assert hit and min(hit) >= 24, hit  # the smallest target a pointer is asked to hit (WCAG 2.5.8)
    assert page.locator("#strip .row > *").evaluate_all("els => new Set(els.filter(e => e.offsetWidth).map(e => Math.round((e.getBoundingClientRect().top + e.getBoundingClientRect().bottom) / 2 / 6))).size") == 1
    box = page.locator(".views").bounding_box()
    assert box["x"] + box["width"] <= width and page.evaluate("document.documentElement.scrollWidth") <= width
    cut = page.locator("#strip .row *").evaluate_all(
        "els => els.filter(e => e.clientWidth && e.scrollWidth > e.clientWidth + 1 && !(getComputedStyle(e).textOverflow === 'ellipsis' && e.title.startsWith(e.textContent.trim().slice(0, 8)))).map(e => e.outerHTML.slice(0, 80))")
    assert cut == []


def test_the_bar_is_one_row_with_nothing_cut_in_every_state_at_both_widths(browser, server_url):
    long_title = "Team invitations by email, with roles, guests, expiry, reminders and an audit trail for the workspace owners"
    for width, height in ((1600, 1000), (1280, 800)):
        page = browser.new_page(viewport={"width": width, "height": height})
        for design in ("zones-sample", "team-invitations", "tasks-sample", "tasks-good", "done-sample", "failed-sample", "zones-failed", "tasks-failed", "map-first"):  # idle and failed, on every step
            open_design(page, server_url, design)
            _one_row_and_nothing_cut(page)
        page.route("**/designs/team-invitations/state*", lambda r: r.fulfill(json={**r.fetch().json(), "title": long_title}))
        page.route("**/designs/team-invitations/status*", lambda r: r.fulfill(json={**r.fetch().json(), "live_line": "Writing the decisions of Invitations: who may invite, and how an invitation ends"}))
        open_design(page, server_url, "team-invitations")
        assert page.get_attribute("#home + b", "title") == long_title  # shortened by design, whole on hover
        _one_row_and_nothing_cut(page)
        api_post(server_url, "/designs/team-invitations/steps/map/run")
        page.wait_for_selector("#stop")  # running
        page.wait_for_selector("#live:not(:empty)")
        _one_row_and_nothing_cut(page)
        assert page.locator("#live").bounding_box()["width"] > 100  # never a sliver of a word
        page.click("#stop")  # each part is short: the sample round arrives by itself after a few seconds
        page.wait_for_selector("#status:has-text('stopped')")
        _one_row_and_nothing_cut(page)
        page.click("#run")
        page.wait_for_selector("#stop")
        page.click("#strip button[data-step=zones]")  # looking at a passed step in the middle of the round
        page.wait_for_selector("#looking")
        _one_row_and_nothing_cut(page)
        page.click("#stop")  # the next width starts from a design with no round running
        page.wait_for_selector("#status:has-text('stopped')")
        page.unroute_all(behavior="ignoreErrors")
        page.close()


def test_the_faults_of_a_failed_round_are_seen_without_a_click(page, server_url):
    for design, n in (("failed-sample", 2), ("zones-failed", 1), ("tasks-failed", 1)):
        open_design(page, server_url, design)
        faults = page.locator("#faults li")
        faults.first.wait_for()
        assert faults.count() == n and all(faults.nth(i).is_visible() for i in range(faults.count()))
        assert design != "failed-sample" or "depends on db-cache" in page.inner_text("#faults")  # the round's own faults, in its words
        assert page.locator("#faults").evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")  # whole, not cut
        assert page.locator("#why-off").is_visible() and "failed" in page.inner_text("#status")
        assert page.locator("#drawer").is_hidden()  # nothing was opened for it


def test_a_failed_round_looked_at_from_a_passed_step_says_where_to_run_it_again(page, server_url):
    open_design(page, server_url, "tasks-failed")
    word = page.inner_text("#run")
    page.click("#strip button[data-step=zones]")
    page.wait_for_selector("#looking")
    assert page.locator("#run").count() == 0 and f"Return to Task breakdown and press {word}." in page.inner_text("#why-off")


def test_the_open_log_keeps_its_scroll_when_the_bar_is_drawn_again(page, server_url):
    lines = [{"at": f"2026-11-29T10:00:{i:02d}+00:00", "step": "map", "text": f"Map round {i} arrived"} for i in range(60)]
    page.route("**/designs/team-invitations/log*", lambda r: r.fulfill(json={"lines": lines}))
    open_design(page, server_url, "team-invitations")
    page.click("#log-box")
    page.evaluate("document.querySelector('#log').scrollTop = 70")
    page.evaluate("strip()")  # what a round that arrives, or a session that names itself, does
    assert page.locator("#log").is_visible() and page.evaluate("document.querySelector('#log').scrollTop") == 70


def test_a_double_click_sends_one_request_and_stop_stays_off_until_the_round_stops(page, server_url):
    open_design(page, server_url, "zones-sample")
    seen = calls(page)
    page.dblclick("#run")
    page.wait_for_selector("#stop")
    assert seen.count(("POST", "/designs/zones-sample/steps/zones/run")) == 1 and page.locator("#toast").count() == 0
    page.route("**/designs/zones-sample/status*", lambda r: r.fulfill(json={**r.fetch().json(), "state": "running"}))  # the round takes its time to stop
    page.click("#stop")
    page.wait_for_function("document.querySelector('#stop')?.disabled")
    page.evaluate("strip()")
    assert page.is_disabled("#stop")
    page.unroute_all(behavior="ignoreErrors")
    page.wait_for_selector("#stop", state="detached")
    open_design(page, server_url, "tasks-good")
    seen = calls(page)
    page.dblclick("#accept")
    page.wait_for_selector("#strip .step.now[data-step=done]")
    assert seen.count(("POST", "/designs/tasks-good/steps/tasks/accept")) == 1 and page.locator("#toast").count() == 0


# ---------- the panels float, the logo goes home, the bar is comfortable, a round brought back says so ----------
def _box(page, sel, frame=None):
    return (page.frame_locator(frame).locator(sel) if frame else page.locator(sel)).bounding_box()


def _apart(a, b):
    return a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]


def test_changes_log_and_sessions_float_over_the_map_and_move_nothing(browser, server_url):
    def long_points(route):  # a list of real length under a summary an old round made long
        body = route.fetch().json()
        if (body.get("content") or {}).get("report"):
            body["content"]["report"].update(points=LONG_POINTS * 3, summary="You rejected passwordless sign-in and asked for a shorter lifetime. " * 5)
        route.fulfill(json=body)
    for width, height in ((1600, 1000), (1280, 800)):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.route("**/designs/team-invitations/steps/map/rounds/*", long_points)
        open_design(page, server_url, "team-invitations")
        page.wait_for_selector("iframe#map")
        page.frame_locator("#map").locator("#ttl:not(:empty)").wait_for()
        still(page)
        bar, before = _box(page, "#strip"), _box(page, "iframe#map")
        assert before["y"] == bar["height"] and before["width"] == width and before["y"] + before["height"] == height
        page.click("#changes-box")
        still(page)
        assert _box(page, "iframe#map") == before and _box(page, "#strip") == bar, width  # nothing is pushed, nothing is made smaller
        ch = _box(page, "#changes")
        assert 340 <= ch["width"] <= 420 and ch["x"] < 30 and ch["y"] > bar["height"]  # a readable measure, not the window's width
        assert page.locator("#changes").evaluate("e => e.scrollHeight > e.clientHeight && getComputedStyle(e).overflowY === 'auto'")  # a long list scrolls inside it
        assert f"{len(LONG_POINTS) * 3} points" in page.inner_text("#changes h3").lower()
        whole = page.locator("#changes li").evaluate_all("els => els.map(e => e.scrollWidth <= e.clientWidth)")
        assert len(whole) == 3 * sum(1 + len(p["sub"]) for p in LONG_POINTS) and all(whole)  # every point and sub-point: a long one wraps, nothing is cut
        # it sits where the map has nothing of its own: clear of the title, the search, the three controls, the rounds and the key
        for sel in ("#ttl", "#q", "#tr", "#undo", "#save", "#rounds", "#pad", "#key"):
            box = _box(page, sel, "#map")
            assert box and _apart(ch, box), (width, sel)
        page.frame_locator("#map").locator("#ttl").click()  # working on the map leaves it open
        assert page.locator("#changes").is_visible()
        for toggle, panel in (("#log-box", "#log"), ("#sessions-box", "#sessions")):
            page.click(toggle)
            still(page)
            box = _box(page, panel)
            assert _box(page, "iframe#map") == before, (width, panel)
            assert 380 <= box["width"] <= 540 and box["x"] + box["width"] <= width and box["y"] >= bar["height"] and box["height"] < height * .7  # as tall as what it holds
            assert _apart(box, ch), (width, panel)  # never over the list he keeps open
            page.mouse.click(width / 2, 20)  # a click elsewhere shuts it; the list stays
            assert page.locator(panel).is_hidden() and page.locator("#changes").is_visible()
        page.click("#changes-x")  # its own x, its toggle, or Escape
        assert page.locator("#changes").is_hidden() and page.get_attribute("#changes-box", "aria-expanded") == "false"
        page.click("#changes-box")
        page.keyboard.press("Escape")
        assert page.locator("#changes").is_hidden()
        # with the terminal open the map starts lower, and so does the list: still under the map's title
        page.click("#glimpse-btn")
        page.click("#changes-box")
        still(page)
        m, ch, ttl = _box(page, "iframe#map"), _box(page, "#changes"), _box(page, "#ttl", "#map")
        assert m["y"] > before["y"] + 100 and ch["y"] >= ttl["y"] + ttl["height"] > m["y"]
        page.unroute_all(behavior="ignoreErrors")
        page.close()


def test_changes_on_the_zones_step_floats_over_the_map_side_and_never_over_the_table(browser, server_url):
    for width, height in ((1600, 1000), (1280, 800)):
        page = browser.new_page(viewport={"width": width, "height": height})
        open_design(page, server_url, "zones-rounds")
        page.wait_for_selector("#zmap")
        before = [_box(page, x) for x in (".panel.table", ".zmap", ".zhead")]
        page.click("#changes-box")
        still(page)
        assert [_box(page, x) for x in (".panel.table", ".zmap", ".zhead")] == before  # the screen keeps its place
        ch, table, zmap = _box(page, "#changes"), before[0], before[1]
        assert _apart(ch, table) and _apart(ch, before[2]) and ch["x"] >= zmap["x"] and ch["x"] + ch["width"] <= zmap["x"] + zmap["width"] and ch["y"] >= zmap["y"]
        assert page.locator("#changes").evaluate("e => e.scrollHeight <= e.clientHeight")  # three points: whole, no scroll
        page.close()


def test_the_logo_goes_to_the_opening_page_and_not_to_the_project(page, server_url):
    open_design(page, server_url, "team-invitations")
    assert page.get_attribute("#home", "href") == "/app/"
    page.click("#home")
    page.wait_for_selector(".first")
    assert page.url == f"{server_url}/app/" and page.locator("#found").inner_text() == ""  # no project is opened
    assert page.input_value("#folder") == ""
    assert page.locator("#recent .recent").first.get_attribute("title") == PROJECT  # the project he came from is one click away


def test_a_round_brought_back_says_whose_changes_its_list_holds(page, server_url):
    # the zones step: round 2 brought back is round 4, and carries round 2's list
    open_design(page, server_url, "zones-rounds")
    page.wait_for_selector("#zmap")
    page.click("#changes-box")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 3: what changed" and page.locator("#brought").count() == 0
    page.click("#zrounds .stop[data-round='2']")
    page.click("#zrestore")
    page.click("#ask-yes")
    page.wait_for_selector("#zrounds .stop[data-round='4']")
    page.wait_for_selector("#brought")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 4 is round 2 brought back"
    assert page.inner_text("#brought") == "These were round 2's changes."
    assert page.locator("#changes > ul > li").first.locator("b").first.inner_text() == "Split 'Site' in two, as you asked"  # round 2's own first point
    assert page.inner_text("#changes .lead").startswith("Five zones now")  # and its summary line, as before
    shot(page, "brought-back-zones")

    def restored(route):  # the map step: the same words, from the map file's restored_from
        body = route.fetch().json()
        if body.get("round") == 4:
            body["content"]["restored_from"] = {"round": 2, "note": ""}
        route.fulfill(json=body)
    page.route("**/designs/team-invitations/steps/map/rounds/*", restored)
    open_design(page, server_url, "team-invitations")
    page.wait_for_selector("iframe#map")
    page.click("#changes-box")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 4 is round 2 brought back" and "6 points" in page.inner_text("#changes h3").lower()
    assert page.inner_text("#brought") == "These were round 2's changes." and page.locator("#changes .lead").is_visible()

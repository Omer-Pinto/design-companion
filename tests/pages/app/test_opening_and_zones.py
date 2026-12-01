"""The opening page (the folder picker, the folders opened lately, the design rows), the zones on the map, the toast."""
import json
import os
import urllib.request
from urllib.parse import quote

import pytest

PROJECT = "/tmp"


@pytest.fixture
def disk(tmp_path):
    """A small disk to browse: a project with a folder inside, a hidden folder, an empty one and one that cannot be read."""
    for name in ("proj/inner", ".hidden", "empty", "locked"):
        (tmp_path / name).mkdir(parents=True)
    os.chmod(tmp_path / "locked", 0)
    yield tmp_path.resolve()
    os.chmod(tmp_path / "locked", 0o755)


def pick_at(page, server_url, folder):
    """The picker opens on the folder it showed last, which the browser keeps."""
    page.goto(f"{server_url}/app/")
    page.evaluate("p => localStorage.setItem('dc-folder', JSON.stringify(p))", str(folder))
    page.click("#pick")
    page.wait_for_selector("#pick-list button:has-text('proj')")


def names(page):
    return page.locator("#pick-list button").all_inner_texts()


def test_pick_browses_folders_and_choose_opens_the_project(page, server_url, disk):
    pick_at(page, server_url, disk)
    assert names(page) == [".. (up)", "empty", "locked", "proj"] and page.inner_text("#pick-path") == str(disk)
    page.check("#pick-hidden")
    assert ".hidden" in names(page)
    page.click("#pick-list button:has-text('proj')")
    page.wait_for_selector("#pick-list button:has-text('inner')")
    assert page.inner_text("#pick-path") == str(disk / "proj")
    page.click("#pick-list button.up")
    page.wait_for_selector("#pick-list button:has-text('locked')")
    page.click("#pick-list button:has-text('proj')")
    page.wait_for_selector("#pick-list button:has-text('inner')")
    page.click("#choose")
    page.wait_for_selector("#found a.design")  # the project opened at once
    assert page.input_value("#folder") == str(disk / "proj") and page.locator("#picker").count() == 0
    assert f"project={quote(str(disk / 'proj'), safe='')}" in page.url  # the address can be kept as a bookmark


def test_the_picker_says_an_empty_folder_and_one_it_cannot_read(page, server_url, disk):
    pick_at(page, server_url, disk)
    page.click("#pick-list button:has-text('locked')")
    page.wait_for_selector("#pick-note:has-text('this folder cannot be read')")
    assert page.inner_text("#pick-path") == str(disk) and "proj" in names(page)  # it stays on the folder it showed
    page.click("#pick-list button:has-text('empty')")
    page.wait_for_selector("#pick-list:has-text('this folder is empty')")
    assert page.inner_text("#pick-note") == ""


def test_the_picker_starts_at_home_when_the_last_folder_is_gone(page, server_url, disk):
    page.goto(f"{server_url}/app/")
    page.evaluate("p => localStorage.setItem('dc-folder', JSON.stringify(p))", str(disk / "gone"))
    page.click("#pick")
    page.wait_for_function("p => document.querySelector('#pick-path').textContent === p", arg=os.path.realpath(os.path.expanduser("~")))


def test_escape_closes_the_picker_and_the_typed_path_stays(page, server_url):
    page.goto(f"{server_url}/app/")
    page.fill("#folder", "/typed/by/hand")
    page.click("#pick")
    page.wait_for_selector("#picker[open]")
    page.keyboard.press("Escape")
    page.wait_for_selector("#picker", state="detached")
    assert page.input_value("#folder") == "/typed/by/hand" and page.evaluate("document.activeElement.id") == "pick"
    page.click("#pick")
    page.mouse.click(5, 5)  # the backdrop
    page.wait_for_selector("#picker", state="detached")


def test_a_folder_opened_before_is_offered_and_opens_in_one_click(page, server_url):
    page.goto(f"{server_url}/app/")
    assert page.locator(".recent").count() == 0
    page.fill("#folder", PROJECT + "/")
    page.click("#open")
    page.wait_for_selector("#found a.design")
    page.goto(f"{server_url}/app/")
    assert page.locator(".recent b").all_inner_texts() == ["tmp"] and page.locator(".recent span").all_inner_texts() == ["/tmp"]
    page.click(".recent")
    page.wait_for_selector("#found a.design")
    assert page.input_value("#folder") == PROJECT


def test_a_design_row_says_its_step_and_opens_the_design(page, server_url):
    urllib.request.urlopen(urllib.request.Request(f"{server_url}/api/designs/zones-failed/steps/zones/run?project=%2Ftmp", method="POST"))
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.wait_for_selector("#found a.design")
    assert "Step 2 of 4: Choosing the zones" in page.inner_text("a.design:has-text('Zones sample')")
    assert page.inner_text("a.design:has-text('Done sample') .says") == "Done"
    assert "A round is running" in page.inner_text("a.design:has-text('Zones failed')")
    assert page.locator("a.design .live").count() == 1
    page.click("a.design:has-text('Zones sample') .says")  # the whole row is the link
    page.wait_for_selector("#strip:not([hidden])")
    assert "design=zones-sample" in page.url


def designs(server_url):
    return [d["id"] for d in json.load(urllib.request.urlopen(f"{server_url}/api/designs?project=%2Ftmp"))["designs"]]


def test_the_trash_asks_and_keep_or_escape_or_a_click_beside_change_nothing(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.wait_for_selector("#found a.design")
    rows, before = page.locator("a.design").count(), designs(server_url)
    trash = page.get_by_role("button", name="Delete Zones sample")
    trash.click()
    assert page.inner_text("#ask h2") == "Delete Zones sample?"
    assert page.inner_text("#ask p") == "Its zones, map, task breakdown and log are removed from this project's folder. This cannot be undone."
    assert page.locator("#ask button").all_inner_texts() == ["Keep", "Delete"]
    assert "design=" not in page.url and page.locator("#strip").is_hidden()  # the trash does not open the design
    page.click("#ask-no")
    page.wait_for_selector("#ask", state="detached")
    trash.click()
    page.keyboard.press("Escape")
    page.wait_for_selector("#ask", state="detached")
    trash.click()
    page.mouse.click(20, 20)  # beside the question
    page.wait_for_selector("#ask", state="detached")
    assert page.locator("a.design").count() == rows and designs(server_url) == before and "design=" not in page.url


def test_delete_removes_the_row_and_the_name_is_free_again(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.wait_for_selector("#found a.design")
    rows = page.locator("a.design").count()
    page.get_by_role("button", name="Delete Zones sample").click()
    page.click("#ask-yes")
    page.wait_for_function("n => document.querySelectorAll('a.design').length === n", arg=rows - 1)
    assert page.locator("a.design:has-text('Zones sample')").count() == 0 and "zones-sample" not in designs(server_url)
    assert "design=" not in page.url and page.locator("#toast").count() == 0
    page.fill("#name", "Zones sample")  # start it anew, under the same name
    page.click("#start")
    page.wait_for_selector("#strip:not([hidden])")
    assert "design=zones-sample" in page.url and "zones-sample" in designs(server_url)


def test_the_trash_of_a_design_with_a_running_round_is_off_and_says_why(page, server_url):
    urllib.request.urlopen(urllib.request.Request(f"{server_url}/api/designs/tasks-sample/steps/tasks/run?project=%2Ftmp", method="POST"))
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.wait_for_selector("#found a.design")
    trash = page.get_by_role("button", name="Delete Tasks sample")
    assert trash.is_disabled() and "stop it first" in trash.get_attribute("title")
    assert page.get_by_role("button", name="Delete Zones sample").is_enabled()


def test_a_name_that_is_taken_is_said_beside_the_form(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.click("#start")
    assert page.inner_text("#start-err") == "Give the design a name."
    page.fill("#name", "Zones sample")
    page.click("#start")
    page.wait_for_selector("#start-err:has-text('It was not started')")
    assert "design=" not in page.url


def test_add_zone_reveals_the_fields_and_adding_saves_as_before(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#add-zone")
    assert not page.is_visible("#new-title") and not page.is_visible("#add")
    page.click("#add-zone")
    assert page.evaluate("document.activeElement.id") == "new-title" and not page.is_visible("#add-zone")
    page.fill("#new-title", "Billing")
    page.fill("#new-summary", "Who pays")
    page.keyboard.press("Enter")
    page.wait_for_selector("tr[data-zone=billing]")
    assert page.is_visible("#new-title") and page.input_value("#new-title") == ""  # open for the next one
    page.wait_for_timeout(300)
    saved = json.load(urllib.request.urlopen(f"{server_url}/api/designs/zones-sample/steps/zones/changes?project=%2Ftmp"))
    assert saved["new_zones"] == [{"id": "billing", "title": "Billing", "summary": "Who pays"}]
    page.click("#add-close")
    assert not page.is_visible("#new-title") and page.is_visible("#add-zone")


def test_the_zones_are_on_the_map_too_and_the_map_sends_nothing(page, server_url):
    sent = []
    page.on("request", lambda r: sent.append((r.method, r.url)) if r.method != "GET" and "/map/" in r.frame.url else None)
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("iframe#zmap")
    assert "round=1" in page.get_attribute("#zmap", "src")
    frame = page.frame_locator("#zmap")
    frame.locator("#scene[aria-label*='as planets']").wait_for()
    zones = [r.inner_text() for r in page.locator("tr[data-zone] .t").all()]
    assert frame.locator("#scene").get_attribute("aria-label") == "The zones of round 1 as planets: " + ", ".join(zones) and len(zones) == 5
    for sel in ("#save", "#undo", "#rounds", "#pad", "#slack", "#q", "#old", "#keyb", "#ttl"):  # nothing to mark, send or bring back
        assert not frame.locator(sel).is_visible(), sel
    box = page.locator("#zmap").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)  # the sun
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.keyboard.press("Meta+z")
    # a new round draws it again
    page.click("#run")
    page.wait_for_selector("#stop")
    page.wait_for_selector("#strip:not([data-state=idle])", state="detached", timeout=8000)
    page.wait_for_function("document.querySelector('#zmap').src.includes('round=2')")
    page.frame_locator("#zmap").locator("#scene[aria-label*='round 2 as planets']").wait_for()
    assert sent == []


def test_before_the_first_round_the_map_place_is_a_calm_empty_state(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.fill("#name", "No zones yet")
    page.click("#start")
    page.click("#basic")
    page.wait_for_selector("#zmap-none")
    assert "No zones yet" in page.inner_text("#zmap-none") and page.locator("#zmap").count() == 0
    assert page.is_visible("#no-zones")


def test_a_passed_zones_step_shows_the_map_and_no_controls(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=team-invitations")
    page.wait_for_selector("iframe#map")
    page.click(".step[data-step=zones]")
    page.wait_for_selector("iframe#zmap")
    page.frame_locator("#zmap").locator("#scene[aria-label*='as planets']").wait_for()
    assert page.locator("tr[data-zone]").count() == 5
    assert page.locator("#add-zone, #comments, .edit, .delete").count() == 0


def test_the_toast_goes_away_by_itself_and_by_its_x(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#run")
    page.route("**/designs/zones-sample/steps/zones/run*", lambda route: route.abort())
    page.click("#run")
    page.wait_for_selector("#toast:has-text('The server was not reached')")
    page.click("#toast .x")
    assert page.locator("#toast").count() == 0
    page.click("#run")
    page.wait_for_selector("#toast")
    page.wait_for_selector("#toast", state="detached", timeout=10000)


def test_two_quick_clicks_in_the_picker_show_the_folder_clicked_last(page, server_url, disk):
    pick_at(page, server_url, disk)
    held = []
    page.route("**/api/browse?path=*empty", lambda route: held.append(route))  # the first answer comes last
    page.click("#pick-list button:has-text('empty')")
    page.click("#pick-list button:has-text('proj')")
    page.wait_for_selector("#pick-list button:has-text('inner')")
    held[0].continue_()
    page.wait_for_timeout(400)
    assert page.inner_text("#pick-path") == str(disk / "proj") and "inner" in names(page)


def test_the_picker_says_when_the_server_does_not_answer_well(page, server_url, disk):
    pick_at(page, server_url, disk)
    page.route("**/api/browse?path=*proj", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    page.click("#pick-list button:has-text('proj')")
    page.wait_for_selector("#pick-note:has-text('the server did not answer')")
    assert page.inner_text("#pick-path") == str(disk)


def test_opening_twice_at_once_draws_the_project_once(page, server_url):
    page.goto(f"{server_url}/app/")
    page.fill("#folder", PROJECT)
    page.evaluate("for (let i = 0; i < 3; i++) document.getElementById('open').click()")
    page.wait_for_selector("#found a.design")
    page.wait_for_timeout(500)
    assert page.locator("#name").count() == 1 and page.locator("#found section").count() == 2


def test_a_server_that_does_not_answer_on_the_opening_page_is_said(page, server_url):
    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.goto(f"{server_url}/app/")
    page.route("**/api/designs?*", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    page.fill("#folder", PROJECT)
    page.click("#open")
    page.wait_for_selector("#found .bad:has-text('The server did not answer')")
    assert errors == []


def test_a_recent_folder_that_is_gone_is_said_and_no_longer_offered(page, server_url):
    page.goto(f"{server_url}/app/")
    page.evaluate("localStorage.setItem('dc-recent', JSON.stringify(['/gone/for/good', '/tmp']))")
    page.reload()
    page.click(".recent:has-text('good')")
    page.wait_for_selector("#found .bad:has-text('does not exist')")
    assert page.locator(".recent span").all_inner_texts() == ["/tmp"]


def test_what_is_typed_and_not_saved_survives_a_redraw_of_the_zones_screen(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#add-zone")
    held = []
    page.route("**/designs/zones-sample/steps/zones/changes*", lambda route: held.append(route) if route.request.method == "PUT" else route.continue_())  # a save that is slow
    page.click("#add-zone")
    page.fill("#new-title", "Half typed")
    page.fill("#comments", "do not lose me")
    page.click(".step[data-step=idea]")  # another screen, and back: the zones screen is drawn again, from what the server has
    page.click("#look-back")
    page.wait_for_selector("tr[data-zone]")
    assert page.input_value("#comments") == "do not lose me"
    assert page.is_visible("#new-title") and page.input_value("#new-title") == "Half typed"
    page.unroute("**/designs/zones-sample/steps/zones/changes*")  # the held saves go on
    page.wait_for_timeout(400)
    saved = json.load(urllib.request.urlopen(f"{server_url}/api/designs/zones-sample/steps/zones/changes?project=%2Ftmp"))
    assert saved["comment"] == "do not lose me"


def test_a_click_that_fails_leaves_the_screen_as_it_is(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#comments")
    page.evaluate("document.getElementById('comments').dataset.mine = '1'")
    page.route("**/designs/zones-sample/steps/zones/run*", lambda route: route.abort())
    page.click("#run")
    page.wait_for_selector("#toast")
    page.wait_for_timeout(800)
    assert page.get_attribute("#comments", "data-mine") == "1"  # the same box: nothing was drawn again under his hands


def test_a_comment_typed_on_the_task_breakdown_survives_a_redraw(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=tasks-sample")
    page.wait_for_selector("#comments")
    page.route("**/designs/tasks-sample/steps/tasks/changes*", lambda route: route.abort() if route.request.method == "PUT" else route.continue_())  # the save fails
    page.fill("#comments", "keep T4 after T2")
    page.click(".step[data-step=idea]")
    page.click("#look-back")
    page.wait_for_selector("#verdict")
    assert page.input_value("#comments") == "keep T4 after T2"


def test_a_comment_typed_before_back_does_not_come_back_with_the_step(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=team-invitations")
    page.wait_for_selector("iframe#map")
    page.click("#accept")
    page.wait_for_selector("#comments")  # the task breakdown, no round yet
    page.fill("#comments", "from before Back")
    page.click("#back")
    page.click("#back-yes")
    page.wait_for_selector("iframe#map")
    page.click("#accept")
    page.wait_for_selector("#comments")
    page.wait_for_timeout(500)
    assert page.input_value("#comments") == ""
    saved = json.load(urllib.request.urlopen(f"{server_url}/api/designs/team-invitations/steps/tasks/changes?project=%2Ftmp"))
    assert saved["comment"] == ""


def test_a_round_that_fails_at_once_does_not_bring_the_sent_comment_back(page, server_url):
    at = f"{server_url}/api/designs/zones-sample"
    status = json.load(urllib.request.urlopen(f"{at}/status?project=%2Ftmp"))
    empty = json.load(urllib.request.urlopen(f"{at}/steps/zones/changes?project=%2Ftmp"))
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#comments")
    page.fill("#comments", "sent with the round")
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    # the round fails before the page ever sees it running, and the server has emptied the changes it sent
    page.route("**/designs/zones-sample/steps/zones/run*", lambda route: route.fulfill(json={**status, "state": "failed", "faults": ["zones.2: a zone has no title"]}))
    page.click("#run")
    page.route("**/designs/zones-sample/status*", lambda route: route.fulfill(json={**status, "state": "failed", "faults": ["zones.2: a zone has no title"]}))
    page.route("**/designs/zones-sample/steps/zones/changes*", lambda route: route.fulfill(json=empty))
    page.wait_for_selector("#why-off")
    page.wait_for_timeout(500)
    assert page.input_value("#comments") == "" and page.is_disabled("#comments")
    assert len(puts) == 1 and page.locator("#toast").count() == 0  # the one save of the blur, before the round; nothing after

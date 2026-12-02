"""The opening page (the folder picker, the folders opened lately, the design rows), the zones on the map, the toast."""
import json
import os
import time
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


def until(get, enough=bool, wait=5.0):
    """What `get` answers, once `enough` says it holds what was just done (a save takes a moment)."""
    end = time.monotonic() + wait
    while True:
        got = get()
        if enough(got) or time.monotonic() > end:
            return got
        time.sleep(0.05)


def drawn(page):
    page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def next_look(page):
    """Waits for the page's next look at the server (about once a second) and the frame drawn after it."""
    with page.expect_response(lambda r: "/status" in r.url and "/api/" in r.url, timeout=5000):
        pass
    drawn(page)


def changes(server_url, design):
    return json.load(urllib.request.urlopen(f"{server_url}/api/designs/{design}/steps/zones/changes?project=%2Ftmp"))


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
    page.wait_for_selector("#pick-note:has-text('This folder cannot be opened.')")
    assert page.inner_text("#pick-path") == str(disk) and "proj" in names(page)  # it stays on the folder it showed
    page.click("#pick-list button:has-text('empty')")
    page.wait_for_selector("#pick-list:has-text('No folders here.')")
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
    assert page.inner_text("#ask p") == "Its zones, map and task breakdown are removed from the project's folder. This cannot be undone."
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
    assert trash.is_disabled() and "Stop it first" in trash.get_attribute("title")
    assert page.get_by_role("button", name="Delete Zones sample").is_enabled()


def test_a_name_that_is_taken_is_said_beside_the_form(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp")
    page.click("#start")
    assert page.inner_text("#start-err") == "Give the design a name."
    page.fill("#name", "Zones sample")
    page.click("#start")
    page.wait_for_selector("#start-err:has-text('A design with this name already exists')")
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
    saved = until(lambda: changes(server_url, "zones-sample"), lambda c: c.get("new_zones"))
    assert saved["new_zones"] == [{"id": "billing", "title": "Billing", "summary": "Who pays"}]
    page.click("#add-close")
    assert not page.is_visible("#new-title") and page.is_visible("#add-zone")


@pytest.mark.quick_rounds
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


def test_the_toast_goes_away_by_itself_and_by_its_x(page, server_url):
    page.clock.install()  # the page's own clock: its seven seconds are run on, not waited for
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#run")
    page.route("**/designs/zones-sample/steps/zones/run*", lambda route: route.abort())
    page.click("#run")
    page.wait_for_selector("#toast:has-text('The server cannot be reached')")
    page.click("#toast .x")
    assert page.locator("#toast").count() == 0
    page.click("#run")
    page.wait_for_selector("#toast")
    page.clock.run_for(6000)
    assert page.locator("#toast").count() == 1  # still there before its time
    page.clock.run_for(2000)
    page.wait_for_selector("#toast", state="detached")


def test_two_quick_clicks_in_the_picker_show_the_folder_clicked_last(page, server_url, disk):
    pick_at(page, server_url, disk)
    held = []
    page.route("**/api/browse?path=*empty", lambda route: held.append(route))  # the first answer comes last
    page.click("#pick-list button:has-text('empty')")
    page.click("#pick-list button:has-text('proj')")
    page.wait_for_selector("#pick-list button:has-text('inner')")
    with page.expect_event("requestfinished"):
        held[0].continue_()  # the late answer arrives
    drawn(page)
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
    asked, answered = [], []
    page.on("request", lambda r: "/api/" in r.url and asked.append(r))
    page.on("requestfinished", lambda r: "/api/" in r.url and answered.append(r))
    page.evaluate("for (let i = 0; i < 3; i++) document.getElementById('open').click()")
    page.wait_for_selector("#found a.design")
    until(lambda: len(answered) == len(asked), wait=5)  # every answer is in, however many calls were made
    drawn(page)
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
    saved = until(lambda: changes(server_url, "zones-sample"), lambda c: c.get("comment"))
    assert saved["comment"] == "do not lose me"


def test_a_click_that_fails_leaves_the_screen_as_it_is(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")
    page.wait_for_selector("#comments")
    page.evaluate("document.getElementById('comments').dataset.mine = '1'")
    page.route("**/designs/zones-sample/steps/zones/run*", lambda route: route.abort())
    page.click("#run")
    page.wait_for_selector("#toast")
    next_look(page)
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
    next_look(page)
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
    next_look(page)
    assert page.input_value("#comments") == "" and page.is_disabled("#comments")
    assert len(puts) == 1 and page.locator("#toast").count() == 0  # the one save of the blur, before the round; nothing after


# ---------- the rounds of the zones step: the strip, an older round, bring it back, what the agent did ----------
ROUNDS = "/app/?project=%2Ftmp&design=zones-rounds"  # three zones rounds; the later two carry their list of changes
ROUND_1 = ["Transcript reader", "Scratch commands", "Site", "Review text"]
ROUND_3 = ["Transcript reader", "/scratch commands and command line", "Local site", "Review page", "Review text sent to Claude"]


def zones_on(page, server_url, n=3, at=ROUNDS):
    page.goto(server_url + at)
    page.wait_for_selector("iframe#zmap")
    planets(page, n)


def planets(page, n):
    page.wait_for_function("n => document.querySelector('#zmap')?.src.endsWith('round=' + n)", arg=n)
    page.frame_locator("#zmap").locator(f"#scene[aria-label*='round {n} as planets']").wait_for()


def zone_names(page):
    return [r.inner_text() for r in page.locator("tr[data-zone] .t").all()]


def test_the_zones_screen_has_the_strip_of_its_rounds_with_the_latest_marked(page, server_url):
    zones_on(page, server_url)
    assert page.locator("#zrounds .stop b").all_inner_texts() == ["1", "2", "3"]
    assert page.locator("#zrounds .stop[aria-current=true]").inner_text().split() == ["3", "latest"]
    assert page.get_attribute("#zrounds .stop[data-round='3']", "aria-label") == "Round 3, as it arrived, the latest"
    assert zone_names(page) == ROUND_3 and page.locator("#zold").count() == 0
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-sample")  # one round: the strip is there, with nothing to go to
    page.wait_for_selector("iframe#zmap")
    assert page.locator("#zrounds .stop b").all_inner_texts() == ["1"]


@pytest.mark.quick_rounds
def test_changes_on_the_zones_step_is_the_agents_list_with_its_unread_mark_and_its_summary_on_top(page, server_url):
    zones_on(page, server_url)
    assert "unread" in page.get_attribute("#changes-box", "class") and page.is_hidden("#changes")  # it never opens by itself
    page.click("#changes-box")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 3: what changed"
    assert page.inner_text("#changes .lead") == "Five zones, as in the last round. The two site zones stay apart; your edits are in as you wrote them."
    assert page.locator("#changes > ul > li > b").all_inner_texts() == [
        "Kept 'Local site' and 'Review page' apart", "Kept your 2 edits as you wrote them", "No zone added for the settings file: it holds one number"]
    assert page.locator("#changes > ul > li").first.locator("li").all_inner_texts() == ["One is the server, the other the page in the browser", "Say 'merge them' and I will"]
    assert "unread" not in page.get_attribute("#changes-box", "class")
    assert page.evaluate("document.querySelector('#changes .lead').compareDocumentPosition(document.querySelector('#changes ul')) & 4") == 4  # the summary leads
    page.reload()
    page.wait_for_selector("#changes-box")
    assert "unread" not in page.get_attribute("#changes-box", "class")  # read once, on this browser
    page.click("#run")  # a new round arrives: unread again
    page.wait_for_selector("#stop")
    page.wait_for_selector("#zrounds .stop[data-round='4']", timeout=8000)
    assert "unread" in page.get_attribute("#changes-box", "class")


def test_the_first_zones_round_has_no_changes_toggle_and_says_its_few_words_on_the_screen(page, server_url):
    zones_on(page, server_url, 1, "/app/?project=%2Ftmp&design=zones-sample")
    assert page.locator("#changes-box").count() == 0 and page.inner_text("#zsays") == "Five zones proposed."
    zones_on(page, server_url)
    assert page.locator("#zsays").count() == 0  # a round with a list says them in Changes


def test_the_summary_of_a_map_round_leads_its_changes_too(page, server_url):
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=team-invitations")
    page.wait_for_selector("iframe#map")
    page.click("#changes-box")
    summary = json.load(urllib.request.urlopen(f"{server_url}/api/designs/team-invitations/steps/map/rounds/4?project=%2Ftmp"))["content"]["report"]["summary"]
    assert summary and page.inner_text("#changes .lead") == summary


def test_an_older_zones_round_shows_in_the_table_and_on_the_map_and_nothing_is_sent(page, server_url):
    zones_on(page, server_url)
    page.fill("#comments", "typed on the latest")
    page.locator("#comments").blur()
    until(lambda: changes(server_url, "zones-rounds"), lambda c: c.get("comment"))
    sent = []
    page.on("request", lambda r: sent.append((r.method, r.url)) if r.method != "GET" else None)
    page.click("#zrounds .stop[data-round='1']")
    page.wait_for_selector("#zold")
    planets(page, 1)  # the map is that round
    assert zone_names(page) == ROUND_1  # and so is the table
    assert page.inner_text("#zold > span:first-child") == "Round 1 as it arrived"
    assert page.locator("#zold button").all_inner_texts() == ["Back to the latest", "Bring it back"]
    assert page.locator("#add-zone, #add-box, #comments, .edit, .delete, .zones input, .zones textarea").count() == 0
    assert page.locator("#zrounds .stop[aria-current=true] b").inner_text() == "1" and page.inner_text(".zmap .under") == "ROUND 1, AS IT ARRIVED"
    assert page.locator("#changes-box").count() == 0  # round 1 has no list
    assert page.is_visible("#run") and page.is_visible("#accept")  # the bar still speaks of the latest
    page.click("#zrounds .stop[data-round='2']")
    planets(page, 2)
    assert "unread" not in page.get_attribute("#changes-box", "class")  # only a round that just arrived is marked
    page.click("#changes-box")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 2: what changed"
    assert page.locator("#changes > ul > li > b").first.inner_text() == "Split 'Site' in two, as you asked"
    page.click("#zlatest")
    page.wait_for_selector("#comments")
    planets(page, 3)
    assert zone_names(page) == ROUND_3 and page.locator("#zold").count() == 0 and page.locator(".edit").count() == 5
    assert page.input_value("#comments") == "typed on the latest"  # looking back lost nothing
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 3: what changed"
    page.click("#zrounds .stop[data-round='2']")
    page.click("#zrounds .stop[data-round='3']")  # the latest's own number brings back too
    page.wait_for_selector("#comments")
    assert sent == []


def test_bring_it_back_asks_first_and_makes_the_old_zones_the_latest_round(page, server_url):
    at = f"{server_url}/api/designs/zones-rounds"
    zones_on(page, server_url)
    page.fill("#comments", "not sent")
    page.locator("#comments").blur()
    page.click("#zrounds .stop[data-round='1']")
    page.click("#zrestore")
    assert page.inner_text("#ask h2") == "Bring round 1 back?"
    assert page.inner_text("#ask p") == "Round 1's zones become round 4, the new latest. Your unsent edits on round 3 are dropped; round 3 itself stays."
    assert page.locator("#ask button").all_inner_texts() == ["Stay on round 3", "Bring it back"]
    page.click("#ask-no")
    page.wait_for_selector("#ask", state="detached")
    assert json.load(urllib.request.urlopen(f"{at}/state?project=%2Ftmp"))["steps"]["zones"]["rounds"] == [1, 2, 3] and page.is_visible("#zold")
    assert page.inner_text("#zold .muted") == "To read only. Run and Accept work on round 3, the latest."
    # the server refuses (a round started in another tab): he is told, and stays on the round he was reading
    page.route("**/steps/zones/rounds/1/restore*", lambda route: route.fulfill(status=409, json={"error": "A round is running. Stop it first, or wait for it."}))
    page.click("#zrestore")
    page.click("#ask-yes")
    page.wait_for_selector("#toast:has-text('A round is running')")
    next_look(page)
    assert page.is_visible("#zold") and zone_names(page) == ROUND_1 and page.locator("#zrounds .stop b").all_inner_texts() == ["1", "2", "3"]
    page.unroute("**/steps/zones/rounds/1/restore*")
    page.click("#toast .x")
    page.click("#zrestore")
    page.click("#ask-yes")
    page.wait_for_selector("#zrounds .stop[data-round='4']")
    planets(page, 4)
    assert page.locator("#zrounds .stop[aria-current=true]").inner_text().split() == ["4", "latest"] and page.locator("#zold").count() == 0
    assert zone_names(page) == ROUND_1 and page.locator(".edit").count() == 4 and page.input_value("#comments") == ""
    r4 = json.load(urllib.request.urlopen(f"{at}/steps/zones/rounds/4?project=%2Ftmp"))["content"]
    assert r4["restored_from"] == {"round": 1, "note": ""} and [z["title"] for z in r4["zones"]] == ROUND_1
    saved = json.load(urllib.request.urlopen(f"{at}/steps/zones/changes?project=%2Ftmp"))
    assert saved["round"] == 4 and not saved.get("comment")  # the unsent comment was dropped
    page.fill("#comments", "on the round brought back")  # and the table works on round 4
    page.locator("#comments").blur()
    assert until(lambda: changes(server_url, "zones-rounds"), lambda c: c.get("comment"))["comment"] == "on the round brought back"
    assert page.locator("#toast").count() == 0


def test_while_a_round_runs_an_older_round_can_be_looked_at_but_not_brought_back(page, server_url):
    zones_on(page, server_url)
    page.click("#run")
    page.wait_for_selector("#stop")
    page.click("#zrounds .stop[data-round='2']")
    page.wait_for_selector("#zold")
    planets(page, 2)
    assert page.is_disabled("#zrestore") and "runs" in page.get_attribute("#zrestore", "title") and page.is_enabled("#zlatest")
    assert page.is_visible("#stop") and len(zone_names(page)) == 5
    # after a failed round too: the strip reads, Bring it back is off
    status = json.load(urllib.request.urlopen(f"{server_url}/api/designs/zones-rounds/status?project=%2Ftmp"))
    page.route("**/designs/zones-rounds/status*", lambda route: route.fulfill(json={**status, "state": "failed", "faults": ["zones.2: a zone has no title"]}))
    page.wait_for_selector("#why-off", timeout=8000)
    page.click("#zrounds .stop[data-round='1']")
    planets(page, 1)
    assert page.is_disabled("#zrestore") and "failed" in page.get_attribute("#zrestore", "title") and zone_names(page) == ROUND_1


def test_the_zones_looked_at_from_a_later_step_show_table_and_map_and_their_rounds_to_read_only(page, server_url):
    sent = []
    page.on("request", lambda r: sent.append((r.method, r.url)) if r.method != "GET" else None)
    page.goto(f"{server_url}/app/?project=%2Ftmp&design=zones-passed")
    page.wait_for_selector("iframe#map")
    page.click(".step[data-step=zones]")
    planets(page, 3)
    assert zone_names(page) == ROUND_3 and page.is_visible("#looking")
    assert page.locator("#add-zone, #comments, .edit, .delete").count() == 0  # the latest round too: to read only
    page.click("#changes-box")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 3: what changed"  # the zones' list, not the map's
    page.click("#zrounds .stop[data-round='1']")
    planets(page, 1)
    assert zone_names(page) == ROUND_1 and page.is_visible("#zlatest")
    assert page.locator("#zrestore, #add-zone, #comments, .edit, .delete").count() == 0
    page.click("#look-back")
    page.wait_for_selector("#zmap", state="detached")
    assert page.inner_text("#changes h3").split("\n")[0] == "Round 4: what changed"  # the map's again
    assert sent == []


def test_a_long_name_and_description_stay_inside_the_map_in_two_lines_each_and_row_and_planet_point_at_each_other(page, server_url):
    for width in (1600, 1280):
        page.set_viewport_size({"width": width, "height": 800 if width == 1280 else 1000})
        zones_on(page, server_url)
        table, zmap = page.locator(".panel.table").bounding_box(), page.locator(".zmap").bounding_box()
        assert zmap["width"] >= (table["width"] + zmap["width"]) / 2, width  # the table does not starve the map
        scene = page.frame_locator("#zmap").locator("#scene")
        assert scene.get_attribute("data-label") is None and page.locator("tr.lit").count() == 0
        page.click("tr[data-zone=scratch-commands] .s")  # a row goes to its planet, and the planet in view lights its row
        page.wait_for_selector("tr.lit[data-zone=scratch-commands]")
        page.wait_for_function("document.querySelector('#zmap').contentDocument.querySelector('#scene').dataset.label")
        label = json.loads(scene.get_attribute("data-label"))
        assert label["zone"] == "scratch-commands" and 0 <= label["left"] < label["right"] <= label["map"], label  # canvas text: the page says where it drew it
        assert label["map"] == round(zmap["width"]) - 2, label  # the map's own width, less its border
        title, summary = label["lines"][:2], label["lines"][2:]
        assert " ".join(title) == "/SCRATCH COMMANDS AND COMMAND LINE"  # 34 characters: two lines, whole
        assert len(summary) == 2 and summary[1].endswith("…") and " ".join(summary)[:-1] in page.inner_text("tr.lit .s")  # 210: two lines, then cut
        assert len(page.inner_text("tr.lit .s")) > 200  # the table has it whole
        page.click("tr[data-zone=review-page] .t")
        page.wait_for_selector("tr.lit[data-zone=review-page]")
        assert page.locator("tr.lit").count() == 1
        short = json.loads(scene.get_attribute("data-label"))["lines"] if json.loads(scene.get_attribute("data-label"))["zone"] == "review-page" else None
        page.click("tr[data-zone=review-page] .t")  # the lit row again: back to all the zones
        page.wait_for_selector("tr.lit", state="detached")
        assert short in (None, ["REVIEW PAGE", "The page in the browser where the turns are read and marked."])  # a short one is one line each

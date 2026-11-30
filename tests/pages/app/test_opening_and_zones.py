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
    page.wait_for_selector("#running #stop")
    page.wait_for_selector("#running", state="detached", timeout=8000)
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

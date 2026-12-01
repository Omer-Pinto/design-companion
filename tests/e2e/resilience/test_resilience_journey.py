"""Tasks 3 and 4, on one design run (it is the expensive part: a map round and a task breakdown are minutes of real work).

zones: running view, Stop, run again | map: old round brought back from the strip | Back to zones, a fresh map session |
task breakdown | after every step: nothing outside the design's folder was touched.
Each phase is a `phase(...)` call: a failure says which one broke.
"""
import subprocess

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from resil import (DESIGN, MAP_WAIT, TASKS_WAIT, ZONES_WAIT, api, comment, log, new_design, no_worker_left, open_app, q, state,  # noqa: F401
                   wait_for, wait_not_running)

pytestmark = pytest.mark.real_claude


def only_inside_design_folder(project, when):
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=project, capture_output=True, text=True, check=True).stdout
    outside = [l for l in out.splitlines() if not l[3:].startswith(".design-companion/")]
    assert out.strip() and not outside, f"after {when}: changes outside .design-companion/: {outside}"


def step_state(ddir, step):
    return state(ddir)["steps"][step]


def test_running_view_stop_strip_back_and_nothing_outside_the_design_folder(site, project, page, browser):
    soft = []
    ddir = new_design(site, project)
    open_app(page, site, project)

    # ---- phase 1: zones, the running view ----
    page.click("#run")
    page.wait_for_selector("#stop")
    t1 = page.inner_text("#elapsed")
    page.wait_for_timeout(2000)
    t2 = page.inner_text("#elapsed")
    secs = lambda t: int(t.split(":")[0]) * 60 + int(t.split(":")[1])  # the time beside the status, as m:ss
    assert secs(t2) > secs(t1), f"phase 1: the time does not count: {t1!r} then {t2!r}"
    wait_for(lambda: step_state(ddir, "zones")["session_id"], "phase 1: no session id in state.json", 60)
    sid = step_state(ddir, "zones")["session_id"]
    # Sessions, a toggle of the bar, holds the command that opens the session; it names the session, so the id is not written twice
    command = api(site, project, DESIGN, "/status")["reattach_command"]
    assert command and command.endswith(f"claude --resume {sid}"), command
    reattach = "#sessions > div:nth-of-type(1) code.reattach"  # the zones row
    try:  # the page should show it as soon as the worker names it (F12); a soft check, so that the rest of the run still tells its story
        page.wait_for_selector(reattach, state="attached", timeout=4000)
    except PlaywrightTimeout:
        soft.append("phase 1: the session id is known to the server but Sessions does not show it (until the page is reloaded)")
    page.reload()
    page.wait_for_selector("#stop")
    page.click("#sessions-box")
    page.wait_for_selector(reattach)
    assert page.inner_text(reattach) == command, "phase 1: Sessions does not show the command of the running session"
    page.click("#sessions-box")
    page.wait_for_function("document.querySelector('#live') && document.querySelector('#live').textContent.trim().length > 0", timeout=120_000)
    # ---- phase 2: Stop, the stopped state, run again ----
    page.click("#stop")
    page.wait_for_selector("#strip[data-state=stopped]", timeout=60_000)
    assert page.locator("#stop").count() == 0 and page.inner_text("#status").strip()
    z = step_state(ddir, "zones")
    assert z["status"] == "stopped" and z["session_id"] == sid and not (ddir / "zones" / "round-001.json").exists(), f"phase 2: {z}"
    assert api(site, project, DESIGN, "/status")["state"] == "stopped" and page.is_enabled("#run")
    assert "Zones round 1 was stopped" in log(site, project)
    page.click("#run")
    page.wait_for_selector("tr[data-zone]", timeout=ZONES_WAIT * 60_000)
    s = wait_not_running(site, project, DESIGN, ZONES_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["zones"] == 1, f"phase 2: {s}"
    assert "Zones round 1 run again" in log(site, project) and "Zones round 1 arrived" in log(site, project)
    assert step_state(ddir, "zones")["session_id"] == sid, "phase 2: the stopped session did not continue"
    only_inside_design_folder(project, "zones")

    # ---- phase 3: the map, first round ----
    page.click("#accept")
    page.wait_for_selector("#no-map")
    only_inside_design_folder(project, "accepting zones")
    page.click("#run")
    page.wait_for_selector("#stop")
    s = wait_not_running(site, project, DESIGN, MAP_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["map"] == 1, f"phase 3: {s}"
    page.wait_for_selector("iframe#map", timeout=30_000)
    map_sid = step_state(ddir, "map")["session_id"]
    assert map_sid and map_sid != sid
    only_inside_design_folder(project, "the first map round")

    # ---- phase 4: the round strip, an old round opened and brought back ----
    mp = browser.new_page(viewport={"width": 1600, "height": 1000})
    try:
        mp.goto(f"{site.url}/map/?project={q(project)}&design={DESIGN}#key=0")
        mp.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
        mp.wait_for_function("document.querySelectorAll('#rounds .stop').length === 1")
        mp.click("#rounds .stop[data-round='0']")
        assert "as it arrived" in mp.inner_text("#old"), "phase 4: round 1 is not shown as it arrived"
        mp.click("[data-act=ask]")
        mp.fill("#why", "Going back to where I started.")
        mp.click("[data-act=restore]")
        mp.wait_for_function("document.querySelectorAll('#rounds .stop').length === 2", timeout=30_000)
        assert "brought back from round 1" in mp.inner_text("#sub"), "phase 4"
    finally:
        mp.close()
    assert api(site, project, DESIGN, "/state")["steps"]["map"]["rounds"] == [1, 2]
    back = api(site, project, DESIGN, "/steps/map/rounds/2")["content"]
    assert back["restored_from"] == {"round": 1, "note": "Going back to where I started."}, "phase 4"
    assert step_state(ddir, "map")["session_id"] == map_sid and step_state(ddir, "map")["status"] == "idle"  # no worker ran

    # ---- phase 5: Back to zones; the zones session continues, the map starts fresh ----
    open_app(page, site, project)
    page.wait_for_selector("iframe#map")
    page.click("#back")
    page.click("#back-yes")
    page.wait_for_selector("#comments")
    st = state(ddir)
    assert st["step"] == "zones" and st["steps"]["zones"]["session_id"] == sid and st["steps"]["zones"]["accepted"] is False, f"phase 5: {st['steps']['zones']}"
    m = st["steps"]["map"]
    assert m["session_id"] is None and m["status"] == "idle" and not m.get("base_round") and m["accepted"] is False, f"phase 5: {m}"
    aside = ddir / "map" / "before-reopen-1"  # the old session's rounds are moved aside, never deleted: the step counts from 1 again
    assert (aside / "round-001.json").exists() and (aside / "round-002.json").exists() and not (ddir / "map" / "round-001.json").exists()
    page.click("#run")  # a zones round on the reopened session, with nothing marked: the review is still a whole reply
    page.wait_for_selector("#stop")
    s = wait_not_running(site, project, DESIGN, ZONES_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["zones"] == 2, f"phase 5: {s}"
    assert step_state(ddir, "zones")["session_id"] == sid, "phase 5: the zones session did not continue (new session id)"
    page.wait_for_selector("tr[data-zone]")
    page.click("#accept")
    page.wait_for_selector("#no-map")  # the map step starts empty
    assert api(site, project, DESIGN, "/state")["steps"]["map"]["rounds"] == []
    page.click("#run")
    page.wait_for_selector("#stop")
    s = wait_not_running(site, project, DESIGN, MAP_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["map"] >= 1, f"phase 5: {s}"
    map_sid2 = step_state(ddir, "map")["session_id"]
    assert map_sid2 and map_sid2 != map_sid, "phase 5: the map step did not start a new session"
    own = api(site, project, DESIGN, "/state")["steps"]["map"]["rounds"]
    assert own == [1], f"phase 5: {own}"
    mp = browser.new_page(viewport={"width": 1600, "height": 1000})
    try:
        mp.goto(f"{site.url}/map/?project={q(project)}&design={DESIGN}#key=0")
        mp.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
        mp.wait_for_timeout(1500)
        assert mp.locator("#rounds .stop").count() == 1, "phase 5: the strip shows rounds of the old session"
    finally:
        mp.close()
    only_inside_design_folder(project, "Back and the second map session")

    # ---- phase 6: the task breakdown ----
    open_app(page, site, project)
    page.wait_for_selector("iframe#map")
    page.click("#accept")
    page.wait_for_selector("#comments")
    only_inside_design_folder(project, "accepting the map")
    page.click("#run")
    page.wait_for_selector("#stop")
    s = wait_not_running(site, project, DESIGN, TASKS_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["tasks"] == 1, f"phase 6: {s}"
    only_inside_design_folder(project, "the task breakdown")
    page.wait_for_selector("#verdict")
    page.click("#accept")
    page.wait_for_selector("a.result[data-step=tasks]")
    assert state(ddir)["step"] == "done"
    only_inside_design_folder(project, "Done (the result pages)")
    # the plan reaches the project's own .devflow-visual only by the owner's click on the Done screen, which this run never makes
    page.wait_for_selector("#handover[data-state=free]")
    assert (ddir / ".devflow-visual" / "plan" / "plan.json").is_file() and not (project / ".devflow-visual").exists()
    assert not soft, soft

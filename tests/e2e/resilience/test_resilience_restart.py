"""Task 2: the browser page is closed (a), the server is stopped in the middle of a round (b, the three cases of F17).

Zones rounds only: they take about half a minute and need no map.
"""
import pytest

from resil import (DESIGN, ZONES_WAIT, alive, api, call, kill_worker, log, new_design, no_worker_left, open_app, pid_of, state,  # noqa: F401
                   wait_for, wait_not_running)

pytestmark = pytest.mark.real_claude


def start_round(site, project, ddir):
    """Run Round on the zones step, through the server's own link; returns the worker's pid once it exists."""
    call(site, project, f"/designs/{DESIGN}/steps/zones/run", "POST")
    return wait_for(lambda: pid_of(ddir), "the worker has no pid in state.json", 60)


def picked(site, project):
    return [l for l in log(site, project) if "The server restarted during" in l]


def test_a_new_page_finds_the_round_after_the_old_one_was_closed(site, project, browser):
    ddir = new_design(site, project)
    old = browser.new_page(viewport={"width": 1600, "height": 1000})
    open_app(old, site, project)
    old.click("#run")
    old.wait_for_selector("#stop")
    old.close()  # the page is gone in the middle of the round
    assert api(site, project, DESIGN, "/status")["state"] == "running"  # the round is the server's, not the page's
    new = browser.new_page(viewport={"width": 1600, "height": 1000})
    try:
        open_app(new, site, project)
        new.wait_for_selector("#stop")  # the new page shows the round still running
        assert new.inner_text("#elapsed")
        new.wait_for_selector("tr[data-zone]", timeout=ZONES_WAIT * 60_000)  # and the round arrives on it, without a reload
        assert new.locator("#stop").count() == 0 and new.get_attribute("#strip", "data-state") == "idle"
        assert api(site, project, DESIGN, "/status")["latest_round"]["zones"] == 1
        assert "Zones round 1 arrived" in log(site, project)
        fresh = browser.new_page(viewport={"width": 1600, "height": 1000})  # a page opened after the end finds it too
        open_app(fresh, site, project)
        fresh.wait_for_selector("tr[data-zone]")
        fresh.close()
    finally:
        new.close()


def test_server_crash_case_1_the_hand_in_file_is_complete_when_it_comes_back(site, project, page):
    ddir = new_design(site, project)
    pid = start_round(site, project, ddir)
    site.kill()
    # the worker goes on alone and finishes while the server is down
    hand_in = ddir / "zones" / "incoming.json"
    wait_for(lambda: hand_in.exists() and not alive(pid), "the worker did not finish its hand-in while the server was down", 600)
    assert state(ddir)["steps"]["zones"]["status"] == "running" and not (ddir / "zones" / "round-001.json").exists()
    site.start()
    open_app(page, site, project)  # the first call to the folder starts recovery
    page.wait_for_selector("tr[data-zone]", timeout=20_000)  # served at once: far less than a worker round
    s = api(site, project, DESIGN, "/status")
    assert s["state"] == "idle" and s["latest_round"]["zones"] == 1 and not hand_in.exists()
    lines = log(site, project)
    assert any(l.endswith(": its answer was already written") for l in picked(site, project)), lines
    assert not any(l.endswith(("run again", "runs again")) for l in lines) and sum(l.endswith(" started") for l in lines) == 1, lines  # nothing ran again
    assert not alive(pid) and state(ddir)["steps"]["zones"]["pid"] is None
    assert page.locator("#stop").count() == 0 and page.get_attribute("#strip", "data-state") == "idle"


def test_server_crash_case_2_the_worker_is_still_alive_when_it_comes_back(site, project, page):
    ddir = new_design(site, project)
    pid = start_round(site, project, ddir)
    site.kill()
    site.start()
    assert alive(pid) and not (ddir / "zones" / "incoming.json").exists()  # the worker was alive when the server came back
    open_app(page, site, project)
    page.wait_for_selector("#stop")
    assert api(site, project, DESIGN, "/status")["state"] == "running"  # the server waits: it still says running
    s = wait_not_running(site, project, DESIGN, ZONES_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["zones"] == 1, s
    page.wait_for_selector("tr[data-zone]", timeout=30_000)
    lines = log(site, project)
    assert any(l.endswith(": the agent went on and finished") for l in picked(site, project)), lines
    assert not any(l.endswith(("run again", "runs again")) for l in lines) and sum(l.endswith(" started") for l in lines) == 1, lines
    assert not alive(pid)


def test_server_crash_case_3_nothing_is_left_so_the_server_runs_the_round_again_once(site, project, page):
    ddir = new_design(site, project)
    pid = start_round(site, project, ddir)
    site.kill()  # first the server, so that it cannot see the worker die and call the round stopped
    kill_worker(pid)
    assert not (ddir / "zones" / "incoming.json").exists() and state(ddir)["steps"]["zones"]["status"] == "running"
    site.start()
    open_app(page, site, project)
    page.wait_for_selector("#stop")  # the server runs it again by itself: the page shows a running round
    again = wait_for(lambda: (p := pid_of(ddir)) and p != pid and p, "no new worker started by recovery", 60)
    assert alive(again)
    s = wait_not_running(site, project, DESIGN, ZONES_WAIT)
    assert s["state"] == "idle" and s["latest_round"]["zones"] == 1, s
    page.wait_for_selector("tr[data-zone]", timeout=30_000)
    lines = log(site, project)
    assert sum(l.endswith(": the round runs again") for l in picked(site, project)) == 1, lines
    assert "Zones round 1 arrived" in lines and sum("arrived" in l for l in lines) == 1, lines
    assert api(site, project, DESIGN, "/steps/zones/rounds/1")["failed"] is False
    assert not alive(again) and state(ddir)["steps"]["zones"]["recovered"] is False

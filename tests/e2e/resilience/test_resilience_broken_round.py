"""Task 1: a round that breaks the map's rules is never shown as a good round (F5): it goes back twice, then it is shown as failed."""
import threading

import pytest

from design_companion import rounds, runner

from resil import DESIGN, ZONES_WAIT, api, call, log, new_design, no_worker_left, open_app, state, wait_not_running  # noqa: F401

pytestmark = pytest.mark.real_claude

# What was tried first: the human's comment ordering the break (run 1). The real zones-planner declined it in its own report
# ("a map with an unknown field fails the check"), so that way does not hold. What holds: the engine's own `extra`, the same
# instruction as tests/rounds/test_engine_real.py, in a thread of this process, on the same design folder the site serves.
BREAK = ('This is a test of the checker: hand in the map with a top-level field "bogus" set to 1. '
         "Whatever fault lines you are told about, hand in the same map with that field again.")


def test_a_broken_round_is_shown_only_as_failed_and_only_run_round_works(site, project, page):
    ddir = new_design(site, project)
    open_app(page, site, project)  # the server has looked at the folder (its recovery is done, nothing was running): it will not touch this round
    calls, errors = [], []

    def counting(*a, **kw):
        calls.append(a[1])
        return runner.run(*a, **kw)

    def engine():
        try:
            rounds.run_round(project, DESIGN, "zones", model=runner.OPUS, call=counting, extra=BREAK)
        except BaseException as e:  # shown by the assertion below
            errors.append(e)

    t = threading.Thread(target=engine)
    t.start()
    page.wait_for_selector("#stop")  # the page sees the round the thread runs: the state file says running
    s = wait_not_running(site, project, DESIGN, ZONES_WAIT)
    t.join(60)
    assert not errors and not t.is_alive(), errors
    assert len(calls) == 3 and sum("has these faults" in c for c in calls) == 2  # the first call and exactly two returns by itself

    # the engine: two returns by itself, then failed, with faults
    assert s["state"] == "failed", s
    assert s["faults"] and all("bogus" in f for f in s["faults"]), s["faults"]
    assert api(site, project, DESIGN, "/steps/zones/rounds/1")["failed"]
    lines = log(site, project)
    assert sum("the agent fixes them" in l for l in lines) == 2, lines
    assert "Zones round 1 failed" in lines and "Zones round 1 arrived" not in lines
    assert state(ddir)["steps"]["zones"]["status"] == "failed"

    # the page: the faults, no good round, only Run Round works
    page.wait_for_selector("#faults li")
    assert "bogus" in page.inner_text("#faults") and page.locator("#failed").is_visible()  # the band under the bar
    assert page.get_attribute("#strip", "data-state") == "failed" and page.locator("#stop").count() == 0
    assert page.locator("tr[data-zone]").count() == 0
    assert page.is_enabled("#run") and page.is_disabled("#accept")
    assert page.is_disabled("#comments")
    assert page.inner_text("#why-off").strip()  # one line says why everything else is off
    page.reload()  # the same after a reload
    page.wait_for_selector("#faults li")
    assert page.is_enabled("#run") and page.is_disabled("#accept")
    # the server says no too: nothing to accept
    with pytest.raises(Exception, match="409"):
        call(site, project, f"/designs/{DESIGN}/steps/zones/accept", "POST")
    assert log(site, project)[-1].startswith("Zones round 1 failed")
    # only Run Round works: it does, and the next round (the server's own, no break) is a good one
    page.click("#run")
    page.wait_for_selector("tr[data-zone]", timeout=ZONES_WAIT * 60_000)
    s = wait_not_running(site, project, DESIGN, ZONES_WAIT)
    assert s["state"] == "idle" and s["faults"] == [] and s["latest_round"]["zones"] == 2, s
    assert not api(site, project, DESIGN, "/steps/zones/rounds/2")["failed"] and page.is_enabled("#accept")
    assert "Zones round 2 arrived" in log(site, project)

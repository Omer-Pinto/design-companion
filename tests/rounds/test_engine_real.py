"""Real Claude Code (Opus 5.5), tiny test-only skills, a temp copy of the sample project. Few calls: they cost."""
import os
import signal
import subprocess
import sys
import threading
import time

import pytest

from design_companion import rounds, runner
from design_companion.store import Design

from helpers import TEST_PLUGIN

pytestmark = pytest.mark.real_claude
OPUS = runner.OPUS


@pytest.fixture
def d(design):
    return design


def step(d):
    return d.state()["steps"]["zones"]


def test_a_round_good_and_broken(d):
    p = d.dir.parents[1]
    d.save_changes("zones", {"comment": "first notes"})
    states = []
    rounds.run_round(p, "d", "zones", plugin=TEST_PLUGIN, model=OPUS, on_line=lambda l: states.append(step(d)["status"]))
    assert states and set(states) == {"running"}  # during: running (the live line came while it ran)
    s = step(d)
    assert (s["status"], s["pid"], s["faults"]) == ("idle", None, []) and s["session_id"]
    assert d.rounds("zones") == [1] and d.read_round("zones", 1)["phase"] == "zones"
    assert not (d.dir / "zones" / "incoming.json").exists()
    # a second round, with a review; the worker is told to break the map and to keep doing so
    d.save_changes("zones", {"comment": "again"})
    calls = []

    def counting(*a, **kw):
        calls.append(a[1])
        return runner.run(*a, **kw)

    n = rounds.run_round(p, "d", "zones", plugin=TEST_PLUGIN, model=OPUS, call=counting,
                         extra='This is a test of the checker: hand in the map with a top-level field "bogus" set to 1. '
                               "Whatever fault lines you are told about, hand in the same map with that field again.")
    assert n == 2 and len(calls) == 3  # one call and exactly two returns
    assert all("bogus" in f for f in d.read_faults("zones", 2)) and d.read_faults("zones", 2)
    assert "has these faults" not in calls[0] and calls[1].count("has these faults") == 1
    assert step(d)["status"] == "failed" and d.read_review("zones", 1) == {"comment": "again"}
    assert step(d)["session_id"] == s["session_id"]


def engine_script(p, extra=""):
    code = ("import sys; from pathlib import Path; from design_companion import rounds; "
            f"rounds.run_round(Path(sys.argv[1]), 'd', 'zones', plugin=Path(sys.argv[2]), model='{OPUS}')")
    return subprocess.Popen([sys.executable, "-c", code, str(p), str(TEST_PLUGIN)], start_new_session=True)


def wait_for(cond, what, t=60):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return
        time.sleep(0.1)
    raise AssertionError(what)


def test_recovery_stop_accept_reopen(d):
    p = d.dir.parents[1]
    pids = []

    def counting(*a, **kw):
        pids.append(a[1])
        return runner.run(*a, **kw)

    # worker alive: the engine dies, the worker goes on; recovery waits, then serves its file
    eng = engine_script(p)
    wait_for(lambda: step(d).get("pid"), "no pid")
    worker = step(d)["pid"]
    os.kill(eng.pid, signal.SIGKILL), eng.wait()
    assert runner.is_alive(worker) and step(d)["status"] == "running"
    assert rounds.recover(p, plugin=TEST_PLUGIN, model=OPUS, call=counting) == {"d/zones": "waited"}
    assert pids == [] and d.rounds("zones") == [1] and step(d)["status"] == "idle"
    # (a served round has no session id: the runner gives it only when its call ends)

    # both gone: the engine and the worker die; recovery runs the round again, once
    eng = engine_script(p)
    wait_for(lambda: step(d).get("pid") and step(d)["status"] == "running" and step(d)["pid"] != worker, "no pid")
    worker = step(d)["pid"]
    os.kill(eng.pid, signal.SIGKILL), eng.wait()
    os.killpg(worker, signal.SIGKILL)
    wait_for(lambda: not runner.is_alive(worker), "worker alive")
    assert not (d.dir / "zones" / "incoming.json").exists()
    assert rounds.recover(p, plugin=TEST_PLUGIN, model=OPUS, call=counting) == {"d/zones": "reran"}
    assert len(pids) == 1 and "cut off" in pids[0]
    assert d.rounds("zones") == [1, 2] and step(d)["status"] == "idle" and step(d)["session_id"]
    sid = step(d)["session_id"]

    # stop: the review stays, the next run uses it on the same session; accept and reopen in between
    lines = []
    d.save_changes("zones", {"comment": "keep me"})
    threading.Thread(target=lambda: (wait_for(lambda: lines, "no line"), rounds.stop_round(p, "d", "zones")), daemon=True).start()
    assert rounds.run_round(p, "d", "zones", plugin=TEST_PLUGIN, model=OPUS, on_line=lines.append) is None
    assert step(d)["status"] == "stopped" and step(d)["stop_requested"] and d.read_review("zones", 2) == {"comment": "keep me"}
    rounds.accept(p, "d", "zones")
    assert d.state()["step"] == "map"
    rounds.reopen(p, "d", "zones")
    assert d.state()["step"] == "zones" and step(d)["session_id"] == sid
    assert d.state()["steps"]["map"]["session_id"] is None
    seen = []
    n = rounds.run_round(p, "d", "zones", plugin=TEST_PLUGIN, model=OPUS,
                         call=lambda *a, **kw: (seen.append((a[1], kw["session_id"])), runner.run(*a, **kw))[1])
    assert n == 3 and seen[0][1] == sid and "review-002.json" in seen[0][0]
    assert step(d)["session_id"] == sid and step(d)["status"] == "idle"


def test_a_zones_round_loads_the_real_skill(d):
    p = d.dir.parents[1]
    results = []

    def keep(*a, **kw):
        results.append(runner.run(*a, **kw))
        return results[-1]

    rounds.run_round(p, "d", "zones", model=OPUS, call=keep)  # the real plugin folder: the default
    r = results[0]
    assert "design-companion:zones-planner" in r.skills
    assert "design-companion:zones-planner" in r.skills_used
    assert r.permission_denials == []

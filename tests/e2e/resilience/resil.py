"""Helpers of the resilience tests (kept here: tests/e2e/conftest.py is shared and fixed).

Named `resil`, not `helpers`: tests/rounds has a helpers.py and the test folders are not packages.
"""
import json
import os
import signal
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from design_companion import runner

ZONES_WAIT, MAP_WAIT, TASKS_WAIT = 15, 15, 25  # minutes
DESIGN = "resilience"
FEATURE = "Bulk import: let a user add many notes at once from a CSV file (columns: title, body). Decide what happens to rows with an empty title."


def q(project: Path) -> str:
    return urllib.parse.quote(str(project), safe="")


def api(site, project, design, path):
    """One of the design's links (as the shared conftest's, which cannot be imported by name: other conftests share it)."""
    return call(site, project, f"/designs/{design}{path}")


def wait_not_running(site, project, design, minutes=15):
    end = time.time() + minutes * 60
    while time.time() < end:
        s = api(site, project, design, "/status")
        if s["state"] != "running":
            return s
        time.sleep(2)
    raise AssertionError(f"still running after {minutes} minutes")


def call(site, project, path, method="GET", body=None):
    """Any link of the server, with the project folder as the pages send it."""
    req = urllib.request.Request(f"{site.url}/api{path}?project={q(project)}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def new_design(site, project) -> Path:
    """A design on the mode step, then the basic mode (as the first two screens do); returns its folder."""
    call(site, project, "/designs", "POST", {"name": DESIGN, "feature": FEATURE})
    call(site, project, f"/designs/{DESIGN}/mode", "PUT", {"mode": "basic"})
    return project / ".design-companion" / DESIGN


def state(ddir: Path) -> dict:
    return json.loads((ddir / "state.json").read_text())


def log(site, project) -> list[str]:
    return [l["text"] for l in api(site, project, DESIGN, "/log")["lines"]]


def open_app(page, site, project):
    page.goto(f"{site.url}/app/?project={q(project)}&design={DESIGN}")
    page.wait_for_selector("#strip .row")


def comment(page, text):
    """The human's comment on the zones screen, saved the way the page saves it (on leaving the box)."""
    page.fill("#comments", text)
    page.press("#comments", "Tab")
    page.wait_for_timeout(800)


def wait_for(cond, what, seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        if v := cond():
            return v
        time.sleep(0.3)
    raise AssertionError(f"timeout: {what}")


def pid_of(ddir, step="zones"):
    return state(ddir)["steps"][step].get("pid")


def alive(pid) -> bool:
    return bool(pid) and runner.is_alive(pid)


def kill_worker(pid):
    """The worker is its own process group (start_new_session): the whole group dies."""
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    wait_for(lambda: not alive(pid), f"worker {pid} still alive", 30)


@pytest.fixture(autouse=True)
def no_worker_left(site, project):
    """After every test, also a failed one: no worker of the design stays alive (the site fixture stops the server after this)."""
    yield
    for st_file in project.glob(".design-companion/*/state.json"):
        for st in json.loads(st_file.read_text())["steps"].values():
            if st.get("pid"):
                try:
                    os.killpg(st["pid"], signal.SIGKILL)
                except ProcessLookupError:
                    pass

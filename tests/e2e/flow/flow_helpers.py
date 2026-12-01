"""Helpers of the flow tests: the shared conftest's pieces (loaded by path, its name is taken by every conftest) and the page drivers."""
import importlib.util
import json
import time
from pathlib import Path

shared_path = Path(__file__).resolve().parents[1] / "conftest.py"
_spec = importlib.util.spec_from_file_location("e2e_shared_conftest", shared_path)
shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shared)
Site, api, q, wait_not_running = shared.Site, shared.api, shared.q, shared.wait_not_running
FEATURE = (shared.REPO / "tests" / "sample_project" / "FEATURE.md").read_text()


def ddir(project: Path, design: str) -> Path:
    return project / ".design-companion" / design


def jf(project: Path, design: str, rel: str):
    return json.loads((ddir(project, design) / rel).read_text())


def create_design(page, site, project, name: str, feature: str = FEATURE) -> str:
    """Start a design from the first screen, choose Basic; returns the design's id (from the address)."""
    page.goto(f"{site.url}/app/?project={q(project)}")
    page.fill("#name", name)
    page.fill("#feature", feature)
    page.click("#start")
    page.wait_for_selector("#basic")
    design = page.evaluate("new URLSearchParams(location.search).get('design')")
    page.click("#basic")
    page.wait_for_selector("#run")
    return design


def open_app(page, site, project, design):
    page.goto(f"{site.url}/app/?project={q(project)}&design={design}")
    page.wait_for_selector("#strip .row")


def run_round(page, site, project, design, step, minutes=15) -> dict:
    """Click Run Round, wait until nothing runs, and say it did not fail. Returns the status."""
    before = api(site, project, design, "/status")["latest_round"][step]
    page.click("#run")
    page.wait_for_selector("#stop")  # while a round runs, Stop is the bar's only action
    s = wait_not_running(site, project, design, minutes)
    assert s["state"] not in ("failed", "stopped"), f"{step} round did not arrive: {s}"
    assert s["latest_round"][step] == before + 1, f"{step}: expected round {before + 1}, status says {s}"
    return s


def poll(fn, what, wait=8.0):
    """The value of fn() once it is truthy; a failure says what never came."""
    end, v = time.time() + wait, None
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.2)
    raise AssertionError(f"never happened within {wait}s: {what} (last: {v!r})")


# ---------- the map page ----------
def map_url(site, project, design, hash_=""):
    return f"{site.url}/map/?project={q(project)}&design={design}&n={time.time_ns()}#{hash_}"


def open_map(browser, site, project, design, hash_="key=0"):
    mp = browser.new_page(viewport={"width": 1600, "height": 1000})
    mp.goto(map_url(site, project, design, hash_))
    mp.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    mp.wait_for_timeout(1200)
    return mp


def open_card(mp, site, project, design, did):
    mp.goto(map_url(site, project, design, f"sel={did}&key=0"))  # a new query: a real load, even for the same card
    mp.wait_for_selector("#card .st")
    mp.wait_for_timeout(400)


def open_zone(mp, site, project, design, zid):
    mp.goto(map_url(site, project, design, f"focus={zid}&core=1&key=0"))
    mp.wait_for_selector("#znote")
    mp.wait_for_timeout(400)


def on_disk(project, design, kind, item_id) -> dict:
    """The saved entry of one decision or zone in map/changes.json, read from the disk file itself."""
    p = ddir(project, design) / "map" / "changes.json"
    if not p.is_file():
        return {}
    return next((x for x in json.loads(p.read_text()).get(kind, []) if x["id"] == item_id), {})


def send_changes(mp):
    mp.click("#save")
    mp.wait_for_selector("[data-act=send]")
    mp.click("[data-act=send]")
    mp.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")

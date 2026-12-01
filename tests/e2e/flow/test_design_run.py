"""Tasks 2, 3 and 4: ONE design run from zones to done, in three tests that continue each other (one real run is paid for once).

Order matters: test_zones_flow makes the design, test_map_rounds takes it through the map, test_tasks_accept_done finishes it.
A later test that finds the design not where the one before should have left it says which step broke.
"""
import json
import re
import urllib.error
import urllib.request

import pytest

from flow_helpers import (FEATURE, Site, api, create_design, ddir, jf, on_disk, open_app, open_card, open_map, open_zone,
                          poll, q, run_round, send_changes, shared, wait_not_running)

pytestmark = pytest.mark.real_claude


@pytest.fixture(scope="module")
def run_site(tmp_path_factory):
    s = Site(tmp_path_factory.mktemp("server") / "server.log").start()
    yield s
    s.stop()


@pytest.fixture(scope="module")
def run_project(tmp_path_factory):
    import shutil
    import subprocess
    p = tmp_path_factory.mktemp("run") / "project"
    shutil.copytree(shared.REPO / "tests" / "sample_project", p, ignore=shutil.ignore_patterns("__pycache__"))
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start"]):
        subprocess.run(["git", *cmd], cwd=p, check=True)
    return p


@pytest.fixture(scope="module")
def run_page(browser):
    pg = browser.new_page(viewport={"width": 1600, "height": 1000})
    yield pg
    pg.close()


@pytest.fixture(scope="module")
def run(run_site, run_project, run_page, browser):
    """What the three tests share: the pieces, and the design's id once the first test has made it."""
    class R:
        site, project, page, br, design, notes = run_site, run_project, run_page, browser, None, {}
    return R


def need_step(r, step, earlier):
    assert r.design, f"{earlier} did not make the design"
    got = api(r.site, r.project, r.design, "/state")["step"]
    assert got == step, f"the design is at step {got!r}, not {step!r}: {earlier} broke before it could be accepted"


def good_map(r, n=None):
    """(round number, map) of the newest good map round (or round n)."""
    st = api(r.site, r.project, r.design, "/state")["steps"]["map"]["rounds"]
    n = n or max(st)
    return n, jf(r.project, r.design, f"map/round-{n:03d}.json")


# ---------- task 2 ----------
def test_zones_flow(run):
    page, site, project = run.page, run.site, run.project
    run.design = design = create_design(page, site, project, "Bulk import")
    run_round(page, site, project, design, "zones")
    page.wait_for_selector("tr[data-zone]")
    z1 = jf(project, design, "zones/round-001.json")["zones"]
    assert len(z1) >= 3, f"too few zones to edit: {[z['id'] for z in z1]}"
    rename_id, delete_id = z1[0]["id"], z1[-1]["id"]

    page.click(f"tr[data-zone='{delete_id}'] .delete")
    page.click(f"tr[data-zone='{rename_id}'] .edit")
    page.fill(f"tr[data-zone='{rename_id}'] .et", "Renamed by me")
    page.click("tr[data-zone] .ok-edit")
    page.fill("#new-title", "Audit trail")
    page.fill("#new-summary", "Who imported what and when.")
    page.click("#add")
    page.fill("#comments", "Second pass: keep my Audit trail zone and my new name.")
    page.press("#comments", "Tab")
    ch = poll(lambda: (lambda c: c if c["comment"] and c["new_zones"] and any(z["id"] == delete_id and z.get("delete") for z in c["zones"])
                       and any(z["id"] == rename_id and z.get("rename") == "Renamed by me" for z in c["zones"]) else None)(
        jf(project, design, "zones/changes.json")), "all four zone changes on disk")
    assert ch["new_zones"][0]["title"] == "Audit trail"

    run_round(page, site, project, design, "zones")
    z2 = jf(project, design, "zones/round-002.json")["zones"]
    assert all(z["id"] != delete_id for z in z2), "the deleted zone is back"
    assert any(z["title"] == "Renamed by me" for z in z2), f"the new name is lost: {[z['title'] for z in z2]}"
    assert any(z["title"].lower() == "audit trail" for z in z2), f"the added zone is missing: {[z['title'] for z in z2]}"

    page.wait_for_selector("tr[data-zone]")
    page.click("#accept")
    page.wait_for_selector("#strip [data-step=map].now")
    st = jf(project, design, "state.json")
    assert st["step"] == "map" and st["steps"]["zones"]["accepted"]


# ---------- task 3 ----------
def _round_marks(r, m, forks_ok=True):
    """Pick decisions for the marks by structure: a leaf to reject, others to approve and comment on, a fork if there is one."""
    ds = {d["id"]: d for d in m["decisions"]}
    has_dependents = {x for d in ds.values() for x in d["depends_on"]}
    plain = [d for d in ds.values() if d["kind"] != "prototype" and d["status"] != "fork"]
    reject = next(d for d in plain if d["id"] not in has_dependents and d["status"] != "approved")
    rest = [d for d in plain if d["id"] != reject["id"] and d["status"] != "approved"]
    approve, comment = rest[0], rest[1]
    fork = next((d for d in ds.values() if d["status"] == "fork" and d["options"]), None)
    return reject, approve, comment, fork


def test_map_rounds(run):
    need_step(run, "map", "test_zones_flow")
    page, site, project, design = run.page, run.site, run.project, run.design
    open_app(page, site, project, design)
    page.wait_for_selector("#no-map")  # no map yet: Run Round is in the top bar
    run_round(page, site, project, design, "map", minutes=15)
    page.wait_for_selector("iframe#map", timeout=30000)
    _, m1 = good_map(run)
    reject, approve, comment, fork = _round_marks(run, m1)
    zone = m1["zones"][0]["id"]

    mp = open_map(run.br, site, project, design)
    try:
        def mark(did, m, note=None):
            open_card(mp, site, project, design, did)
            mp.click(f"[data-mark={m}]")
            if note:
                mp.fill("#note", note)
                mp.press("#note", "Enter")
            poll(lambda: on_disk(project, design, "decisions", did).get("mark") == m and
                 (not note or on_disk(project, design, "decisions", did).get("comment") == note), f"{m} on {did} on disk", 5)

        mark(approve["id"], "approve")
        mark(reject["id"], "reject", "Rejected: not needed.")
        open_card(mp, site, project, design, comment["id"])
        asking = "" if fork else " Also: for one decision where there is a real choice, make it a fork with two or three options."
        question = "Why is this the right call?" + asking
        mp.fill("#note", question)
        mp.press("#note", "Enter")
        poll(lambda: on_disk(project, design, "decisions", comment["id"]).get("comment") == question, "comment on disk", 5)
        if fork:
            open_card(mp, site, project, design, fork["id"])
            choice = fork["options"][0]["id"]
            mp.click(f"[data-choice={choice}]")
            poll(lambda: on_disk(project, design, "decisions", fork["id"]).get("choice") == choice, "choice on disk", 5)
        open_zone(mp, site, project, design, zone)
        mp.fill("#zname", "Renamed on the map")
        mp.press("#zname", "Enter")
        poll(lambda: on_disk(project, design, "zones", zone).get("rename") == "Renamed on the map", "zone rename on disk", 5)

        # sending: marking is off while the round runs
        send_changes(mp)
        page.wait_for_selector("#stop", timeout=30000)
        open_card(mp, site, project, design, approve["id"])
        assert mp.locator("[data-mark]:not([disabled])").count() == 0, "marks are still on while a round runs"
        with pytest.raises(urllib.error.HTTPError) as e:
            req = urllib.request.Request(f"{site.url}/api/designs/{design}/steps/map/changes?project={q(project)}", method="PUT",
                                         data=json.dumps({"round": 1}).encode(), headers={"content-type": "application/json"})
            urllib.request.urlopen(req)
        assert e.value.code == 409
        s = wait_not_running(site, project, design, 15)
        assert s["state"] not in ("failed", "stopped") and s["latest_round"]["map"] == 2, s
        m2 = jf(project, design, "map/round-002.json")
        d2 = {d["id"]: d for d in m2["decisions"]}
        assert d2[approve["id"]]["status"] in ("approved", "back_for_approval")  # only a worker may take an approval back, and must say so
        assert reject["id"] not in d2, "the rejected decision is still there"
        assert d2[comment["id"]]["from_agents"]["reply"].strip(), "the comment got no reply"
        assert next(z for z in m2["zones"] if z["id"] == zone)["title"] == "Renamed on the map"
        if fork:
            assert fork["id"] in d2 and d2[fork["id"]]["status"] == "approved" and d2[fork["id"]]["statement"] == fork["options"][0]["text"]
            return

        # no fork in round 1: it was asked for in the comment; choose one now and send again
        forks = [d for d in m2["decisions"] if d["status"] == "fork" and d["options"]]
        assert forks, "no decision became a fork although a comment asked for one"
        f = forks[0]
        open_card(mp, site, project, design, f["id"])
        mp.click(f"[data-choice={f['options'][0]['id']}]")
        poll(lambda: on_disk(project, design, "decisions", f["id"]).get("choice") == f["options"][0]["id"], "choice on disk", 5)
        send_changes(mp)
        page.wait_for_selector("#stop", timeout=30000)
        s = wait_not_running(site, project, design, 15)
        assert s["state"] not in ("failed", "stopped") and s["latest_round"]["map"] == 3, s
        d3 = {d["id"]: d for d in jf(project, design, "map/round-003.json")["decisions"]}
        assert d3[f["id"]]["status"] == "approved" and d3[f["id"]]["statement"] == f["options"][0]["text"]
        assert d3[approve["id"]]["status"] in ("approved", "back_for_approval")
    finally:
        mp.close()


# ---------- task 4 ----------
def test_tasks_accept_done(run):
    need_step(run, "map", "test_map_rounds")
    page, site, project, design = run.page, run.site, run.project, run.design
    n, m = good_map(run)
    assert any(d["status"] in ("pending", "fork") for d in m["decisions"]), "the test wants open decisions at accept"
    open_app(page, site, project, design)
    page.wait_for_selector("iframe#map")
    page.click("#accept")
    page.wait_for_selector("#strip [data-step=tasks].now", timeout=30000)
    assert ddir(project, design).joinpath("design-map.html").is_file()

    page.wait_for_selector("#comments")
    page.check("input[name=layout][value=waves]")
    page.click("#run")
    page.wait_for_selector("#stop")
    s = wait_not_running(site, project, design, 25)  # the builder, then the reviewer (and up to two fix passes)
    assert s["state"] not in ("failed", "stopped") and s["latest_round"]["tasks"] >= 1, s
    tn = s["latest_round"]["tasks"]
    stored = jf(project, design, f"tasks/round-{tn:03d}.json")
    assert {"mode", "plan", "ledger", "coverage", "review"} <= set(stored), f"the stored round is {list(stored)}"
    # the wave system's own plan: waves -> parts -> tasks, and every decision of the map accounted for
    tasks = [t for w in stored["plan"]["waves"] for p in w["parts"] for t in p["tasks"]]
    assert stored["mode"] == "waves" and tasks and all({"n", "pv", "task", "target"} <= set(t) for t in tasks), stored["plan"]
    open_ids = {d["id"] for d in m["decisions"] if d["status"] != "rejected"}
    assert {c["decision"] for c in stored["coverage"]} == open_ids and all(c["extent"] in ("full", "part", "none") for c in stored["coverage"])
    page.wait_for_selector("#verdict", timeout=30000)
    assert page.locator("#v-summary").count() == 1, "the screen shows no verdict"
    # the whole plan, before Accept, opens inside the site: the wave system's page under the bar
    page.click("#plan-link")
    page.wait_for_selector("#result-view iframe#result")
    assert page.url.endswith("#result=plan") and "/tasks.html" in page.get_attribute("iframe#result", "src")
    page.frame_locator("#result").locator("#v-plan tr[id]").first.wait_for(state="attached", timeout=15000)
    page.click("#result-back")
    page.wait_for_selector("#verdict")
    lines = api(site, project, design, "/log")["lines"]
    said = [l["text"] for l in lines if l["step"] == "tasks"]
    assert "The builder started" in said, said
    assert any(t.startswith("The reviewer started") for t in said), said
    assert any(t.endswith("arrived") for t in said), said

    page.click("#accept")
    page.wait_for_selector("a.result[data-step=tasks]", timeout=30000)
    page.wait_for_selector("a.result[data-step=map]")
    # a result opens inside the site (#result=<step>): the bar stays, the result's own page shows under it
    pages = {}
    for step in ("tasks", "map"):
        page.click(f"a.result[data-step={step}]")
        page.wait_for_selector("#result-view iframe#result")
        assert page.url.endswith(f"#result={step}") and page.locator("#strip .row").is_visible()
        src = page.get_attribute("iframe#result", "src")
        assert src == page.get_attribute("#result-alone", "href") and f"/result-pages/{design}/{step}.html" in src, src
        inside = "#v-plan tr[id]" if step == "tasks" else "#ttl"  # the wave system's plan page; the map's own page
        page.frame_locator("#result").locator(inside).first.wait_for(state="attached", timeout=15000)
        assert page.locator("#result-none").count() == 0, f"the {step} page was not given"
        pages[step] = site.url + src
        page.click("#result-back")
        page.wait_for_selector("a.result[data-step=tasks]")
        assert "#result" not in page.url

    # the plan as the wave system's own files: inside the design's folder at Accept, in the project only by the owner's click
    mine, theirs = ddir(project, design) / ".devflow-visual", project / ".devflow-visual"
    assert json.loads((mine / "plan" / "plan.json").read_text()) == stored["plan"] and not theirs.exists()
    page.wait_for_selector("#handover[data-state=free]")
    assert api(site, project, design, "/handover")["state"] == "free"
    page.click("#handover-btn")
    page.wait_for_selector("#handover[data-state=done]")
    assert page.locator("#handover-btn").count() == 0 and api(site, project, design, "/handover")["state"] == "done"
    assert json.loads((theirs / "plan" / "plan.json").read_text()) == stored["plan"]
    assert (theirs / "progress" / "status.json").is_file() and (theirs / "progress" / "ledger.jsonl").is_file()

    html = (ddir(project, design) / "design-map.html").read_text()
    raw = re.search(r'<script type="application/json" id="map-json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(raw) == jf(project, design, f"map/round-{max(api(site, project, design, '/state')['steps']['map']['rounds']):03d}.json")
    page.goto(pages["map"])  # the same page alone, without the site around it ("Open in its own tab")
    served = page.evaluate("JSON.parse(document.getElementById('map-json').textContent)")
    assert served == json.loads(raw)
    page.goto(pages["tasks"])
    assert page.evaluate("JSON.parse(document.getElementById('plan-json').textContent).plan") == stored["plan"]
    assert (ddir(project, design) / "task-breakdown.html").is_file()

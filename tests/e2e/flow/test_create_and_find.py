"""Task 1: a design is made in one browser page and found again, unchanged, from another page; a second design is listed beside it."""
import json

import pytest

from flow_helpers import api, create_design, ddir, jf, open_app, poll, q, run_round

pytestmark = pytest.mark.real_claude


def test_create_close_and_find_again(site, project, page, browser):
    design = create_design(page, site, project, "Bulk import")
    run_round(page, site, project, design, "zones")
    page.wait_for_selector("tr[data-zone]")
    zones = jf(project, design, "zones/round-001.json")["zones"]
    assert zones, "the first zones round has no zones"
    gone = zones[-1]["id"]
    page.click(f"tr[data-zone='{gone}'] .delete")  # the saved mark: one zone deleted, and a comment
    page.fill("#comments", "Keep it small.")
    page.press("#comments", "Tab")
    poll(lambda: (lambda c: c.get("comment") == "Keep it small." and any(z["id"] == gone and z.get("delete") for z in c["zones"]))(
        json.loads((ddir(project, design) / "zones" / "changes.json").read_text())), "changes saved on disk")
    state_before = api(site, project, design, "/state")
    page.close()

    other = browser.new_page(viewport={"width": 1600, "height": 1000})
    try:
        open_app(other, site, project, design)
        other.wait_for_selector("tr[data-zone]")
        assert other.locator("#strip .step.now").get_attribute("data-step") == "zones"
        assert api(site, project, design, "/state") == state_before
        assert state_before["steps"]["zones"]["rounds"] == [1]
        assert other.locator(f"tr[data-zone='{gone}']").count() == 0, "the deleted zone is back"
        assert other.locator("tr[data-zone]").count() == len(zones) - 1
        assert other.input_value("#comments") == "Keep it small."

        # a second design in the same project, made from the second page, is listed beside the first
        other.goto(f"{site.url}/app/?project={q(project)}")
        other.wait_for_selector("#name")
        other.fill("#name", "Second design")
        other.fill("#feature", "Export notes to CSV.")
        other.click("#start")
        other.wait_for_selector("#basic")
        second = other.evaluate("new URLSearchParams(location.search).get('design')")
        assert second != design
        other.goto(f"{site.url}/app/?project={q(project)}")
        other.wait_for_selector("#found a.design")
        listed = other.locator("#found a.design").evaluate_all("els => els.map(e => new URL(e.href).searchParams.get('design'))")
        assert {design, second} <= set(listed)
        assert {d["id"] for d in api_designs(site, project)} == {design, second}
    finally:
        other.close()


def api_designs(site, project):
    import urllib.request
    with urllib.request.urlopen(f"{site.url}/api/designs?project={q(project)}") as r:
        return json.load(r)["designs"]

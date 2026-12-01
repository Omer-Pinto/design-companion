"""Every address of the contract answers with the shape the contract names.

Called through the server's web address, as the pages call it.
"""
import os
from pathlib import Path
import time

import pytest
from fastapi.testclient import TestClient

from design_companion.server.skeleton import create_app
from design_companion.server.contract import ROUTES, Refusal

Q = {"project": "/tmp/some-project"}
DESIGN = "team-invitations"  # the sample design: zones accepted, map open with 4 rounds
MAP_CHANGES = {"map_id": DESIGN, "round": 4, "sent_by": "human", "settings": {}, "restored_from": None,
               "zones": [], "decisions": [{"id": "sec-token", "mark": "approve", "choice": None, "comment": ""}]}

# what each address needs to be called well: the step it is called on, its body,
# and a call that must come first
NEEDS = {
    ("GET", "/api/project"): {"params": {"path": "/tmp"}},
    ("POST", "/api/designs"): {"json": {"name": "Bulk import", "feature": "Import many notes."}},
    ("PUT", "/api/designs/{design}/mode"): {"json": {"mode": "basic"}},
    ("POST", "/api/designs/{design}/steps/{step}/rounds/{n}/restore"): {"json": {"note": "back to round 2"}},
    ("PUT", "/api/designs/{design}/steps/{step}/changes"): {"json": MAP_CHANGES},
    ("POST", "/api/designs/{design}/steps/{step}/stop"): {"first": "/steps/map/run"},
    ("POST", "/api/designs/{design}/steps/{step}/reopen"): {"step": "zones"},
    ("POST", "/api/designs/{design}/handover"): {"design": "done-sample"},  # only a finished design has a plan to hand over
}


@pytest.fixture
def client():
    return TestClient(create_app())


def address(path: str, step: str = "map", design: str = DESIGN) -> str:
    return path.format(design=design, step=step, n=2)


@pytest.mark.parametrize("method,path,takes,answers,what", ROUTES, ids=[f"{m} {p}" for m, p, *_ in ROUTES])
def test_address_answers_with_its_shape(client, method, path, takes, answers, what):
    needs = NEEDS.get((method, path), {})
    assert (takes is None) == ("json" not in needs), "the contract and this test disagree on the body"
    if "first" in needs:
        assert client.post(f"/api/designs/{DESIGN}{needs['first']}", params=Q).status_code == 200
    reply = client.request(method, address(path, needs.get("step", "map"), needs.get("design", DESIGN)),
                           params=needs.get("params", Q), json=needs.get("json"))
    assert reply.status_code == 200, reply.text
    if answers is dict:
        assert isinstance(reply.json(), dict)
    else:
        # the answer has exactly the fields of the contract's shape, with the right types
        assert reply.json().keys() == answers.model_fields.keys()
        answers.model_validate(reply.json(), strict=True)


def test_no_address_outside_the_contract_and_none_missing(client):
    served = {(m, r.path) for r in client.app.routes if r.path.startswith("/api") for m in r.methods}
    assert served == {(m, p) for m, p, *_ in ROUTES}


@pytest.mark.parametrize("method,url,code", [
    ("GET", "/api/nope", 404),
    ("GET", f"/api/designs/no-such-design/state?project=/tmp", 404),
    ("GET", f"/api/designs/{DESIGN}/state", 422),  # the project folder is not named
    ("GET", f"/api/designs/{DESIGN}/steps/map/rounds/99?project=/tmp", 404),
    ("POST", f"/api/designs/{DESIGN}/steps/map/stop?project=/tmp", 409),  # nothing is running
    ("DELETE", f"/api/designs/{DESIGN}/state?project=/tmp", 405),
])
def test_a_refusal_has_the_refusal_shape(client, method, url, code):
    reply = client.request(method, url)
    assert reply.status_code == code
    assert reply.json().keys() == Refusal.model_fields.keys()
    Refusal.model_validate(reply.json(), strict=True)


def test_run_round_twice_is_refused_and_marking_is_off_while_running(client):
    run = f"/api/designs/{DESIGN}/steps/map/run"
    assert client.post(run, params=Q).json()["state"] == "running"
    assert client.post(run, params=Q).status_code == 409
    assert client.put(f"/api/designs/{DESIGN}/steps/map/changes", params=Q, json=MAP_CHANGES).status_code == 409


def test_saved_changes_are_found_again_and_old_round_changes_are_refused(client):
    url = f"/api/designs/{DESIGN}/steps/map/changes"
    saved = client.put(url, params=Q, json=MAP_CHANGES)
    assert saved.status_code == 200 and saved.json() == MAP_CHANGES
    assert client.get(url, params=Q).json() == MAP_CHANGES
    assert client.put(url, params=Q, json={**MAP_CHANGES, "round": 3}).status_code == 409


def test_the_map_page_loads_from_the_server(client):
    page = client.get("/map/")
    assert page.status_code == 200 and "<script src=\"data.js\">" in page.text
    for name in ("data.js", "rounds.js", "why-small.js", "data-large.js", "sky.js"):
        assert client.get(f"/map/{name}").status_code == 200
    assert client.get("/", follow_redirects=False).headers["location"] == "/map/"


# the folder picker of the first screen; the real server serves the very same function
def test_browse_lists_folders_only_sorted_by_lowercase_name(client, tmp_path):
    for name in ("beta", "Alpha", ".git", "gamma/deep"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "a-file.txt").write_text("never read")
    here = tmp_path.resolve()
    got = client.get("/api/browse", params={"path": str(tmp_path)}).json()
    assert got == {"path": str(here), "parent": str(here.parent),
                   "entries": [{"name": n, "path": str(here / n)} for n in (".git", "Alpha", "beta", "gamma")]}


def test_browse_starts_at_home_and_the_root_has_no_parent(client):
    home = str(Path.home().resolve())
    assert client.get("/api/browse").json()["path"] == home
    assert client.get("/api/browse", params={"path": "~"}).json()["path"] == home
    assert client.get("/api/browse", params={"path": "/"}).json()["parent"] is None


def test_browse_refuses_what_is_not_a_folder_and_what_it_cannot_read(client, tmp_path):
    (tmp_path / "file").write_text("x")
    (tmp_path / "locked").mkdir()
    for path in (tmp_path / "nope", tmp_path / "file", "relative/path"):
        reply = client.get("/api/browse", params={"path": str(path)})
        assert (reply.status_code, reply.json()) == (404, {"error": "This folder does not exist."})
    os.chmod(tmp_path / "locked", 0)
    try:
        reply = client.get("/api/browse", params={"path": str(tmp_path / "locked")})
    finally:
        os.chmod(tmp_path / "locked", 0o755)
    assert (reply.status_code, reply.json()) == (403, {"error": "This folder cannot be opened."})


def test_the_real_server_browses_the_same_way(tmp_path):
    from design_companion.server.app import create_app as real
    (tmp_path / "one").mkdir()
    got = TestClient(real()).get("/api/browse", params={"path": str(tmp_path)}).json()
    assert [e["name"] for e in got["entries"]] == ["one"]


def test_the_skeleton_stream_grows_while_its_round_runs_and_starts_over_with_the_next(client):
    at = "/api/designs/zones-sample"
    assert client.get(f"{at}/stream?project=/tmp").json() == {"start": None, "lines": [], "offset": 0, "skipped": False}
    client.post(f"{at}/steps/zones/run?project=/tmp")
    first = client.get(f"{at}/stream?project=/tmp").json()
    assert first["start"].startswith("Zones round 2, started ") and first["lines"][0] == first["start"]
    time.sleep(0.3)
    more = client.get(f"{at}/stream?project=/tmp&after={first['offset']}").json()
    assert more["lines"] and more["offset"] > first["offset"] and more["start"] == first["start"] and not more["skipped"]
    assert client.get(f"{at}/stream?project=/tmp").json()["lines"] == first["lines"] + more["lines"] + client.get(f"{at}/stream?project=/tmp&after={more['offset']}").json()["lines"]


def test_browse_says_no_such_folder_for_a_user_that_does_not_exist(client):
    reply = client.get("/api/browse", params={"path": "~nosuchuser-of-this-machine/x"})
    assert (reply.status_code, reply.json()) == (404, {"error": "This folder does not exist."})


def test_browse_leaves_out_a_bad_entry_and_keeps_the_rest(client, tmp_path):
    (tmp_path / "good").mkdir()
    (tmp_path / "loop").symlink_to(tmp_path / "loop")  # a link that points at itself
    reply = client.get("/api/browse", params={"path": str(tmp_path)})
    assert reply.status_code == 200 and [e["name"] for e in reply.json()["entries"]] == ["good"]

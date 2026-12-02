"""Every address of the contract answers with the shape the contract names, on the real server and on the sample server.

The pages are built and tested against the sample server; the real server is what the owner runs. One loop over the
contract calls every address on both, as the pages call it, so the two cannot drift apart.
"""
import json
import os
import shutil
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from design_companion import runner
from design_companion.server import app as real, skeleton
from design_companion.server.contract import ROUTES, Refusal
from design_companion.store import Design

SAMPLE = Path(__file__).parent / "sample_project"
SAMPLE_MAPS = json.loads((Path(skeleton.__file__).parent / "sample" / "rounds.json").read_text())
DESIGN = "team-invitations"  # on both servers: zones accepted, the map open with 4 rounds
MAP_CHANGES = {"map_id": DESIGN, "round": 4, "sent_by": "human", "settings": {}, "restored_from": None,
               "zones": [], "decisions": [{"id": "sec-token", "mark": "approve", "choice": None, "comment": ""}]}

# what each address needs to be called well: the step it is called on, its body, its query, and a call that must come first
NEEDS = {
    ("GET", "/api/project"): {"path": True},  # the project folder goes in ?path=
    ("POST", "/api/designs"): {"json": {"name": "Bulk import", "feature": "Import many notes."}},
    ("PUT", "/api/designs/{design}/mode"): {"json": {"mode": "basic"}},
    ("POST", "/api/designs/{design}/steps/{step}/rounds/{n}/restore"): {"json": {"note": "back to round 2"}},
    ("PUT", "/api/designs/{design}/steps/{step}/changes"): {"json": MAP_CHANGES},
    ("POST", "/api/designs/{design}/steps/{step}/stop"): {"first": "/steps/map/run"},
    ("POST", "/api/designs/{design}/steps/{step}/reopen"): {"step": "zones"},
}


def until(ok, what: str) -> None:
    for _ in range(250):
        if ok():
            return
        time.sleep(0.02)
    raise AssertionError(what)


class Server:
    """One server holding the sample design. On the real server it is a design folder on disk, and the round's worker
    waits until `done()` lets it end (with no hand-in, so the round ends stopped)."""

    def __init__(self, kind: str, tmp_path: Path):
        self.kind, self.go = kind, threading.Event()
        if kind == "sample":
            self.project, self.client = Path("/tmp"), TestClient(skeleton.create_app())
            return
        self.project = tmp_path / "p"
        shutil.copytree(SAMPLE, self.project, ignore=shutil.ignore_patterns("__pycache__"))
        self.design = Design.create(self.project, DESIGN, "Team invitations by email", "Let a team owner invite people by email.")
        self.design.update_state(mode="basic", step="map")
        self.design.write_round("zones", {"round": 1})
        self.design.update_step("zones", accepted=True)
        for m in SAMPLE_MAPS:
            self.design.write_round("map", m)

        def call(*_a, **_kw):
            self.go.wait(5)
            return runner.Result(session_id="s", is_error=False, result="", models_used=[], stopped=False, exit_code=0)

        app = real.create_app(call=call)
        skeleton._check_contract(app)  # it serves every address of the contract, and nothing else under /api
        self.client = TestClient(app)

    def q(self) -> dict:
        return {"project": str(self.project)}

    def running(self) -> bool:
        return self.client.get(f"/api/designs/{DESIGN}/status", params=self.q()).json().get("state") == "running"

    def started(self) -> bool:
        """The real server starts a round in a thread: the state file says so a moment after Run answers."""
        return self.kind == "sample" or self.design.state()["steps"]["map"]["status"] == "running"

    def done(self) -> None:
        self.go.set()
        if self.kind == "real":  # the round's thread ends before the folder is left behind
            until(lambda: self.design.dir.exists() is False or not self.running(), "the round did not end")


SERVERS = ["real", "sample"]


@pytest.mark.parametrize("kind", SERVERS)
def test_every_address_of_the_contract_answers_in_its_shape(kind, tmp_path):
    for i, (method, path, takes, answers, _) in enumerate(ROUTES):
        needs = NEEDS.get((method, path), {})
        assert (takes is None) == ("json" not in needs), "the contract and this test disagree on the body"
        server = Server(kind, tmp_path / str(i))  # a fresh design for each address: what one call changes is not the next one's start
        if "first" in needs:
            assert server.client.post(f"/api/designs/{DESIGN}{needs['first']}", params=server.q()).status_code == 200
            until(server.started, "the round did not start")
        params = {"path": str(server.project)} if "path" in needs else server.q()
        reply = server.client.request(method, path.format(design=DESIGN, step=needs.get("step", "map"), n=2), params=params, json=needs.get("json"))
        server.done()
        assert reply.status_code == 200, (kind, method, path, reply.text)
        if answers is dict:
            assert isinstance(reply.json(), dict), (kind, method, path)
        else:  # exactly the fields of the contract's shape, with the right types
            assert reply.json().keys() == answers.model_fields.keys(), (kind, method, path)
            answers.model_validate(reply.json(), strict=True)


@pytest.mark.parametrize("kind", SERVERS)
def test_every_refusal_has_the_refusal_shape(kind, tmp_path):
    server = Server(kind, tmp_path)
    q = server.q()
    for method, url, params, code in [
        ("GET", "/api/nope", {}, 404),
        ("GET", "/api/designs/no-such-design/state", q, 404),
        ("GET", f"/api/designs/{DESIGN}/state", {}, 422),  # the project folder is not named
        ("GET", f"/api/designs/{DESIGN}/steps/map/rounds/99", q, 404),
        ("POST", f"/api/designs/{DESIGN}/steps/map/stop", q, 409),  # nothing is running
        ("DELETE", f"/api/designs/{DESIGN}/state", q, 405),
    ]:
        reply = server.client.request(method, url, params=params)
        assert reply.status_code == code, (kind, method, url, reply.text)
        assert reply.json().keys() == Refusal.model_fields.keys(), (kind, method, url)
        Refusal.model_validate(reply.json(), strict=True)


@pytest.fixture
def client():
    return TestClient(skeleton.create_app())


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
    (tmp_path / "one").mkdir()
    got = TestClient(real.create_app()).get("/api/browse", params={"path": str(tmp_path)}).json()
    assert [e["name"] for e in got["entries"]] == ["one"]


def test_browse_says_no_such_folder_for_a_user_that_does_not_exist(client):
    reply = client.get("/api/browse", params={"path": "~nosuchuser-of-this-machine/x"})
    assert (reply.status_code, reply.json()) == (404, {"error": "This folder does not exist."})


def test_browse_leaves_out_a_bad_entry_and_keeps_the_rest(client, tmp_path):
    (tmp_path / "good").mkdir()
    (tmp_path / "loop").symlink_to(tmp_path / "loop")  # a link that points at itself
    reply = client.get("/api/browse", params={"path": str(tmp_path)})
    assert reply.status_code == 200 and [e["name"] for e in reply.json()["entries"]] == ["good"]

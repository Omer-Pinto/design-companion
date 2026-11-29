"""Shared by the end-to-end tests: the real server as its own process (Opus 5.5), a temp copy of the sample project, a headless browser.

Every test here starts real Claude Code sessions and is marked real_claude. Never opens a browser window.
"""
import json
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from design_companion import runner

REPO = Path(__file__).resolve().parents[2]


class Site:
    """The real server on a free port. stop() ends it the polite way, kill() the way a crash does; start() brings it back."""

    def __init__(self, log: Path):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url, self.log, self.proc = f"http://127.0.0.1:{self.port}", log, None

    def start(self):
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "design_companion.server", "--host", "127.0.0.1", "--port", str(self.port), "--model", runner.OPUS],
            cwd=REPO, stdout=self.log.open("a"), stderr=subprocess.STDOUT)
        for _ in range(200):
            try:
                urllib.request.urlopen(self.url + "/app/")
                return self
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("the server did not start: " + self.log.read_text()[-500:])

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(20)

    def kill(self):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGKILL)
            self.proc.wait(20)


@pytest.fixture
def project(tmp_path):
    """A copy of the sample project, as a git repository with one commit, so a test can see what was touched."""
    p = tmp_path / "project"
    shutil.copytree(REPO / "tests" / "sample_project", p, ignore=shutil.ignore_patterns("__pycache__"))
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start"]):
        subprocess.run(["git", *cmd], cwd=p, check=True)
    return p


@pytest.fixture
def site(tmp_path):
    s = Site(tmp_path / "server.log").start()
    yield s
    s.stop()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    pg = browser.new_page(viewport={"width": 1600, "height": 1000})
    yield pg
    pg.close()


def q(project: Path) -> str:
    return urllib.parse.quote(str(project), safe="")


def api(site: Site, project: Path, design: str, path: str):
    """Read one of the design's links, as the pages do."""
    with urllib.request.urlopen(f"{site.url}/api/designs/{design}{path}?project={q(project)}") as r:
        return json.load(r)


def wait_not_running(site: Site, project: Path, design: str, minutes: float = 15) -> dict:
    """The status once no round runs."""
    end = time.time() + minutes * 60
    while time.time() < end:
        s = api(site, project, design, "/status")
        if s["state"] != "running":
            return s
        time.sleep(2)
    raise AssertionError(f"still running after {minutes} minutes")

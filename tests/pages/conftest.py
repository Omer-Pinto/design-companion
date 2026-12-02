"""Shared by the page tests: the skeleton server on a free port, and a headless browser page.

Never opens a browser window. Uses the Chrome already installed on the machine.
"""
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from design_companion.server import skeleton
from design_companion.server.skeleton import create_app


def pytest_configure(config):
    config.addinivalue_line("markers", "quick_rounds: the sample server's running round arrives after 1.5 s, not 3 s "
                            "(for a test that waits for a round to arrive, not one that watches it run)")


@pytest.fixture
def server_url(request, monkeypatch):
    """A fresh skeleton server per test, so one test's marks never reach another."""
    if request.node.get_closest_marker("quick_rounds"):
        monkeypatch.setattr(skeleton, "ROUND_SECONDS", 1.5)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    yield page
    page.close()

import os
import subprocess
import sys
from pathlib import Path

from design_companion import runner as r


def test_live_lines():
    proj = Path("/p")
    assert r.live_line("Read", {"file_path": "/p/notes/service.py"}, proj) == "Reading notes/service.py"
    assert r.live_line("Grep", {}, proj) == "Searching"
    assert r.live_line("Write", {"file_path": "/p/.design-companion/map.json"}, proj) == "Writing the map"
    assert r.live_line("Whatever", {}) == "Working"


def test_command_per_model():
    default = r.build_command("hi")
    assert default[default.index("--model") + 1] == r.FABLE
    assert default[default.index("--fallback-model") + 1] == r.OPUS
    opus = r.build_command("hi", model=r.OPUS)
    assert "--fallback-model" not in opus and opus[opus.index("--model") + 1] == r.OPUS


def test_command_resume():
    cmd = r.build_command("hi", "abc")
    assert cmd[cmd.index("--resume") + 1] == "abc" and "--append-system-prompt" not in cmd


def test_clean_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/owner/config")  # the owner's own setting stays
    env = r.build_env()
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDECODE" not in env
    assert env["CLAUDE_CONFIG_DIR"] == "/owner/config"


def test_is_alive():
    assert r.is_alive(os.getpid())
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    assert not r.is_alive(p.pid)


def test_command_loads_the_plugin_and_skips_permission_checks():
    cmd = r.build_command("hi", plugin=Path("/p"))
    assert cmd[:3] == ["claude", "-p", "hi"]
    assert "--plugin-dir=/p" in cmd and "--dangerously-skip-permissions" in cmd
    assert not [c for c in cmd if c.startswith(("--add-dir", "--allowedTools", "--permission-mode"))]
    assert f"--plugin-dir={r.PLUGIN}" in r.build_command("hi")


def test_live_line_for_a_skill():
    assert r.live_line("Skill", {"skill": "design-companion:map-round"}) == "Loading the skill map-round"

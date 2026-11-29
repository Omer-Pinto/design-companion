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


def test_command_resume_and_skills():
    cmd = r.build_command("hi", "abc", ("one", "two"))
    assert cmd[cmd.index("--resume") + 1] == "abc"
    assert cmd[cmd.index("--append-system-prompt") + 1] == "one\n\ntwo"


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


def test_command_adds_folders_and_tools_without_swallowing_the_prompt():
    cmd = r.build_command("hi", add_dirs=("/s",), allowed_tools=("Bash(a b:*)", "Bash(c:*)"))
    assert cmd[:3] == ["claude", "-p", "hi"]
    assert cmd[-3:] == ["--add-dir=/s", "--allowedTools=Bash(a b:*)", "--allowedTools=Bash(c:*)"]
    assert "--permission-mode" not in cmd and "--add-dir" not in r.build_command("hi")

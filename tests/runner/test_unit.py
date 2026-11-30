import json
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


# the shapes of a real session's stream (Claude Code 2.1, `-p --output-format stream-json --verbose`), cut to what is read
AGENT = "toolu_01YF"
STREAM = [
    ({"type": "system", "subtype": "init", "skills": []}, []),
    ({"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "", "signature": "CAQS"}]}, "parent_tool_use_id": None}, []),
    ({"type": "assistant", "message": {"content": [{"type": "text", "text": "I will run each step.\n\nFirst the list."}]}, "parent_tool_use_id": None},
     ["I will run each step.", "", "First the list."]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "echo hello; ls", "description": "List"}}]}},
     ["> Bash: echo hello; ls"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "cat <<EOF\na\nEOF"}}]}},
     ["> Bash: cat <<EOF ... (2 more lines)"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t1", "type": "tool_result", "content": "hello\na.txt", "is_error": False}]}},
     ["  | hello", "  | a.txt"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t1", "type": "tool_result", "content": "", "is_error": False}]}}, []),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "/p/notes/service.py"}}]}},
     ["> Read: notes/service.py"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t2", "type": "tool_result", "content": "\n".join(f"{i}\tline" for i in range(1, 9))}]}},
     [*(f"  | {i}\tline" for i in range(1, 6)), "  | ... (3 more lines)"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t2", "type": "tool_result", "content": "x" * 900}]}}, ["  | " + "x" * 300]),
    ({"type": "user", "message": {"content": [{"type": "tool_result", "content": "File does not exist.", "is_error": True, "tool_use_id": "t3"}]}},
     ["  ! File does not exist."]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t4", "name": "Edit", "input": {"file_path": "/p/.design-companion/d/map/incoming.json", "old_string": "a", "new_string": "b"}}]}},
     ["> Edit: .design-companion/d/map/incoming.json"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t5", "name": "Grep", "input": {"pattern": "def save", "path": "/p/notes"}}]}},
     ["> Grep: def save in notes"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t6", "name": "Glob", "input": {"pattern": "**/*.py"}}]}}, ["> Glob: **/*.py"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t7", "name": "Skill", "input": {"skill": "design-companion:map-round"}}]}},
     ["> Skill: design-companion:map-round"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": AGENT, "name": "Agent", "input": {"description": "Echo sub test", "prompt": "long", "subagent_type": "general-purpose"}}]}},
     ["> Agent: Echo sub test"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": AGENT, "type": "tool_result", "content": [{"type": "text", "text": "Async agent launched."}]}]}},
     ["  | Async agent launched."]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t8", "name": "Bash", "input": {"command": "echo sub"}}]}, "parent_tool_use_id": AGENT},
     ["    > Bash: echo sub"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t8", "type": "tool_result", "content": "sub", "is_error": False}]}, "parent_tool_use_id": AGENT},
     ["      | sub"]),
    ({"type": "assistant", "message": {"content": [{"type": "text", "text": "sub"}]}, "parent_tool_use_id": AGENT}, ["    sub"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t9", "name": "TodoWrite", "input": {"todos": []}}]}}, ['> TodoWrite: {"todos": []}']),
    ({"type": "user", "message": {"content": "a plain text of the user"}}, []),
    ({"type": "system", "subtype": "task_started", "description": "Echo sub test"}, []),
    ({"type": "rate_limit_event", "rate_limit_info": {}}, []),
    ({"type": "result", "subtype": "success", "is_error": False, "result": "Done."}, []),
    ({"type": "result", "is_error": True, "result": "No conversation found with session ID: x"}, ["  ! No conversation found with session ID: x"]),
]


def test_stream_lines_of_every_kind_of_event():
    for event, lines in STREAM:
        assert r.stream_lines(event, Path("/p")) == lines, event


def fake_claude(tmp_path, monkeypatch, events):
    """A `claude` on the PATH that prints these lines and ends."""
    (tmp_path / "out.txt").write_text("\n".join(e if isinstance(e, str) else json.dumps(e) for e in events) + "\n")
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir()
    exe.write_text(f"#!/bin/sh\ncat {tmp_path / 'out.txt'}\n")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{exe.parent}{os.pathsep}{os.environ['PATH']}")


def test_run_hands_the_stream_on_and_a_bad_event_or_a_failing_reader_does_not_end_the_call(tmp_path, monkeypatch):
    text = {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello"}]}}
    done = {"type": "result", "is_error": False, "result": "ok", "session_id": "s1"}
    fake_claude(tmp_path, monkeypatch, ["not json", {"type": "user", "message": {"content": [5]}}, text, done])
    got = []
    assert r.run(tmp_path, "hi", on_stream=got.append).result == "ok" and got == [["hello"]]

    def full_disk(lines):
        raise OSError("no space left")
    assert r.run(tmp_path, "hi", on_stream=full_disk).is_error is False
    assert r.run(tmp_path, "hi").result == "ok"  # nobody reads it

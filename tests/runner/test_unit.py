import json
import os
import subprocess
import sys
from pathlib import Path

from design_companion import runner as r


def test_live_lines():
    proj = Path("/p")
    assert r.live_line("Read", {"file_path": "/p/notes/service.py"}, proj) == "Reading notes/service.py"
    assert r.live_line("Grep", {}, proj) == "Searching the code"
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


# the shapes of a real session's stream (Claude Code 2.1, `-p --output-format stream-json --verbose`), with only the ids shortened
AGENT = "toolu_01YF"
LONG, MANY = "x" * 100_000, "\n".join(f"{i}\tline" for i in range(1, 5001))
STREAM = [
    ({"type": "system", "subtype": "init", "cwd": "/p", "session_id": "s", "tools": ["Task", "Bash"], "model": "claude-fable-5-2", "claude_code_version": "2.1.332", "skills": []},
     [":: session started", "::   model: claude-fable-5-2", "::   claude_code_version: 2.1.332", "::   cwd: /p"]),
    ({"type": "system", "subtype": "hook_response", "hook_name": "SessionStart:startup", "output": "Be short.\nBe kind.", "uuid": "u", "session_id": "s"},
     [":: hook_response", "::   hook_name: SessionStart:startup", "::   output: Be short.", "::     Be kind."]),
    ({"type": "system", "subtype": "task_started", "task_id": "a1", "description": "Echo sub test", "is_backgrounded": True, "uuid": "u", "session_id": "s"},
     [":: task_started", "::   task_id: a1", "::   description: Echo sub test", "::   is_backgrounded: true"]),
    ({"type": "system", "subtype": "task_notification", "task_id": "a1", "status": "completed", "summary": "sub"},
     [":: task_notification", "::   task_id: a1", "::   status: completed", "::   summary: sub"]),
    *(({"type": "system", "subtype": quiet, "estimated_tokens": 50, "tasks": [], "patch": {"status": "completed"}}, []) for quiet in sorted(r.QUIET)),
    ({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "resetsAt": 1796054400}}, []),
    ({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 1796054400, "rateLimitType": "five_hour"}},
     [":: rate limit", "::   status: rejected", "::   resetsAt: 1796054400", "::   rateLimitType: five_hour"]),
    ({"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "", "signature": "CAQS"}]}, "parent_tool_use_id": None}, []),
    ({"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "First the list.\nThen the file.", "signature": "CAQS"}]}},
     ["  ~ First the list.", "  ~ Then the file."]),
    ({"type": "assistant", "message": {"content": [{"type": "text", "text": "I will run each step.\n\nFirst the list."}]}, "parent_tool_use_id": None},
     ["I will run each step.", "", "First the list."]),
    ({"type": "assistant", "message": {"content": [{"type": "text", "text": LONG}]}}, [LONG]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "echo hello; ls", "description": "List"}, "caller": {"type": "direct"}}]}},
     ["> Bash", ">   command: echo hello; ls", ">   description: List"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "cat <<EOF\na\nEOF", "timeout": 5000}}]}},
     ["> Bash", ">   command: cat <<EOF", ">     a", ">     EOF", ">   timeout: 5000"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t1", "type": "tool_result", "content": "hello\na.txt", "is_error": False}]}},
     ["  | hello", "  | a.txt"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t1", "type": "tool_result", "content": "", "is_error": False}]}}, []),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "/p/notes/service.py"}}]}},
     ["> Read", ">   file_path: /p/notes/service.py"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t2", "type": "tool_result", "content": MANY}]}}, [f"  | {i}\tline" for i in range(1, 5001)]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t2", "type": "tool_result", "content": LONG}]}}, ["  | " + LONG]),
    ({"type": "user", "message": {"content": [{"type": "tool_result", "content": "File does not exist.\nNote: you are in /p.", "is_error": True, "tool_use_id": "t3"}]}},
     ["  ! File does not exist.", "  ! Note: you are in /p."]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t4", "name": "Edit", "input": {"file_path": "/p/a.py", "old_string": "a = 1\nb = 2", "new_string": "a = 3", "replace_all": False}}]}},
     ["> Edit", ">   file_path: /p/a.py", ">   old_string: a = 1", ">     b = 2", ">   new_string: a = 3", ">   replace_all: false"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t4", "name": "Write", "input": {"file_path": "/p/a.py", "content": MANY}}]}},
     ["> Write", ">   file_path: /p/a.py", ">   content: 1\tline", *(f">     {i}\tline" for i in range(2, 5001))]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t5", "name": "Grep", "input": {"pattern": "def save", "path": "/p/notes", "-n": True}}]}},
     ["> Grep", ">   pattern: def save", ">   path: /p/notes", ">   -n: true"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t7", "name": "Skill", "input": {"skill": "design-companion:map-round"}}]}},
     ["> Skill", ">   skill: design-companion:map-round"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": AGENT, "name": "Agent", "input": {"description": "Echo sub test", "prompt": "Run: echo sub\n\nReply with the output.", "subagent_type": "general-purpose"}}]}},
     ["> Agent", ">   description: Echo sub test", ">   prompt: Run: echo sub", ">     ", ">     Reply with the output.", ">   subagent_type: general-purpose"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": AGENT, "type": "tool_result", "content": [{"type": "text", "text": "Async agent launched.\nagentId: a1"}, {"type": "image", "source": {"data": "QUJD"}}]}]}},
     ["  | Async agent launched.", "  | agentId: a1", '  | {"type": "image", "source": {"data": "QUJD"}}']),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t2", "type": "tool_result", "content": ["a plain string", 5, {"type": "text", "text": "then text"}]}]}},
     ["  | a plain string", "  | 5", "  | then text"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t8", "name": "Bash", "input": {"command": "echo sub"}}]}, "parent_tool_use_id": AGENT},
     ["    > Bash", "    >   command: echo sub"]),
    ({"type": "user", "message": {"content": [{"tool_use_id": "t8", "type": "tool_result", "content": "sub", "is_error": False}]}, "parent_tool_use_id": AGENT},
     ["      | sub"]),
    ({"type": "assistant", "message": {"content": [{"type": "text", "text": "sub"}]}, "parent_tool_use_id": AGENT}, ["    sub"]),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t9", "name": "TodoWrite", "input": {"todos": [{"content": "é"}]}}]}},
     ["> TodoWrite", ">   todos: [", ">       {", '>         "content": "é"', ">       }", ">     ]"]),
    ({"type": "assistant", "message": {"content": [{"type": "redacted_thinking", "data": "abc"}]}}, [':: {"type": "redacted_thinking", "data": "abc"}']),
    ({"type": "user", "message": {"content": "a plain text\nfor the agent"}}, ["<< a plain text", "<< for the agent"]),
    ({"type": "user", "message": {"content": [{"type": "text", "text": "The skill's own words."}]}}, ["<< The skill's own words."]),
    ({"type": "result", "subtype": "success", "is_error": False, "result": "Done.\nTwo zones.", "total_cost_usd": 0.02},
     [":: the call ended", "::   Done.", "::   Two zones."]),
    ({"type": "result", "is_error": True, "result": "No conversation found with session ID: x"},
     [":: the call ended with an error", "  ! No conversation found with session ID: x"]),
]


def test_stream_lines_of_every_kind_of_event_whole():
    for event, lines in STREAM:
        assert r.stream_lines(event) == lines, str(event)[:200]


def fake_claude(tmp_path, monkeypatch, events, then=""):
    """A `claude` on the PATH that prints these lines, then runs `then` (Python), and ends. Ctrl-C ends it as it ends a real one,
    even when the tests run where Ctrl-C is ignored."""
    (tmp_path / "out.txt").write_text("\n".join(e if isinstance(e, str) else json.dumps(e) for e in events) + "\n")
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir(exist_ok=True)
    exe.write_text(f"#!{sys.executable}\nimport signal, sys, time\nsignal.signal(signal.SIGINT, signal.SIG_DFL)\n"
                   f"sys.stdout.write(open({str(tmp_path / 'out.txt')!r}).read())\nsys.stdout.flush()\n{then}\n")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{exe.parent}{os.pathsep}{os.environ['PATH']}")


INIT = {"type": "system", "subtype": "init", "session_id": "s1", "model": "claude-fable-5-2"}


def test_stop_interrupts_the_call_and_its_result_says_it_was_stopped(tmp_path, monkeypatch):
    """The human's Stop: the agent's process and what it started end at once, and the result says it was a stop, not a failure."""
    fake_claude(tmp_path, monkeypatch, [INIT], then="import subprocess; subprocess.Popen(['sleep', '20']); time.sleep(20)")
    pids = []
    result = r.run(tmp_path, "hi", on_start=pids.append, on_stream=lambda lines: r.stop(pids[0]))  # Stop as soon as it speaks
    assert result.stopped is True and result.session_id == "s1" and result.exit_code != 0
    assert not r.is_alive(pids[0])
    r.stop(pids[0])  # a Stop that comes after the call ended does no harm


def test_a_call_that_crashes_is_an_error_in_its_own_words_and_not_a_stop(tmp_path, monkeypatch):
    fake_claude(tmp_path, monkeypatch, [INIT], then="sys.stderr.write('Error: the connection was lost\\n'); sys.exit(3)")
    crashed = r.run(tmp_path, "hi")
    assert (crashed.is_error, crashed.stopped, crashed.exit_code, crashed.session_id) == (True, False, 3, "s1")
    assert "the connection was lost" in crashed.result
    # a call that ends with an error code is an error even when its last event says it went well
    (tmp_path / "bin" / "claude").unlink()
    fake_claude(tmp_path, monkeypatch, [INIT, {"type": "result", "is_error": False, "result": "ok", "session_id": "s1"}], then="sys.exit(1)")
    assert r.run(tmp_path, "hi").is_error is True


def test_run_hands_the_stream_on_and_a_bad_event_or_a_failing_reader_does_not_end_the_call(tmp_path, monkeypatch):
    text = {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello"}]}}
    done = {"type": "result", "is_error": False, "result": "ok", "session_id": "s1"}
    fake_claude(tmp_path, monkeypatch, ["not json", {"type": "user", "message": {"content": [5]}}, text, done])
    got = []
    assert r.run(tmp_path, "hi", on_stream=got.append).result == "ok" and got == [["hello"], [":: the call ended", "::   ok"]]

    def full_disk(lines):
        raise OSError("no space left")
    assert r.run(tmp_path, "hi", on_stream=full_disk).is_error is False
    assert r.run(tmp_path, "hi").result == "ok"  # nobody reads it

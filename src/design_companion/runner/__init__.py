"""Runs Claude Code with no terminal: start a session, continue it, watch it, stop it."""
import contextlib
import json
import os
import signal
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

FABLE = "claude-fable-5-2"
OPUS = "claude-opus-5-5"
DESIGN_DIR = ".design-companion"
PLUGIN = Path(__file__).parents[3]  # the repository root is the plugin folder: its skills/ are the five skills

# Only these: the rest of the owner's CLAUDE_* and ANTHROPIC_* variables are his settings and stay.
NOT_PASSED_DOWN = {
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT",
    "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT", "CLAUDE_CODE_EXECPATH", "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_BRIDGE_SESSION_ID", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
}

_stopped: set[int] = set()  # process numbers of calls we stopped


@dataclass
class Result:
    session_id: str | None
    is_error: bool  # exit code 0 is not success: this is
    result: str
    models_used: list[str]
    stopped: bool
    permission_denials: list = field(default_factory=list)  # as Claude Code reports them
    skills: list[str] = field(default_factory=list)  # the skills the session announced when it started
    skills_used: list[str] = field(default_factory=list)  # the skills it invoked, through the Skill tool
    exit_code: int | None = None


def build_env() -> dict[str, str]:
    """The owner's own environment, minus an API key (his login is used) and minus what marks us a child of another session."""
    return {k: v for k, v in os.environ.items() if k not in NOT_PASSED_DOWN}


def build_command(prompt: str, session_id: str | None = None,
                  model: str = FABLE, plugin: Path = PLUGIN) -> list[str]:
    # `--flag=value`, so the flag cannot swallow what follows. No terminal, so no permission checks.
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--model", model, f"--plugin-dir={plugin}", "--dangerously-skip-permissions"]
    if model != OPUS:
        cmd += ["--fallback-model", OPUS]
    if session_id:
        cmd += ["--resume", session_id]
    return cmd


def _path(args: dict, project: Path | None) -> str:
    path = str(args.get("file_path") or args.get("path") or "")
    if project and path:
        try:
            path = str(Path(path).relative_to(project))
        except ValueError:
            pass
    return path


def live_line(tool: str, args: dict, project: Path | None = None) -> str:
    """A short plain line for one tool use."""
    path = _path(args, project)
    if tool == "Read":
        return f"Reading {path}".strip()
    if tool in ("Write", "Edit", "MultiEdit"):
        return "Writing the map" if DESIGN_DIR in Path(path).parts else f"Writing {path}".strip()
    if tool in ("Grep", "Glob"):
        return "Searching"
    if tool == "Bash":
        return "Running a command"
    if tool == "Skill":
        return f"Loading the skill {str(args.get('skill', '')).removeprefix('design-companion:')}".strip()
    if tool in ("Task", "Agent"):
        return "Asking a helper"
    return "Working"


STREAM_LINE, STREAM_RESULT, STREAM_TEXT = 300, 5, 200  # the longest line; the lines shown of a tool's result, and of one text of the agent


def _head(text, n: int) -> list[str]:
    lines = str(text).strip().splitlines()
    return [l[:STREAM_LINE] for l in lines[:n]] + ([f"... ({len(lines) - n} more lines)"] if len(lines) > n else [])


def stream_lines(event: dict, project: Path | None = None) -> list[str]:
    """What the page's "agent working" panel shows for one event of the stream, like a terminal:
    the agent's text, each tool with the part a human wants ("> "), the top of each result ("  | ", a failed one "  ! ").
    A helper's own events are indented. Thinking comes empty in the stream, and the system's events say nothing to a human: left out."""
    kind, out = event.get("type"), []
    content = (event.get("message") or {}).get("content")
    if kind == "result" and event.get("is_error"):
        out = [f"  ! {l}" for l in _head(event.get("result") or "the call ended with an error", STREAM_RESULT)]
    for b in content if kind in ("assistant", "user") and isinstance(content, list) else []:
        if b.get("type") == "text" and kind == "assistant":
            out += _head(b["text"], STREAM_TEXT)
        elif b.get("type") == "tool_use":
            tool, args = b["name"], b.get("input") or {}
            path = _path(args, project)
            part = (" ".join(_head(args.get("command", ""), 1)) if tool == "Bash"
                    else f"{args.get('pattern', '')}{' in ' + path if path else ''}" if tool in ("Grep", "Glob")
                    else args.get("skill", "") if tool == "Skill"
                    else args.get("description", "") if tool in ("Task", "Agent")
                    else path or json.dumps(args))
            out.append(f"> {tool}: {part}"[:STREAM_LINE])
        elif b.get("type") == "tool_result":
            c = b.get("content") or ""
            text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
            out += [f"  {'!' if b.get('is_error') else '|'} {l}" for l in _head(text, STREAM_RESULT)]
    return [("    " if event.get("parent_tool_use_id") else "") + l for l in out]


def run(project: Path, prompt: str, *, session_id: str | None = None,
        model: str = FABLE, plugin: Path = PLUGIN,
        on_line: Callable[[str], None] | None = None, on_start: Callable[[int], None] | None = None,
        on_session: Callable[[str], None] | None = None,
        on_stream: Callable[[list[str]], None] | None = None) -> Result:
    """One call; returns when it ends. on_start gets the process number as soon as it exists, on_session the session id as soon as the call names it,
    on_stream the lines of stream_lines for every event that has some."""
    errors = tempfile.TemporaryFile("w+")  # a file, so a chatty stderr cannot block the call
    p = subprocess.Popen(build_command(prompt, session_id, model, plugin), cwd=project, env=build_env(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, text=True, start_new_session=True)
    final: dict = {}
    sid = session_id
    announced: list[str] = []
    used: list[str] = []
    try:
        if on_start:
            on_start(p.pid)
        for raw in p.stdout:
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if on_stream:
                with contextlib.suppress(Exception):  # an event of a shape not seen before must not end the round
                    (lines := stream_lines(event, project)) and on_stream(lines)
            if event.get("session_id") and event["session_id"] != sid:
                sid = event["session_id"]
                on_session and on_session(sid)
            if event.get("type") == "system" and event.get("subtype") == "init":
                announced = event.get("skills", [])
            if event.get("type") == "result":
                final = event
            elif event.get("type") == "assistant":
                for block in event["message"]["content"]:
                    if block.get("type") == "tool_use":
                        if block["name"] == "Skill":
                            used.append(block.get("input", {}).get("skill", ""))
                        on_line and on_line(live_line(block["name"], block.get("input", {}), project))
        code = p.wait()
    finally:  # never leave a call running, whatever happened above
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    errors.seek(0)
    return Result(session_id=final.get("session_id", sid),
                  is_error=bool(final.get("is_error", True)) or code != 0,
                  result=final.get("result") or errors.read()[-500:],
                  models_used=list(final.get("modelUsage", {})), stopped=p.pid in _stopped,
                  permission_denials=final.get("permission_denials", []), skills=announced, skills_used=used,
                  exit_code=code)


def start(project: Path, prompt: str, **kw) -> Result:
    return run(project, prompt, **kw)


def continue_session(project: Path, session_id: str, prompt: str, **kw) -> Result:
    return run(project, prompt, session_id=session_id, **kw)


def stop(pid: int) -> None:
    """Interrupt a running call; the session stays usable."""
    _stopped.add(pid)
    with contextlib.suppress(ProcessLookupError):  # the call may have just ended
        os.killpg(pid, signal.SIGINT)


def is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True

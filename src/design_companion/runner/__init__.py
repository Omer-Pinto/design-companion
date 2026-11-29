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
    exit_code: int | None = None


def build_env() -> dict[str, str]:
    """The owner's own environment, minus an API key (his login is used) and minus what marks us a child of another session."""
    return {k: v for k, v in os.environ.items() if k not in NOT_PASSED_DOWN}


def build_command(prompt: str, session_id: str | None = None, skills: tuple[str, ...] = (),
                  model: str = FABLE, add_dirs: tuple[str, ...] = (), allowed_tools: tuple[str, ...] = ()) -> list[str]:
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--model", model]
    if model != OPUS:
        cmd += ["--fallback-model", OPUS]
    if session_id:
        cmd += ["--resume", session_id]
    if skills:
        cmd += ["--append-system-prompt", "\n\n".join(skills)]
    # Added only, no permission mode. The flags take lists, so one `--flag=value` each: they cannot swallow what follows.
    cmd += [f"--add-dir={x}" for x in add_dirs] + [f"--allowedTools={x}" for x in allowed_tools]
    return cmd


def live_line(tool: str, args: dict, project: Path | None = None) -> str:
    """A short plain line for one tool use."""
    path = args.get("file_path") or args.get("path") or ""
    if project and path:
        try:
            path = str(Path(path).relative_to(project))
        except ValueError:
            pass
    if tool == "Read":
        return f"Reading {path}".strip()
    if tool in ("Write", "Edit", "MultiEdit"):
        return "Writing the map" if DESIGN_DIR in Path(path).parts else f"Writing {path}".strip()
    if tool in ("Grep", "Glob"):
        return "Searching"
    if tool == "Bash":
        return "Running a command"
    if tool in ("Task", "Agent"):
        return "Asking a helper"
    return "Working"


def run(project: Path, prompt: str, *, session_id: str | None = None, skills: tuple[str, ...] = (),
        model: str = FABLE, add_dirs: tuple[str, ...] = (), allowed_tools: tuple[str, ...] = (),
        on_line: Callable[[str], None] | None = None, on_start: Callable[[int], None] | None = None) -> Result:
    """One call; returns when it ends. on_start gets the process number as soon as it exists."""
    errors = tempfile.TemporaryFile("w+")  # a file, so a chatty stderr cannot block the call
    p = subprocess.Popen(build_command(prompt, session_id, skills, model, add_dirs, allowed_tools), cwd=project, env=build_env(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, text=True, start_new_session=True)
    final: dict = {}
    sid = session_id
    try:
        if on_start:
            on_start(p.pid)
        for raw in p.stdout:
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            sid = event.get("session_id", sid)
            if event.get("type") == "result":
                final = event
            elif event.get("type") == "assistant" and on_line:
                for block in event["message"]["content"]:
                    if block.get("type") == "tool_use":
                        on_line(live_line(block["name"], block.get("input", {}), project))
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
                  permission_denials=final.get("permission_denials", []), exit_code=code)


def start(project: Path, prompt: str, skills: tuple[str, ...] = (), **kw) -> Result:
    return run(project, prompt, skills=skills, **kw)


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

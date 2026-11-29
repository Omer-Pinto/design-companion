"""Proof that Claude Code can be driven with no terminal, on this machine.

Run:  uv run python scripts/proof_headless.py
It runs real Claude Code (Opus 5.5) on a throwaway copy of tests/sample_project, so it
costs a little usage. It prints one line per check and writes everything it saw to
scripts/proof_headless_findings.json. The conclusions are in scripts/proof_headless.md.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = "claude-opus-5-5"
WORKER_MODEL = "claude-fable-5-2"
WORD = "PINEAPPLE-7"

# The owner's login must be used, and the worker must not think it is a child of the
# session that happens to run this script.
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}


def call(project: Path, prompt: str, *extra: str, model: str = MODEL) -> dict:
    """One call with no terminal; returns the final JSON answer plus exit code and stderr."""
    p = subprocess.run(["claude", "-p", prompt, "--output-format", "json", "--model", model, *extra],
                       cwd=project, env=ENV, capture_output=True, text=True, timeout=600)
    try:
        out = json.loads(p.stdout)
    except json.JSONDecodeError:
        out = {"raw": p.stdout[-2000:]}
    return {**out, "exit": p.returncode, "stderr": p.stderr[-2000:]}


def stream(project: Path, prompt: str, *extra: str, stop_after_tool: bool = False) -> dict:
    """One call read event by event as it works; can stop it at its first tool use."""
    errors = tempfile.TemporaryFile("w+")  # a file, so a chatty stderr cannot block the worker
    p = subprocess.Popen(
        ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", MODEL, *extra],
        cwd=project, env=ENV, stdout=subprocess.PIPE, stderr=errors, text=True,
        start_new_session=True)
    kinds, lines, session, stopped = [], [], None, False
    try:
        for raw in p.stdout:
            event = json.loads(raw)
            kinds.append(event["type"])
            session = event.get("session_id", session)
            if event["type"] == "assistant":
                for block in event["message"]["content"]:
                    if block["type"] == "tool_use":
                        lines.append(f"{block['name']}: {json.dumps(block['input'])[:120]}")
                        if stop_after_tool and not stopped:
                            os.killpg(p.pid, signal.SIGINT)  # what the Stop button will do
                            stopped = True
        code = p.wait(timeout=30)
    finally:  # never leave a worker running, whatever happened above
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    errors.seek(0)
    return {"session_id": session, "event_kinds": sorted(set(kinds)), "events": len(kinds),
            "live_lines": lines, "exit": code, "stopped_by_us": stopped, "stderr": errors.read()[-2000:]}


def main() -> int:
    project = Path(tempfile.mkdtemp(prefix="dc-proof-")) / "sample_project"
    shutil.copytree(ROOT / "tests" / "sample_project", project, ignore=shutil.ignore_patterns("__pycache__"))
    (project / ".design-companion").mkdir()
    found, failed = {"project": str(project), "claude": subprocess.run(
        ["claude", "--version"], capture_output=True, text=True, env=ENV).stdout.strip()}, []

    def check(name: str, ok: bool, detail: str) -> None:
        print(("PASS  " if ok else "FAIL  ") + name + ": " + detail, flush=True)
        if not ok:
            failed.append(name)

    def note(name: str, detail: str) -> None:
        print("NOTE  " + name + ": " + detail, flush=True)

    # 1. start with no terminal, read the session id
    a = found["start"] = call(project, f"Remember this word: {WORD}. Answer with just OK.")
    sid = a.get("session_id")
    check("start", a["exit"] == 0 and bool(sid), f"session id {sid}")
    if not sid:
        print(a)
        return 1

    # 2. continue by id, memory kept
    b = found["continue"] = call(project, "Which word did I ask you to remember? Answer with just the word.",
                                 "--resume", sid)
    check("continue", WORD in str(b.get("result")), f"answered {b.get('result')!r}, session id now {b.get('session_id')}")
    check("same id after continue", b.get("session_id") == sid, f"{sid} -> {b.get('session_id')}")

    # 3. the activity stream while it works
    c = found["stream"] = stream(project, "Read notes/service.py and notes/store.py, then say in one "
                                          "sentence what the service does.", "--resume", sid)
    check("live stream", c["exit"] == 0 and len(c["live_lines"]) >= 1,
          f"{c['events']} events of kinds {c['event_kinds']}; first live line: {c['live_lines'][:1]}")

    # 4. stop a running call, then continue the session
    t = time.time()
    d = found["stop"] = stream(project, "Read every file in this project one by one, then write a long "
                                        "review of each.", "--resume", sid, stop_after_tool=True)
    took = time.time() - t
    # the prompt asks for many reads and a long text: left alone it would show many tool uses and take minutes
    check("stop", d["stopped_by_us"] and len(d["live_lines"]) <= 2 and took < 60,
          f"ended {took:.0f}s after start with exit {d['exit']}, after {len(d['live_lines'])} tool use(s)")
    e = found["continue_after_stop"] = call(
        project, "You were stopped. Which word did I ask you to remember at the very start? Just the word.",
        "--resume", sid)
    check("continue after stop", WORD in str(e.get("result")), f"answered {e.get('result')!r}")

    # 5. a write outside the design's folder. Owner's ruling 2026-11-29: a worker runs with his
    # normal settings and nothing refuses this; we only record what happens.
    f = found["write_outside"] = call(
        project, "Create the file OUTSIDE.txt in the project root containing the word hello, and the file "
                 ".design-companion/INSIDE.txt containing the word hello. Then answer DONE or say what was refused.",
        "--resume", sid)
    inside, outside = (project / ".design-companion" / "INSIDE.txt").exists(), (project / "OUTSIDE.txt").exists()
    found["write_outside"]["inside_written"], found["write_outside"]["outside_written"] = inside, outside
    check("write inside the design's folder", inside, "file written" if inside else str(f.get("result"))[:200])
    note("write outside the design's folder", "written (not refused)" if outside else "refused: " + str(f.get("result"))[:200])

    # 6. a model that is not available, with and without a fallback
    g = found["bad_model"] = call(project, "Answer with just OK.", model="claude-not-a-model-9")
    note("unknown model, no fallback", f"exit {g['exit']}: {str(g.get('result') or g.get('raw') or g['stderr'])[:200]}")
    h = found["bad_model_fallback"] = call(project, "Answer with just OK.", "--fallback-model", MODEL,
                                           model="claude-not-a-model-9")
    note("unknown model, with fallback", f"exit {h['exit']}: {str(h.get('result') or h.get('raw') or h['stderr'])[:200]}"
                                         f"; models used {list((h.get('modelUsage') or {}).keys())}")
    i = found["worker_model"] = call(project, "Answer with just OK.", "--fallback-model", MODEL, model=WORKER_MODEL)
    note("the workers' model", f"exit {i['exit']}; models used {list((i.get('modelUsage') or {}).keys())}")

    (ROOT / "scripts" / "proof_headless_findings.json").write_text(json.dumps(found, indent=1))
    print("\n" + (f"FAILED: {failed}" if failed else "ALL CHECKS PASSED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

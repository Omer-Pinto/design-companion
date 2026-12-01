"""Skeleton server: every address of contract.py answers with fixed sample data.

Wave 4 replaces the insides with the design store and the round engine. Until then one
sample design exists, whatever project folder is named, and what the page saves is kept
in memory only.
"""
import copy
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as AnyHTTPException

from .contract import (ROUTES, DesignList, DesignState, DesignSummary, Folder, FolderEntry, Handover, LiveStatus, Log, ModeChoice,
                       NewDesign, ProjectInfo, Restore, Round, Step, StepResult, StepState, Stream)

WEB = Path(__file__).resolve().parents[3] / "web"
SAMPLE_ROUNDS = json.loads((Path(__file__).parent / "sample" / "rounds.json").read_text())
SESSION = "00000000-0000-4000-8000-00000000000{}"
ORDER = ["mode", "zones", "map", "tasks", "done"]
ROUND_SECONDS = 3  # the skeleton has no worker: a running round arrives by itself after this long
# a tasks round as the builder hands it in: the wave system's plan, its ledger, and the coverage of the sample map (waves, and flat)
SAMPLE_TASKS = json.loads((Path(__file__).parent / "sample" / "tasks.json").read_text())
SAMPLE_FLAT = json.loads((Path(__file__).parent / "sample" / "tasks-flat.json").read_text())
# a tasks round as an earlier version stored it: a list of tasks, each naming its decisions; the verdict lists every decision, at length
OLD_TASKS = {"mode": "flat", "plan": None, "uncovered": [{"decision": "api-rate", "why": "No task yet."}], "tasks": [
    {"id": "T1", "title": "One-time token", "summary": "Make the token.", "target": "new_token() returns a token and its hash.", "files": ["invites/tokens.py"],
     "place": None, "covers": [{"decision": "sec-token", "extent": "full"}], "waits_on": []}],
    "review": {"verdict": "good", "passes": 0, "summary": "Every decision that can be built is covered. " * 6, "plan_faults": [], "fixed": [],
               "decisions": [{"decision": "sec-token", "claimed": "full", "found": "full", "note": "T1 builds the whole rule."},
                             {"decision": "api-rate", "claimed": "none", "found": "none", "note": "Nothing limits the calls yet. " * 12}]}}
# the reviewer's verdict of the contract: one that asks for fixes, one that is good
REVIEW_FIX = {
    "verdict": "fix", "passes": 2, "summary": "Two decisions are covered less than the plan says. One task runs before the task it needs.",
    "decisions": [
        {"decision": "api-rate", "claimed": "full", "found": "none", "note": "1B task 2 counts per caller, not per team."},
        {"decision": "mail-queue", "claimed": "full", "found": "part", "note": "Nothing retries a mail the service refused."},
        {"decision": "site-pending-list", "claimed": "part", "found": "part", "note": "Cancelling from the list has no task."}],
    "plan_faults": [{"where": "2B task 1", "fault": "Needs the route that 2A task 1 posts to, in the same wave.", "fix": "Move it into 2A, after task 1."}],
    "fixed": ["1A task 1 now stores only the hash."]}
REVIEW_GOOD = {"verdict": "good", "passes": 0, "summary": "Every approved decision is covered. The waves are in a workable order.",
               "decisions": [{"decision": "site-pending-list", "claimed": "part", "found": "part", "note": "Cancelling from the list has no task."}],
               "plan_faults": [], "fixed": []}
LOG_AT = "2026-11-29T10:00:{:02d}+00:00"
NAMES = {"zones": "Zones", "map": "Map", "tasks": "Task breakdown"}  # as the real log says them
HANDED = "The builder handed in the plan: 4 waves, 7 parts, 14 tasks"
# what a Run on the tasks step says while its 3 seconds pass: (seconds after the start, line)
RUN_SCRIPT = [(0.3, "The builder started"), (0.6, HANDED), (0.9, "The reviewer started"),
              (1.5, "The reviewer found 1 fault"),
              (1.6, "To fix: 100 per hour: covered not at all, the plan says in full"), (1.8, "The fixes went back to the builder (1 of 2)"),
              (2.0, "The builder handed in the fixed plan: 4 waves, 7 parts, 14 tasks"), (2.5, "The reviewer started again (pass 2)")]
# what the agent of a running round "says": 20 of these lines a second, round and round
STREAM_SAMPLE = [":: session started", "::   model: claude-fable-5-2", "I will read the notes before I change anything.",
                 "> Read", ">   file_path: /tmp/notes/service.py", "  | 1\tclass Service:", "  | 2\t    def add(self, note):",
                 "> Bash", ">   command: ls notes", ">   description: List the notes", "  | service.py", "  | store.py",
                 "> Read", ">   file_path: /tmp/notes/missing.py", "  ! File does not exist.",
                 "> Agent", ">   description: Check the store", ">   prompt: Find where a note is saved.", ">     Report the line.",
                 "    > Bash", "    >   command: grep -n save notes/store.py", "      | 12:    def save(self, note):"]


def _lines(*rows: tuple[int, str, str]) -> list[dict]:
    """Log lines from (second, step, text); the seconds run on past 59 into the next minute."""
    return [{"at": f"2026-11-29T10:{s // 60:02d}:{s % 60:02d}+00:00", "step": step, "text": text} for s, step, text in rows]


EARLIER = _lines((1, "zones", "Zones round 1 started"), (40, "zones", "Zones round 1 arrived"), (55, "zones", "Zones accepted"),
                 (60, "map", "Map round 1 started"), (150, "map", "Map round 1 arrived"), (200, "map", "Map accepted"))
T = "Task breakdown round 1"
RUN_FIXES = _lines(
    (210, "tasks", f"{T} started"), (212, "tasks", "The builder started"), (288, "tasks", HANDED), (290, "tasks", "The reviewer started"),
    (330, "tasks", "The reviewer found 4 faults"),
    (331, "tasks", "To fix: 100 per hour: covered not at all, the plan says in full"),
    (331, "tasks", "To fix: Send from a queue: covered in part, the plan says in full"),
    (331, "tasks", "To fix: Store hash only: covered in part, the plan says in full"),
    (331, "tasks", "To fix: 2B task 1: Needs the route that 2A task 1 posts to, in the same wave."),
    (332, "tasks", "The fixes went back to the builder (1 of 2)"), (378, "tasks", "The builder handed in the fixed plan: 4 waves, 7 parts, 14 tasks"),
    (380, "tasks", "The reviewer started again (pass 2)"),
    (420, "tasks", "The reviewer found 3 faults"),
    (421, "tasks", "To fix: 100 per hour: covered not at all, the plan says in full"),
    (421, "tasks", "To fix: Send from a queue: covered in part, the plan says in full"),
    (421, "tasks", "To fix: 2B task 1: Needs the route that 2A task 1 posts to, in the same wave."),
    (422, "tasks", "The fixes went back to the builder (2 of 2)"), (468, "tasks", "The builder handed in the fixed plan: 4 waves, 7 parts, 14 tasks"),
    (470, "tasks", "The reviewer started again (pass 3)"),
    (500, "tasks", "The reviewer found 3 faults"), (500, "tasks", "Fixes went back 2 times already: the plan is shown with these faults open"),
    (501, "tasks", f"{T} arrived"))
RUN_GOOD = _lines((210, "tasks", f"{T} started"), (212, "tasks", "The builder started"), (288, "tasks", HANDED), (290, "tasks", "The reviewer started"),
                  (330, "tasks", "The reviewer found the plan good"), (331, "tasks", f"{T} arrived"))


def _zones_round() -> dict:
    return {**copy.deepcopy(SAMPLE_ROUNDS[0]), "phase": "zones", "decisions": [],
            "report": {"summary": "Five zones proposed.", "zones": []}}


def _zones_rounds() -> list[dict]:
    """Three zones rounds of one design: the first has no list of changes, the later ones answer a review.
    In the third a zone carries a long name and a long description of the human's own, which no limit holds."""
    def zone(id: str, title: str, summary: str) -> dict:
        return {"id": id, "title": title, "summary": summary, "state": "in_process"}

    def rnd(n: int, zones: list[dict], summary: str, points: list[dict]) -> dict:
        return {**_zones_round(), "title": "Earlier turns in a review", "round": n, "zones": zones,
                "report": {"summary": summary, "zones": [], **({"points": points} if points else {})}}
    reader = zone("transcript-reader", "Transcript reader", "The script that reads a session's transcript and returns its turns.")
    scratch = zone("scratch-commands", "Scratch commands", "The /scratch commands and the program's send command.")
    text = zone("review-text", "Review text", "The text that is sent back to Claude after a review.")
    local, page = zone("local-site", "Local site", "The server on the user's machine that serves the review."), zone("review-page", "Review page", "The page in the browser where the turns are read and marked.")
    his = zone("scratch-commands", "/scratch commands and command line",
               "The /scratch, /scratch <file> and /scratch-always commands and the program's send command: which of them bring earlier turns along, "
               "how many, and what the user types to ask for it when the default is not what he wants.")
    return [
        rnd(1, [reader, scratch, zone("site", "Site", "The local site of the review, server and page."), text],
            "Four areas: the script that reads the transcript, the commands, the site and the text sent back.", []),
        rnd(2, [reader, scratch, local, page, text], "Five zones now: the site is two, a server and a page. The rest is as it was.",
            [{"text": "Split 'Site' in two, as you asked", "sub": ["Local site: the server", "Review page: the page in the browser"]},
             {"text": "Kept 'Review text' as its own zone", "sub": ["It is a format two parts share, not a part of the page"]}]),
        rnd(3, [reader, his, local, page, zone("review-text", "Review text sent to Claude", text["summary"])],
            "Five zones, as in the last round. The two site zones stay apart; your edits are in as you wrote them.",
            [{"text": "Kept 'Local site' and 'Review page' apart", "sub": ["One is the server, the other the page in the browser", "Say 'merge them' and I will"]},
             {"text": "Kept your 2 edits as you wrote them", "sub": ["Renamed and described again: the scratch commands", "Renamed: Review text sent to Claude"]},
             {"text": "No zone added for the settings file: it holds one number", "sub": ["It lives in 'Scratch commands' for now"]}]),
    ]


def _samples() -> dict[str, dict]:
    """One sample design per place a design can stand, so every screen has something to show."""
    def at(design_id: str, step: str, statuses: str, **more) -> dict:
        d = {**_sample(), "id": design_id, "title": design_id.replace("-", " ").capitalize(), "step": step,
             "status": dict(zip(("zones", "map", "tasks"), statuses.split())), **more}
        for s, status in d["status"].items():
            if status == "not_started":
                d["rounds"][s] = []
        return d
    return {d["id"]: d for d in (
        at("team-invitations", "map", "accepted open not_started", title="Team invitations by email"),
        # accepted zones, no map round yet: the map's first round has to be started from the frame
        at("map-first", "map", "accepted open not_started", rounds={"zones": [_zones_round()], "map": [], "tasks": []}),
        at("zones-sample", "zones", "open not_started not_started"),
        # three zones rounds, the later two with their list of changes
        at("zones-rounds", "zones", "open not_started not_started", rounds={"zones": _zones_rounds(), "map": [], "tasks": []},
           log=_lines(*[(s, "zones", f"Zones round {n} {w}") for n in (1, 2, 3) for s, w in ((n * 100, "started"), (n * 100 + 40, "arrived"))])),
        # the same rounds, accepted: the zones looked at from the map step
        at("zones-passed", "map", "accepted open not_started", rounds={**_sample()["rounds"], "zones": _zones_rounds()}),
        at("tasks-sample", "tasks", "accepted accepted open", rounds={**_sample()["rounds"], "tasks": [{**SAMPLE_TASKS, "review": REVIEW_FIX}]}, log=EARLIER + RUN_FIXES),
        at("tasks-good", "tasks", "accepted accepted open", rounds={**_sample()["rounds"], "tasks": [{**SAMPLE_TASKS, "review": REVIEW_GOOD}]}, log=EARLIER + RUN_GOOD),
        at("tasks-flat", "tasks", "accepted accepted open", rounds={**_sample()["rounds"], "tasks": [{**SAMPLE_FLAT, "review": REVIEW_GOOD}]}, log=EARLIER + RUN_GOOD),
        # a design whose tasks round an earlier version made: it must still open
        at("tasks-old", "tasks", "accepted accepted open", rounds={**_sample()["rounds"], "tasks": [OLD_TASKS]}, log=EARLIER + RUN_GOOD),
        at("done-sample", "done", "accepted accepted accepted"),
        # a finished design in a project whose .devflow-visual already holds another plan: the hand-over is refused
        at("done-taken", "done", "accepted accepted accepted", taken=True),
        at("failed-sample", "map", "accepted open not_started", state="failed",
           faults=["decisions.3.depends_on: depends on db-cache, which does not exist",
                   "decisions.7: api-rate changed, but the report does not list it as changed"]),
        # the newest zones round is a failed one: the worker's raw hand-in file, no zones list; round 1 is good
        at("zones-failed", "zones", "open not_started not_started", state="failed", faults=["zones.2: a zone has no title"],
           failed_rounds={2}, rounds={"zones": [_zones_round(), {"note": "raw hand-in file"}], "map": [], "tasks": []}),
        at("tasks-failed", "tasks", "accepted accepted open", state="failed", faults=["tasks.1.covers: no such decision"],
           log=EARLIER + RUN_GOOD[:2] + RUN_GOOD[-1:]),
    )}


def _sample() -> dict:
    """One design, standing in the map step with the mock's four rounds."""
    zones_round = _zones_round()
    return {
        "id": "team-invitations", "title": "Team invitations by email",
        "feature": "Let a team owner invite people by email.", "mode": "basic", "step": "map",
        "state": "idle", "started_at": None, "script": [],
        "rounds": {"zones": [zones_round], "map": copy.deepcopy(SAMPLE_ROUNDS), "tasks": [copy.deepcopy(SAMPLE_TASKS)]},
        "status": {"zones": "accepted", "map": "open", "tasks": "not_started"},
        "changes": {}, "stream": [],
        "log": [{"at": LOG_AT.format(1), "step": "map", "text": "Map round 4 started"},
                {"at": LOG_AT.format(30), "step": "map", "text": "Map round 4 arrived"}],
    }


def browse(path: str | None = None) -> Folder:
    """The folder picker of the first screen, the same in both servers. It reads names and kinds, never a file."""
    try:
        p = Path(path).expanduser() if path else Path.home()
    except RuntimeError:  # ~nosuchuser
        raise HTTPException(404, "no such folder") from None
    if not p.is_absolute() or not p.is_dir():
        raise HTTPException(404, "no such folder")
    p = p.resolve()

    def folder(e: os.DirEntry) -> bool:
        """One bad entry (a link that points at itself, a name that is not text) is left out, not the whole folder."""
        try:
            e.name.encode()
            return e.is_dir()
        except (OSError, UnicodeError):
            return False

    try:
        names = sorted((e.name for e in os.scandir(p) if folder(e)), key=str.lower)
    except OSError:
        raise HTTPException(403, "this folder cannot be read") from None
    return Folder(path=str(p), parent=None if p.parent == p else str(p.parent),
                  entries=[FolderEntry(name=n, path=str(p / n)) for n in names])


def create_app() -> FastAPI:
    app = FastAPI(title="Design Companion")
    designs = _samples()

    @app.exception_handler(AnyHTTPException)  # also Starlette's own 404 and 405
    async def refusal(_: Request, e: AnyHTTPException):
        return JSONResponse({"error": e.detail}, status_code=e.status_code)

    @app.exception_handler(RequestValidationError)
    async def bad_call(_: Request, e: RequestValidationError):
        faults = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return JSONResponse({"error": faults}, status_code=422)

    def get(design: str) -> dict:
        if design not in designs:
            raise HTTPException(404, f"no design named {design}")
        d = designs[design]
        if d["state"] == "running":
            late = time.monotonic() - d["running_since"]
            who = "" if d["step"] != "tasks" else "Builder: " if late < 1 else "Reviewer: "
            while len(d["stream"]) < 1 + min(late, ROUND_SECONDS) * 20:
                d["stream"].append(who + STREAM_SAMPLE[len(d["stream"]) % len(STREAM_SAMPLE)])
            while d["script"] and (d["script"][0][0] < late or late > ROUND_SECONDS):
                note(d, d["script"].pop(0)[1])
            if late > ROUND_SECONDS:
                arrive(d)
        return d

    def note(d: dict, text: str) -> None:
        d["log"].append({"at": datetime.now(timezone.utc).isoformat(), "step": d["step"], "text": text})

    def arrive(d: dict) -> None:
        """The next round of the running step: a copy of the latest one with the next number."""
        step, rounds = d["step"], d["rounds"][d["step"]]
        first = {"zones": _zones_round(), "map": SAMPLE_ROUNDS[0], "tasks": SAMPLE_TASKS}[step]
        good = [r for i, r in enumerate(rounds, 1) if i not in d.get("failed_rounds", ())]
        new = copy.deepcopy(good[-1] if good else first)
        if step != "tasks":
            new["round"] = len(rounds) + 1
        rounds.append(new)
        d["changes"].pop(step, None)
        d["state"] = "idle"
        note(d, f"{NAMES[step]} round {len(rounds)} arrived")

    def session(d: dict, step: str) -> str:
        """A step that started again (Back) has a new session, as in the real server."""
        return SESSION.format(["zones", "map", "tasks"].index(step) + 1).replace("-4000-", f"-4{d.get('again', {}).get(step, 0):03d}-")

    def state(d: dict) -> DesignState:
        steps = {}
        for s in ("zones", "map", "tasks"):
            started = d["status"][s] != "not_started"
            steps[s] = StepState(
                status=d["status"][s], rounds=list(range(1, len(d["rounds"][s]) + 1)),
                session_id=session(d, s) if started else None,
                reattach_command=f"claude --resume {session(d, s)}" if started else None,
                has_result=d["status"][s] == "accepted" and s != "zones")
        return DesignState(id=d["id"], title=d["title"], feature=d["feature"], mode=d["mode"],
                           step=d["step"], steps=steps)

    def status(d: dict) -> LiveStatus:
        step = d["step"]
        working = step in ("zones", "map", "tasks")
        running = d["state"] == "running"
        return LiveStatus(
            state=d["state"], step=step,
            latest_round={s: len(r) for s, r in d["rounds"].items()},
            started_at=d["started_at"] if running else None,
            session_id=session(d, step) if working else None,
            reattach_command=f"claude --resume {session(d, step)}" if working else None,
            live_line="Reading the project" if running else None,
            faults=d.get("faults", []) if d["state"] == "failed" else [])

    def empty_changes(d: dict, step: str) -> dict:
        if step == "tasks":
            return {"layout": "waves", "comment": ""}
        return {"map_id": d["id"], "round": len(d["rounds"][step]), "sent_by": "human",
                "settings": {}, "restored_from": None, "zones": [], "decisions": []}

    def round_of(d: dict, step: str, n: int) -> Round:
        if not 1 <= n <= len(d["rounds"][step]):
            raise HTTPException(404, f"{step} has no round {n}")
        failed = step == "zones" and n in d.get("failed_rounds", ())
        return Round(step=step, round=n, failed=failed, faults=d.get("faults", []) if failed else [],
                     content=d["rounds"][step][n - 1])

    def not_running(d: dict) -> None:
        if d["state"] == "running":
            raise HTTPException(409, "a round is running")

    def at_step(d: dict, step: str) -> None:
        if d["step"] != step:
            raise HTTPException(409, f"the design is in step {d['step']}, not {step}")

    @app.get("/api/project")
    def open_project(path: str) -> ProjectInfo:
        return ProjectInfo(path=path, exists=Path(path).is_dir())

    @app.get("/api/designs")
    def list_designs(project: str) -> DesignList:
        return DesignList(designs=[DesignSummary(id=d["id"], title=d["title"], step=d["step"], running=d["state"] == "running")
                                   for d in map(get, list(designs))])

    app.get("/api/browse")(browse)

    @app.post("/api/designs")
    def create_design(project: str, new: NewDesign) -> DesignState:
        design_id = "-".join(new.name.lower().split())
        if not design_id or design_id in designs:
            raise HTTPException(409, f"a design named {design_id!r} cannot be created")
        designs[design_id] = {
            **_sample(), "id": design_id, "title": new.name, "feature": new.feature, "mode": None,
            "step": "mode", "rounds": {"zones": [], "map": [], "tasks": []},
            "status": {"zones": "not_started", "map": "not_started", "tasks": "not_started"}}
        return state(designs[design_id])

    @app.delete("/api/designs/{design}")
    def delete_design(design: str, project: str) -> DesignList:
        if get(design)["state"] == "running":
            raise HTTPException(409, "a round is running: stop it first")
        del designs[design]
        return list_designs(project)

    @app.get("/api/designs/{design}/state")
    def get_state(design: str, project: str) -> DesignState:
        return state(get(design))

    @app.put("/api/designs/{design}/mode")
    def put_mode(design: str, project: str, choice: ModeChoice) -> DesignState:
        d = get(design)
        d["mode"] = choice.mode
        if d["step"] == "mode":
            d["step"], d["status"]["zones"] = "zones", "open"
        return state(d)

    @app.get("/api/designs/{design}/status")
    def get_status(design: str, project: str) -> LiveStatus:
        return status(get(design))

    @app.get("/api/designs/{design}/log")
    def get_log(design: str, project: str) -> Log:
        return Log(lines=get(design)["log"])

    @app.get("/api/designs/{design}/stream")
    def get_stream(design: str, project: str, after: int = 0) -> Stream:
        lines = get(design)["stream"]
        return Stream(start=lines[0] if lines else None, lines=lines[max(after, 0):], offset=len(lines), skipped=False)

    @app.get("/api/designs/{design}/steps/{step}/rounds/{n}")
    def get_round(design: str, step: Step, n: int, project: str) -> Round:
        return round_of(get(design), step, n)

    @app.post("/api/designs/{design}/steps/{step}/rounds/{n}/restore")
    def restore(design: str, step: Step, n: int, project: str, body: Restore) -> Round:
        d = get(design)
        not_running(d)
        at_step(d, step)
        old = round_of(d, step, n).content
        latest = len(d["rounds"][step]) + 1
        d["rounds"][step].append({**copy.deepcopy(old), "round": latest,
                                  "restored_from": {"round": n, "note": body.note}})
        d["changes"].pop(step, None)
        return round_of(d, step, latest)

    @app.get("/api/designs/{design}/steps/{step}/changes")
    def get_changes(design: str, step: Step, project: str) -> dict:
        d = get(design)
        return d["changes"].get(step) or empty_changes(d, step)

    @app.put("/api/designs/{design}/steps/{step}/changes")
    def put_changes(design: str, step: Step, project: str, changes: dict = Body(...)) -> dict:
        d = get(design)
        not_running(d)
        at_step(d, step)
        # a stale tab must not write old marks onto a newer round
        good = [i for i in range(1, len(d["rounds"][step]) + 1) if not (step == "zones" and i in d.get("failed_rounds", ()))]
        if step != "tasks" and changes.get("round") != (good[-1] if good else 0):
            raise HTTPException(409, "these changes are not on the latest round")
        d["changes"][step] = changes
        return changes

    @app.post("/api/designs/{design}/steps/{step}/run")
    def run(design: str, step: Step, project: str) -> LiveStatus:
        d = get(design)
        not_running(d)
        at_step(d, step)
        d["state"], d["started_at"] = "running", datetime.now(timezone.utc).isoformat()
        d["running_since"] = time.monotonic()
        d["script"] = list(RUN_SCRIPT) if step == "tasks" else []
        note(d, f"{NAMES[step]} round {len(d['rounds'][step]) + 1} started")
        d["stream"] = [f"{NAMES[step]} round {len(d['rounds'][step]) + 1}, started {d['started_at']}"]
        return status(d)

    @app.post("/api/designs/{design}/steps/{step}/stop")
    def stop(design: str, step: Step, project: str) -> LiveStatus:
        d = get(design)
        at_step(d, step)
        if d["state"] != "running":
            raise HTTPException(409, "no round is running")
        d["state"] = "stopped"
        d["script"] = []
        note(d, f"{NAMES[step]} round {len(d['rounds'][step]) + 1} was stopped")
        return status(d)

    @app.post("/api/designs/{design}/steps/{step}/accept")
    def accept(design: str, step: Step, project: str) -> DesignState:
        d = get(design)
        not_running(d)
        at_step(d, step)
        d["status"][step] = "accepted"
        d["step"] = ORDER[ORDER.index(step) + 1]
        if d["step"] != "done":
            d["status"][d["step"]] = "open"
        return state(d)

    @app.post("/api/designs/{design}/steps/{step}/reopen")
    def reopen(design: str, step: Step, project: str) -> DesignState:
        d = get(design)
        not_running(d)
        if ORDER.index(d["step"]) != ORDER.index(step) + 1:
            raise HTTPException(409, "only the step before the current one can be reopened")
        if d["step"] != "done":
            d["status"][d["step"]], d["rounds"][d["step"]] = "not_started", []
            d["changes"].pop(d["step"], None)
            d["again"] = {**d.get("again", {}), d["step"]: d.get("again", {}).get(d["step"], 0) + 1}
        d["status"][step], d["step"] = "open", step
        return state(d)

    @app.get("/api/designs/{design}/steps/{step}/result")
    def result(design: str, step: Step, project: str) -> StepResult:
        d = get(design)
        ready = d["status"][step] == "accepted" and step != "zones"
        return StepResult(step=step, url=f"/results/{design}/{step}.html" if ready else None)

    def handover(d: dict, project: str) -> Handover:
        where = f"{project}/.devflow-visual"
        run, copy = "/devflow-visual-parallel-wave-executor", f"cp -R {project}/.design-companion/{d['id']}/.devflow-visual {project}/"
        if d["step"] != "done":
            return Handover(state="none", where=where, said="", by_hand=copy, run=run)
        if d.get("handed"):
            return Handover(state="done", where=where, said=f"This plan was already handed over on {d['handed']}. It lives in {where}.", by_hand=copy, run=run)
        if d.get("taken"):
            return Handover(state="taken", where=where, by_hand=copy, run=run,
                            said="This project already holds a plan in .devflow-visual (plan/plan.json, progress/status.json). Nothing was changed.")
        return Handover(state="free", where=where, said=f"Copies the plan, its progress and its ledger into {where}, so that {run} can run it.", by_hand=copy, run=run)

    @app.get("/api/designs/{design}/handover")
    def get_handover(design: str, project: str) -> Handover:
        return handover(get(design), project)

    @app.post("/api/designs/{design}/handover")
    def post_handover(design: str, project: str) -> Handover:
        d = get(design)
        now = handover(d, project)
        if now.state != "free":
            raise HTTPException(409, now.said or "There is no accepted plan of the wave system to hand over.")
        d["handed"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        d["log"].append({"at": datetime.now(timezone.utc).isoformat(), "step": "tasks", "text": f"The plan was handed over to the wave system: {now.where}"})
        return handover(d, project)

    @app.get("/result-pages/{design}/tasks.html")
    def plan_page(design: str):
        """The plan of the sample design as the real server shows it: the wave system's page, drawn from the latest tasks round."""
        from design_companion.store import results  # here, not on top: the store is the real server's
        d = get(design)
        if not d["rounds"]["tasks"]:
            raise HTTPException(404, "no result page for tasks")
        return HTMLResponse(results.tasks_page(results.page_data(d["rounds"]["map"][-1], d["rounds"]["tasks"][-1])))

    @app.get("/help")
    def help_page():
        return FileResponse(WEB.parent / "docs" / "mocks" / "card-explained.html")

    @app.get("/")
    def home():
        return RedirectResponse("/map/")

    for name in ("map", "app", "results"):
        app.mount(f"/{name}", StaticFiles(directory=WEB / name, html=True), name=name)
    return app


# every address of the contract must be served, and nothing else under /api
def _check_contract(app: FastAPI) -> None:
    served = {(m, r.path) for r in app.routes if r.path.startswith("/api") for m in r.methods}
    assert served == {(m, p) for m, p, *_ in ROUTES}, served ^ {(m, p) for m, p, *_ in ROUTES}


app = create_app()
_check_contract(app)

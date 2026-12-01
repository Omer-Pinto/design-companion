"""The addresses the pages call, and the JSON each one takes and answers.

This file is the one contract between the pages (web/) and the server. Waves 2 to 4 build
against it; a change here is a change for both sides.

Every address under /api/designs takes `?project=<absolute path of the project folder>`:
the server is stateless, so the browser names the folder on every call.
Every refusal is answered with the `Refusal` body and a 4xx code (409 = not now, 404 = not there).
"""
from typing import Any, Literal

from pydantic import BaseModel

Step = Literal["zones", "map", "tasks"]  # the three working steps, one worker each
DesignStep = Literal["mode", "zones", "map", "tasks", "done"]  # where a design stands
StepStatus = Literal["not_started", "open", "accepted"]
RunState = Literal["idle", "running", "failed", "stopped"]

# The map and the reply stay untyped here until wave 1 brings their Pydantic classes
# (model/); their shape is "The JSON" in docs/design-brief.md.
MapJson = dict[str, Any]
ChangesJson = dict[str, Any]  # zones, map: the reply. tasks: {"layout": "waves" | "flat", "comment": str}


class Refusal(BaseModel):
    error: str


class ProjectInfo(BaseModel):
    path: str
    exists: bool


class FolderEntry(BaseModel):
    name: str
    path: str


class Folder(BaseModel):
    """The folders inside one folder of the server's disk, for the page's folder picker. Names only."""
    path: str
    parent: str | None  # null at the root
    entries: list[FolderEntry]  # folders only, sorted by lowercase name


class DesignSummary(BaseModel):
    id: str
    title: str
    step: DesignStep
    running: bool  # a round is running on it now


class DesignList(BaseModel):
    designs: list[DesignSummary]


class NewDesign(BaseModel):
    name: str
    feature: str


class ModeChoice(BaseModel):
    mode: Literal["basic"]


class StepState(BaseModel):
    status: StepStatus
    rounds: list[int]  # the round numbers on disk, for the round strip
    session_id: str | None  # stays visible after the step is closed
    reattach_command: str | None
    has_result: bool


class DesignState(BaseModel):
    id: str
    title: str
    feature: str
    mode: Literal["basic"] | None
    step: DesignStep
    steps: dict[Step, StepState]


class LiveStatus(BaseModel):
    """What the pages poll, about once a second."""
    state: RunState
    step: DesignStep
    latest_round: dict[Step, int]  # 0 = no round yet; the page sees a new round arrive here
    started_at: str | None  # ISO time the running round started
    session_id: str | None
    reattach_command: str | None
    live_line: str | None  # what the worker is doing now
    faults: list[str]  # filled when state is "failed"


class Round(BaseModel):
    step: Step
    round: int
    failed: bool
    faults: list[str]
    content: MapJson  # zones, map: the map file. tasks: the task breakdown


class Restore(BaseModel):
    note: str = ""


class StepResult(BaseModel):
    step: Step
    url: str | None  # the result page of an accepted step, or null


class Handover(BaseModel):
    """Where the accepted plan stands against the wave system's folder of the project, in the owner's words."""
    state: Literal["none", "free", "taken", "done"]  # none: no accepted plan to hand over. taken: the place holds something. done: handed over
    where: str  # <project>/.devflow-visual
    said: str  # one plain sentence: what the hand-over does, what is in its way, or when it was done
    by_hand: str  # the command that copies the plan by hand
    run: str  # the command that runs the plan in the wave system


class LogLine(BaseModel):
    at: str  # ISO time
    step: Step | None
    text: str  # one plain sentence


class Log(BaseModel):
    lines: list[LogLine]  # oldest first


class Stream(BaseModel):
    """The session of the running round as the server saw it (or of the last round, until the next starts)."""
    start: str | None  # the round's own first line; another value is another round: the page starts over
    lines: list[str]  # the whole lines after `?after=`, each as it was written: nothing is cut
    offset: int  # the `after` of the next call (the real server: a place in the file, in bytes)
    skipped: bool  # more was new than one answer carries: the oldest of it is not here, the file has it


D = "/api/designs/{design}"
S = D + "/steps/{step}"

# (method, address, body it takes, what it answers, what it is for)
ROUTES: list[tuple[str, str, type | None, type, str]] = [
    ("GET", "/api/project", None, ProjectInfo, "open a folder: ?path="),
    ("GET", "/api/browse", None, Folder, "the folders inside a folder: ?path= (none: the home folder)"),
    ("GET", "/api/designs", None, DesignList, "list the designs of a project"),
    ("POST", "/api/designs", NewDesign, DesignState, "create a design"),
    ("DELETE", D, None, DesignList, "delete a design (409 while a round runs on it): its folder is removed, its sessions are not; answers the list that is left"),
    ("GET", D + "/state", None, DesignState, "where the design stands"),
    ("PUT", D + "/mode", ModeChoice, DesignState, "pick the running mode"),
    ("GET", D + "/status", None, LiveStatus, "live status, polled"),
    ("GET", D + "/log", None, Log, "the design's log, oldest first"),
    ("GET", D + "/stream", None, Stream, "the agent working, line by line: ?after=<offset> answers only what is new"),
    ("GET", S + "/rounds/{n}", None, Round, "one round as it arrived"),
    ("POST", S + "/rounds/{n}/restore", Restore, Round, "bring an old round back as the latest"),
    ("GET", S + "/changes", None, dict, "the human's current changes (ChangesJson)"),
    ("PUT", S + "/changes", dict, dict, "save the whole current changes after every mark"),
    ("POST", S + "/run", None, LiveStatus, "Run Round"),
    ("POST", S + "/stop", None, LiveStatus, "Stop the running round"),
    ("POST", S + "/accept", None, DesignState, "Accept the step"),
    ("POST", S + "/reopen", None, DesignState, "reopen the step before the current one"),
    ("GET", S + "/result", None, StepResult, "the result page of a step"),
    ("GET", D + "/handover", None, Handover, "where the hand-over of the accepted plan to the wave system stands"),
    ("POST", D + "/handover", None, Handover, "hand the accepted plan over: copy its files into the project's .devflow-visual (409, nothing changed, when that place is not free)"),
]

"""The round engine: runs one round of a step with a worker, checks it, stores it, and keeps the state honest.

The agreement with the workers is skills/CONTRACT.md. The state of a step lives in state.json (steps.<step>):
  status        idle | running | failed | stopped   (the page's run state)
  session_id, pid, started_at, faults               (as the store made them)
  accepted      the human closed the step
  base_round    only in designs reopened before a reopen moved the old files aside: rounds numbered up to this belong to the older session
  stop_requested  the human stopped the call: survives a server restart
  recovered     recovery already ran this round again once
  reviewer_session_id  tasks only: the reviewer's own session (the builder's is session_id)
  error         why a call ended without a hand-in, when Claude Code said so
"""
import json
import os
import shlex
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from design_companion import runner
from design_companion.model import limits
from design_companion.model.check import NEEDS, hand_in_faults, load
from design_companion.model.compare import compare_rounds, limit_faults
from design_companion.model.plan import NEEDS as TASK_NEEDS, counts, hand_in_faults as plan_faults, verdict_faults
from design_companion.model.verdict import RANK, Verdict
from design_companion.store import NAMES, STEPS, Design, list_designs

RETURNS = 2  # F5: a round that fails the checks goes back this many times
NEXT = {"zones": "map", "map": "tasks", "tasks": "done"}
_lock = threading.RLock()  # the run thread and the server's stop/accept both write state.json


class RoundError(Exception):
    """A refusal: not now (the server answers 409)."""


def _set(d: Design, step: str, **fields) -> None:
    with _lock:
        d.update_step(step, **fields)


def _get(d: Design, step: str, key: str, default=None):
    return d.state()["steps"][step].get(key, default)


def step_rounds(d: Design, step: str) -> list[int]:
    """The rounds of the step's current session."""
    base = _get(d, step, "base_round", 0)
    return [n for n in d.rounds(step) if n > base]


def last_good(d: Design, step: str) -> int | None:
    """F17's last good round: the newest of the session with no fault file. The worker builds on it and the checks compare with it."""
    return next((n for n in reversed(step_rounds(d, step)) if not d.read_faults(step, n)), None)


OPENING = (
    "You are running with all permissions, so that nothing blocks you in a session with no terminal. "
    "Use them only for this job: helping the owner reach a sound design, with real engineering depth and care for the small details. "
    "Write only inside the design folder.",
    "Do one round of a design. Load the skill named on the Skill line with the Skill tool before anything else, and follow it.",
)


def _round_path(d: Design, step: str, n: int) -> Path:
    return d.dir / step / f"round-{n:03d}.json"


def _label(d: Design, step: str) -> str:
    """'Map round 5': the round being written, for the log."""
    return f"{NAMES[step]} round {max(d.rounds(step), default=0) + 1}"


def _skill(step: str, first: bool) -> str:
    return {"zones": "zones-planner", "tasks": "task-breakdown"}.get(step) or ("map-start" if first else "map-round")


def _programs(step: str = "map") -> tuple[str, str]:
    """The two commands of the Check and Merge lines. The tasks step checks a plan, not a map."""
    py = shlex.quote(sys.executable)
    return f"{py} -m design_companion.model.{'plan' if step == 'tasks' else 'check'}", f"{py} -m design_companion.merge"


def limits_ready() -> None:
    """A round does not start on a limits file that cannot be used: the refusal says which file and what is wrong in it."""
    try:
        limits.read(needs=NEEDS | TASK_NEEDS)
    except limits.LimitsError as e:
        raise RoundError(str(e)) from None


def _review_file(d: Design, step: str, review: Path | None) -> Path | None:
    """The human's review the builder is given: the one passed in, else the stored one of the last good round."""
    good = last_good(d, step)
    if good and review is None and (d.dir / step / f"review-{good:03d}.json").exists():
        return d.dir / step / f"review-{good:03d}.json"
    return review


def build_instruction(d: Design, step: str, *, review: Path | None = None,
                      notes: tuple[str, ...] = ()) -> str:
    """The lines of skills/CONTRACT.md, in its order, then free text."""
    mine = step_rounds(d, step)
    good = last_good(d, step)
    last = _round_path(d, step, good) if good else None
    before = {"map": "zones", "tasks": "map"}.get(step)
    start = [n for n in [last_good(d, before)] if n] if before else []
    review = _review_file(d, step, review)
    check, merge = _programs(step)
    lines = [
        *OPENING,
        f"Skill: design-companion:{_skill(step, not good)}",
        f"Project: {d.dir.parents[1]}",
        f"Design folder: {d.dir}/",
        f"Feature: {d.dir / 'idea.txt'}",
        f"Round to write: {max(d.rounds(step), default=0) + 1}",
        f"Last round: {last or 'none'}",
        f"Review: {review or 'none'}",
        f"Start from: {_round_path(d, before, start[0]) if start else 'none'}",
        f"Hand in: {d.dir / step / 'incoming.json'}",
        f"Open work: {d.dir / step / 'open-work.json'}",
        f"Check: {check}",
        f"Merge: {merge}",
        f"Limits: {limits.FILE}",
    ]
    if mine and (faults := d.read_faults(step, mine[-1])):
        notes += ("The last round failed these checks; fix them in this round:", *(f"- {f}" for f in faults))
    return "\n".join(lines + list(notes))


def reviewer_instruction(d: Design, plan: Path, last: Path | None, review: Path | None = None) -> str:
    """The reviewer's lines of skills/CONTRACT.md. `review` is the human's review the builder was given for this run."""
    start, good = last_good(d, "map"), last_good(d, "tasks")
    return "\n".join([
        *OPENING,
        "Skill: design-companion:task-review",
        f"Project: {d.dir.parents[1]}",
        f"Design folder: {d.dir}/",
        f"Start from: {_round_path(d, 'map', start) if start else 'none'}",
        f"Plan: {plan}",
        f"Last verdict: {last or 'none'}",
        f"Review: {review or 'none'}",
        f"Plan before: {_round_path(d, 'tasks', good) if good else 'none'}",
        f"Hand in: {d.dir / 'tasks' / 'verdict.json'}",
        f"Check: {_programs('tasks')[0]} --verdict",
        f"Limits: {limits.FILE}",
    ])


def _map(d: Design) -> dict | None:
    """The accepted map the plan is made from, or None when the design has none."""
    n = last_good(d, "map")
    return d.read_round("map", n) if n else None


def _limits_fault() -> list:
    """The one fault line of a limits file that cannot be used, marked as not an agent's to fix; nothing when the file is fine."""
    try:
        limits.read(needs=NEEDS | TASK_NEEDS)
        return []
    except limits.LimitsError as e:
        return [limits.LimitsFault(e)]


def _read_verdict(path: Path, map_: dict | None = None) -> tuple[dict | None, str]:
    """The verdict and "", or None and what is wrong with the file, as the Verdict class says it."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None, "the file is missing"
    if faults := verdict_faults(raw, map_):
        return None, "; ".join(faults[:5])
    return Verdict.model_validate_json(raw).model_dump(), ""


def _changed(v: dict) -> list[dict]:
    """The decisions that go back to the builder: the reviewer found less than the plan claims. A claim that holds is never one."""
    return [x for x in v.get("decisions") or [] if isinstance(x, dict) and RANK.get(x.get("found"), 0) < RANK.get(x.get("claimed"), 0)]


def _found(v: dict) -> str:
    """The log's one line for a verdict. Its summary is on the verdict screen, not in the log."""
    n = len(_changed(v)) + len(v.get("plan_faults") or [])
    return "The reviewer found the plan good" if v["verdict"] == "good" else f"The reviewer found {n} problem{'' if n == 1 else 's'}"


def _to_fix(v: dict, map_: dict | None = None) -> list[str]:
    """One short log line per item that goes back to the builder, every one of them: the decision's title or the place, and the fault."""
    title = {x.get("id"): x.get("title") for x in (map_ or {}).get("decisions") or [] if isinstance(x, dict)}
    says = {"full": "in full", "part": "in part", "none": "not covered"}
    items = [f"To fix: {title.get(x['decision']) or x['decision']}: {says[x['found']]} (plan: {says[x['claimed']]})" for x in _changed(v)]
    return items + [f"To fix: {x.get('where')}: {x.get('fault')}" for x in v.get("plan_faults") or []]


def _handed_in(plan: dict, fixed: bool = False) -> str:
    c = counts(plan.get("plan") or {})
    n = lambda k: f"{c[k + 's']} {k}{'' if c[k + 's'] == 1 else 's'}"
    shape = f"{n('task')} in one list" if plan.get("mode") == "flat" else f"{n('wave')}, {n('part')}, {n('task')}"
    return f"The {'fixed plan' if fixed else 'builder’s plan'}: {shape}".replace("’", "'")


KEPT = "The plan is kept: no comment was sent"


def _comment(d: Design, n: int) -> dict | None:
    """What the human asked of tasks round `n`, as {"layout", "comment"}; None when its review is missing or cannot be read."""
    try:
        review = d.read_review("tasks", n)
    except (OSError, ValueError):
        return None
    if not isinstance(review, dict) or not isinstance(review.get("comment", ""), str):
        return None
    return {"layout": review.get("layout"), "comment": review.get("comment", "").strip()}


def _kept(d: Design) -> dict | None:
    """D6: the last good plan, as its builder handed it in, when the human asked for no change to it; else None and the builder runs.

    No change = the last good round still passes a hand-in's checks against the accepted map (so it is today's shape), and the review
    has no comment and asks for the layout the plan already has. A comment on a failed round after it counts as a comment."""
    good = last_good(d, "tasks")
    if not good:
        return None
    try:
        plan = {k: v for k, v in d.read_round("tasks", good).items() if k != "review"}  # the round is the plan and its verdict
    except (OSError, ValueError, AttributeError):
        return None
    if plan_faults(plan, _map(d)):  # an earlier version's shape, or the map changed under it: the same check a hand-in passes
        return None
    for n in {good, step_rounds(d, "tasks")[-1]}:
        asked = _comment(d, n)
        if asked is None or asked["comment"] or asked["layout"] not in (None, plan.get("mode")):
            return None
    return plan


def _answered(d: Design, step: str, good: int | None) -> dict:
    """The review a hand-in answers, as it was saved: the last good round's, or the human's notes before the first round."""
    try:
        review = json.loads((d.dir / step / (f"review-{good:03d}.json" if good else "first-notes.json")).read_bytes())
    except (OSError, ValueError):
        return {}
    return review if isinstance(review, dict) else {}


def _faults_of(d: Design, step: str, path: Path) -> tuple[dict, list[str]]:
    """The hand-in's content and its faults (none = good)."""
    raw = path.read_bytes()
    try:
        content = json.loads(raw)
    except ValueError as e:  # not JSON, or not UTF-8
        return {"hand_in": raw.decode(errors="replace")}, [f"the hand-in file is not JSON: {e}"]
    if not isinstance(content, dict):
        return {"hand_in": content}, ["the hand-in file must be a JSON object"]
    if step == "tasks":
        return content, plan_faults(content, _map(d))
    new, faults = load(str(path))
    good = last_good(d, step)
    last = load(str(_round_path(d, step, good)))[0] if new and good else None
    if new:
        zones = last_good(d, "zones") if step == "map" and not good else None  # a first map round: the accepted zones are the human's
        faults += hand_in_faults(new, last, _answered(d, step, good), start=load(str(_round_path(d, "zones", zones)))[0] if zones else None)
    n = max(d.rounds(step), default=0) + 1
    if new and new.round != n:
        faults.append(f"round: is {new.round}, but the round to write is {n}")
    if last:
        faults += map(str, compare_rounds(last, new))
        review = d.dir / step / f"review-{good:03d}.json"
        try:
            faults += map(str, limit_faults(last, new, d.read_review(step, good) if review.exists() else {}))
        except (ValueError, TypeError, AttributeError):  # the review is saved as it came: a broken one is not the worker's fault
            d.log(step, f"Your changes on {NAMES[step]} round {good} could not be read: the limits you set for the round were not checked")
    return content, faults


def _publish(d: Design, step: str, content: dict, faults: list[str], session_id: str | None) -> int:
    """Store the round, remove the hand-in file, close the running state."""
    hand_in = d.dir / step / "incoming.json"
    first = last_good(d, step) is None
    n = d.write_round(step, content, faults)
    hand_in.unlink(missing_ok=True)
    for name in ("verdict.json", "verdict-last.json"):
        (d.dir / step / name).unlink(missing_ok=True)
    d.log(step, f"{NAMES[step]} round {n} failed" if faults else f"{NAMES[step]} round {n} arrived")
    notes = d.dir / step / "first-notes.json"
    if first and not faults and notes.exists():  # kept beside the round it went with, like a review; a failed round keeps them for the retry
        os.replace(notes, d.dir / step / f"first-notes-{n:03d}.json")
    _set(d, step, status="failed" if faults else "idle", faults=faults, pid=None, session_id=session_id,
         recovered=False, stop_requested=False, error=None)
    return n


def _run(d: Design, step: str, *, plugin: Path, model: str, extra: str, notes: tuple[str, ...],
         call: Callable, on_line: Callable[[str], None] | None) -> int | None:
    """The calls of one round, until a round is stored (its number) or the worker ended with nothing (None)."""
    review = None
    if last_good(d, step) is None:  # nothing to answer yet: the human's first notes, if any, are the review
        changes, notes_file = d.dir / step / "changes.json", d.dir / step / "first-notes.json"
        if changes.exists() and not notes_file.exists():
            os.replace(changes, notes_file)
        review = notes_file if notes_file.exists() else None
    hand_in = d.dir / step / "incoming.json"
    verdicts = [d.dir / step / "verdict.json", d.dir / step / "verdict-last.json"]
    for f in verdicts:  # leftovers of a run that was cut off
        f.unlink(missing_ok=True)
    base = text = build_instruction(d, step, review=review, notes=notes) + (f"\n{extra}" if extra else "")
    tasks = step == "tasks"

    def started(pid: int) -> None:
        _set(d, step, pid=pid)
        if _get(d, step, "stop_requested"):  # the stop came before the number was stored
            runner.stop(pid)

    def ask(text: str, key: str = "session_id", who: str = ""):
        """One call, builder (the step's own session) or reviewer. `who` prefixes the live line on the tasks step."""
        session = _get(d, step, key)
        go = lambda sid: call(d.dir.parents[1], text, session_id=sid, model=model, on_start=started, plugin=plugin,
                              on_line=on_line and (lambda line: on_line(who + line)),
                              on_stream=lambda lines: d.stream([who + l for l in lines]),
                              on_session=lambda new: _set(d, step, **{key: new}))  # the page shows it while the round runs
        result = go(session)
        if session and result.is_error and "No conversation found" in (result.result or "") and not _get(d, step, "stop_requested"):
            # the session was cut off in its first seconds, before Claude Code saved it: nothing to continue
            d.log(step, f"{who}The agent's session was lost: a new one is started")
            session = None
            result = go(None)
        _set(d, step, **{key: result.session_id or session}, pid=None)  # the call is over: a stop must not signal this number
        return result

    def stopped(result=None) -> None:
        _set(d, step, status="stopped", recovered=False, error=result.result if result and result.is_error and not result.stopped else None)
        d.log(step, f"{_label(d, step)} was stopped")

    if tasks and (kept := _kept(d)):  # D6: nothing was asked, so the builder is not started: only what the reviewer finds can change the plan
        hand_in.write_text(json.dumps(kept))
        d.log(step, KEPT)
        d.stream([KEPT])
        on_line and on_line(KEPT)
        return _review(d, kept, ask, stopped, base, _review_file(d, step, review))
    for attempt in range(RETURNS + 1):
        hand_in.unlink(missing_ok=True)  # a leftover would be judged as this call's
        (d.dir / step / "open-work.json").unlink(missing_ok=True)
        if tasks and not attempt:
            d.log(step, "The builder started")
        result = ask(text, who="Builder: " * tasks)
        if not hand_in.exists():  # a stopped call also ends with code 0: only the file counts
            stopped(result)
            return None
        content, faults = _faults_of(d, step, hand_in)
        if tasks and not faults:
            d.log(step, _handed_in(content))
            return _review(d, content, ask, stopped, base, _review_file(d, step, review))
        not_the_agents = any(isinstance(f, limits.LimitsFault) for f in faults)  # the limits file broke: nothing the worker can fix
        if not faults or attempt == RETURNS or not_the_agents:
            return _publish(d, step, content, faults, _get(d, step, "session_id"))
        if _get(d, step, "stop_requested"):
            stopped()
            return None
        d.log(step, f"{_label(d, step)} has problems: the agent fixes them (try {attempt + 1} of {RETURNS})")
        text = base + "\n\nThe hand-in file was checked and has these faults. Fix them and write the hand-in file again:\n" + "\n".join(f"- {f}" for f in faults)
    raise AssertionError("unreachable")


def _review(d: Design, plan: dict, ask: Callable, stopped: Callable, base: str, review: Path | None) -> int | None:
    """D5, D6: the reviewer reads the plan; fixes go back to the builder up to RETURNS times; then plan and last verdict are stored."""
    hand_in, verdict, before = d.dir / "tasks" / "incoming.json", d.dir / "tasks" / "verdict.json", d.dir / "tasks" / "verdict-last.json"
    passes, last, map_ = 0, None, _map(d)
    while True:
        d.log("tasks", "The reviewer started" if not passes else "The reviewer reads the fixed plan")
        if last:  # the reviewer's own words of the pass before stay readable beside the new ones
            os.replace(verdict, before)
        text = reviewer_instruction(d, hand_in, before if last else None, review)
        for again in (False, True):
            result = ask(text, "reviewer_session_id", "Reviewer: ")
            if result.stopped or _get(d, "tasks", "stop_requested"):
                stopped(result)
                return None
            last, why = _read_verdict(verdict, map_)
            if broken := _limits_fault():  # the limits file broke: nobody's verdict can be judged, and no agent can fix that
                return _publish(d, "tasks", plan, broken, _get(d, "tasks", "session_id"))
            if last or again:
                break
            d.log("tasks", "The reviewer's verdict could not be used: it writes it again")
            verdict.unlink(missing_ok=True)
            text += f"\nYour verdict file could not be used ({why}). Write it again in the form of the skill."
        if last is None:  # the human still gets the plan
            d.log("tasks", "The reviewer left no verdict that can be used: the plan is shown without a review")
            return _publish(d, "tasks", plan | {"review": None}, [], _get(d, "tasks", "session_id"))
        d.log("tasks", _found(last))
        if last["verdict"] == "good" or passes == RETURNS:
            if last["verdict"] != "good":
                d.log("tasks", "No more tries: shown with these problems open")
            return _publish(d, "tasks", plan | {"review": last | {"passes": passes}}, [], _get(d, "tasks", "session_id"))
        passes += 1
        for line in _to_fix(last, map_):
            d.log("tasks", line)
        d.log("tasks", f"The builder fixes them (try {passes} of {RETURNS})")
        text = base + f"\nVerdict: {verdict}"
        for again in (False, True):  # a fixed plan that fails its checks goes back once more, with the faults
            hand_in.unlink(missing_ok=True)  # only a file this call wrote is the fix
            result = ask(text, who="Builder: ")
            if not hand_in.exists() or _get(d, "tasks", "stop_requested"):
                stopped(result)
                return None
            fixed, faults = _faults_of(d, "tasks", hand_in)
            if any(isinstance(f, limits.LimitsFault) for f in faults):  # the limits file broke: nothing the builder can fix, the round fails at once
                return _publish(d, "tasks", fixed, faults, _get(d, "tasks", "session_id"))
            if not faults or again:
                break
            d.log("tasks", "The fixed plan has problems: the builder fixes them")
            text = base + f"\nVerdict: {verdict}\n\nThe hand-in file was checked and has these faults. Fix them and write the hand-in file again:\n" + "\n".join(f"- {f}" for f in faults)
        if faults:  # the plan the reviewer read is not thrown away for a fix that cannot be used
            hand_in.write_text(json.dumps(plan))  # what is stored is what the hand-in file holds, as a restart expects
            d.log("tasks", "The fixed plan still has problems: the plan is shown as the reviewer last read it")
            return _publish(d, "tasks", plan | {"review": last | {"passes": passes}}, [], _get(d, "tasks", "session_id"))
        d.log("tasks", _handed_in(fixed, fixed=True))
        plan = fixed


def run_round(project: Path, design_id: str, step: str, *, plugin: Path = runner.PLUGIN, model: str = runner.FABLE,
              extra: str = "", call: Callable = runner.run, on_line: Callable[[str], None] | None = None,
              _cut_off: bool = False) -> int | None:
    """Run Run Round for a step; blocks until it ends (minutes). Returns the new round number, or None if stopped.

    Sends the current changes as the review of the latest round (a stopped round reuses its review),
    starts the step's worker or continues its session. `extra` is added to the worker's instruction.
    `call` runs one call; it is runner.run unless a test hands in another.
    """
    d = Design(project, design_id)
    if step not in STEPS or d.state()["step"] != step:
        raise RoundError("The design is on another step now. Reload the page.")
    limits_ready()
    with _lock:  # check and set in one hold: two Run Rounds cannot both start
        if _get(d, step, "status") == "running":
            raise RoundError("A round is already running.")
        again = _get(d, step, "status") == "stopped"
        _set(d, step, status="running", pid=None, started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
             faults=[], stop_requested=False, error=None, recovered=_cut_off)
    if not _cut_off:  # recovery says it in its own words
        d.log(step, f"{_label(d, step)} {'run again' if again else 'started'}")
        d.stream([f"{_label(d, step)}, started {_get(d, step, 'started_at')}"], new=True)
    notes = ("You were cut off in the middle of this round. Do the round again from the Last round and the Review.",) if _cut_off else ()
    try:
        mine = step_rounds(d, step)
        if mine and not (d.dir / step / f"review-{mine[-1]:03d}.json").exists():
            d.send(step)
        return _run(d, step, plugin=plugin, model=model, extra=extra, notes=notes, call=call, on_line=on_line)
    except BaseException:  # the state must not say running when nothing runs
        _set(d, step, status="stopped", pid=None)
        raise


def stop_round(project: Path, design_id: str, step: str) -> None:
    """Stop the running call. The flag is in the state file, so a restart still knows we did it."""
    d = Design(project, design_id)
    if _get(d, step, "status") != "running":
        raise RoundError("No round is running, so there is nothing to stop.")
    _set(d, step, stop_requested=True)
    if pid := _get(d, step, "pid"):
        runner.stop(pid)


def accept(project: Path, design_id: str, step: str) -> None:
    """Close the step (A7: at any time, with any result) and move the design on. Starts nothing."""
    d = Design(project, design_id)
    if d.state()["step"] != step:
        raise RoundError("The design is on another step now. Reload the page.")
    with _lock:
        if _get(d, step, "status") == "running":
            raise RoundError("A round is running. Stop it first, or wait for it.")
        if last_good(d, step) is None:
            raise RoundError("There is nothing to accept yet: no round has passed its checks. Press Run first.")
        _set(d, step, accepted=True)
        d.update_state(step=NEXT[step])
        d.log(step, f"{NAMES[step]} accepted")


def reopen(project: Path, design_id: str, step: str) -> None:
    """F11: reopen `step`, a step before the current. Its session continues; every step after it starts again, fresh.

    A far step is reopened one step at a time, the nearest first: the design ends exactly as if Back was pressed once per step.
    """
    d = Design(project, design_id)
    order, cur = [*NEXT, "done"], d.state()["step"]
    if step not in NEXT or cur not in order or order.index(step) >= order.index(cur):
        raise RoundError("The design is on another step now. Reload the page.")
    with _lock:
        if cur != "done" and _get(d, cur, "status") == "running":
            raise RoundError("A round is running. Stop it first, or wait for it.")
        for before in reversed(order[order.index(step):order.index(cur)]):
            _reopen_one(d, before)


def _reopen_one(d: Design, step: str) -> None:
    """Reopen `step`, the one before the current: one press of Back."""
    after = NEXT[step]
    with _lock:
        if after != "done":
            # the old session's files are moved aside, never deleted: the step counts its rounds from 1 again.
            # Before any state is written: after a move that fails halfway the step is still the old session's
            if old := [f for f in (d.dir / after).iterdir() if f.is_file()]:
                n = 1
                while (aside := d.dir / after / f"before-reopen-{n}").exists():
                    n += 1
                aside.mkdir()
                for f in sorted(old, reverse=True):  # rounds before fault files: a failed round left behind alone would look good
                    os.replace(f, aside / f.name)
        _set(d, step, accepted=False)
        if after != "done":
            # a design reopened before files were moved aside has a base_round: its old rounds moved too, so it must not hide the new ones
            _set(d, after, session_id=None, reviewer_session_id=None, status="idle", faults=[], pid=None, accepted=False, recovered=False,
                 stop_requested=False, error=None, **({"base_round": 0} if _get(d, after, "base_round") else {}))
        d.update_state(step=step)
        d.log(step, f"{NAMES[step]} reopened")


def recover(project: Path, **run_kw) -> dict[str, str]:
    """F17, for every design whose state says a round is running; blocks while it waits or reruns.

    In order: a hand-in file that passes the checks is served; a living process is waited for;
    else the round runs again once (a second death, or a stop by the human, marks it stopped).
    Returns "design/step" -> "served" | "waited" | "reran" | "stopped".
    """
    done = {}
    for design_id in list_designs(project):
        d = Design(project, design_id)
        for step in STEPS:
            st = d.state()["steps"][step]
            if st["status"] != "running":
                continue
            label = _label(d, step)
            pick = lambda how, label=label: d.log(step, f"The server restarted during {label}: {how}")
            try:
                if _serve(d, step):
                    how = "served"
                    pick("its answer was already written", label=f"{NAMES[step]} round {max(d.rounds(step))}")  # it is stored now
                else:
                    waited = bool(st["pid"]) and runner.is_alive(st["pid"])
                    if waited:  # the process is waited for, but its stream went to the server that died
                        d.stream(["The server restarted: the rest of this round cannot be shown."])
                    while waited and runner.is_alive(st["pid"]):
                        time.sleep(1)
                    if waited and _serve(d, step):
                        how = "waited"
                        pick("the agent went on and finished", label=f"{NAMES[step]} round {max(d.rounds(step))}")
                    elif _get(d, step, "stop_requested") or _get(d, step, "recovered"):
                        _set(d, step, status="stopped", pid=None, recovered=False)
                        how = "stopped"
                        pick("the round is stopped")
                    else:
                        how = "reran"
                        pick("the round runs again")
                        d.stream(["The server restarted: the round runs again."])
                        _set(d, step, status="idle")  # run_round refuses a running step
                        run_round(project, design_id, step, _cut_off=True, **run_kw)
            except Exception as e:  # one design's failure must not stop the others
                _set(d, step, status="stopped", pid=None, error=str(e))
                how = "stopped"
            done[f"{design_id}/{step}"] = how
    return done


def _serve(d: Design, step: str) -> bool:
    hand_in = d.dir / step / "incoming.json"
    if not hand_in.exists():
        return False
    mine = step_rounds(d, step)
    try:  # the server died after storing this very round: close the state, store nothing again
        stored = d.read_round(step, mine[-1]) if mine else None
        if step == "tasks" and stored:
            stored = {k: v for k, v in stored.items() if k != "review"}  # the plan was stored with its verdict
        same = bool(mine) and json.loads(hand_in.read_bytes()) == stored
        if step == "tasks" and same and (d.dir / step / f"review-{mine[-1]:03d}.json").exists():
            same = False  # that round was already answered: this is the next round's plan, equal to it (a kept plan), still to be reviewed
    except ValueError:
        same = False
    if same:
        hand_in.unlink()
        (d.dir / step / "verdict.json").unlink(missing_ok=True)
        (d.dir / step / "verdict-last.json").unlink(missing_ok=True)
        faults = d.read_faults(step, mine[-1])
        _set(d, step, status="failed" if faults else "idle", faults=faults, pid=None, recovered=False,
             stop_requested=False, error=None)
        return True
    if step == "tasks":  # a plan with no stored round is not finished: it still needs its review, so the builder runs again
        return False
    content, faults = _faults_of(d, step, hand_in)
    if faults:
        return False
    _publish(d, step, content, [], _get(d, step, "session_id"))
    return True

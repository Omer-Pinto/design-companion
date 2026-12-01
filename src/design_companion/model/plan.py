"""The task breakdown as the wave system's own files, and the check of a tasks hand-in.

A tasks hand-in is one JSON object: {"mode", "plan", "ledger", "coverage"}.
  plan      exactly the wave system's plan/plan.json (the devflow DSL: waves -> parts -> tasks)
  ledger    the lines of progress/ledger.jsonl a fresh plan starts with (the cross-part test verdict), without their time
  coverage  the one thing the map adds: every decision of the map, the tasks that build it, and how far
progress/status.json is not handed in: a fresh one follows from the plan (fresh_status).

The shape rules are a Python port of the wave system's validator (devflow-visual-state-writer/validate.js), so the
application needs no node; tests/model/test_plan.py runs the real validator beside it when it is installed.

python -m design_companion.model.plan <hand-in.json> [<map.json>]            one fault per line, or nothing
python -m design_companion.model.plan --verdict <verdict.json> [<map.json>]  the same for the reviewer's verdict
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from design_companion.model.limits import LimitsError, LimitsFault
from design_companion.model.limits import read as read_limits
from design_companion.model.verdict import Verdict

WAVE_ST = ("pending", "active", "done", "blocked")
TASK_ST = ("pending", "active", "done", "blocked", "review")
KINDS = ("gate-catch", "deferral", "ruling", "test-recon", "note")
STAGES = ("idea", "analysis-gate", "analysis", "grill", "grill-done", "alternatives", "spec", "plan", "test-plan", "summary", "done")
EXTENTS = ("full", "part", "none")

# Every text of the tasks step that is held to a length, by its key in the limits file's "tasks" section: what the text is.
# The numbers are in skills/limits.json only (about a third above the longest in the owner's own plans).
WHAT = {
    "plan_name": "the plan's name is the project's name, a few words",
    "plan_inputs": "the inputs line says which map the plan was made from, in one short line",
    "guiding_principle": "the guiding principle is one or two sentences",
    "wave_name": "a wave's name is a few words",
    "wave_gives": "what a wave gives is one line",
    "wave_decides": "what a wave decides is one or two plain sentences",
    "wave_leaves_open": "what a wave leaves open is one or two plain sentences",
    "wave_after": "the check after a wave is one or two lines",
    "part_name": "a part's name is a few words",
    "part_scope": "a part's scope is its folders and files",
    "legend_line": "a legend line is one line",
    "task_pv": "the product improvement view is a few short sentences",
    "task_pv_ref": "a pvRef points at one other task in a few words",
    "task_cell": "the task cell is short",
    "task_target": "the target is readable prose, not the whole design",
    "task_notes": "the notes are a reference or a gotcha in one line",
    "coverage_why": "why a decision is not fully covered is one short line",
    "ledger_text": "a ledger line is one plain sentence or two",
    "verdict_summary": "the summary is short",
    "verdict_note": "a note is one short line",
    "verdict_where": "the place is a task (2A task 3), a part, a wave or a decision's title",
    "verdict_fault": "a fault is one short line",
    "verdict_fix": "a fix is one short line",
    "verdict_fixed": "a fixed thing is one short line",
}
NEEDS = {"tasks": (*WHAT, "parts_per_wave", "task_pv_sentences", "verdict_sentences")}  # a limits file without one of them is refused whole


def _limits(path: Path | None = None) -> dict[str, int]:
    return read_limits(path, NEEDS)["tasks"]


def over(place: str, text, lim: dict[str, int], key: str) -> list[str]:
    """One fault line when a text is over its length in the limits file."""
    return [f"{place}: {len(text)} characters; {WHAT[key]}, at most {lim[key]}"] if isinstance(text, str) and len(text) > lim[key] else []


def _list(x) -> list:
    return x if isinstance(x, list) else []


def _dicts(x) -> list[dict]:
    return [i for i in _list(x) if isinstance(i, dict)]


def _k(x):
    """A value as a key of a set or a dict: a list or an object where an id should be must not crash the check."""
    return x if isinstance(x, (str, int, float, type(None))) and not isinstance(x, bool) else json.dumps(x, default=str)  # true is not task 1


SENTENCE = re.compile(r"[.!?](?=\s+[A-Z]|\s*$)")  # the end of a sentence; a dot inside a file name or "e.g." is not one


def plan_tasks(plan: dict) -> list[tuple[dict, dict, dict]]:
    """Every (wave, part, task) of the plan, in order."""
    return [(w, p, t) for w in _dicts(plan.get("waves")) for p in _dicts(w.get("parts")) for t in _dicts(p.get("tasks"))]


def counts(plan: dict) -> dict:
    ws = _dicts(plan.get("waves"))
    ts = plan_tasks(plan)
    return {"waves": len(ws), "parts": sum(len(_dicts(w.get("parts"))) for w in ws), "tasks": len(ts), "tests": sum(1 for *_, t in ts if t.get("test"))}


# ---------- the validator's rules (validate.js, rule by rule, same words) ----------

def plan_faults(plan) -> list[str]:
    """plan.json: what validate.js checks, plus that the lists are lists (JavaScript would crash where Python must say why)."""
    if not isinstance(plan, dict):
        return ["plan: must be an object (the wave system's plan.json)"]
    E = [f'plan.json: missing "{k}"' for k in ("project", "created", "guidingPrinciple", "waves") if k not in plan]
    if "waves" in plan and (not isinstance(plan["waves"], list) or not plan["waves"]):
        E.append('plan.json: "waves" must be a list with at least one wave')
    wave_ids, heaviest = set(), 0
    for w in _list(plan.get("waves")):
        if not isinstance(w, dict):
            E.append("plan.json: a wave must be an object")
            continue
        wtag = f"plan wave {w.get('id')}"
        if str(w.get("id")) in wave_ids:
            E.append(f"{wtag}: duplicate wave id")
        wave_ids.add(str(w.get("id")))
        E += [f'{wtag}: missing "{k}"' for k in ("id", "name", "gives", "decides", "parts") if k not in w]
        if "id" in w and not isinstance(w["id"], str):
            E.append(f"{wtag}: the id must be a string")
        if "parts" in w and (not isinstance(w["parts"], list) or not w["parts"]):
            E.append(f'{wtag}: "parts" must be a list with at least one part')
        heaviest += bool(w.get("heaviest"))
        part_ids = set()
        for p in _list(w.get("parts")):
            if not isinstance(p, dict):
                E.append(f"{wtag}: a part must be an object")
                continue
            ptag = f"{wtag} part {p.get('id')}"
            if _k(p.get("id")) in part_ids:
                E.append(f"{ptag}: duplicate part id")
            part_ids.add(_k(p.get("id")))
            if "id" in p and not isinstance(p["id"], str):
                E.append(f"{ptag}: the id must be a string")
            E += [f'{ptag}: missing "{k}"' for k in ("id", "name", "type", "scope", "tasks") if k not in p]
            if "tasks" in p and (not isinstance(p["tasks"], list) or not p["tasks"]):
                E.append(f'{ptag}: "tasks" must be a list with at least one task')
            if "adrLegend" in p:
                if not isinstance(p["adrLegend"], list):
                    E.append(f'{ptag}: "adrLegend" must be a list')
                for a in _list(p["adrLegend"]):
                    E += [f'{ptag}: adrLegend entry missing "{k}"' for k in ("ref", "line") if not isinstance(a, dict) or k not in a]
            ns = set()
            for t in _list(p.get("tasks")):
                if not isinstance(t, dict):
                    E.append(f"{ptag}: a task must be an object")
                    continue
                if _k(t.get("n")) in ns:
                    E.append(f"{ptag}: duplicate task n={t.get('n')}")
                ns.add(_k(t.get("n")))
                E += [f'{ptag} task {t.get("n")}: missing "{k}"' for k in ("n", "pv", "task", "target") if k not in t]
                E += [f'{ptag} task {t.get("n")}: "{k}" must be text' for k in ("pv", "pvRef", "task", "target", "notes") if t.get(k) is not None and not isinstance(t[k], str)]
                if "n" in t and (not isinstance(t["n"], int) or isinstance(t["n"], bool)):
                    E.append(f"{ptag} task {t.get('n')}: n must be a whole number")
    if heaviest > 1:
        E.append("plan.json: more than one wave marked heaviest")
    return E


def status_faults(plan: dict | None, st) -> list[str]:
    """status.json against its plan."""
    if not isinstance(st, dict):
        return ["status.json: must be an object"]
    E = [f'status.json: missing "{k}"' for k in ("project", "updatedAt", "updatedBy", "waves") if k not in st]
    plan_waves = {str(w.get("id")): w for w in _dicts(plan.get("waves"))} if plan else None
    waves = _dicts(st.get("waves"))
    if plan_waves is not None and len(plan_waves) != len(waves):
        E.append(f"status.json: {len(waves)} waves vs {len(plan_waves)} in plan.json")
    for w in waves:
        wtag = f"status wave {w.get('id')}"
        if w.get("status") not in WAVE_ST:
            E.append(f'{wtag}: illegal status "{w.get("status")}"')
        pw = plan_waves.get(str(w.get("id"))) if plan_waves is not None else None
        if plan_waves is not None and pw is None:
            E.append(f"{wtag}: not in plan.json")
            continue
        plan_parts = {_k(p.get("id")): p for p in _dicts(pw.get("parts"))} if pw else None
        parts = _dicts(w.get("parts"))
        if plan_parts is not None and len(plan_parts) != len(parts):
            E.append(f"{wtag}: {len(parts)} parts vs {len(plan_parts)} in plan.json")
        for p in parts:
            ptag = f"{wtag} part {p.get('id')}"
            if p.get("status") not in TASK_ST:
                E.append(f'{ptag}: illegal status "{p.get("status")}"')
            pp = plan_parts.get(_k(p.get("id"))) if plan_parts is not None else None
            if plan_parts is not None and pp is None:
                E.append(f"{ptag}: not in plan.json")
                continue
            done, total = p.get("done"), p.get("total")
            if pp and total != len(_list(pp.get("tasks"))):
                E.append(f"{ptag}: total {total} != {len(_list(pp.get('tasks')))} plan tasks")
            if isinstance(done, int) and isinstance(total, int) and done > total:
                E.append(f"{ptag}: done {done} > total {total}")
            if "tasks" in p:
                rows = _dicts(p["tasks"])
                if pp:
                    plan_ns, st_ns = sorted(str(t.get("n")) for t in _dicts(pp.get("tasks"))), sorted(str(t.get("n")) for t in rows)
                    if plan_ns != st_ns:
                        E.append(f"{ptag}: task ns [{','.join(st_ns)}] != plan [{','.join(plan_ns)}]")
                E += [f'{ptag} task {t.get("n")}: illegal status "{t.get("status")}"' for t in rows if t.get("status") not in TASK_ST]
                marked = sum(1 for t in rows if t.get("status") == "done")
                if marked != done:
                    E.append(f"{ptag}: done {done} != {marked} tasks marked done")
    return E


def ledger_faults(lines: list, stamped: bool = True) -> list[str]:
    """ledger.jsonl, one object per line. A hand-in's lines carry no time yet (stamped=False): the server gives it."""
    E = []
    for i, r in enumerate(lines, 1):
        if not isinstance(r, dict):
            E.append(f"ledger line {i}: not valid JSON")
            continue
        if r.get("kind") not in KINDS:
            E.append(f'ledger line {i}: illegal kind "{r.get("kind")}"')
        if not r.get("text"):
            E.append(f"ledger line {i}: empty text")
        if stamped and not r.get("ts"):
            E.append(f"ledger line {i}: missing ts")
    return E


def state_faults(state_dir: Path) -> list[str]:
    """A whole .devflow-visual folder, as `node validate.js <state-dir>` judges it. Missing files are skipped."""
    def read(name):
        try:
            return (Path(state_dir) / name).read_text()
        except OSError:
            return None

    E, plan = [], None
    if (raw := read("plan/plan.json")) is not None:
        try:
            plan = json.loads(raw)
        except ValueError as e:
            E.append(f"plan.json: not valid JSON - {e}")
        else:
            E += plan_faults(plan)
            plan = plan if isinstance(plan, dict) else None
    if (raw := read("progress/status.json")) is not None:
        try:
            E += status_faults(plan, json.loads(raw))
        except ValueError as e:
            E.append(f"status.json: not valid JSON - {e}")
    if (raw := read("progress/ledger.jsonl")) is not None:
        rows = []
        for l in filter(None, raw.strip().split("\n")):
            try:
                rows.append(json.loads(l))
            except ValueError:
                rows.append(None)
        E += ledger_faults(rows)
    if (raw := read("pipeline.json")) is not None:
        try:
            stage = json.loads(raw).get("stage")
            if stage not in STAGES:
                E.append(f'pipeline.json: unknown stage "{stage}"')
        except (ValueError, AttributeError) as e:
            E.append(f"pipeline.json: not valid JSON - {e}")
    return E


def fresh_status(plan: dict, at: datetime | None = None) -> dict:
    """The status.json a fresh plan starts with: everything pending, per-task rows from the start (the wave planner's own rule)."""
    at = at or datetime.now()
    return {"project": plan.get("project"), "branch": plan.get("branch"), "updatedAt": at.strftime("%Y-%m-%d %H:%M"), "updatedBy": "wave-planner",
            "waves": [{"id": w.get("id"), "status": "pending", "parts": [
                {"id": p.get("id"), "status": "pending", "done": 0, "total": len(_dicts(p.get("tasks"))),
                 "tasks": [{"n": t.get("n"), "status": "pending"} for t in _dicts(p.get("tasks"))]}
                for p in _dicts(w.get("parts"))]} for w in _dicts(plan.get("waves"))]}


def stamped(ledger: list, at: datetime | None = None) -> list[dict]:
    """The hand-in's ledger lines as the file holds them: wave, part and time on every line."""
    ts = (at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [{"kind": r.get("kind"), "wave": r.get("wave"), "part": r.get("part"), "text": r.get("text"), "ts": r.get("ts") or ts} for r in _dicts(ledger)]


# ---------- what the validator does not check: the wave rules a program can see, the mode, the coverage, the lengths ----------

def rule_faults(plan: dict, mode: str, lim: dict[str, int]) -> list[str]:
    E = []
    waves = _dicts(plan.get("waves"))
    if mode == "flat":
        if len(waves) != 1 or len(_dicts(waves[0].get("parts"))) != 1:
            E.append("plan: a flat list is one wave with one part that holds every task in order")
    for w in waves:
        parts = _dicts(w.get("parts"))
        if len(parts) > lim["parts_per_wave"]:
            E.append(f"plan wave {w.get('id')}: {len(parts)} parts; a wave has at most {lim['parts_per_wave']}")
        if mode == "waves" and str(w.get("id")) == "0" and len(parts) > 1:
            E.append("plan wave 0: wave 0 is the orchestrator's own setup, done in order: one part")
        for p in parts:
            for t in _dicts(p.get("tasks")):
                if not str(t.get("pv") or "").strip() and not str(t.get("pvRef") or "").strip():
                    E.append(f'plan wave {w.get("id")} part {p.get("id")} task {t.get("n")}: the product improvement view is empty; say what the owner can see or prove '
                             'once the task is done (a test task: "Proved by test: ..."), or set pvRef for a task that shows nothing by itself')
                elif str(t.get("pv") or "").strip() and str(t.get("pvRef") or "").strip():
                    E.append(f'plan wave {w.get("id")} part {p.get("id")} task {t.get("n")}: it has a pvRef, so its pv is empty: the page shows both, one after the other')
                said = len(SENTENCE.findall(t["pv"].strip())) if isinstance(t.get("pv"), str) else 0
                if said > lim["task_pv_sentences"]:
                    E.append(f'plan wave {w.get("id")} part {p.get("id")} task {t.get("n")} pv: {said} sentences; the product improvement view is at most {lim["task_pv_sentences"]}')
                tagged = isinstance(t.get("task"), str) and t["task"].startswith("[TEST]")
                if bool(t.get("test")) != tagged:
                    E.append(f'plan wave {w.get("id")} part {p.get("id")} task {t.get("n")}: a test task has "test": true and a task cell that starts with [TEST]; it has only one of the two')
    return E


def text_faults(plan: dict, ledger: list, coverage: list, lim: dict[str, int]) -> list[str]:
    E = over("plan project", plan.get("project"), lim, "plan_name") + over("plan inputs", plan.get("inputs"), lim, "plan_inputs")
    E += over("plan guidingPrinciple", plan.get("guidingPrinciple"), lim, "guiding_principle")
    for w in _dicts(plan.get("waves")):
        wtag = f"plan wave {w.get('id')}"
        for k, key in (("name", "wave_name"), ("gives", "wave_gives"), ("decides", "wave_decides"), ("leavesOpen", "wave_leaves_open"), ("afterWave", "wave_after")):
            E += over(f"{wtag} {k}", w.get(k), lim, key)
        for p in _dicts(w.get("parts")):
            ptag = f"{wtag} part {p.get('id')}"
            for k in ("name", "scope"):
                E += over(f"{ptag} {k}", p.get(k), lim, f"part_{k}")
            for a in _dicts(p.get("adrLegend")):
                E += over(f"{ptag} legend {a.get('ref')}", a.get("line"), lim, "legend_line")
            for t in _dicts(p.get("tasks")):
                for k, key in (("pv", "task_pv"), ("pvRef", "task_pv_ref"), ("task", "task_cell"), ("target", "task_target"), ("notes", "task_notes")):
                    E += over(f"{ptag} task {t.get('n')} {k}", t.get(k), lim, key)
    for i, r in enumerate(_dicts(ledger), 1):
        E += over(f"ledger line {i}", r.get("text"), lim, "ledger_text")
    for c in _dicts(coverage):
        E += over(f"coverage {c.get('decision')} why", c.get("why"), lim, "coverage_why")
    return E


def coverage_faults(coverage, plan: dict, decisions: list[dict] | None) -> list[str]:
    """Every decision of the map is accounted for, and every task named is a task of the plan. `decisions` None: no map to hold it to."""
    if not isinstance(coverage, list):
        return ["coverage: must be a list, one entry per decision of the map"]
    E, seen = [], set()
    real = {(str(w.get("id")), _k(p.get("id")), _k(t.get("n"))) for w, p, t in plan_tasks(plan)}
    status = {d["id"]: d.get("status") for d in decisions} if decisions is not None else None
    for i, c in enumerate(coverage):
        if not isinstance(c, dict) or not isinstance(c.get("decision"), str):
            E.append(f"coverage.{i}: an entry is an object with the decision's id")
            continue
        tag = f"coverage {c['decision']}"
        if c["decision"] in seen:
            E.append(f"{tag}: listed twice")
        seen.add(c["decision"])
        if status is not None and c["decision"] not in status:
            E.append(f"{tag}: no such decision in the map")
        elif status is not None and status[c["decision"]] == "rejected":
            E.append(f"{tag}: the decision is rejected; it needs no task and no entry")
        extent, tasks = c.get("extent"), c.get("tasks")
        if extent not in EXTENTS:
            E.append(f'{tag}: extent must be "full", "part" or "none"')
        if not isinstance(tasks, list):
            E.append(f"{tag}: tasks must be a list (empty when no task builds the decision)")
            continue
        for t in tasks:
            if not isinstance(t, dict) or (str(t.get("wave")), _k(t.get("part")), _k(t.get("n"))) not in real:
                at = f"{t.get('part')} task {t.get('n')} of wave {t.get('wave')}" if isinstance(t, dict) else str(t)
                E.append(f"{tag}: names {at}, which is not a task of the plan")
            elif t.get("extent") not in ("full", "part"):
                E.append(f'{tag}: {t.get("part")} task {t.get("n")} must say "full" or "part"')
        if extent == "none" and tasks:
            E.append(f"{tag}: says not covered, but names tasks")
        if extent in ("full", "part") and not tasks:
            E.append(f"{tag}: says covered, but names no task")
        if extent in ("part", "none") and not (isinstance(c.get("why"), str) and c["why"].strip()):
            E.append(f"{tag}: not fully covered, so it needs a why: one short line that says what is missing")
    if status is not None:
        E += [f"coverage: decision {i} of the map is missing; every decision is listed, the ones no task covers too"
              for i, s in status.items() if s != "rejected" and i not in seen]
    return E


def hand_in_faults(content: dict, map_: dict | None, limits: Path | None = None) -> list[str]:
    """Every fault of a tasks hand-in (none = good). `map_` is the accepted map, or None when there is none to hold it to.
    A limits file that cannot be used is the only fault then, and it is not the builder's (LimitsFault)."""
    try:
        lim = _limits(limits)
    except LimitsError as e:
        return [LimitsFault(e)]
    old = [k for k in ("tasks", "uncovered") if k in content]
    if old:
        return [f'the hand-in file has "{old[0]}": that is the shape of an earlier version. Write {{"mode", "plan", "ledger", "coverage"}} as the skill says']
    E = []
    mode = content.get("mode")
    if mode not in ("waves", "flat"):
        E.append('mode: must be "waves" or "flat"')
    plan, ledger, coverage = content.get("plan"), content.get("ledger", []), content.get("coverage")
    E += plan_faults(plan)
    if not isinstance(ledger, list):
        E.append("ledger: must be a list of ledger lines")
    E += ledger_faults(_list(ledger), stamped=False)
    if not isinstance(plan, dict):
        return E
    if "status" in content:
        E += status_faults(plan, content["status"])
    E += rule_faults(plan, mode, lim)
    decisions = [d for d in _list(map_.get("decisions")) if isinstance(d, dict) and isinstance(d.get("id"), str)] if isinstance(map_, dict) else None
    E += coverage_faults(coverage, plan, decisions)
    E += text_faults(plan, _list(ledger), _list(coverage), lim)
    return E


def verdict_faults(raw: bytes, map_: dict | None, limits: Path | None = None) -> list[str]:
    """The reviewer's verdict file: its shape by the Verdict class, its texts by their lengths (the human reads it on one screen),
    and with the map, that every decision it names exists."""
    try:
        lim = _limits(limits)
    except LimitsError as e:
        return [LimitsFault(e)]
    try:
        v = Verdict.model_validate_json(raw)
    except ValidationError as e:
        return [(".".join(map(str, x["loc"])) or "the file") + ": " + x["msg"].removeprefix("Value error, ") for x in e.errors()]
    E = over("summary", v.summary, lim, "verdict_summary")
    n = len(SENTENCE.findall(v.summary.strip()))
    if n > lim["verdict_sentences"]:
        E.append(f"summary: {n} sentences; the summary is at most {lim['verdict_sentences']} short sentences")
    ids = {d.get("id") for d in _dicts(map_.get("decisions"))} if isinstance(map_, dict) else None
    for i, x in enumerate(v.decisions):
        if ids is not None and x.decision not in ids:
            E.append(f"decisions.{i}.decision: no decision {x.decision} in the map")
        E += over(f"decisions.{i}.note", x.note, lim, "verdict_note")
    for i, f in enumerate(v.plan_faults):
        for k in ("where", "fault", "fix"):
            E += over(f"plan_faults.{i}.{k}", getattr(f, k), lim, f"verdict_{k}")
    for i, line in enumerate(v.fixed):
        E += over(f"fixed.{i}", line, lim, "verdict_fixed")
    return E


def main(argv: list[str]) -> int:
    is_verdict = argv[:1] == ["--verdict"]
    args = argv[1:] if is_verdict else argv
    if not 1 <= len(args) <= 2:
        print(__doc__.strip().split("\n\n")[-1])
        return 2
    try:
        raw = Path(args[0]).read_bytes()
        map_ = json.loads(Path(args[1]).read_bytes()) if len(args) == 2 else None
        if is_verdict:
            faults = verdict_faults(raw, map_)
        else:
            content = json.loads(raw)
            faults = hand_in_faults(content, map_) if isinstance(content, dict) else ["the hand-in file must be a JSON object"]
    except (OSError, ValueError) as e:
        faults = [f"{args[0]}: {e}"]
    print("\n".join(faults), end="\n" if faults else "")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

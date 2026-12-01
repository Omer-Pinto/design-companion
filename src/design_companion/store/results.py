"""The results of a design: one self-contained page per accepted step, in the design's folder, and the accepted
task breakdown as the wave system's own files.

The server calls write_page (and, for the tasks step, hand_over) right after a step is accepted.
"""
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from html import escape as esc
from pathlib import Path

from design_companion.model import plan as planlib
from design_companion.rounds import last_good

from . import Design, StoreError

PAGES = {"map": "design-map.html", "tasks": "task-breakdown.html"}  # zones has no result page
WEB = Path(__file__).resolve().parents[3] / "web"


def page_path(d: Design, step: str) -> Path:
    return d.dir / PAGES[step]


def _good(d: Design, step: str) -> dict:
    n = last_good(d, step)
    if n is None:
        raise StoreError(f"step {step} has no good round")
    return d.read_round(step, n)


def _map_page(m: dict) -> str:
    """The map's own page with its scripts inlined and the accepted map inside; live.js answers from that map."""
    html = (WEB / "map" / "index.html").read_text()
    for name in ("live.js", "sky.js"):
        tag = f'<script src="{name}"></script>'
        code = (WEB / "map" / name).read_text()
        if name == "live.js":  # the map goes first: live.js looks for it when it runs. "<" is escaped so no "</script>" can end the tag early
            html = html.replace(tag, '<script type="application/json" id="map-json">' + json.dumps(m).replace("<", "\\u003c") + "</script>\n" + tag)
        html = html.replace(tag, f"<script>{code.replace('</script', '<\\/script')}</script>")
    sample = '<script src="data.js"></script>\n<script src="rounds.js"></script>\n<script src="why-small.js"></script>\n<script src="data-large.js"></script>\n'
    assert sample in html, "web/map/index.html changed: the sample-data script tags are not where the result page expects them"
    html = html.replace(sample, "")
    html = html.replace('<link rel="icon" href="/app/logo.svg" type="image/svg+xml">\n', "")  # opened from disk: no server to give the icon
    # no current changes and no sending on a frozen page
    return html.replace("</head>", "<style>#pad,#undo,#save,#draft{display:none!important}</style>\n</head>", 1)


# ---------- the task breakdown: the wave system's own files, and its own pages ----------

STATE_DIR = ".devflow-visual"  # the wave system's folder: plan/plan.json, progress/status.json, progress/ledger.jsonl
MARK = "design-companion.json"  # beside them: which design the files came from
OLD = ("This task breakdown was made by an earlier version of Design Companion. It is shown as far as its file allows; "
       "run the round again to get the wave system's plan.")


def is_old(t: dict) -> bool:
    """A tasks round that is not the wave system's plan with its coverage: an earlier version wrote it."""
    return "coverage" not in t or not isinstance(t.get("plan"), dict)


def _upgrade(t: dict, m: dict) -> dict:
    """A tasks round of the earlier shape ({"tasks": [...], "uncovered": [...], "plan": plan or null}) as today's, to be shown."""
    tasks, plan = t.get("tasks") or [], t.get("plan")
    place = {k["id"]: k.get("place") for k in tasks}
    if not plan:  # the earlier flat list had no plan at all
        place = {k["id"]: {"wave": "1", "part": "1A", "n": i} for i, k in enumerate(tasks, 1)}
        rows = [{"n": i, "pv": k.get("summary") or "", "task": k.get("title", ""), "target": k.get("target", ""),
                 "notes": ", ".join(k.get("files") or []) or "-", "test": False} for i, k in enumerate(tasks, 1)]
        plan = {"project": m.get("title", ""), "branch": None, "created": "", "inputs": "the accepted design map", "guidingPrinciple": "",
                "waves": [{"id": "1", "name": "all tasks", "gives": "", "decides": "", "parts": [
                    {"id": "1A", "name": "All tasks", "type": "general-purpose", "scope": "", "tasks": rows}]}]}
    why = {u["decision"]: u.get("why", "") for u in t.get("uncovered") or []}
    coverage = []
    for dec in m.get("decisions") or []:
        if dec.get("status") == "rejected":
            continue
        named = [(place.get(k["id"]), c["extent"]) for k in tasks for c in k.get("covers") or [] if c["decision"] == dec["id"]]
        named = [{**at, "extent": e} for at, e in named if at]
        extent = "full" if any(x["extent"] == "full" for x in named) else "part" if named else "none"
        coverage.append({"decision": dec["id"], "extent": extent, "tasks": named, "why": why.get(dec["id"], "" if extent == "full" else "No task covers it.")})
    return {"mode": "flat" if not t.get("plan") else "waves", "plan": plan, "ledger": [], "coverage": coverage, "review": t.get("review")}


def _root(d: Design) -> Path:
    """The wave system's folder of the project, where its executors look."""
    return d.dir.parents[1] / STATE_DIR


def _mark(d: Design) -> dict | None:
    """The mark of a hand-over of this very design in the project's folder, or None."""
    try:
        mark = json.loads((_root(d) / MARK).read_text())
        return mark if mark.get("design") == d.dir.name else None
    except (OSError, ValueError, AttributeError):
        return None


def _state_files(root: Path) -> tuple[dict, dict, list] | None:
    """The plan, the status and the ledger of a wave-system folder, when all three are there and hold together."""
    try:
        if planlib.state_faults(root):
            return None
        return (json.loads((root / "plan" / "plan.json").read_text()), json.loads((root / "progress" / "status.json").read_text()),
                [json.loads(l) for l in (root / "progress" / "ledger.jsonl").read_text().splitlines() if l.strip()])
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None  # a file is missing, or an executor is in the middle of a write


def _data(d: Design, live: bool = False) -> dict:
    """`live`: when the plan was handed to the wave system, the status and the ledger are read from where its executors write them."""
    return page_data(_good(d, "map"), _good(d, "tasks"), d if live else None)


def page_data(m: dict, t: dict, d: Design | None = None) -> dict:
    """What the page draws from: the plan, its status, its ledger, the coverage and the map's decisions (`m` the map, `t` the tasks round)."""
    live, note = d is not None, None
    if is_old(t):
        note = OLD
        try:
            t = _upgrade(t, m)
            json.dumps(planlib.fresh_status(t["plan"]))
        except (KeyError, TypeError, AttributeError):  # not even the earlier shape: the note alone
            t = {"mode": "waves", "plan": {"project": m.get("title", ""), "waves": []}, "ledger": [], "coverage": [], "review": None}
    plan = t["plan"]
    status, ledger = planlib.fresh_status(plan), planlib.stamped(t.get("ledger") or [])
    if live and note is None:
        # where the plan lives now: the project's folder once it was handed over (its executors write there, and its
        # test plan may have patched the plan), else the design's own copy; the round's own when neither can be read
        found = _state_files(_root(d) if _mark(d) else d.dir / STATE_DIR)
        if found:
            plan, status, ledger = found
    zone = {z.get("id"): z.get("title") for z in m.get("zones") or []}
    decisions = [{"id": x["id"], "title": x.get("title") or x["id"], "zone": x.get("zone"), "zoneTitle": zone.get(x.get("zone")) or x.get("zone"),
                  "status": x.get("status")} for x in m.get("decisions") or []]
    return {"mode": t.get("mode"), "plan": plan, "status": status, "ledger": ledger, "coverage": t.get("coverage") or [],
            "decisions": decisions, "review": t.get("review"), "note": note}


def tasks_page(data: dict) -> str:
    fill = {"{{title}}": esc(f"{data['plan'].get('project') or 'Plan'} — Task Breakdown"),
            "{{data}}": json.dumps(data).replace("<", "\\u003c")}  # no "</script>" can end the tag early
    return re.sub(r"\{\{(?:title|data)\}\}", lambda x: fill[x.group()], (WEB / "results" / "plan.html").read_text())  # one pass: a value is never scanned again


def plan_page(d: Design, live: bool = False) -> str:
    """The task breakdown page of the latest good tasks round; nothing is written. Before Accept, and after it with the live progress."""
    return tasks_page(_data(d, live))


# The files of a plan in the wave system's layout. The mark and the plan come last: a folder with a plan in it is a whole one.
FILES = ("progress/status.json", "progress/ledger.jsonl", "pipeline.json", "coverage.json", "plan/plan.json", MARK)
RUN = "/devflow-visual-parallel-wave-executor"  # what the owner types in the project to run the plan


class Refused(Exception):
    """The hand-over was not done and nothing changed; the text is one plain sentence for the owner."""


def state_files(d: Design) -> dict[str, str] | None:
    """The accepted plan as the wave system's own files, name -> text; None for a round an earlier version made."""
    t = _good(d, "tasks")
    if is_old(t):
        return None
    plan, now = t["plan"], datetime.now(timezone.utc)
    return {
        "progress/status.json": json.dumps(planlib.fresh_status(plan), indent=2),
        "progress/ledger.jsonl": "".join(json.dumps(r) + "\n" for r in planlib.stamped(t.get("ledger") or [], now)),
        "pipeline.json": json.dumps({"stage": "done", "app": d.state()["title"], "updatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ")}),
        "coverage.json": json.dumps({"map": d.dir.name, "mode": t.get("mode"), "coverage": t.get("coverage") or []}, indent=2),
        "plan/plan.json": json.dumps(plan, indent=2),
        MARK: json.dumps({"design": d.dir.name, "from": str(d.dir), "at": now.astimezone().strftime("%Y-%m-%d %H:%M")}),
    }


def write_state(d: Design, files: dict[str, str] | None) -> None:
    """On Accept: the plan's files inside the design's folder (`<design>/.devflow-visual/`), and nowhere else."""
    for name, text in (files or {}).items():
        path = d.dir / STATE_DIR / name
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, path)


def handover_state(d: Design) -> dict:
    """Where the hand-over to the wave system stands, in the owner's words (the Handover of contract.py)."""
    root, mine = _root(d), d.dir / STATE_DIR
    copy = f"cp -R {mine} {root.parent}/"
    out = {"state": "none", "where": str(root), "said": "", "by_hand": copy, "run": RUN}
    if not all((mine / name).is_file() for name in FILES):
        return out  # not accepted yet, or a plan of an earlier version: there is nothing to hand over
    mark = _mark(d)
    there = [name for name in FILES if (root / name).exists()]
    if mark:
        return out | {"state": "done", "said": f"This plan was already handed over on {mark.get('at') or 'an earlier day'}. It lives in {root}."}
    if there:
        what = "a plan" if "plan/plan.json" in there else "a planning session" if "pipeline.json" in there else "files of the wave system"
        return out | {"state": "taken", "said": f"This project already holds {what} in {STATE_DIR} ({', '.join(there)}). Nothing was changed."}
    return out | {"state": "free", "said": f"Copies the plan, its progress and its ledger into {root}, so that {RUN} can run it."}


def hand_over(d: Design) -> dict:
    """The owner's own act: copy the plan's files from the design's folder into the project's `.devflow-visual/`.

    Only when that place is free, and never over a file that exists. All or nothing: on any failure the files this call made
    are removed again. Raises Refused with one plain sentence; nothing changed then.
    """
    state = handover_state(d)
    if state["state"] == "none":
        raise Refused("There is no accepted plan of the wave system to hand over.")
    if state["state"] != "free":
        raise Refused(state["said"])
    root, mine, made, dirs = _root(d), d.dir / STATE_DIR, [], []
    try:
        for name in FILES:
            path = root / name
            for folder in [p for p in reversed(path.parents) if p == root or root in p.parents]:
                if not folder.exists():
                    folder.mkdir()
                    dirs.append(folder)
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
            made.append(Path(tmp))
            with os.fdopen(fd, "w") as f:
                f.write((mine / name).read_text())
            os.link(tmp, path)  # fails when the file exists: a file that is there is never replaced
            made.append(path)
            Path(tmp).unlink()
            made.remove(Path(tmp))
    except OSError as e:
        for path in made:
            path.unlink(missing_ok=True)
        for folder in reversed(dirs):  # only the folders this call made, and only when nothing else is in them
            try:
                folder.rmdir()
            except OSError:
                pass
        raise Refused(f"Nothing was handed over: {e.strerror or e} ({e.filename or root}).") from None
    return handover_state(d)


def write_page(d: Design, step: str) -> Path:
    """Write the result page of an accepted step from its last good round; returns the file."""
    path = page_path(d, step)
    html = _map_page(_good(d, "map")) if step == "map" else plan_page(d)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")  # all or nothing, like the store's JSON
    with os.fdopen(fd, "w") as f:
        f.write(html)
    os.replace(tmp, path)
    return path

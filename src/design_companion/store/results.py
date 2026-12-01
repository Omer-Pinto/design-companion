"""The results of a design: the self-contained pages of the accepted steps and the plan's files, all in the design's folder.

The server calls write_page (and, for the tasks step, write_plan) right after a step is accepted. Nothing is ever
written outside the design's folder.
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

# zones has no result page; the tasks step has two, as the wave system has: the task breakdown and the progress
PAGES = {"map": "design-map.html", "tasks": "task-breakdown.html", "progress": "progress.html"}
WEB = Path(__file__).resolve().parents[3] / "web"


def page_path(d: Design, step: str) -> Path:
    return d.dir / PAGES[step]


def _good(d: Design, step: str) -> dict:
    n = last_good(d, step)
    if n is None:
        raise StoreError("no round of this step has passed its checks")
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


# ---------- the task breakdown: the wave system's own files, and its own two pages ----------

PLAN_DIR = "plan"  # inside the design's folder: the plan's files, in the wave system's own format
PLAN, STATUS, LEDGER, COVERAGE = "plan.json", "status.json", "ledger.jsonl", "coverage.json"
OLD_DIR = ".devflow-visual"  # where an earlier version wrote them (plan/plan.json, progress/status.json, progress/ledger.jsonl): read, never written
OLD = "An earlier version of Design Companion made this plan, so parts of it may be missing."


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


def _read(plan: Path, status: Path, ledger: Path) -> tuple[dict, dict, list] | None:
    """The plan, the status and the ledger from their files, when all three are there and hold together."""
    try:
        if planlib.files_faults(plan, status, ledger):
            return None
        return json.loads(plan.read_text()), json.loads(status.read_text()), [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None  # a file is missing, or someone is in the middle of a write


def _files(d: Design) -> tuple[dict, dict, list] | None:
    """The accepted plan's files as they stand now: the design's own, or where an earlier version left them."""
    mine = d.dir / PLAN_DIR
    if (mine / PLAN).is_file():
        return _read(mine / PLAN, mine / STATUS, mine / LEDGER)
    old = [d.dir / OLD_DIR]
    try:  # an earlier version could copy the plan into the project's own folder, and marked it with the design's name
        there = d.dir.parents[1] / OLD_DIR
        if json.loads((there / "design-companion.json").read_text()).get("design") == d.dir.name:
            old.insert(0, there)
    except (OSError, ValueError, AttributeError):
        pass
    for root in old:
        if found := _read(root / "plan" / PLAN, root / "progress" / STATUS, root / "progress" / LEDGER):
            return found
    return None


# How the two pages name each other: as files side by side in the design's folder, and as the server serves them.
ON_DISK = {"tasks": PAGES["tasks"], "progress": PAGES["progress"]}
SERVED = {"tasks": "tasks.html", "progress": "progress.html"}


def _data(d: Design, live: bool = False) -> dict:
    """`live`: the accepted plan, with its status and ledger as its files hold them now."""
    return page_data(_good(d, "map"), _good(d, "tasks"), d if live else None)


def page_data(m: dict, t: dict, d: Design | None = None, links: dict = SERVED) -> dict:
    """What the two pages draw from: the plan, its status, its ledger, the coverage and the map's decisions (`m` the map, `t` the tasks round)."""
    note = None
    if is_old(t):
        note = OLD
        try:
            t = _upgrade(t, m)
            json.dumps(planlib.fresh_status(t["plan"]))
        except (KeyError, TypeError, AttributeError):  # not even the earlier shape: the note alone
            t = {"mode": "waves", "plan": {"project": m.get("title", ""), "waves": []}, "ledger": [], "coverage": [], "review": None}
    plan = t["plan"]
    status, ledger = planlib.fresh_status(plan), planlib.stamped(t.get("ledger") or [])
    if d is not None and note is None and (found := _files(d)):  # the round's own when the files cannot be read
        plan, status, ledger = found
    zone = {z.get("id"): z.get("title") for z in m.get("zones") or []}
    decisions = [{"id": x["id"], "title": x.get("title") or x["id"], "zone": x.get("zone"), "zoneTitle": zone.get(x.get("zone")) or x.get("zone"),
                  "status": x.get("status")} for x in m.get("decisions") or []]
    return {"mode": t.get("mode"), "plan": plan, "status": status, "ledger": ledger, "coverage": t.get("coverage") or [],
            "decisions": decisions, "review": t.get("review"), "note": note, "links": links}


TITLES = {"tasks": "Task Breakdown", "progress": "Progress"}


def plan_page_of(data: dict, page: str = "tasks") -> str:
    """One of the two pages (`page`: "tasks" or "progress") with its data inside."""
    fill = {"{{title}}": esc(f"{data['plan'].get('project') or 'Plan'} — {TITLES[page]}"),
            "{{data}}": json.dumps(data).replace("<", "\\u003c")}  # no "</script>" can end the tag early
    return re.sub(r"\{\{(?:title|data)\}\}", lambda x: fill[x.group()], (WEB / "results" / PAGES[page]).read_text())  # one pass: a value is never scanned again


def plan_page(d: Design, page: str = "tasks", live: bool = False) -> str:
    """A page of the latest good tasks round; nothing is written. Before Accept, and after it with the progress as its file holds it."""
    return plan_page_of(_data(d, live), page)


def plan_files(d: Design) -> dict[str, str] | None:
    """The accepted plan as the wave system's own files, name -> text; None for a round an earlier version made."""
    t = _good(d, "tasks")
    if is_old(t):
        return None
    plan = t["plan"]
    return {
        STATUS: json.dumps(planlib.fresh_status(plan), indent=2),
        LEDGER: "".join(json.dumps(r) + "\n" for r in planlib.stamped(t.get("ledger") or [], datetime.now(timezone.utc))),
        COVERAGE: json.dumps({"map": d.dir.name, "mode": t.get("mode"), "coverage": t.get("coverage") or []}, indent=2),
        PLAN: json.dumps(plan, indent=2),  # last: a folder with a plan in it is a whole one
    }


def _write(path: Path, text: str) -> None:
    """All or nothing, like the store's JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def write_plan(d: Design, files: dict[str, str] | None) -> None:
    """On Accept: the plan's files, in `<design>/plan/` and nowhere else."""
    for name, text in (files or {}).items():
        _write(d.dir / PLAN_DIR / name, text)


def write_page(d: Design, step: str) -> Path:
    """Write the result of an accepted step from its last good round; returns the page (for the tasks step, the task
    breakdown: the progress page is written beside it)."""
    if step == "map":
        _write(page_path(d, "map"), _map_page(_good(d, "map")))
    else:
        data = page_data(_good(d, "map"), _good(d, "tasks"), links=ON_DISK)
        for page in ("progress", "tasks"):
            _write(page_path(d, page), plan_page_of(data, page))
    return page_path(d, step)

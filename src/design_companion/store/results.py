"""The result pages of a design: one self-contained page per accepted step, in the design's folder.

The server calls write_page right after a step is accepted and serves the file at page_path.
"""
import json
import os
import re
import tempfile
from html import escape as esc
from pathlib import Path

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


def _review_html(r: dict | None, name) -> str:
    """The reviewer's verdict, at the top of the page; a round without one shows nothing."""
    if not r:
        return ""
    found = lambda x: x.get("claimed") != x.get("found") or x.get("note")
    ds = "".join(f'<li data-decision="{esc(str(x.get("decision")))}">{name(x.get("decision", ""))}: the plan says {esc(str(x.get("claimed")))}, the reviewer found {esc(str(x.get("found")))}. {esc(str(x.get("note") or ""))}</li>'
                 for x in r.get("decisions") or [] if found(x))
    fs = "".join(f'<li><code>{esc(str(x.get("where")))}</code> {esc(str(x.get("fault")))} <span class="muted">{esc(str(x.get("fix") or ""))}</span></li>' for x in r.get("plan_faults") or [])
    head = "The reviewer finds the plan good" if r.get("verdict") == "good" else "The reviewer asks for fixes"
    return (f'<div class="review" data-verdict="{esc(str(r.get("verdict")))}"><h2>{head}</h2><p>{esc(str(r.get("summary") or ""))}</p>'
            + (f'<h3>Decisions the plan does not cover as it says</h3><ul>{ds}</ul>' if ds else "")
            + (f'<h3>Faults in the plan</h3><ul>{fs}</ul>' if fs else "") + "</div>")


def _tasks_page(m: dict, t: dict) -> str:
    titles = {d["id"]: d["title"] for d in m["decisions"]}
    name = lambda i: f"{esc(titles.get(i, i))} <code>{esc(i)}</code>"
    tasks = t["tasks"]
    covered = {c["decision"] for k in tasks for c in k["covers"]}
    why = {u["decision"]: u["why"] for u in t.get("uncovered", [])}
    # rejected decisions need no task; every other one that no task names is listed with the worker's reason
    missing = [d["id"] for d in m["decisions"] if d["status"] != "rejected" and d["id"] not in covered] + [i for i in why if i not in covered and i not in {d["id"] for d in m["decisions"]}]

    def task(k):
        extent = {"full": "in full", "part": "in part"}
        lines = "".join(f'<li>{name(c["decision"])}: <span class="{c["extent"]}">{extent[c["extent"]]}</span></li>' for c in k["covers"])
        wait = f'<p class="muted">Waits on: {", ".join(name(i) for i in k["waits_on"])}</p>' if k.get("waits_on") else ""
        files = f'<p class="muted">Files: {", ".join(f"<code>{esc(f)}</code>" for f in k.get("files", []))}</p>' if k.get("files") else ""
        summary = f'<p>{esc(k["summary"])}</p>' if k.get("summary") else ""
        return f'<div class="task" data-task="{esc(k["id"])}"><h4>{esc(k["id"])}: {esc(k["title"])}</h4>{summary}<p>{esc(k["target"])}</p>{files}<ul class="covers">{lines or "<li class=muted>covers no decision</li>"}</ul>{wait}</div>'

    body, printed = _review_html(t.get("review"), name), set()
    if missing:
        body += '<h2>No task covers these decisions</h2>' + "".join(
            f'<div class="uncovered" data-decision="{esc(i)}">{name(i)}<br><span class="muted">{esc(why.get(i, "No task covers it."))}</span></div>' for i in missing)
    if t.get("mode") == "waves" and t.get("plan"):
        for w in t["plan"]["waves"]:
            body += f'<h2>Wave {esc(w["id"])}: {esc(w["name"])}</h2><p class="muted">{esc(w.get("gives", ""))}</p>'
            for p in w["parts"]:
                here = [k for k in tasks if k.get("place") and k["place"]["wave"] == w["id"] and k["place"]["part"] == p["id"]]
                printed.update(k["id"] for k in here)
                body += f'<h3>Part {esc(p["id"])}: {esc(p["name"])}</h3>' + "".join(map(task, here))
        loose = [k for k in tasks if k["id"] not in printed]
        if loose:
            body += "<h2>Tasks not placed in a part</h2>" + "".join(map(task, loose))
    else:
        body += "<h2>Tasks</h2>" + "".join(task(k) for k in tasks)
    fill = {"{{title}}": esc(m["title"] + ": task breakdown"), "{{body}}": body}
    return re.sub(r"\{\{(?:title|body)\}\}", lambda x: fill[x.group()], (WEB / "results" / "tasks.html").read_text())  # one pass: a value is never scanned again


def plan_page(d: Design) -> str:
    """The task breakdown page of the latest good tasks round, before it is accepted; nothing is written."""
    return _tasks_page(_good(d, "map"), _good(d, "tasks"))


def write_page(d: Design, step: str) -> Path:
    """Write the result page of an accepted step from its last good round; returns the file."""
    path = page_path(d, step)
    m = _good(d, "map")
    html = _map_page(m) if step == "map" else _tasks_page(m, _good(d, "tasks"))
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")  # all or nothing, like the store's JSON
    with os.fdopen(fd, "w") as f:
        f.write(html)
    os.replace(tmp, path)
    return path

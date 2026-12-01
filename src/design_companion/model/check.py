"""python -m design_companion.model.check <map.json> [<previous-round.json>] [<review.json>]: one fault per line, or nothing."""
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from design_companion.model.compare import compare_rounds
from design_companion.model.map import Map

# the list of changes is scanned, not read: the skills quote these numbers
MAX_POINTS, MAX_SUB, MAX_CHARS = 12, 6, 100

# every text the human reads on the map: the most characters, and what the text is. A card is glanced at, not read.
TEXT = {
    "statement": (140, "the statement is one short sentence"),
    "details": (320, "the Why is two or three short sentences and the code line"),
    "option": (140, "an option is one short sentence"),
    "depends_why": (80, "a link's reason is a few words"),
    "change_note": (120, "the note says what changed in one line"),
    "reply": (200, "the reply is one or two short sentences"),
    "summary": (300, "the round's summary is two or three short sentences"),
    "progress": (160, "the progress line is one line"),
    "zone_summary": (200, "a zone's sentence is one or two short sentences"),
    "removed_why": (200, "why it was removed is one or two short sentences"),
}


def load(path: str) -> tuple[Map | None, list[str]]:
    try:
        return Map.model_validate_json(Path(path).read_bytes()), []
    except ValidationError as e:
        return None, [(".".join(map(str, x["loc"])) or path) + ": " + x["msg"] for x in e.errors()]
    except OSError as e:
        return None, [f"{path}: {e.strerror}"]


def text_faults(m: Map, last: Map | None) -> list[str]:
    """Texts over their length, but only those written in this round: a text the last round already held is never faulted."""
    lines = []

    def held(kind: str, place: str, text: str | None, had: set = frozenset()):
        most, what = TEXT[kind]
        if text and len(text) > most and text not in had:
            lines.append(f"{place}: {len(text)} characters; {what}, at most {most}")

    before = {d.id: d for d in last.decisions} if last else {}
    for i, d in enumerate(m.decisions):
        o, at = before.get(d.id), f"decisions.{i}"
        # a chosen option becomes the statement, so the last round's option texts count as text it already had
        had = {o.statement, o.details, o.from_agents.change_note, o.from_agents.reply, *o.depends_why.values(),
               *(x.text for x in o.options)} if o else set()
        held("statement", f"{at}.statement", d.statement, had)
        held("details", f"{at}.details", d.details, had)
        for j, x in enumerate(d.options):
            held("option", f"{at}.options.{j}.text", x.text, had)
        for k, why in d.depends_why.items():
            held("depends_why", f"{at}.depends_why.{k}", why, had)
        held("change_note", f"{at}.from_agents.change_note", d.from_agents.change_note, had)
        held("reply", f"{at}.from_agents.reply", d.from_agents.reply, had)
    held("summary", "report.summary", m.report.summary)
    held("progress", "report.progress", m.report.progress)
    for i, z in enumerate(m.report.zones):
        held("zone_summary", f"report.zones.{i}.summary", z.summary)
        for j, x in enumerate(z.removed):
            held("removed_why", f"report.zones.{i}.removed.{j}.why", x.why)
    return lines


def hand_in_faults(m: Map, last: Map | None = None, review: dict | None = None) -> list[str]:
    """What only a hand-in is held to, outside the class: a stored round must still load. `last` is the last good round, if any;
    `review` (the reply the hand-in answers) is read in the zones phase only."""
    if m.phase != "design":
        return zones_hand_in_faults(m, last, review)
    points, lines = m.report.points, []
    if not any(p.text.strip() for p in points):
        return ["report.points: the list of the round's changes is empty; write at least one point"]
    if len(points) > MAX_POINTS:
        lines.append(f"report.points: {len(points)} points; the list is at most {MAX_POINTS}")
    for i, p in enumerate(points):
        if len(p.text) > MAX_CHARS:
            lines.append(f"report.points.{i}.text: {len(p.text)} characters; a point is one short line, at most {MAX_CHARS}")
        if len(p.sub) > MAX_SUB:
            lines.append(f"report.points.{i}.sub: {len(p.sub)} sub-points; a point holds at most {MAX_SUB}")
        lines += [f"report.points.{i}.sub.{j}: {len(x)} characters; a sub-point is a few words, at most {MAX_CHARS}"
                  for j, x in enumerate(p.sub) if len(x) > MAX_CHARS]
    return lines + text_faults(m, last)


# ---------- the zones phase ----------
# A zone's name is drawn under its planet and its description under the name, in two lines at the most.
ZONE_TITLE, ZONE_SUMMARY = 24, 90


def zones_hand_in_faults(m: Map, last: Map | None = None, review: dict | None = None) -> list[str]:
    """A zones-phase hand-in. With a last good round it answers a review, so it carries the list of changes, held as the map's.
    Its summary is as short as the map's in every round. The worker's own names and descriptions are short. The human's are
    never judged: what the review holds (a zone he added, a name or description he edited), and what a zone already said in
    the last good round."""
    # the same list, the same limits and the same line for a long summary; the first round has no list to carry
    lines = hand_in_faults(m.model_copy(update={"phase": "design"})) if last else text_faults(m, None)
    review = review if isinstance(review, dict) else {}  # saved as it came: a broken one is not the worker's fault
    his: dict[str, set] = {}
    # only lists of objects with a text id and text values count: anything else in a broken review is passed over, never raised
    for z in [x for k in ("zones", "new_zones") if isinstance(review.get(k), list) for x in review[k]]:
        if isinstance(z, dict) and isinstance(z.get("id"), str):
            his.setdefault(z["id"], set()).update(v for k in ("rename", "title", "summary") if isinstance(v := z.get(k), str))
    before = {z.id: z for z in last.zones} if last else {}
    for i, z in enumerate(m.zones):
        kept = his.get(z.id, set()) | ({before[z.id].title, before[z.id].summary} if z.id in before else set())
        if len(z.title) > ZONE_TITLE and z.title not in kept:
            lines.append(f"zones.{i}.title: {len(z.title)} characters; a zone's name sits under its planet, two or three words, at most {ZONE_TITLE}")
        if len(z.summary) > ZONE_SUMMARY and z.summary not in kept:
            lines.append(f"zones.{i}.summary: {len(z.summary)} characters; a zone's description is one short line under its name, at most {ZONE_SUMMARY}")
    return lines


def _review(path: str) -> dict | None:
    """The file's content when it is the human's reply, which says so itself."""
    try:
        r = json.loads(Path(path).read_bytes())
    except (OSError, ValueError):
        return None
    return r if isinstance(r, dict) and r.get("sent_by") == "human" else None


def main(argv: list[str]) -> int:
    review = next((r for a in argv[1:] if (r := _review(a)) is not None), None)
    maps = [a for a in argv[1:] if _review(a) is None]
    if not argv or len(maps) > 1 or len(argv) > 3:
        print("usage: check <map.json> [<previous-round.json>] [<review.json>]", file=sys.stderr)
        return 2
    new, lines = load(argv[0])
    previous, more = load(maps[0]) if maps else (None, [])
    if new:
        lines += hand_in_faults(new, previous, review)
    lines += [f"previous round: {x}" for x in more]
    if new and previous:
        lines += map(str, compare_rounds(previous, new))
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

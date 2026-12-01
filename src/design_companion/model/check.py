"""python -m design_companion.model.check <map.json> [<previous-round.json>]: one fault per line, or nothing."""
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


def hand_in_faults(m: Map, last: Map | None = None) -> list[str]:
    """What only a hand-in is held to, outside the class: a stored round must still load. `last` is the last good round, if any."""
    if m.phase != "design":
        return []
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


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print("usage: check <map.json> [<previous-round.json>]", file=sys.stderr)
        return 2
    new, lines = load(argv[0])
    previous, more = load(argv[1]) if len(argv) == 2 else (None, [])
    if new:
        lines += hand_in_faults(new, previous)
    lines += [f"previous round: {x}" for x in more]
    if new and previous:
        lines += map(str, compare_rounds(previous, new))
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

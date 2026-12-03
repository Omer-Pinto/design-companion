"""python -m design_companion.model.check <map.json> [<previous-round.json>] [<review.json>]: one fault per line, or nothing.

For a first map round the previous file is the accepted zones round (`Start from`): it says which zone names are the human's."""
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from design_companion.model.compare import compare_rounds
from design_companion.model.limits import LimitsError, LimitsFault
from design_companion.model.limits import read as read_limits
from design_companion.model.map import Map

# every text the human reads on the map, by its key in the limits file's "map" section: what the text is. A card is glanced at, not read.
WHAT = {
    "title": "a decision's title is a few words that name it, not a sentence",
    "map_title": "the map's title is the feature's short name, a few words",
    "statement": "the statement is one short sentence",
    "details": "the Why is a few lines of one short sentence each and the code line",
    "option": "an option is one short sentence",
    "link_reason": "a link's reason is a few words",
    "change_note": "the note says what changed in one line",
    "reply": "the reply is one or two short sentences",
    "summary": "the round's summary is one or two short sentences",
    "progress": "the progress line is one line",
    "zone_sentence": "a zone's sentence is one or two short sentences",
    "removed_why": "why it was removed is one or two short sentences",
}
# the keys of the limits file this check asks for; a file without one of them is refused whole
NEEDS = {"points": ("most_points", "most_sub_points", "most_characters"), "map": (*WHAT, "why_lines", "why_line"),
         "zones": ("title", "summary")}
CODE_LINE = "In the code:"  # the last line of a Why that rests on existing code; the card draws it apart from the bullets


def load(path: str) -> tuple[Map | None, list[str]]:
    try:
        return Map.model_validate_json(Path(path).read_bytes()), []
    except ValidationError as e:
        return None, [(".".join(map(str, x["loc"])) or path) + ": " + x["msg"] for x in e.errors()]
    except OSError as e:
        return None, [f"{path}: {e.strerror}"]


def text_faults(m: Map, last: Map | None, most_of: dict[str, int]) -> list[str]:
    """Texts over their length, but only those written in this round: a text the last round already held is never faulted."""
    lines = []

    def held(kind: str, place: str, text: str | None, had: set = frozenset()):
        most, what = most_of[kind], WHAT[kind]
        if text and len(text) > most and text not in had:
            lines.append(f"{place}: {len(text)} characters; {what}, at most {most}")

    before = {d.id: d for d in last.decisions} if last else {}
    for i, d in enumerate(m.decisions):
        o, at = before.get(d.id), f"decisions.{i}"
        # a chosen option becomes the statement, so the last round's option texts count as text it already had
        had = {o.title, o.statement, o.details, o.from_agents.change_note, o.from_agents.reply, *o.depends_why.values(),
               *(x.text for x in o.options)} if o else set()
        held("title", f"{at}.title", d.title, had)
        held("statement", f"{at}.statement", d.statement, had)
        held("details", f"{at}.details", d.details, had)
        if d.details not in had:  # the Why is drawn as bullets, one per line: few lines, one sentence each
            why = [x for x in d.details.splitlines() if x.strip()]
            n, lines_most, line_most = sum(not x.startswith(CODE_LINE) for x in why), most_of["why_lines"], most_of["why_line"]
            if n > lines_most:
                lines.append(f"{at}.details: {n} lines; the Why is a few lines beside the code line, each a bullet on the card, at most {lines_most}")
            lines += [f"{at}.details.{j}: {len(x)} characters; a line of the Why is one short sentence, at most {line_most}"
                      for j, x in enumerate(why) if len(x) > line_most]
        for j, x in enumerate(d.options):
            held("option", f"{at}.options.{j}.text", x.text, had)
        for k, why in d.depends_why.items():
            held("link_reason", f"{at}.depends_why.{k}", why, had)
        held("change_note", f"{at}.from_agents.change_note", d.from_agents.change_note, had)
        held("reply", f"{at}.from_agents.reply", d.from_agents.reply, had)
    held("summary", "report.summary", m.report.summary)
    held("progress", "report.progress", m.report.progress)
    for i, z in enumerate(m.report.zones):
        held("zone_sentence", f"report.zones.{i}.summary", z.summary)
        for j, x in enumerate(z.removed):
            # a removed decision is shown with its statement: the one it had stands, a new wording is as short as any statement
            held("statement", f"report.zones.{i}.removed.{j}.statement", x.statement, {o.statement for o in before.values()})
            held("removed_why", f"report.zones.{i}.removed.{j}.why", x.why)
    return lines


def hand_in_faults(m: Map, last: Map | None = None, review: dict | None = None, limits: Path | None = None,
                   start: Map | None = None) -> list[str]:
    """What only a hand-in is held to, outside the class: a stored round must still load. `last` is the last good round, if any;
    `review` is the reply the hand-in answers (it says which zone names and descriptions are the human's); `start` is the
    accepted zones round a first map round starts from. The limits file (`limits`, or the one in the skills folder) is read
    at every call; one that cannot be used is the one fault, never "no limit"."""
    try:
        lim = read_limits(limits, NEEDS)
    except LimitsError as e:
        return [LimitsFault(e)]
    title = _map_title_fault(m, last or start, lim)
    if m.phase == "zones":
        return title + _zones_faults(m, last, review, lim)
    # the zones of a map are the human's. They are judged only when the check can tell his words from the agent's:
    # with the round before and the review it answers, or in a first map round with the accepted zones
    zones = _zone_text_faults(m, last or start, review, lim) if (last and review is not None) or (not last and start) else []
    return title + _design_faults(m, last, lim) + zones


def _map_title_fault(m: Map, before: Map | None, lim: dict) -> list[str]:
    """The map's own title, the heading of the map page. One that stands as the round before had it is never judged again."""
    most = lim["map"]["map_title"]
    if len(m.title) <= most or (before and before.title == m.title):
        return []
    return [f"title: {len(m.title)} characters; {WHAT['map_title']}, at most {most}"]


def _design_faults(m: Map, last: Map | None, lim: dict) -> list[str]:
    most_points, most_sub, most_chars = (lim["points"][k] for k in NEEDS["points"])
    points, lines = m.report.points, []
    if not any(p.text.strip() for p in points):
        return ["report.points: the list of the round's changes is empty; write at least one point"]
    if len(points) > most_points:
        lines.append(f"report.points: {len(points)} points; the list is at most {most_points}")
    for i, p in enumerate(points):
        if len(p.text) > most_chars:
            lines.append(f"report.points.{i}.text: {len(p.text)} characters; a point is one short line, at most {most_chars}")
        if len(p.sub) > most_sub:
            lines.append(f"report.points.{i}.sub: {len(p.sub)} sub-points; a point holds at most {most_sub}")
        lines += [f"report.points.{i}.sub.{j}: {len(x)} characters; a sub-point is a few words, at most {most_chars}"
                  for j, x in enumerate(p.sub) if len(x) > most_chars]
    return lines + text_faults(m, last, lim["map"])


# ---------- the zones phase ----------
# A zone's name is drawn under its planet and its description under the name, in two lines at the most.


def _zones_faults(m: Map, last: Map | None, review: dict | None, lim: dict) -> list[str]:
    """A zones-phase hand-in. With a last good round it answers a review, so it carries the list of changes, held as the map's.
    Its summary is as short as the map's in every round. The worker's own names and descriptions are short. The human's are
    never judged: what the review holds (a zone he added, a name or description he edited), and what a zone already said in
    the last good round."""
    # the same list, the same limits and the same line for a long summary; the first round has no list to carry
    lines = _design_faults(m, None, lim) if last else text_faults(m, None, lim["map"])
    return lines + _zone_text_faults(m, last, review, lim)


def _zone_text_faults(m: Map, last: Map | None, review: dict | None, lim: dict) -> list[str]:
    """The agent's own zone names and descriptions over their length, in either phase. Never the human's: what the review holds,
    and what a zone already said in the round before (`last`: the last good round, or the accepted zones of a first map round)."""
    lines = []
    title, summary = lim["zones"]["title"], lim["zones"]["summary"]
    review = review if isinstance(review, dict) else {}  # saved as it came: a broken one is not the agent's fault
    his: dict[str, set] = {}
    # only lists of objects with a text id and text values count: anything else in a broken review is passed over, never raised
    for z in [x for k in ("zones", "new_zones") if isinstance(review.get(k), list) for x in review[k]]:
        if isinstance(z, dict) and isinstance(z.get("id"), str):
            his.setdefault(z["id"], set()).update(v for k in ("rename", "title", "summary") if isinstance(v := z.get(k), str))
    before = {z.id: z for z in last.zones} if last else {}
    for i, z in enumerate(m.zones):
        kept = his.get(z.id, set()) | ({before[z.id].title, before[z.id].summary} if z.id in before else set())
        if len(z.title) > title and z.title not in kept:
            lines.append(f"zones.{i}.title: {len(z.title)} characters; a zone's name sits under its planet, two or three words, at most {title}")
        if len(z.summary) > summary and z.summary not in kept:
            lines.append(f"zones.{i}.summary: {len(z.summary)} characters; a zone's description is one short line under its name, at most {summary}")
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
    start = None
    if new and previous and new.phase == "design" and previous.phase == "zones":  # the accepted zones, not a round to compare with
        start, previous = previous, None
    if new:
        lines += hand_in_faults(new, previous, review, start=start)
    lines += [f"previous round: {x}" for x in more]
    if new and previous:
        lines += map(str, compare_rounds(previous, new))
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

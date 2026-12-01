"""python -m design_companion.model.check <map.json> [<previous-round.json>] [<review.json>]: one fault per line, or nothing."""
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from design_companion.model.compare import compare_rounds
from design_companion.model.map import Map

# the list of changes is scanned, not read: the skills quote these numbers
MAX_POINTS, MAX_SUB, MAX_CHARS = 12, 6, 100


def load(path: str) -> tuple[Map | None, list[str]]:
    try:
        return Map.model_validate_json(Path(path).read_bytes()), []
    except ValidationError as e:
        return None, [(".".join(map(str, x["loc"])) or path) + ": " + x["msg"] for x in e.errors()]
    except OSError as e:
        return None, [f"{path}: {e.strerror}"]


def hand_in_faults(m: Map, last: Map | None = None, review: dict | None = None) -> list[str]:
    """What only a hand-in is held to, outside the class: a round stored before the list existed must still load.
    `last` (the last good round) and `review` (the reply the hand-in answers) are read in the zones phase only."""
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
    return lines


# ---------- the zones phase ----------
# A zone's name is drawn under its planet and its description under the name, in two lines at the most.
ZONE_TITLE, ZONE_SUMMARY, ZONES_REPORT = 24, 90, 300


def zones_hand_in_faults(m: Map, last: Map | None = None, review: dict | None = None) -> list[str]:
    """A zones-phase hand-in. With a last good round it answers a review, so it carries the list of changes, held as the map's.
    The worker's own names and descriptions are short. The human's are never judged: what the review holds (a zone he
    added, a name or description he edited), and what a zone already said in the last good round."""
    lines = []
    if len(m.report.summary) > ZONES_REPORT:
        lines.append(f"report.summary: {len(m.report.summary)} characters; in the zones phase it is one or two short sentences, at most {ZONES_REPORT}")
    if last:
        lines += hand_in_faults(m.model_copy(update={"phase": "design"}))  # the same list, the same limits
    review = review if isinstance(review, dict) else {}  # saved as it came: a broken one is not the worker's fault
    his: dict[str, set] = {}
    for z in [*(review.get("zones") or []), *(review.get("new_zones") or [])]:
        if isinstance(z, dict):
            his.setdefault(z.get("id"), set()).update(z.get(k) for k in ("rename", "title", "summary"))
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
    if maps:
        lines += [f"previous round: {x}" for x in more]
        if new and previous:
            lines += map(str, compare_rounds(previous, new))
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

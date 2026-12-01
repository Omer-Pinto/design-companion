"""python -m design_companion.model.check <map.json> [<previous-round.json>]: one fault per line, or nothing."""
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


def hand_in_faults(m: Map) -> list[str]:
    """What only a hand-in is held to, outside the class: a round stored before the list existed must still load."""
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
    return lines


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print("usage: check <map.json> [<previous-round.json>]", file=sys.stderr)
        return 2
    new, lines = load(argv[0])
    if new:
        lines += hand_in_faults(new)
    if len(argv) == 2:
        previous, more = load(argv[1])
        lines += [f"previous round: {x}" for x in more]
        if new and previous:
            lines += map(str, compare_rounds(previous, new))
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

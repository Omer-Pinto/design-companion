"""python -m design_companion.model.check <map.json> [<previous-round.json>]: one fault per line, or nothing."""
import sys
from pathlib import Path

from pydantic import ValidationError

from design_companion.model.compare import compare_rounds
from design_companion.model.map import Map


def load(path: str) -> tuple[Map | None, list[str]]:
    try:
        return Map.model_validate_json(Path(path).read_bytes()), []
    except ValidationError as e:
        return None, [(".".join(map(str, x["loc"])) or path) + ": " + x["msg"] for x in e.errors()]
    except OSError as e:
        return None, [f"{path}: {e.strerror}"]


def hand_in_faults(m: Map) -> list[str]:
    """What only a hand-in is held to, outside the class: a round stored before the list existed must still load."""
    if m.phase == "design" and not any(p.text.strip() for p in m.report.points):
        return ["report.points: the list of the round's changes is empty; write at least one point"]
    return []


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

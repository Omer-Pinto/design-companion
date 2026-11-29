"""python -m design_companion.merge <last-map.json> <reply.json> <new-map.json> <open-work.json>"""
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from design_companion.merge.merge import MergeError, merge
from design_companion.model.map import Map
from design_companion.model.reply import Reply


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("usage: merge <last-map.json> <reply.json> <new-map.json> <open-work.json>", file=sys.stderr)
        return 2
    try:
        last = Map.model_validate_json(Path(argv[0]).read_bytes())
        reply = Reply.model_validate_json(Path(argv[1]).read_bytes())
        new, work = merge(last, reply)
    except (OSError, ValidationError, MergeError) as e:
        print(f"merge: {e}", file=sys.stderr)
        return 1
    Path(argv[2]).write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n")
    Path(argv[3]).write_text(json.dumps(work, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

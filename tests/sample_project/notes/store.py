"""Notes kept in one JSON file: a list of {"id", "title", "body"}."""
import json
from pathlib import Path


class NoteStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text())

    def save(self, notes: list[dict]) -> None:
        self.path.write_text(json.dumps(notes, indent=2))

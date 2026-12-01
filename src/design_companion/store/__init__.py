"""A design's folder: the files are the only state.

<project>/.design-companion/<design-id>/
    idea.txt            the idea, as typed
    log.jsonl           the design's log, one JSON line per event
    stream.log          the running round's session as the server saw it (or the last round's), one shown line per line
    state.json          title, mode, current step, and per step: session, status, faults, process
    analysis.json       the saved code analysis
    zones/ map/ tasks/  one folder per step:
        round-001.json    the round as it arrived (a failed round too: state says it failed)
        review-001.json   the review sent on round 1 (kept, never shown)
        changes.json      the human's unsent marks (absent = empty)
        before-reopen-1/  the step's files of a session that Back ended (F11), as they were; never read again

Every write is all-or-nothing: temp file in the same folder, then an atomic rename.
Task breakdown rounds are plain JSON, never the Map class. One writer at a time is assumed (the server).
"""
import contextlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from design_companion.runner import DESIGN_DIR

STEPS = ("zones", "map", "tasks")
# what a step's state may hold: the store's own, and the round engine's (see rounds/__init__.py)
STEP_FIELDS = {"session_id", "status", "faults", "pid", "started_at",
               "accepted", "base_round", "stop_requested", "recovered", "error", "reviewer_session_id"}
NAMES = {"zones": "Zones", "map": "Map", "tasks": "Task breakdown"}  # the log names a step in words
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class StoreError(Exception):
    pass


def _write(path: Path, data) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read(path: Path):
    return json.loads(path.read_text())


def list_designs(project: Path) -> list[str]:
    root = Path(project) / DESIGN_DIR
    return sorted(p.name for p in root.iterdir() if (p / "state.json").is_file()) if root.is_dir() else []


class Design:
    def __init__(self, project: Path, design_id: str):
        if not _NAME.fullmatch(design_id):
            raise StoreError(f"not a simple design name: {design_id!r}")
        self.dir = Path(project) / DESIGN_DIR / design_id
        if not (self.dir / "state.json").is_file():
            raise StoreError("This design does not exist any more. Go back to the opening page.")

    @classmethod
    def create(cls, project: Path, design_id: str, title: str, idea: str) -> "Design":
        if not _NAME.fullmatch(design_id):
            raise StoreError(f"not a simple design name: {design_id!r}")
        d = Path(project) / DESIGN_DIR / design_id
        if (d / "state.json").exists():
            raise StoreError(f"design {design_id!r} already exists")
        for step in STEPS:
            (d / step).mkdir(parents=True, exist_ok=True)
        (d / "idea.txt").write_text(idea)
        _write(d / "state.json", {
            "title": title, "mode": None, "step": "mode",
            "steps": {s: {"session_id": None, "status": "idle",
                          "faults": [], "pid": None, "started_at": None} for s in STEPS},
        })  # state.json goes last: it is what makes the folder a design
        return cls(project, design_id)

    def delete(self) -> None:
        """Remove the design's folder and nothing else: it must be a real folder right inside the project's designs folder, never a link."""
        if self.dir.resolve() != self.dir.parent.resolve() / self.dir.name:
            raise StoreError("This design does not exist any more. Go back to the opening page.")
        shutil.rmtree(self.dir)

    @property
    def idea(self) -> str:
        return (self.dir / "idea.txt").read_text()

    # state
    def state(self) -> dict:
        return _read(self.dir / "state.json")

    def update_state(self, **top) -> dict:
        """Change top-level fields (step, mode, title)."""
        s = self.state() | top
        _write(self.dir / "state.json", s)
        return s

    def update_step(self, step: str, **fields) -> dict:
        """Change fields of one step (STEP_FIELDS)."""
        s = self.state()
        if fields.keys() - STEP_FIELDS:
            raise StoreError(f"unknown step fields: {sorted(fields.keys() - STEP_FIELDS)}")
        s["steps"][step].update(fields)
        _write(self.dir / "state.json", s)
        return s

    # rounds
    def _step_dir(self, step: str) -> Path:
        if step not in STEPS:
            raise StoreError(f"unknown step {step!r}")
        return self.dir / step

    def rounds(self, step: str) -> list[int]:
        return sorted(int(p.stem[6:]) for p in self._step_dir(step).glob("round-[0-9][0-9][0-9]*.json"))

    def write_round(self, step: str, content: dict, faults: list | None = None) -> int:
        """Store the next round as given (valid or not: checking is the round engine's job); returns its number.

        Faults of a failed round go in fault-NNN.json beside it (written first: a round never shows without them).
        """
        n = max(self.rounds(step), default=0) + 1
        if faults:
            _write(self._step_dir(step) / f"fault-{n:03d}.json", faults)
        else:  # a fault file left by a round that never got written
            (self._step_dir(step) / f"fault-{n:03d}.json").unlink(missing_ok=True)
        _write(self._step_dir(step) / f"round-{n:03d}.json", content)
        return n

    def read_round(self, step: str, n: int) -> dict:
        try:
            return _read(self._step_dir(step) / f"round-{n:03d}.json")
        except FileNotFoundError:
            raise StoreError(f"There is no round {n} in this step.") from None

    def read_faults(self, step: str, n: int) -> list:
        try:
            return _read(self._step_dir(step) / f"fault-{n:03d}.json")
        except FileNotFoundError:
            return []

    def read_review(self, step: str, n: int) -> dict:
        return _read(self._step_dir(step) / f"review-{n:03d}.json")

    # current changes
    def read_changes(self, step: str) -> dict:
        try:
            return _read(self._step_dir(step) / "changes.json")
        except FileNotFoundError:
            return {}

    def save_changes(self, step: str, changes: dict) -> None:
        """The whole object, after every mark."""
        _write(self._step_dir(step) / "changes.json", changes)

    def send(self, step: str) -> int:
        """Turn the current changes into the review of the latest round and empty them; returns that round."""
        n = max(self.rounds(step), default=0)
        if not n:
            raise StoreError("This step has no round yet.")
        changes = self._step_dir(step) / "changes.json"
        review = self._step_dir(step) / f"review-{n:03d}.json"
        if review.exists():
            raise StoreError(f"Your changes on round {n} were already sent.")
        if changes.exists():
            os.replace(changes, review)  # one step: a crash cannot leave the marks to go out twice
        elif step == "tasks":
            _write(review, {})
        else:  # nothing was marked: still a whole reply, the merge program needs its fields
            last = self.read_round(step, n)
            _write(review, {"map_id": last.get("map_id") or self.dir.name, "round": n, "sent_by": "human",
                            "settings": last.get("settings") or {"agent_runway": 3}, "restored_from": None, "zones": [], "decisions": []})
        return n

    def restore(self, step: str, n: int, note: str) -> int:
        """Bring round n back (A7) as a new latest round; the unsent marks are dropped. Returns the new number."""
        old = self.read_round(step, n)
        new = max(self.rounds(step)) + 1
        new_round = old | {"restored_from": {"round": n, "note": note}}
        if "round" in old:
            new_round["round"] = new
        self.write_round(step, new_round)
        (self._step_dir(step) / "changes.json").unlink(missing_ok=True)
        self.log(step, f"{NAMES[step]} round {n} was brought back as round {new}")
        return new

    # the design's log (F24): one JSON line per event, appended; the engine and the server's restore are the only writers
    def log(self, step: str | None, text: str) -> None:
        line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "step": step, "text": text}
        with open(self.dir / "log.jsonl", "a") as f:
            f.write(json.dumps(line) + "\n")

    def read_log(self) -> list[dict]:
        try:
            return [json.loads(l) for l in (self.dir / "log.jsonl").read_text().splitlines() if l.strip()]
        except FileNotFoundError:
            return []

    # the session of the running round, for the page's "agent working" panel (F12); the run thread is the only writer
    def stream(self, lines: list[str], new: bool = False) -> None:
        """Append shown lines (`new`: a round starts, the file starts over). Never raises: a full disk must not fail the round."""
        with contextlib.suppress(OSError, ValueError), open(self.dir / "stream.log", "w" if new else "a", encoding="utf-8", errors="replace") as f:  # half a character in a result must not lose the event
            f.write("".join(l.replace("\n", " ") + "\n" for l in lines))

    def read_stream(self, after: int = 0, most: int = 2_000_000) -> dict:
        """The whole lines after byte `after`, and `offset`: the `after` of the next look. Only the new bytes are read, `most` at the most:
        when there is more, the oldest are skipped (`skipped`) and the file still holds them.
        `start` is the round's own first line: it tells one round from the next."""
        try:
            f = open(self.dir / "stream.log", "rb")
        except OSError:
            return {"start": None, "lines": [], "offset": 0, "skipped": False}
        with f:
            start = f.readline()
            size = f.seek(0, os.SEEK_END)
            after = min(max(after, 0), size)
            begin = max(after, size - most)
            f.seek(begin)
            chunk = f.read(most)
        chunk = chunk[:chunk.rfind(b"\n") + 1]  # a line still being written waits for the next look
        new = begin + len(chunk)
        if begin > after and b"\n" in chunk[:-1]:  # the skip landed inside a line: from the next whole one (one line longer than `most` shows its end)
            chunk = chunk[chunk.find(b"\n") + 1:]
        return {"start": start.decode(errors="replace").rstrip("\n") if start.endswith(b"\n") else None,
                "lines": chunk.decode(errors="replace").split("\n")[:-1], "offset": new, "skipped": begin > after}

    # code analysis
    def save_analysis(self, analysis: dict) -> None:
        _write(self.dir / "analysis.json", analysis)

    def read_analysis(self) -> dict | None:
        try:
            return _read(self.dir / "analysis.json")
        except FileNotFoundError:
            return None

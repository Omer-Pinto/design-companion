import json
import subprocess
import sys
from pathlib import Path

import pytest

from design_companion import store
from design_companion.model.reply import Reply
from design_companion.store import Design, StoreError, list_designs


def test_two_designs_found_from_a_fresh_process(tmp_path):
    Design.create(tmp_path, "alpha", "Alpha", "idea a")
    Design.create(tmp_path, "beta", "Beta", "idea b")
    code = "import sys, json; from pathlib import Path; from design_companion.store import *; " \
           "p = Path(sys.argv[1]); print(json.dumps([list_designs(p), Design(p, 'beta').idea]))"
    out = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [["alpha", "beta"], "idea b"]


@pytest.mark.parametrize("bad", ["../x", "a/b", "..", "", ".hidden", "a b"])
def test_design_id_must_be_a_simple_name(tmp_path, bad):
    with pytest.raises(StoreError):
        Design.create(tmp_path, bad, "t", "i")


def test_state_round_trip(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    d.update_state(mode="basic", step="zones")
    d.update_step("zones", session_id="s1", status="running", pid=123, started_at="2026-01-01T00:00:00")
    s = Design(tmp_path, "a").state()
    assert s["mode"] == "basic" and s["steps"]["zones"]["pid"] == 123 and s["steps"]["map"]["status"] == "idle"
    with pytest.raises(StoreError):
        d.update_step("zones", nonsense=1)


def test_marks_saved_one_by_one_then_sent(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    d.write_round("map", {"round": 1})
    marks = {"decisions": []}
    for i in range(3):
        marks["decisions"].append({"id": f"D{i}", "mark": "approve"})
        d.save_changes("map", marks)
        assert Design(tmp_path, "a").read_changes("map") == marks
    assert d.send("map") == 1
    assert d.read_changes("map") == {}
    assert d.read_review("map", 1) == marks


def test_interrupted_round_write_is_never_a_round(tmp_path, monkeypatch):
    d = Design.create(tmp_path, "a", "A", "i")
    d.write_round("zones", {"round": 1})

    def boom(*a):
        raise OSError("killed")
    monkeypatch.setattr(store.os, "replace", boom)
    with pytest.raises(OSError):
        d.write_round("zones", {"round": 2})
    monkeypatch.undo()
    assert d.rounds("zones") == [1]
    assert [p.name for p in (d.dir / "zones").iterdir()] == ["round-001.json"]  # no temp file left


def test_failed_round_and_task_rounds_are_stored_as_given(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    assert d.write_round("map", {"not": "a map"}) == 1
    d.update_step("map", status="failed", faults=["decisions.1.depends_on: unknown"])
    assert d.read_round("map", 1) == {"not": "a map"}
    d.write_round("tasks", {"waves": []})
    assert d.read_round("tasks", 1) == {"waves": []}


def test_bring_a_round_back(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    d.write_round("map", {"round": 1, "title": "one"})
    d.write_round("map", {"round": 2, "title": "two"})
    d.save_changes("map", {"decisions": [{"id": "D1"}]})
    assert d.restore("map", 1, "two was worse") == 3
    r = d.read_round("map", 3)
    assert r["title"] == "one" and r["round"] == 3 and r["restored_from"] == {"round": 1, "note": "two was worse"}
    assert d.read_changes("map") == {}
    assert d.read_round("map", 1) == {"round": 1, "title": "one"}  # the old round is untouched


def test_analysis(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    assert d.read_analysis() is None
    d.save_analysis({"files": 3})
    assert d.read_analysis() == {"files": 3}


def test_faults_of_a_failed_round_are_kept_beside_it(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    d.write_round("map", {"round": 1}, faults=["bad"])
    d.write_round("map", {"round": 2})
    assert d.rounds("map") == [1, 2]
    assert (d.read_faults("map", 1), d.read_faults("map", 2)) == (["bad"], [])


def test_send_twice_is_refused(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    d.write_round("map", {"round": 1})
    d.save_changes("map", {"decisions": [{"id": "D", "mark": "approve"}]})
    d.send("map")
    with pytest.raises(StoreError):
        d.send("map")
    assert d.read_review("map", 1)["decisions"]


def test_send_moves_the_marks_in_one_step_and_empty_marks_make_an_empty_review(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    d.write_round("map", {"round": 1})
    d.save_changes("map", {"x": 1})
    assert d.send("map") == 1
    assert d.read_review("map", 1) == {"x": 1} and not (d.dir / "map" / "changes.json").exists()
    d.write_round("map", {"round": 2, "map_id": "m", "settings": {"agent_runway": 4}})
    d.send("map")  # nothing marked: still a whole reply, which the merge program can read
    assert d.read_review("map", 2) == {"map_id": "m", "round": 2, "sent_by": "human", "settings": {"agent_runway": 4}, "restored_from": None,
                                       "zones": [], "decisions": []}
    Reply.model_validate(d.read_review("map", 2))
    d.write_round("tasks", {"p": 1})
    d.send("tasks")
    assert d.read_review("tasks", 1) == {}


def test_stale_fault_file_does_not_stick_to_a_good_round(tmp_path):
    d = Design.create(tmp_path, "a", "A", "i")
    (d.dir / "map" / "fault-001.json").write_text('["old"]')
    d.write_round("map", {"round": 1})
    assert d.read_faults("map", 1) == []


def test_half_made_design_can_be_created_again(tmp_path):
    (tmp_path / store.DESIGN_DIR / "a" / "zones").mkdir(parents=True)
    d = Design.create(tmp_path, "a", "A", "i")
    assert d.state()["title"] == "A"


def test_the_stream_grows_starts_over_and_never_raises(tmp_path):
    d = Design.create(tmp_path, "d", "D", "idea")
    assert d.read_stream() == {"start": None, "lines": [], "offset": 0, "skipped": False}
    head = "Zones round 1, started t1"
    d.stream([head], new=True)
    d.stream(["one", "two\nhalves", "é"])
    all_of_it = d.read_stream()
    assert all_of_it == {"start": head, "lines": [head, "one", "two halves", "é"], "offset": (d.dir / "stream.log").stat().st_size, "skipped": False}
    at = len(head) + 1 + len("one\n")
    assert d.read_stream(at)["lines"] == ["two halves", "é"] and d.read_stream(all_of_it["offset"])["lines"] == []
    assert d.read_stream(10**9) == {**all_of_it, "lines": []}  # past the end: the end
    with open(d.dir / "stream.log", "a") as f:
        f.write("half a li")  # the writer is in the middle of a line
    assert d.read_stream(all_of_it["offset"]) == {**all_of_it, "lines": []}
    d.stream(["Zones round 2, started t2"], new=True)
    assert d.read_stream(all_of_it["offset"])["start"] == "Zones round 2, started t2"  # the page sees another round and reads from 0
    (d.dir / "stream.log").unlink()
    (d.dir / "stream.log").mkdir()  # it cannot be written, nor read
    d.stream(["lost"])
    assert d.read_stream()["lines"] == []


def test_the_stream_is_kept_whole_and_a_look_reads_only_what_is_new(tmp_path):
    d = Design.create(tmp_path, "d", "D", "idea")
    long, many = "x" * 100_000, [f"  | {i}\tline" for i in range(5000)]
    d.stream(["head", *many, long], new=True)
    assert d.read_stream()["lines"] == ["head", *many, long] and (d.dir / "stream.log").read_text() == "\n".join(["head", *many, long, ""])
    # a look carries `most` bytes at the most: the oldest are skipped, said so, and never half a line
    r = d.read_stream(0, most=1000 + len(long) + 1)
    assert r["skipped"] and r["lines"][-1] == long and r["lines"][:-1] == many[-len(r["lines"]) + 1:] and 50 < len(r["lines"]) < 100
    assert r["offset"] == (d.dir / "stream.log").stat().st_size and r["start"] == "head"
    assert d.read_stream(r["offset"] - len(long) - 1, most=1000 + len(long) + 1) == {**r, "lines": [long], "skipped": False}
    old = d.read_stream(len("head\n") + 7, most=1000 + len(long) + 1)  # from an old place inside a line: the same skip, from a whole line
    assert old == r
    tail = d.read_stream(0, most=500)  # one line longer than a look carries: its end is shown, the next look goes on after it
    assert tail["skipped"] and tail["lines"] == ["x" * 499] and tail["offset"] == r["offset"]


def test_half_a_character_in_the_stream_does_not_lose_the_events_lines(tmp_path):
    d = Design.create(tmp_path, "d", "D", "idea")
    d.stream(["head", "> Read", "  | half \ud83d here", "  | the next line"], new=True)  # a lone surrogate, as json.loads gives it
    assert d.read_stream()["lines"] == ["head", "> Read", "  | half ? here", "  | the next line"]

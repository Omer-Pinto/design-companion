"""skills/limits.json is the only place a limit's number lives: the check reads it at every call, and a broken one is one plain line."""
import json
import re
from pathlib import Path

import pytest

from design_companion.model import check, limits, plan
from design_companion.model.check import NEEDS, hand_in_faults, main
from design_companion.model.map import Map

from mock_samples import strip_mock_only

REPO = Path(__file__).parents[2]
FILE = REPO / "skills" / "limits.json"
SAMPLES = REPO / "src" / "design_companion" / "server" / "sample"
SAMPLE_MAP, SAMPLE_PLAN = json.loads((SAMPLES / "rounds.json").read_text())[-1], json.loads((SAMPLES / "tasks.json").read_text())


def zmap(title="Short", summary="s", **more):
    return Map.model_validate({"map_id": "m", "title": "M", "phase": "zones", "round": 1, "sent_by": "agents", "settings": {"agent_runway": 3},
                               "report": {"summary": summary}, "decisions": [],
                               "zones": [{"id": "a", "title": title, "summary": "One short line.", "state": "in_process"}]} | more)


def changed(tmp_path, **sections) -> Path:
    """A copy of the real file with some numbers changed, `section={key: number}`."""
    content = json.loads(FILE.read_text())
    for name, keys in sections.items():
        content[name] |= keys
    (tmp_path / "limits.json").write_text(json.dumps(content))
    return tmp_path / "limits.json"


def every_number(tmp_path, n: int) -> Path:
    """A copy of the real file with every number set to n."""
    content = json.loads(FILE.read_text())
    for name, section in content.items():
        if not name.startswith("_"):
            content[name] = {k: (v if k.startswith("_") else n) for k, v in section.items()}
    (tmp_path / f"limits-{n}.json").write_text(json.dumps(content))
    return tmp_path / f"limits-{n}.json"


def all_faults(path: Path) -> list[str]:
    """What the checks say about one hand-in of each kind, with a text in every place a limit holds, under this limits file."""
    design = strip_mock_only(json.loads(json.dumps(SAMPLE_MAP)))
    design["report"]["progress"] = "Half of it."
    linked = next(d for d in design["decisions"] if d["depends_on"])
    linked["depends_why"] = {linked["depends_on"][0]: "It needs it."}
    linked["details"] = "One line.\nA second line."
    zones = zmap(title="Two words", summary="Line.")
    verdict = {"verdict": "fix", "summary": "Two things. Both small.", "plan_faults": [{"where": "1A task 1", "fault": "f.", "fix": "x."}], "fixed": ["y."],
               "decisions": [{"decision": "sec-token", "claimed": "full", "found": "part", "note": "n."}]}
    return (hand_in_faults(Map.model_validate(design), limits=path) + hand_in_faults(zones, limits=path)
            + plan.hand_in_faults(SAMPLE_PLAN, SAMPLE_MAP, path) + plan.verdict_faults(json.dumps(verdict).encode(), SAMPLE_MAP, path))


# how the checks name the text each number of the file holds
SAID = {("map", k): what for k, what in check.WHAT.items()} | {("tasks", k): what for k, what in plan.WHAT.items()} | {
    ("points", "most_points"): "the list is at most", ("points", "most_sub_points"): "a point holds at most",
    ("points", "most_characters"): "a point is one short line", ("zones", "title"): "a zone's name", ("zones", "summary"): "a zone's description",
    ("tasks", "verdict_sentences"): "sentences; the summary is at most", ("map", "why_lines"): "the Why is a few lines beside the code line",
    ("map", "why_line"): "a line of the Why is one short sentence"}


def test_every_limit_the_checks_hold_is_the_files_number_and_no_other(tmp_path):
    """The file is the only place a limit's number lives: with every number at 1, every text is held to 1, each number of
    the file is used, and no fault names another number; with every number far up, nothing is held at all."""
    tight = all_faults(every_number(tmp_path, 1))
    assert tight and [f for f in tight if not re.search(r"at most 1( short sentences)?$", f)] == []
    for name, section in limits.read().items():
        for key in section:
            assert any(SAID[name, key] in f for f in tight), f"{name}.{key} is in the file, but no check holds a text to it"
    assert all_faults(every_number(tmp_path, 10**6)) == []


def test_a_changed_number_changes_what_the_check_holds(tmp_path):
    m = zmap(title="x" * 20, summary="y" * 150)
    assert hand_in_faults(m) == []
    tight = changed(tmp_path, zones={"title": 10}, map={"summary": 100})
    assert hand_in_faults(m, limits=tight) == [
        "report.summary: 150 characters; the round's summary is one or two short sentences, at most 100",
        "zones.0.title: 20 characters; a zone's name sits under its planet, two or three words, at most 10"]
    wide = changed(tmp_path, zones={"title": 60})
    assert hand_in_faults(zmap(title="x" * 60), limits=wide) == [] and len(hand_in_faults(zmap(title="x" * 60))) == 1


def test_the_file_is_read_at_every_check_so_a_change_needs_no_restart(tmp_path, monkeypatch, capsys):
    path = changed(tmp_path)
    monkeypatch.setattr(limits, "FILE", path)
    (tmp_path / "m.json").write_text(zmap(title="x" * 20).model_dump_json())
    assert main([str(tmp_path / "m.json")]) == 0
    changed(tmp_path, zones={"title": 5})  # the same file, edited between two checks
    assert main([str(tmp_path / "m.json")]) == 1
    assert capsys.readouterr().out == "zones.0.title: 20 characters; a zone's name sits under its planet, two or three words, at most 5\n"


def test_the_points_of_the_list_are_held_to_the_files_numbers(tmp_path):
    design = zmap(phase="design", report={"summary": "s", "points": [{"text": "x" * 30, "sub": ["a", "b"]}, {"text": "p"}]}, zones=[])
    assert hand_in_faults(design) == []
    assert hand_in_faults(design, limits=changed(tmp_path, points={"most_points": 1, "most_sub_points": 1, "most_characters": 29})) == [
        "report.points: 2 points; the list is at most 1",
        "report.points.0.text: 30 characters; a point is one short line, at most 29",
        "report.points.0.sub: 2 sub-points; a point holds at most 1"]


def test_a_section_may_be_empty_and_may_gain_keys(tmp_path):
    path = changed(tmp_path, tasks={"title": 60, "_note": "a note is not a number"})
    assert limits.read(path)["tasks"] == limits.read(FILE)["tasks"] | {"title": 60}  # the new key is read, the note is not
    assert limits.read(path, {"tasks": ("title",)})["tasks"]["title"] == 60
    assert limits.read(FILE)["tasks"] is not None and hand_in_faults(zmap(), limits=path) == []


BROKEN = [
    ("{", "it is not JSON"),
    ("[1, 2]", "it must be a JSON object of sections"),
    ('{"points": 12}', '"points" must be a section: an object of numbers'),
    ("zero", '"zones.title" is 0; it must be a positive whole number'),
    ("minus", '"zones.title" is -3; it must be a positive whole number'),
    ("half", '"zones.title" is 24.5; it must be a positive whole number'),
    ("words", '"zones.title" is "24"; it must be a positive whole number'),
    ("true", '"zones.title" is true; it must be a positive whole number'),
    ("null", '"zones.title" is null; it must be a positive whole number'),
    ("no key", '"map.statement" is missing'),
    ("no section", '"points.most_points" is missing'),
]


@pytest.mark.parametrize("what, why", BROKEN)
def test_a_broken_file_is_one_plain_line_and_never_no_limit(tmp_path, what, why, monkeypatch, capsys):
    path, content = tmp_path / "limits.json", json.loads(FILE.read_text())
    values = {"zero": 0, "minus": -3, "half": 24.5, "words": "24", "true": True, "null": None}
    if what in values:
        content["zones"]["title"] = values[what]
    elif what == "no key":
        del content["map"]["statement"]
    elif what == "no section":
        del content["points"]
    path.write_text(json.dumps(content) if what in values or what.startswith("no ") else what)
    with pytest.raises(limits.LimitsError) as e:
        limits.read(path, NEEDS)
    line = str(e.value)
    assert line.startswith(f"the limits file {path} cannot be read: ") and why in line and "\n" not in line
    long = zmap(title="x" * 500)  # far over any limit: a broken file must not let it through
    assert hand_in_faults(long, limits=path) == [line]
    monkeypatch.setattr(limits, "FILE", path)  # the check program: the same one line, exit 1, no traceback
    (tmp_path / "m.json").write_text(long.model_dump_json())
    assert main([str(tmp_path / "m.json")]) == 1
    assert capsys.readouterr().out == line + "\n"


def test_a_missing_file_names_the_file(tmp_path):
    path = tmp_path / "nowhere" / "limits.json"
    assert hand_in_faults(zmap(), limits=path) == [f"the limits file {path} cannot be read: No such file or directory"]

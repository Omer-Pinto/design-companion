"""skills/limits.json is the only place a limit's number lives: the check reads it at every call, and a broken one is one plain line."""
import ast
import json
import re
from pathlib import Path

import pytest

from design_companion.model import check, limits
from design_companion.model.check import NEEDS, hand_in_faults, main
from design_companion.model.map import Map

REPO = Path(__file__).parents[2]
FILE = REPO / "skills" / "limits.json"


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


def test_the_file_is_where_the_loader_looks_and_holds_what_the_check_asks_for():
    assert limits.FILE == FILE
    content = json.loads(FILE.read_text())
    assert isinstance(content["_about"], str) and content["tasks"] is not None  # the note is passed over; the tasks section may be empty
    read = limits.read(needs=NEEDS)
    assert "_about" not in read and set(read) == {"points", "map", "zones", "tasks"}
    for name, keys in NEEDS.items():
        assert set(keys) <= set(read[name])
    assert all(type(n) is int and n > 0 for section in read.values() for n in section.values())


def test_no_limit_number_is_written_in_the_python_source():
    for name in ("check.py", "limits.py", "plan.py", "verdict.py"):
        source = (REPO / "src" / "design_companion" / "model" / name).read_text()
        assert re.findall(r"\b\d{2,}\b", source) == [], name  # what is left are places in argv and exit codes
        bare = lambda v: (isinstance(v, ast.Constant) and type(v.value) is int) or (isinstance(v, ast.Tuple) and any(map(bare, v.elts)))
        named = [ast.unparse(t) for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value and bare(n.value)
                 for t in (n.targets if isinstance(n, ast.Assign) else [n.target])]
        assert [x for x in named if x.isupper()] == [], name  # no constant holds a whole number, however small
    assert not hasattr(check, "MAX_CHARS") and not hasattr(check, "TEXT") and not hasattr(check, "ZONE_TITLE")


def test_a_changed_number_changes_what_the_check_holds(tmp_path):
    m = zmap(title="x" * 20, summary="y" * 250)
    assert hand_in_faults(m) == []
    tight = changed(tmp_path, zones={"title": 10}, map={"summary": 200})
    assert hand_in_faults(m, limits=tight) == [
        "report.summary: 250 characters; the round's summary is two or three short sentences, at most 200",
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

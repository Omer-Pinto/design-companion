"""map-structure skill: every broken example fails the check program on its own rule, and the skill says what it prints."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from design_companion.merge.merge import merge
from design_companion.model.check import MAX_CHARS, MAX_POINTS, MAX_SUB, TEXT
from design_companion.model.map import Map
from design_companion.model.reply import Reply

SKILL = Path(__file__).parents[2] / "skills" / "map-structure"
EXAMPLES = SKILL / "examples"

# rule: the place its one fault names
PLACES = {
    1: "decisions.0.depends_on.0", 2: "decisions.1.depends_on.0", 3: "decisions.1.depends_on",
    4: "decisions.0.recommended", 5: "decisions.0.options", 6: "decisions.0.zone", 7: "decisions.1.id",
    8: "decisions.1.depends_why.api-z", 9: "zones.0.state", 10: "report.zones.0.added.0", 11: "decisions",
}


def check(path: Path) -> tuple[int, list[str]]:
    p = subprocess.run([sys.executable, "-m", "design_companion.model.check", str(path)], capture_output=True, text=True)
    return p.returncode, p.stdout.splitlines()


def example(rule: int) -> Path:
    return next(EXAMPLES.glob(f"rule-{rule:02d}-*.json"))


@pytest.mark.parametrize("rule", PLACES)
def test_broken_example_fails_on_its_rule(rule):
    code, lines = check(example(rule))
    assert code == 1 and len(lines) == 1
    assert lines[0].split(": ")[0] == PLACES[rule]
    assert f"`{lines[0]}`" in (SKILL / "SKILL.md").read_text()  # the skill shows the line the program prints
    assert f"examples/{example(rule).name}" in (SKILL / "SKILL.md").read_text()


def test_eleven_examples_and_a_valid_map():
    assert len(list(EXAMPLES.glob("rule-*.json"))) == 11
    assert check(EXAMPLES / "valid-map.json") == (0, [])


def test_skill_names_every_open_work_key_and_command():
    valid = Map.model_validate_json((EXAMPLES / "valid-map.json").read_text())
    reply = Reply.model_validate({"map_id": valid.map_id, "round": valid.round, "sent_by": "human", "settings": {"agent_runway": 3},
                                  "comment": "c", "decisions": [{"id": "api-format", "mark": "reject"}]})
    _, work = merge(valid, reply)
    text = (SKILL / "SKILL.md").read_text()
    for key in work:
        assert f"`{key}`" in text
    assert "api-bad-rows" in [x["id"] for x in work["dangling_links"]]  # the example's link stays and is listed
    assert json.loads(json.dumps(work))


def test_a_design_map_without_its_list_of_changes_prints_the_line_the_skill_shows(tmp_path):
    m = json.loads((EXAMPLES / "valid-map.json").read_text())
    m["report"]["points"] = []
    (tmp_path / "bare.json").write_text(json.dumps(m))
    code, lines = check(tmp_path / "bare.json")
    assert code == 1 and len(lines) == 1 and f"`{lines[0]}`" in (SKILL / "SKILL.md").read_text()


def test_a_wall_of_a_list_prints_the_lines_the_skill_shows_and_every_skill_quotes_the_limits(tmp_path):
    m = json.loads((EXAMPLES / "valid-map.json").read_text())
    m["report"]["points"] = ([{"text": "p", "sub": ["s"] * 7}, {"text": "p", "sub": ["y" * 229]}, {"text": "x" * 317}] + [{"text": "p"}] * 10)
    (tmp_path / "wall.json").write_text(json.dumps(m))
    code, lines = check(tmp_path / "wall.json")
    assert code == 1 and len(lines) == 4
    for line in lines:
        assert f"`{line}`" in (SKILL / "SKILL.md").read_text()
    limits = f"at most {MAX_POINTS} points, {MAX_SUB} sub-points under one point, {MAX_CHARS} characters in a point or a sub-point"
    for doc in ("skills/map-round/SKILL.md", "skills/map-start/SKILL.md", "skills/map-structure/SKILL.md", "skills/CONTRACT.md",
                "docs/design-brief.md"):
        assert limits in (SKILL.parents[1] / doc).read_text(), doc


def test_a_long_text_prints_the_lines_the_skill_shows_and_the_skills_quote_every_length(tmp_path):
    m = json.loads((EXAMPLES / "valid-map.json").read_text())
    m["decisions"][1] |= {"details": "x" * 608, "statement": "x" * 160}
    m["decisions"][1]["from_agents"]["reply"] = "x" * 229
    m["report"]["summary"] = "x" * 330
    (tmp_path / "long.json").write_text(json.dumps(m))
    code, lines = check(tmp_path / "long.json")
    text = (SKILL / "SKILL.md").read_text()
    assert code == 1 and len(lines) == 4
    for line in lines:
        assert f"`{line}`" in text
    rows = [l for l in text.splitlines() if l.startswith("| ") and l.rstrip(" |").split("| ")[-1].isdigit()]
    assert [int(l.rstrip(" |").split("| ")[-1]) for l in rows] == [most for most, _ in TEXT.values()]  # the table, in the order of the constants
    most = {k: v for k, (v, _) in TEXT.items()}
    brief = (SKILL.parents[1] / "docs/design-brief.md").read_text()
    for said in (f"the statement {most['statement']};", f"included) {most['details']};", f"choice {most['option']};", f"reason {most['depends_why']};",
                 f"`change_note`) {most['change_note']};", f"(`reply`) {most['reply']};", f"summary {most['summary']};", f"progress line {most['progress']};",
                 f"report {most['zone_summary']};", f"removed {most['removed_why']}."):
        assert said in brief, said
    for name in ("map-start", "map-round"):
        skill = (SKILL.parent / name / "SKILL.md").read_text()
        for said in (f"at most {most['statement']} characters;", f"at most {most['details']} characters in all;", f"(at most {most['depends_why']} characters)",
                     f"(at most {most['summary']} characters)", f"(at most {most['progress']} characters)"):
            assert said in skill, (name, said)
    round_ = (SKILL.parent / "map-round" / "SKILL.md").read_text()
    assert f"(at most {most['reply']} characters)" in round_ and f"(at most {most['zone_summary']} characters)" in round_

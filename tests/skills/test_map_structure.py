"""map-structure skill: every broken example fails the check program on its own rule, and the skill says what it prints."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from design_companion.merge.merge import merge
from design_companion.model import limits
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


def shown(line: str) -> str:
    """A fault line as the skill shows it: the count and the most are not written there, the limits file holds the number."""
    return re.sub(r"at most \d+$", "at most <most>", re.sub(r": \d+ ", ": <n> ", line, count=1))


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


def test_a_wall_of_a_list_prints_the_lines_the_skill_shows(tmp_path):
    m = json.loads((EXAMPLES / "valid-map.json").read_text())
    m["report"]["points"] = ([{"text": "p", "sub": ["s"] * 7}, {"text": "p", "sub": ["y" * 229]}, {"text": "x" * 317}] + [{"text": "p"}] * 10)
    (tmp_path / "wall.json").write_text(json.dumps(m))
    code, lines = check(tmp_path / "wall.json")
    assert code == 1 and len(lines) == 4
    for line in lines:
        assert f"`{shown(line)}`" in (SKILL / "SKILL.md").read_text()


def test_a_long_text_prints_the_lines_the_skill_shows(tmp_path):
    m = json.loads((EXAMPLES / "valid-map.json").read_text())
    m["decisions"][1] |= {"details": "x" * 608, "statement": "x" * 160}
    m["decisions"][1]["from_agents"]["reply"] = "x" * 229
    m["report"]["summary"] = "x" * 330
    (tmp_path / "long.json").write_text(json.dumps(m))
    code, lines = check(tmp_path / "long.json")
    text = (SKILL / "SKILL.md").read_text()
    assert code == 1 and len(lines) == 4
    for line in lines:
        assert f"`{shown(line)}`" in text


SKILLS = SKILL.parent
PHASE_SKILLS = ("zones-planner", "map-start", "map-round", "task-breakdown", "task-review")
# a number said as a limit: "at most 140 characters", "at most 12", "100 characters", "6 sub-points", "12 points"
A_LIMIT = re.compile(r"at most \d+|up to \d+|\b\d+ (?:characters|sub-points|points|sentences)\b|\b\d+ \w+(?: \w+)? at most")  # one digit too: "up to 3 sentences"


def test_no_skill_and_no_decision_line_writes_a_limits_number():
    for doc in [*SKILLS.glob("*/SKILL.md"), SKILLS / "CONTRACT.md"]:
        assert A_LIMIT.findall(doc.read_text()) == [], doc
    for doc, rows in (("docs/design-brief.md", ("| C8 |", "| C9 |")), ("docs/application-brief.md", ("| F30 |", "| F31 |"))):
        for row in rows:
            line = next(l for l in (SKILLS.parent / doc).read_text().splitlines() if l.startswith(row))
            assert A_LIMIT.findall(line) == [] and "skills/limits.json" in line, row


def test_the_skills_send_the_agent_to_the_limits_file_and_name_its_keys():
    for name in PHASE_SKILLS:  # each tells the agent to read the file of the Limits line before it writes
        text = (SKILLS / name / "SKILL.md").read_text()
        assert "`Limits`" in text and "limits file" in text and "before you write" in text.lower(), name
    structure = (SKILL / "SKILL.md").read_text()
    read = limits.read()
    for key in read["map"]:  # the table of lengths names every text by its key in the file, with no number
        assert f"| `map.{key}` |" in structure, key
    for name in read:
        assert f"`{name}`" in structure, name
    about = (SKILLS / "LIMITS.md").read_text()
    for name, section in read.items():
        for key in section:
            assert f"| `{name}` | `{key}` |" in about, (name, key)
    contract = (SKILLS / "CONTRACT.md").read_text()
    assert contract.index("- `Merge`:") < contract.index("- `Limits`:") and "`skills/limits.json`" in contract

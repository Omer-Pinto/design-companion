"""map-structure skill: every broken example fails the check program on its own rule, and what the skill shows the agent is
what the programs print and write. The skills are what the agents read: a line the program no longer prints, or a key it
no longer writes, leaves an agent fixing the wrong thing."""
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


def test_the_skills_valid_example_passes_the_check():
    assert check(EXAMPLES / "valid-map.json") == (0, [])


def breaks(m: dict) -> None:
    """The faults of a list of changes or a text: no list, a wall of a list, texts far too long."""
    m["decisions"][1] |= {"details": "x" * 608, "statement": "x" * 160}
    m["decisions"][1]["from_agents"]["reply"] = "x" * 229
    m["report"]["summary"] = "x" * 330


def test_the_skill_shows_each_line_the_check_prints_and_each_key_the_merge_writes(tmp_path):
    text = (SKILL / "SKILL.md").read_text()
    valid = json.loads((EXAMPLES / "valid-map.json").read_text())
    for name, points, more in (("bare", [], None), ("long", valid["report"]["points"], breaks),
                               ("wall", [{"text": "p", "sub": ["s"] * 7}, {"text": "p", "sub": ["y" * 229]}, {"text": "x" * 317}] + [{"text": "p"}] * 10, None)):
        m = json.loads(json.dumps(valid))
        m["report"]["points"] = points
        more and more(m)
        (tmp_path / f"{name}.json").write_text(json.dumps(m))
        code, lines = check(tmp_path / f"{name}.json")
        assert code == 1 and lines, name
        for line in lines:  # the agent finds every line it can be given, in the skill
            assert f"`{shown(line)}`" in text or f"`{line}`" in text, (name, line)
    m = Map.model_validate(valid)
    reply = Reply.model_validate({"map_id": m.map_id, "round": m.round, "sent_by": "human", "settings": {"agent_runway": 3},
                                  "comment": "c", "decisions": [{"id": "api-format", "mark": "reject"}]})
    _, work = merge(m, reply)
    for key in work:  # every list of the open-work file is explained to the agent who reads it
        assert f"`{key}`" in text, key


SKILLS = SKILL.parent
PHASE_SKILLS = ("zones-planner", "map-start", "map-round", "task-breakdown", "task-review")
# a number said as a limit: "at most 140 characters", "at most 12", "100 characters", "6 sub-points", "12 points"
A_LIMIT = re.compile(r"at most \d+|up to \d+|\b\d+ (?:characters|sub-points|points|sentences)\b|\b\d+ \w+(?: \w+)? at most")  # one digit too: "up to 3 sentences"


# The builder's skill is the wave system's own planner, so it carries the wave system's own rules in the wave system's own
# words. They are not limits of this application: they are in no limits file and no check of ours enforces them.
WAVE_SYSTEMS_OWN = {"up to 3 sentences": "devflow-visual-state-writer/DSL.md", "Max 6 agents per wave": "devflow-wave-planner/SKILL.md",
                    "max 6 parts per wave": "devflow-test-plan/SKILL.md"}


def test_an_agent_learns_every_limit_from_the_file_and_from_nowhere_else():
    """A number written in a skill would stay behind when the owner changes the file: every skill sends the agent to the
    file of the Limits line, writes no number of its own, and names only keys the file has."""
    read = limits.read()
    for doc in [*SKILLS.glob("*/SKILL.md"), SKILLS / "CONTRACT.md"]:
        text = doc.read_text()
        if doc.parent.name == "task-breakdown":
            for rule in WAVE_SYSTEMS_OWN:
                assert rule in text, rule
                text = text.replace(rule, "")
        assert A_LIMIT.findall(text) == [], doc
        named = set(re.findall(r"`(points|map|zones|tasks)\.(\w+)`", text))
        assert {(s, k) for s, k in named if k not in read[s]} == set(), doc  # no key that is not in the file
    for rule, source in WAVE_SYSTEMS_OWN.items():  # each is the wave system's wording, checked against it where it is installed
        if (theirs := Path.home() / ".claude" / "skills" / source).exists():
            assert rule in " ".join(theirs.read_text().split()), (rule, source)
    for doc, rows in (("docs/design-brief.md", ("| C8 |", "| C9 |")), ("docs/application-brief.md", ("| F30 |", "| F31 |"))):
        for row in rows:
            line = next(l for l in (SKILLS.parent / doc).read_text().splitlines() if l.startswith(row))
            assert A_LIMIT.findall(line) == [] and "skills/limits.json" in line, row
    for name in PHASE_SKILLS:  # each tells the agent to read the file of the Limits line before it writes
        text = (SKILLS / name / "SKILL.md").read_text()
        assert "`Limits`" in text and "limits file" in text and "before you write" in text.lower(), name
    structure = (SKILL / "SKILL.md").read_text()
    for key in read["map"]:  # the table of lengths names every text by its key in the file, with no number
        assert f"| `map.{key}` |" in structure, key
    for name in read:
        assert f"`{name}`" in structure, name
    about = (SKILLS / "LIMITS.md").read_text()  # what each key is, for the owner: every key, and none that is gone
    assert set(re.findall(r"^\| `(\w+)` \| `(\w+)` \|", about, re.M)) == {(name, key) for name, section in read.items() for key in section}
    assert "`skills/limits.json`" in (SKILLS / "CONTRACT.md").read_text()

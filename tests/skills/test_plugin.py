"""The repository root is the plugin folder: its file, and the six skills with their front matter."""
import json
import re

from design_companion import rounds
from design_companion.runner import PLUGIN
from design_companion.store import Design

NAMES = ["map-structure", "zones-planner", "map-start", "map-round", "task-breakdown", "task-review"]


def test_every_skill_the_engine_tells_a_worker_to_load_is_one_this_plugin_has(tmp_path):
    """A worker loads the skill its Skill line names, as `<plugin>:<skill>`: a renamed plugin or skill would leave it with none."""
    plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["name"]
    d = Design.create(tmp_path, "d", "D", "the idea")
    told = [rounds.build_instruction(d, "zones"), rounds.build_instruction(d, "map"), rounds.build_instruction(d, "tasks"),
            rounds.reviewer_instruction(d, tmp_path / "plan.json", None)]
    d.write_round("map", {"round": 1})
    told.append(rounds.build_instruction(d, "map"))  # a later map round has its own skill
    for text in told:
        prefix, skill = re.search(r"^Skill: (.+)$", text, re.M).group(1).split(":")
        assert prefix == plugin and re.search(rf"^name: {skill}$", (PLUGIN / "skills" / skill / "SKILL.md").read_text(), re.M), skill


def test_six_skills_with_front_matter():
    assert sorted(p.name for p in (PLUGIN / "skills").iterdir() if p.is_dir()) == sorted(NAMES)
    for name in NAMES:
        head = (PLUGIN / "skills" / name / "SKILL.md").read_text().split("---\n")
        assert head[0] == "" and f"name: {name}\n" in head[1] and "description: " in head[1], name

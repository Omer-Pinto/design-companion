"""The repository root is the plugin folder: its file, and the six skills with their front matter."""
import json

from design_companion.runner import PLUGIN

NAMES = ["map-structure", "zones-planner", "map-start", "map-round", "task-breakdown", "task-review"]


def test_plugin_file():
    assert json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["name"] == "design-companion"


def test_six_skills_with_front_matter():
    assert sorted(p.name for p in (PLUGIN / "skills").iterdir() if p.is_dir()) == sorted(NAMES)
    for name in NAMES:
        head = (PLUGIN / "skills" / name / "SKILL.md").read_text().split("---\n")
        assert head[0] == "" and f"name: {name}\n" in head[1] and "description: " in head[1], name

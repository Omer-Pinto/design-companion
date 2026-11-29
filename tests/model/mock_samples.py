"""The mock's sample maps (docs/mocks/*.js), read by running the files in node, minus what is mock-only."""
import json
import shutil
import subprocess
from pathlib import Path

MOCKS = Path(__file__).parents[2] / "docs" / "mocks"
NODE = shutil.which("node")

_JS = """
const vm = require("vm"), fs = require("fs"), g = {}; g.window = g; vm.createContext(g);
for (const f of ["data.js", "rounds.js", "why-small.js", "data-large.js"])
  vm.runInContext(fs.readFileSync(process.argv[1] + "/" + f, "utf8"), g, { filename: f });
console.log(JSON.stringify({ small: g.ROUNDS, large: g.ROUNDS_LARGE }));
"""


def strip_mock_only(m: dict) -> dict:
    """The page's own extras, not the agents' map: `_` fields, `from_human`, a top-level `removed`."""
    clean = {k: v for k, v in m.items() if k != "removed" and not k.startswith("_")}
    for item in clean["zones"] + clean["decisions"]:
        item.pop("from_human", None)
        for k in [k for k in item if k.startswith("_")]:
            del item[k]
    return clean


def load_rounds() -> dict[str, list[dict]]:
    out = subprocess.run([NODE, "-e", _JS, str(MOCKS)], capture_output=True, text=True, check=True).stdout
    return {k: [strip_mock_only(m) for m in v] for k, v in json.loads(out).items()}

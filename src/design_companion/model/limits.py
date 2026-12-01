"""The limits on what agents write. Every number lives in skills/limits.json and nowhere else; the file is read again at
every check, so a change needs no restart."""
import json
from pathlib import Path

FILE = Path(__file__).parents[3] / "skills" / "limits.json"  # the skills folder is the plugin every agent session loads


class LimitsError(Exception):
    """The file cannot be used. The text is one plain line that names the file and what is wrong in it."""


class LimitsFault(str):
    """The fault line of a check that met a limits file it cannot use: not the agent's to fix, so it is never sent back."""


def read(path: Path | None = None, needs: dict[str, tuple[str, ...]] | None = None) -> dict[str, dict[str, int]]:
    """The file's sections, each `{key: number}`. A key that starts with `_` is a note for the reader and is passed over.
    `needs` names the keys the caller will ask for (`{section: keys}`): one that is missing is refused here, not found later."""
    path = Path(path or FILE)

    def bad(why: str) -> LimitsError:
        return LimitsError(f"the limits file {path} cannot be read: {why}")

    try:
        content = json.loads(path.read_bytes())
    except OSError as e:
        raise bad(e.strerror or str(e)) from None
    except ValueError as e:  # not JSON, or not UTF-8
        raise bad(f"it is not JSON ({e})") from None
    if not isinstance(content, dict):
        raise bad("it must be a JSON object of sections")
    sections: dict[str, dict[str, int]] = {}
    for name, section in content.items():
        if name.startswith("_"):
            continue
        if not isinstance(section, dict):
            raise bad(f'"{name}" must be a section: an object of numbers')
        for key, n in section.items():
            if key.startswith("_"):
                continue
            if type(n) is not int or n < 1:  # `true` and a number with a point are not whole numbers a human meant
                raise bad(f'"{name}.{key}" is {json.dumps(n)}; it must be a positive whole number')
        sections[name] = {k: n for k, n in section.items() if not k.startswith("_")}
    for name, keys in (needs or {}).items():
        for key in keys:
            if key not in sections.get(name, {}):
                raise bad(f'"{name}.{key}" is missing')
    return sections

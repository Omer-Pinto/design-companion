"""The agents' map, as "The JSON" in docs/design-brief.md describes it, and its eleven rules."""
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator
from pydantic_core import InitErrorDetails, PydanticCustomError


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Settings(Strict):
    agent_runway: Literal[1, 2, 3, 4, 5]
    max_new_per_round: int | None = None
    expand_zones: list[str] | None = None


class RestoredFrom(Strict):
    round: int
    note: str


class Removed(Strict):
    id: str
    statement: str
    why: str


class ZoneReport(Strict):
    zone: str
    summary: str
    added: list[str]
    changed: list[str]
    back_for_approval: list[str]
    removed: list[Removed]


class Point(Strict):
    text: str
    sub: list[str] = []


class Report(Strict):
    summary: str
    progress: str | None = None
    points: list[Point] = []  # the round's changes as a list for the human; empty in the first zones round and in rounds older than the list
    zones: list[ZoneReport] = []  # empty in the `zones` phase: the summary alone


class Zone(Strict):
    id: str
    title: str
    summary: str
    state: Literal["in_process", "complete"]


class Option(Strict):
    id: str
    text: str


class FromAgents(Strict):
    change: Literal["new", "changed", "back_for_approval"] | None = None
    change_note: str = ""
    reply: str = ""


class Decision(Strict):
    id: str
    zone: str
    kind: Literal["pivotal", "ordinary", "prototype"]
    title: str
    statement: str
    details: str
    depends_on: list[str]
    depends_why: dict[str, str] = {}
    status: Literal["approved", "pending", "back_for_approval", "fork", "rejected"]
    options: list[Option] = []
    recommended: str | None = None
    from_agents: FromAgents


class Fault(NamedTuple):
    place: str  # for example decisions.1.depends_on
    message: str

    def __str__(self) -> str:
        return f"{self.place}: {self.message}"


def map_faults(m: "Map") -> list[Fault]:
    """The eleven rules of "Rules for the map": every fault, in the order found."""
    faults: list[Fault] = []
    zone_ids = {z.id for z in m.zones}
    first: dict[str, int] = {}  # id -> index of the first decision with it
    for i, d in enumerate(m.decisions):
        if d.id in first:
            faults.append(Fault(f"decisions.{i}.id", f"{d.id} is also the id of decisions.{first[d.id]}"))  # 7
        first.setdefault(d.id, i)
    for i, d in enumerate(m.decisions):
        p = f"decisions.{i}"
        for j, dep in enumerate(d.depends_on):
            if dep not in first:
                faults.append(Fault(f"{p}.depends_on.{j}", f"depends on {dep}, which does not exist"))  # 1
            elif m.decisions[first[dep]].kind == "prototype":
                faults.append(Fault(f"{p}.depends_on.{j}", f"depends on {dep}, which is a prototype"))  # 2
        if d.recommended is not None and d.recommended not in {o.id for o in d.options}:
            faults.append(Fault(f"{p}.recommended", f"{d.recommended} is not one of its options"))  # 4
        if d.options and d.status != "fork":
            faults.append(Fault(f"{p}.options", f"has options but is {d.status}, not a fork"))  # 5
        if d.zone not in zone_ids:
            faults.append(Fault(f"{p}.zone", f"is in {d.zone}, which does not exist"))  # 6
        for key in d.depends_why:
            if key not in d.depends_on:
                faults.append(Fault(f"{p}.depends_why.{key}", f"explains {key}, which is not in its depends_on"))  # 8
    faults += _circles(m, first)  # 3
    for i, z in enumerate(m.zones):
        if z.state == "complete":
            for d in m.decisions:
                if d.zone == z.id and d.status != "approved":
                    faults.append(Fault(f"zones.{i}.state", f"is complete, but {d.id} is {d.status}"))  # 9
    ids = set(first)
    for i, zr in enumerate(m.report.zones):
        for kind in ("added", "changed", "back_for_approval"):
            for j, x in enumerate(getattr(zr, kind)):
                if x not in ids:
                    faults.append(Fault(f"report.zones.{i}.{kind}.{j}", f"names {x}, which is not in the map"))  # 10
        for j, r in enumerate(zr.removed):
            if r.id in ids:
                faults.append(Fault(f"report.zones.{i}.removed.{j}.id", f"names {r.id} as removed, but it is in the map"))  # 10
    if m.phase == "zones" and m.decisions:
        faults.append(Fault("decisions", "the zones phase holds no decisions"))  # 11
    return faults


def _circles(m: "Map", first: dict[str, int]) -> list[Fault]:
    """Rule 3, walked with a stack, not recursion: a long chain must not hit the recursion limit."""
    faults: list[Fault] = []
    state: dict[str, int] = {}  # 1 on the path now, 2 finished
    for start in first:
        if start in state:
            continue
        path = [start]
        todo = [iter(m.decisions[first[start]].depends_on)]
        state[start] = 1
        while todo:
            for dep in todo[-1]:
                if dep not in first:
                    continue
                if state.get(dep) == 1:
                    ring = path[path.index(dep):] + [dep]
                    i = first[path[-1]]
                    faults.append(Fault(f"decisions.{i}.depends_on", f"closes a circle: {' -> '.join(ring)}"))
                elif dep not in state:
                    state[dep] = 1
                    path.append(dep)
                    todo.append(iter(m.decisions[first[dep]].depends_on))
                    break
            else:
                state[path.pop()] = 2
                todo.pop()
    return faults


class Map(Strict):
    map_id: str
    title: str
    phase: Literal["zones", "design"]
    round: int
    sent_by: Literal["agents"]
    settings: Settings
    restored_from: RestoredFrom | None = None
    report: Report
    zones: list[Zone]
    decisions: list[Decision]

    @model_validator(mode="after")
    def _rules(self) -> "Map":
        faults = map_faults(self)
        if faults:  # one item per fault, so the place stays apart from the words
            raise ValidationError.from_exception_data(
                "Map",
                [
                    InitErrorDetails(
                        type=PydanticCustomError("rule", "{message}", {"message": f.message}),
                        loc=tuple(int(x) if x.isdigit() else x for x in f.place.split(".")),
                        input=None,
                    )
                    for f in faults
                ],
            )
        return self

"""The reviewer's verdict on a task breakdown (skills/CONTRACT.md): checked by class, like the map."""
from typing import Literal

from .map import Strict

Extent = Literal["full", "part", "none"]


class DecisionVerdict(Strict):
    decision: str
    claimed: Extent  # what the plan says
    found: Extent  # what the reviewer finds
    note: str = ""


class PlanFault(Strict):
    where: str
    fault: str
    fix: str


class Verdict(Strict):
    verdict: Literal["good", "fix"]
    summary: str
    decisions: list[DecisionVerdict]
    plan_faults: list[PlanFault] = []
    fixed: list[str] = []

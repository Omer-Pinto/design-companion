"""The reviewer's verdict on a task breakdown (skills/CONTRACT.md): its shape, checked by class like the map.

The human reads it on one screen, so it is short by rule: one word, two sentences, and one line per thing that is wrong.
The lengths of its texts are in the limits file and are checked with the shape by model/plan.py (verdict_faults).
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

Extent = Literal["full", "part", "none"]
RANK = {"none": 0, "part": 1, "full": 2}


class Lenient(BaseModel):
    """A field the reviewer adds on its own is dropped, not a fault: only what the pages and the builder read is checked."""
    model_config = ConfigDict(extra="ignore")


class DecisionVerdict(Lenient):
    decision: str
    claimed: Extent  # what the plan says
    found: Extent  # what the reviewer finds
    note: str = ""


class PlanFault(Lenient):
    where: str
    fault: str
    fix: str


class Verdict(Lenient):
    verdict: Literal["good", "fix"]
    summary: str
    decisions: list[DecisionVerdict] = []  # only the decisions where something is wrong or partial
    plan_faults: list[PlanFault] = []
    fixed: list[str] = []

    @model_validator(mode="after")
    def _the_word_agrees_with_the_lists(self):
        whole = [x.decision for x in self.decisions if x.claimed == x.found == "full"]
        if whole:
            raise ValueError("decisions lists only what is wrong or partial; these are claimed full and found full, leave them out: " + ", ".join(whole))
        less = [x.decision for x in self.decisions if RANK[x.found] < RANK[x.claimed]]  # the plan claims more than it does
        if self.verdict == "good" and (self.plan_faults or less):
            raise ValueError("verdict is 'good' but something is listed to fix: " + ", ".join([f.where for f in self.plan_faults] + less))
        if self.verdict == "fix" and not self.plan_faults and not less:
            raise ValueError("verdict is 'fix' but nothing is listed to fix")
        return self

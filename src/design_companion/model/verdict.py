"""The reviewer's verdict on a task breakdown (skills/CONTRACT.md): checked by class, like the map.

The human reads it on one screen, so it is short by rule: one word, two sentences, and one line per thing that is wrong.
A verdict over its lengths is a fault like any other, and goes back to the reviewer once.
"""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from design_companion.model.plan import LIMITS, over

Extent = Literal["full", "part", "none"]
RANK = {"none": 0, "part": 1, "full": 2}
L = LIMITS["verdict"]


def _short(name: str):
    """A validator that holds the field `name` to its length in LIMITS."""
    def check(cls, v: str) -> str:
        if faults := over("", v, L[name]):
            raise ValueError(faults[0].removeprefix(": "))
        return v
    return check


class Lenient(BaseModel):
    """A field the reviewer adds on its own is dropped, not a fault: only what the pages and the builder read is checked."""
    model_config = ConfigDict(extra="ignore")


class DecisionVerdict(Lenient):
    decision: str
    claimed: Extent  # what the plan says
    found: Extent  # what the reviewer finds
    note: str = ""

    _note = field_validator("note")(_short("note"))


class PlanFault(Lenient):
    where: str
    fault: str
    fix: str

    _where = field_validator("where")(_short("where"))
    _fault = field_validator("fault")(_short("fault"))
    _fix = field_validator("fix")(_short("fix"))


class Verdict(Lenient):
    verdict: Literal["good", "fix"]
    summary: str
    decisions: list[DecisionVerdict] = []  # only the decisions where something is wrong or partial
    plan_faults: list[PlanFault] = []
    fixed: list[str] = []

    _summary = field_validator("summary")(_short("summary"))

    @field_validator("summary")
    @classmethod
    def _two_sentences(cls, v: str) -> str:
        n = len(re.findall(r"[.!?](?=\s+[A-Z]|\s*$)", v.strip()))
        if n > L["summary_sentences"]:
            raise ValueError(f"{n} sentences; the summary is at most {L['summary_sentences']} short sentences")
        return v

    @field_validator("fixed")
    @classmethod
    def _fixed_lines(cls, v: list[str]) -> list[str]:
        for i, line in enumerate(v):
            if faults := over(str(i), line, L["fixed"]):
                raise ValueError(faults[0])
        return v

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

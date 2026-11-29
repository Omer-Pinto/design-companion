"""The human's reply, as "The reply" in docs/design-brief.md describes it."""
from typing import Literal

from design_companion.model.map import RestoredFrom, Settings, Strict


class ZoneChange(Strict):
    id: str
    mark: Literal["reopen"] | None = None
    comment: str = ""
    rename: str | None = None
    summary: str | None = None  # a new description for the zone (F8)
    delete: bool = False  # delete the zone (F8)


class NewZone(Strict):  # add a zone (F8)
    id: str
    title: str
    summary: str


class DecisionChange(Strict):
    id: str
    mark: Literal["approve", "reject", "needs_details", "keep", "prototype_worked", "prototype_failed"] | None = None
    choice: str | None = None
    comment: str = ""


class Reply(Strict):
    map_id: str
    round: int
    sent_by: Literal["human"]
    settings: Settings
    restored_from: RestoredFrom | None = None
    comment: str = ""  # one general comment for the agents (proposed)
    zones: list[ZoneChange] = []
    new_zones: list[NewZone] = []
    decisions: list[DecisionChange] = []

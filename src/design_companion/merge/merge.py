"""The mechanical part of a round (F19): apply the human's marks by fixed rules, list the rest for the worker (F20).

The new map is returned as a plain dict, not a Map: while the worker has not finished, it may break a rule of the
map (a decision that depends on a removed one names an id that is gone, rule 1), and the strict class cannot hold that.
"""
from design_companion.model.map import FromAgents, Map, Removed, Report, Zone, ZoneReport
from design_companion.model.reply import Reply


class MergeError(ValueError):
    """The reply does not fit the map."""


def merge(last: Map, reply: Reply) -> tuple[dict, dict]:
    """(last map, reply) -> (new map, open work). Neither argument is changed."""
    if (reply.map_id, reply.round) != (last.map_id, last.round):
        raise MergeError(f"the reply is for {reply.map_id} round {reply.round}, the map is {last.map_id} round {last.round}")
    decisions = {d.id: d.model_copy(deep=True) for d in last.decisions}
    zones = {z.id: z.model_copy() for z in last.zones}
    for c in reply.decisions:
        if c.id not in decisions:
            raise MergeError(f"the reply names decision {c.id}, which is not in the map")
    for z in reply.zones:
        if z.id not in zones:
            raise MergeError(f"the reply names zone {z.id}, which is not in the map")
    if last.phase != "zones" and (reply.new_zones or any(z.delete or z.summary is not None for z in reply.zones)):
        raise MergeError("deleting, editing the description of and adding a zone belong to the zones phase")
    for nz in reply.new_zones:
        if nz.id in zones:
            raise MergeError(f"the reply adds zone {nz.id}, which is already in the map")

    work: dict = {"report": "write the report: summary, progress, and each zone's summary and lists",
                  "comments_to_answer": [], "needs_details": [], "finished_prototypes": [], "candidates_for_removal": [],
                  "dangling_links": [], "zone_comments": [], "reopened_zones": []}
    if reply.comment:
        work["general_comment"] = reply.comment
    removed: list[str] = []
    changed: list[str] = []
    kept: set[str] = set()
    for c in reply.decisions:
        d = decisions[c.id]
        proto = d.kind == "prototype"
        if c.comment:
            work["comments_to_answer"].append({"id": c.id, "comment": c.comment})
        if c.mark in ("approve", "needs_details") and proto or c.mark in ("prototype_worked", "prototype_failed") and not proto:
            raise MergeError(f"{c.id} is a {d.kind}: it cannot take the mark {c.mark}")
        if c.mark == "approve" and d.status == "fork" and c.choice is None:  # with a choice, the approve is ignored
            raise MergeError(f"{c.id} is a fork: it takes a choice, not an approval")
        if c.mark == "approve" and c.choice is None:
            d.status = "approved"
        elif c.mark == "needs_details":  # status stays; the worker writes the details
            work["needs_details"].append({"id": c.id, "comment": c.comment})
        elif c.mark in ("prototype_worked", "prototype_failed"):  # what replaces the node is the worker's to think
            outcome = c.mark.removeprefix("prototype_")
            work["finished_prototypes"].append({"id": c.id, "outcome": outcome, "comment": c.comment})
        elif c.mark == "reject":
            removed.append(c.id)
        elif c.mark == "keep":
            kept.add(c.id)
        if c.choice is not None and c.mark != "reject":
            option = next((o for o in d.options if o.id == c.choice), None) if d.status == "fork" else None
            if option is None:
                raise MergeError(f"{c.id} has no fork option {c.choice}")
            d.statement, d.status, d.options, d.recommended = option.text, "approved", [], None
            changed.append(c.id)

    # B9, B21: everything that depends on a removed decision, at any depth, unless the human kept it or it
    # hangs only under one he kept (the walk does not go on through a kept one)
    dependents: dict[str, list[str]] = {}
    for d in decisions.values():
        for dep in d.depends_on:
            dependents.setdefault(dep, []).append(d.id)
    candidates: dict[str, None] = {}
    todo = list(removed)
    while todo:
        for x in dependents.get(todo.pop(), []):
            if x not in candidates and x not in kept and x not in removed:
                candidates[x] = None
                todo.append(x)
    for k in kept:
        if k not in candidates and not _under(k, decisions, removed):
            raise MergeError(f"{k} is not a candidate for removal: there is nothing to keep it from")
    work["candidates_for_removal"] = list(candidates)

    zone_report: dict[str, ZoneReport] = {}

    def entry(zone: str) -> ZoneReport:
        return zone_report.setdefault(zone, ZoneReport(zone=zone, summary="", added=[], changed=[], back_for_approval=[], removed=[]))

    for i in removed:
        d = decisions.pop(i)
        why = "Not prototyped, as the human asked." if d.kind == "prototype" else "Rejected by the human."
        entry(d.zone).removed.append(Removed(id=i, statement=d.statement, why=why))
        zones[d.zone].state = "in_process"  # B16
    for i in changed:
        entry(decisions[i].zone).changed.append(i)
    for d in decisions.values():
        gone = [x for x in d.depends_on if x in removed]
        if gone:
            work["dangling_links"].append({"id": d.id, "removed": gone})
        d.from_agents = FromAgents()

    for z in reply.zones:
        if z.comment:
            work["zone_comments"].append({"zone": z.id, "comment": z.comment})
        if z.mark == "reopen":  # B15
            zones[z.id].state = "in_process"
            work["reopened_zones"].append({"zone": z.id, "comment": z.comment})
        if z.rename is not None:
            zones[z.id].title = z.rename
        if z.summary is not None:
            zones[z.id].summary = z.summary
        if z.delete:
            del zones[z.id]
    for nz in reply.new_zones:
        zones[nz.id] = Zone(id=nz.id, title=nz.title, summary=nz.summary, state="in_process")

    new = {
        "map_id": last.map_id, "title": last.title, "phase": last.phase, "round": last.round + 1, "sent_by": "agents",
        "settings": last.settings.model_dump(mode="json") | reply.settings.model_dump(mode="json", include=reply.settings.model_fields_set),
        "restored_from": reply.restored_from.model_dump() if reply.restored_from else None,
        "report": Report(summary="", zones=list(zone_report.values())).model_dump(mode="json"),
        "zones": [z.model_dump() for z in zones.values()],
        "decisions": [d.model_dump(mode="json") for d in decisions.values()],
    }
    return new, work


def _under(k: str, decisions: dict, removed: list[str]) -> bool:
    """Whether k hangs, at any depth, under a removed decision."""
    seen: set[str] = set()
    todo = [k]
    while todo:
        for dep in decisions[todo.pop()].depends_on:
            if dep in removed:
                return True
            if dep in decisions and dep not in seen:
                seen.add(dep)
                todo.append(dep)
    return False

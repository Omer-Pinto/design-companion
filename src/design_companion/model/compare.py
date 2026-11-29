"""B2: a decision that differs from the last round must be named in the new round's report."""
from design_companion.model.map import Decision, Fault, Map

PER_ROUND = {"from_agents", "status"}  # status follows the human's marks; back_for_approval is checked apart


def compare_rounds(previous: Map, new: Map) -> list[Fault]:
    """Faults when the new round changed something its report does not say, or says something that did not happen."""
    old = {d.id: d for d in previous.decisions}
    cur = {d.id: d for d in new.decisions}
    named = {k: {x for zr in new.report.zones for x in getattr(zr, k)} for k in ("added", "changed", "back_for_approval")}
    named["removed"] = {r.id for zr in new.report.zones for r in zr.removed}
    faults: list[Fault] = []
    for i, d in enumerate(new.decisions):
        p = f"decisions.{i}"
        before = old.get(d.id)
        if before is None:
            if d.id not in named["added"]:
                faults.append(Fault(p, f"{d.id} is new, but the report does not list it as added"))
            continue
        if _changed(before, d) and d.id not in named["changed"]:
            faults.append(Fault(p, f"{d.id} changed, but the report does not list it as changed"))
        if d.status == "back_for_approval" and before.status != d.status and d.id not in named["back_for_approval"]:
            faults.append(Fault(p, f"{d.id} went back for approval, but the report does not list it"))
        if _lost_approval(before, d) and d.id not in named["changed"]:
            faults.append(Fault(p, f"{d.id} was approved and is now {d.status}, but the report does not list it as changed"))
    for d in previous.decisions:
        if d.id not in cur and d.id not in named["removed"]:
            faults.append(Fault("decisions", f"{d.id} is gone, but the report does not list it as removed"))
    for i, zr in enumerate(new.report.zones):
        for j, x in enumerate(zr.added):
            if x in old:
                faults.append(Fault(f"report.zones.{i}.added.{j}", f"names {x} as added, but it was in the last round"))
        for j, x in enumerate(zr.changed):
            if x in old and x in cur and not _changed(old[x], cur[x]) and not _lost_approval(old[x], cur[x]):
                faults.append(Fault(f"report.zones.{i}.changed.{j}", f"names {x} as changed, but it did not change"))
            elif x not in old:
                faults.append(Fault(f"report.zones.{i}.changed.{j}", f"names {x} as changed, but it is new"))
        for j, x in enumerate(zr.back_for_approval):
            if x in cur and cur[x].status != "back_for_approval":
                faults.append(Fault(f"report.zones.{i}.back_for_approval.{j}", f"names {x} as back for approval, but it is {cur[x].status}"))
        for j, r in enumerate(zr.removed):
            if r.id not in old:
                faults.append(Fault(f"report.zones.{i}.removed.{j}.id", f"names {r.id} as removed, but it was not in the last round"))
    return faults


def _lost_approval(a: Decision, b: Decision) -> bool:
    # status is the human's, except here: only the worker can take an approval away (back for approval is checked apart)
    return a.status == "approved" and b.status not in ("approved", "back_for_approval")


def _changed(a: Decision, b: Decision) -> bool:
    # a fork the human chose on loses its options by rule 5; that is his mark, not a change
    skip = PER_ROUND | ({"options", "recommended"} if a.status == "fork" != b.status else set())
    return a.model_dump(exclude=skip) != b.model_dump(exclude=skip)

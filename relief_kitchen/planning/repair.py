"""Module M2 - local plan repair: after a disruption, change only the part of the plan that broke.

Idea (four steps, each a small function below):
  1. Check the OLD plan against the NEW world. Every constraint of the new CSP that the old
     solution breaks marks its steps as invalid, e.g. "O2.b0.cook needs a working station"
     after stove C2 fails (`broken_steps`).
  2. Add everything downstream of a broken step in the same order: if cooking moves, packing and
     dispatch must move too (the causal chain fetch -> prep -> cook -> pack -> dispatch, `downstream`).
  3. Pin every other step to its old value and re-solve the CSP, so only the affected steps get
     new values (`repair`). If that has no solution, widen once: free every step of the affected
     orders, still pinning all other orders. New or previously rejected orders are then added one by one.
  4. If even that fails, fall back to a full replan (M1's `solve_scenario`). The same happens when a
     new order has higher priority than planned work but does not fit: priority beats keeping the plan.

The result says how much of the old plan was kept, what changed, and why.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..algorithms.diagnosis import diagnose_order
from ..algorithms.kitchen_csp import build_model
from ..algorithms.planner import solve_scenario
from ..algorithms.routing import depot_routes
from ..support.csp_build import violated
from ..support.diagnosis_checks import summary
from ..support.env.scenario import Scenario
from ..support.extras import enrich
from ..support.model_helpers import decode, solve_model
from ..support.records import M1Result


@dataclass
class RepairReport:
    label: str
    reasons: dict[str, str]  # broken variable -> why (the constraint it now breaks)
    affected: set[str]  # broken steps plus everything downstream of them
    kept: int  # steps with the same agent / station / time as before
    changed: int  # steps that exist in both plans but got a new value
    added: int  # steps of new or enlarged orders
    fallback: bool  # True if the pinned repair failed and the whole plan was rebuilt
    result: M1Result
    log: list[str] = field(default_factory=list)

    @property
    def kept_share(self) -> float:
        total = self.kept + self.changed
        return self.kept / total if total else 1.0


def is_step(var: str) -> bool:
    """Plan steps are the task and dispatch variables (the recipe choice is not a step)."""
    return not var.endswith(".variant")


def broken_steps(model, old: dict, changed_orders: set[str]) -> dict[str, str]:
    """Step 1. {variable: reason} for every old value the new world no longer allows."""
    reasons: dict[str, str] = {}
    for c in violated(model.csp, {v: old[v] for v in model.csp.domains if v in old}):
        for var in c.scope:
            reasons.setdefault(var, f"{c.category}: {c.description}")
    for var in model.csp.domains:  # an order whose size changed is re-planned as a whole
        if var.split(".")[0] in changed_orders:
            reasons.setdefault(var, "order size changed")
    return reasons


def downstream(model, broken: set[str]) -> set[str]:
    """Step 2. Broken steps plus all their successors in the order's task graph (and its dispatch)."""
    out = set(broken)
    for oid, g in model.graphs.items():
        if f"{oid}.variant" in broken:  # a new recipe changes every step of the order
            out |= set(g.nodes) | {f"{oid}.variant"}
            continue
        frontier = [n for n in g.nodes if n in out]
        while frontier:
            n = frontier.pop()
            for succ in (m.id for m in g.nodes.values() if n in m.preds):
                if succ not in out:
                    out.add(succ)
                    frontier.append(succ)
    return out


def repair(prev: M1Result, sc: Scenario, label: str = "repaired plan") -> RepairReport:
    """Steps 3 and 4. Repair `prev` for the new scenario `sc`."""
    t0 = time.perf_counter()
    urgency = lambda o: (-o.priority, o.deadline, o.id)  # noqa: E731
    old = prev.allocation.result.solution if prev.allocation else {}
    before = {o.id: o.meals for o in prev.scenario.orders}
    changed_orders = {o.id for o in sc.orders if o.id in before and before[o.id] != o.meals}
    kept_orders = sorted((o for o in sc.orders if o.id in {a.id for a in prev.accepted}), key=urgency)

    reasons: dict[str, str] = {}
    affected: set[str] = set()
    best, log, pin = None, [], {}
    if kept_orders:
        model = build_model(sc, kept_orders)
        reasons = broken_steps(model, old, changed_orders)
        # widen the repair region step by step: broken steps + successors, then whole affected orders
        steps = downstream(model, set(reasons))
        orders = {v.split(".")[0] for v in steps}
        whole_orders = {v for v in model.csp.domains if v.split(".")[0] in orders}
        for level, region in (("steps", steps), ("orders", whole_orders)):
            pin = {v: old[v] for v in model.csp.domains if v in old and v not in region}
            res = solve_model(model, hints=old, pin=pin)
            if res.ok:
                best, affected = (model, res), region
                log.append(f"repair ({level}): {len(region)} variables re-decided, {len(pin)} pinned")
                break
            log.append(f"repair ({level}) failed with {len(region)} variables free")

    if best is None:  # Step 4. fallback
        result = solve_scenario(sc, label=label)
        log.append("pinned repair failed -> full replan")
        return _report(label, reasons, affected, old, result, True, log)

    # add orders that were not in the old plan (new, or rejected before) without moving pinned steps
    accepted, hints = list(kept_orders), best[1].solution
    diagnoses = {}
    for order in sorted((o for o in sc.orders if o not in kept_orders), key=urgency):
        model = build_model(sc, accepted + [order])
        res = solve_model(model, hints=hints, pin=pin)
        if res.ok:
            accepted.append(order)
            hints, best = res.solution, (model, res)
            log.append(f"accept {order.id}")
        elif order.id not in before and any(order.priority > o.priority for o in accepted):
            # a more urgent order must not be blocked by less urgent pinned work: rebuild by priority
            log.append(f"{order.id} has higher priority than planned work but does not fit -> full replan")
            return _report(label, reasons, affected, old, solve_scenario(sc, label=label), True, log)
        else:
            diagnoses[order.id] = d = diagnose_order(sc, order, accepted, hints)
            log.append(f"reject {order.id}: {summary(d)}")
    alloc = decode(*best)
    result = M1Result(sc, label, accepted, alloc, diagnoses, depot_routes(sc.roads), log=log,
                      seconds=time.perf_counter() - t0, **enrich(sc, alloc, accepted))
    return _report(label, reasons, affected, old, result, False, log)


def _report(label, reasons, affected, old, result, fallback, log) -> RepairReport:
    new = result.allocation.result.solution if result.allocation else {}
    both = [v for v in new if v in old and is_step(v)]
    kept = sum(new[v] == old[v] for v in both)
    added = sum(1 for v in new if v not in old and is_step(v))
    if fallback:  # a full replan re-decides every step
        affected = set(new)
    return RepairReport(label, reasons, {v for v in affected if is_step(v)},
                        kept, len(both) - kept, added, fallback, result, log)


def run_timeline_repair(path: str) -> tuple[list[M1Result], list[RepairReport]]:
    """Like M1's `run_timeline`, but each event repairs the previous plan instead of rebuilding it.

    Returns the results (initial plan, then one per event) and one RepairReport per event."""
    from ..support.env.scenario import apply_event, load_scenario

    sc = load_scenario(path)
    results, reports = [solve_scenario(sc, label="initial plan")], []
    for ev in sc.events:
        sc, text = apply_event(sc, ev)
        rep = repair(results[-1], sc, label=f"after: {text}")
        results.append(rep.result)
        reports.append(rep)
    return results, reports

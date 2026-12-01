"""Module M5 - role agents (chef, inventory, packaging, logistics, delivery) and the coordinator.

How it works, in one paragraph:
  Each role agent is a small function that reads the *outputs* of M1-M4 (plan, repair report,
  routes, beliefs, order risks) and compares the current step with the previous one. It sends a
  message only when something in its area changed, so messages stay short. The coordinator collects
  the messages, notices conflicts (an urgent order at risk, a rejected order, a team that went
  silent), starts the M2 plan repair, and writes an explanation for every order that is rejected or
  changed: the CAUSE (M1 diagnosis), the AFFECTED recipients, and a SAFE ALTERNATIVE that the M1
  CSP has actually checked (so it always respects the order's diet). An LLM, if configured, may only
  reword the finished explanation (`llm.py`); it never makes a decision.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..algorithms.kitchen_csp import build_model
from ..support.env.scenario import clock
from ..support.model_helpers import solve_model
from .llm import rephrase
from .messages import Message

ROLES = ("chef", "inventory", "packaging", "logistics", "delivery")
ESCALATE = {  # what to ask for when no in-house option works, by the main cause from M1's diagnosis
    "ingredients": "request an emergency delivery of the missing ingredient",
    "equipment": "request a mobile stove or a neighbouring kitchen",
    "staff": "call in reserve cooks or volunteers",
    "time": "ask the recipient to accept a later delivery",
    "transport": "wait for the road to reopen or arrange an off-road / air drop",
}


@dataclass
class Explanation:
    order: str
    recipients: str  # who is affected, e.g. "District Hospital: 60 soft meals"
    cause: str
    alternative: str
    text: str  # final wording shown to the recipients
    wording: str  # "template" or "LLM"


@dataclass
class StepLog:
    label: str
    messages: list[Message]
    explanations: list[Explanation]
    dropped: int = 0  # messages lost to a communication failure


# ---------------------------------------------------------------------------------------------
# small lookups
# ---------------------------------------------------------------------------------------------
def place(sc, pid: str) -> str:
    return sc.roads.places[pid].label


def diet_text(order) -> str:
    return ", ".join(sorted(order.diet)) or "regular"


def tasks_by_id(result) -> dict:
    return {t.id: t for t in result.allocation.tasks} if result and result.allocation else {}


def deliveries(result) -> dict:
    return {d.order: d for d in result.allocation.deliveries} if result and result.allocation else {}


# ---------------------------------------------------------------------------------------------
# role agents: each returns the messages for this step (empty when nothing changed)
# ---------------------------------------------------------------------------------------------
def chef(prev, cur, repair) -> list[Message]:
    sc, out = cur.scenario, []
    before = prev.scenario if prev else None
    for sid, st in sc.kitchen.stations.items():
        if st.failed and (before is None or not before.kitchen.stations[sid].failed):
            moved = [t for t in tasks_by_id(prev).values() if t.station == sid]
            out.append(Message("chef", "coordinator", "alert", f"station {sid}", "confirmed",
                               f"{sid} is out of order; {len(moved)} planned tasks used it",
                               "move its batches to working stations", "environment + M1 plan"))
    for aid, ag in sc.agents.items():
        if ag.shift_end == 0 and (before is None or before.agents[aid].shift_end != 0):
            old = [t for t in tasks_by_id(prev).values() if t.agent == aid]
            takers = sorted({t.agent for t in cur.allocation.tasks if t.id in {o.id for o in old}}) if cur.allocation else []
            out.append(Message("chef", "coordinator", "request", f"agent {aid}", "confirmed",
                               f"{aid} is unavailable; {len(old)} of their tasks need cover",
                               f"covered by {', '.join(takers) or 'nobody yet'}", "M2 repair"))
    if repair and repair.changed:
        cooks = [v for v in repair.reasons if v.endswith(".cook")]
        if cooks:
            out.append(Message("chef", "coordinator", "status", "cooking plan", "confirmed",
                               f"{len(cooks)} cook batches re-planned, {repair.kept} steps unchanged", "", "M2 repair"))
    if prev is None and cur.allocation:
        stoves = sorted({t.station for t in cur.allocation.tasks if t.stage == "cook"})
        out.append(Message("chef", "coordinator", "status", "cooking plan", "confirmed",
                           f"{sum(t.stage == 'cook' for t in cur.allocation.tasks)} cook batches on {', '.join(stoves)}",
                           "", "M1 CSP"))
    return out


def inventory(prev, cur, facts) -> list[Message]:
    sc, out = cur.scenario, []
    if prev:
        for sid, st in sc.kitchen.stations.items():
            for ing, kg in st.stock.items():
                was = prev.scenario.kitchen.stations[sid].stock.get(ing, 0.0) if sid in prev.scenario.kitchen.stations else 0
                if abs(kg - was) > 1e-9:
                    out.append(Message("inventory", "coordinator", "alert", f"{ing} on {sid}", "confirmed",
                                       f"re-counted: {kg:g} kg (record said {was:g} kg)", "", "stock count"))
        old_v, new_v = prev.allocation.variants if prev.allocation else {}, cur.allocation.variants if cur.allocation else {}
        for oid, rid in new_v.items():
            if oid in old_v and old_v[oid] != rid:
                order = next(o for o in sc.orders if o.id == oid)
                out.append(Message("inventory", "coordinator", "proposal", f"order {oid}", "confirmed",
                                   f"menu {sc.recipes[old_v[oid]].name} no longer fits the stock",
                                   f"substitute {sc.recipes[rid].name} (meets diet: {diet_text(order)})", "M1 CSP"))
    for oid, d in cur.diagnoses.items():
        if "ingredients" in d.categories and (prev is None or oid not in prev.diagnoses):
            out.append(Message("inventory", "coordinator", "alert", f"order {oid}", "confirmed",
                               "not enough suitable ingredients", "", "M1 diagnosis"))
    risky = [f for f in facts if f.status == "estimated" and f.name.startswith("stock:")]
    if prev is None and risky:
        out.append(Message("inventory", "coordinator", "status", "stock records", "estimated",
                           f"{len(risky)} ingredients are known only from records (+-20%)", "re-count before cooking",
                           "M3 provenance"))
    return out


def packaging(prev, cur) -> list[Message]:
    count = lambda r: sum(t.stage == "pack" for t in r.allocation.tasks) if r and r.allocation else 0  # noqa: E731
    if prev and count(prev) == count(cur):
        return []
    last = max((t.end for t in cur.allocation.tasks if t.stage == "pack"), default=0) if cur.allocation else 0
    return [Message("packaging", "coordinator", "status", "packing load", "confirmed",
                    f"{count(cur)} batches to pack, last done by {clock(cur.scenario, last)}", "", "M1 CSP")]


def logistics(prev, cur) -> list[Message]:
    sc, out = cur.scenario, []
    if prev:
        for pid, route in cur.routes.items():
            old = prev.routes.get(pid)
            if sc.roads.places[pid].kind == "junction" or (old and route and old.roads == route.roads):
                continue
            if route is None and old is not None:
                out.append(Message("logistics", "coordinator", "alert", f"route to {place(sc, pid)}", "confirmed",
                                   "no open road any more", "", "M1 routing (A*)"))
            elif route is not None and old is not None:
                out.append(Message("logistics", "coordinator", "status", f"route to {place(sc, pid)}", "confirmed",
                                   f"now {'-'.join(route.roads)} ({route.minutes:.0f} min, was {old.minutes:.0f})", "",
                                   "M1 routing (A*)"))
    old_d, new_d = deliveries(prev), deliveries(cur)
    for oid, d in new_d.items():
        o = old_d.get(oid)
        if o and (o.vehicle != d.vehicle or abs(o.arrive - d.arrive) >= 1):
            out.append(Message("logistics", "coordinator", "status", f"order {oid}", "confirmed",
                               f"{d.vehicle} leaves {clock(sc, d.depart)}, arrives {clock(sc, d.arrive)} "
                               f"(was {o.vehicle}, {clock(sc, o.arrive)})", "", "M1 CSP"))
    return out


def delivery(prev_risks, risks) -> list[Message]:
    before = {r.order for r in prev_risks if r.contingency}
    return [Message("delivery", "coordinator", "alert", f"order {r.order}", "estimated",
                    f"P(success) = {r.p_success:.2f}", r.contingency[0], "M3 order risk")
            for r in risks if r.contingency and r.order not in before]


# ---------------------------------------------------------------------------------------------
# coordinator
# ---------------------------------------------------------------------------------------------
def safe_alternative(sc, order, accepted, hints) -> str:
    """Try safe options in order and keep the first one the M1 CSP can actually schedule:
    part of the meals by the deadline, or all meals a little later. Diet constraints stay in."""
    for frac in (0.75, 0.5, 0.25):
        part = replace(order, meals=max(1, int(order.meals * frac)))
        res = solve_model(build_model(sc, accepted + [part]), hints=hints, node_limit=1500)
        if res.ok:
            menu = sc.recipes[res.solution[f"{order.id}.variant"]].name
            return (f"send {part.meals} of the {order.meals} meals ({menu}) by {clock(sc, order.deadline)} "
                    f"and the remaining {order.meals - part.meals} in the next round")
    for extra in (60, 120, 180, 240):
        later = replace(order, deadline=order.deadline + extra)
        res = solve_model(build_model(sc, accepted + [later]), hints=hints, node_limit=1500)
        if res.ok:
            menu = sc.recipes[res.solution[f"{order.id}.variant"]].name
            return f"send all {order.meals} meals ({menu}) by {clock(sc, later.deadline)} instead"
    return "no safe option today: escalate to the district relief office for outside supply"


def explain_rejection(cur, oid) -> Explanation:
    sc, d = cur.scenario, cur.diagnoses[oid]
    order = next(o for o in sc.orders if o.id == oid)
    hints = cur.allocation.result.solution if cur.allocation else None
    recipients = f"{place(sc, order.destination)}: {order.meals} {diet_text(order)} meals"
    cause = "; ".join(f"{c.category} - {c.detail}" for c in d.causes)
    alt = safe_alternative(sc, order, cur.accepted, hints)
    if alt.startswith("no safe option"):  # say what outside help would fix the main cause
        alt += f" ({ESCALATE.get(d.categories[0], 'manual review') if d.categories else 'manual review'})"
    text = (f"Order {oid} for {recipients} cannot be delivered as requested by {clock(sc, order.deadline)}. "
            f"Cause: {cause}. Proposed: {alt}.")
    worded, how = rephrase(text)
    return Explanation(oid, recipients, cause, alt, worded, how)


def explain_change(prev, cur, oid) -> Explanation | None:
    """Explain an accepted order whose menu changed or that now arrives later."""
    sc = cur.scenario
    order = next(o for o in sc.orders if o.id == oid)
    old, new = deliveries(prev).get(oid), deliveries(cur).get(oid)
    if not old or not new:
        return None
    changes = []
    if old.recipe != new.recipe:
        changes.append(f"menu changed from {sc.recipes[old.recipe].name} to {sc.recipes[new.recipe].name} "
                       f"(still {diet_text(order)})")
    if new.arrive - old.arrive >= 10:
        changes.append(f"arrives {clock(sc, new.arrive)} instead of {clock(sc, old.arrive)}, "
                       f"still before the {clock(sc, order.deadline)} deadline")
    if not changes:
        return None
    recipients = f"{place(sc, order.destination)}: {order.meals} {diet_text(order)} meals"
    cause = cur.label.removeprefix("after: ")
    text = f"Order {oid} for {recipients}: {'; '.join(changes)}. Reason: {cause}."
    worded, how = rephrase(text)
    return Explanation(oid, recipients, cause, "none needed", worded, how)


def coordinator(prev, cur, repair, inbox: list[Message], silent: set[str], was_silent: set[str]):
    """Filter lost messages, flag conflicts, trigger replanning and write explanations."""
    sc, out = cur.scenario, []
    heard = [m for m in inbox if m.sender not in silent]
    dropped = len(inbox) - len(heard)
    for role in sorted(silent - was_silent):
        out.append(Message("coordinator", "all", "alert", f"{role} team", "confirmed",
                           "no updates received (communication failure)",
                           "keep their last known plan; send a runner to confirm", "message bus"))
    if repair is not None:
        how = "full replan" if repair.fallback else "local repair"
        out.append(Message("coordinator", "all", "replan", cur.label.removeprefix("after: "), "confirmed",
                           f"{how}: {repair.kept} steps kept, {repair.changed} changed, {repair.added} added",
                           "", "M2 repair"))
    urgent = [o for o in sc.orders if o.priority >= 3]
    for o in urgent:
        if o.id in cur.diagnoses and (prev is None or o.id not in prev.diagnoses):
            out.append(Message("coordinator", "all", "alert", f"order {o.id}", "confirmed",
                               f"high-priority order for {place(sc, o.destination)} cannot be served", "",
                               "M1 diagnosis"))
    explanations = [explain_rejection(cur, oid) for oid in cur.diagnoses
                    if prev is None or oid not in prev.diagnoses or
                    next(o.meals for o in sc.orders if o.id == oid) != prev.diagnoses[oid].meals]
    if prev:
        explanations += [e for o in cur.accepted if (e := explain_change(prev, cur, o.id))]
    return heard + out, explanations, dropped

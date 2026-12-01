"""Module M5 - run the whole system over a scenario timeline and collect the agents' messages.

For each step (initial plan, then one per disruption event):
  M1 + M2 repair -> plan        M3 -> beliefs, order risks, provenance
  role agents    -> messages    coordinator -> filtered messages, replan notice, explanations
"""

from __future__ import annotations

from ..planning.repair import run_timeline_repair
from ..uncertainty.order_risk import order_success, provenance
from ..uncertainty.timeline import belief_timeline
from .agents import StepLog, chef, coordinator, delivery, inventory, logistics, packaging


def run_agents(path: str):
    """Returns (results, repair reports, step logs)."""
    results, reports = run_timeline_repair(path)
    beliefs = belief_timeline(results)
    first = results[0].scenario
    logs, prev_risks, was_silent = [], [], set()
    for i, cur in enumerate(results):
        prev = results[i - 1] if i else None
        repair = reports[i - 1] if i else None
        facts = provenance(first, cur)
        risks = order_success(first, cur, beliefs[i].probs)
        inbox = (chef(prev, cur, repair) + inventory(prev, cur, facts) + packaging(prev, cur)
                 + logistics(prev, cur) + delivery(prev_risks, risks))
        silent = set(cur.scenario.silent)
        messages, explanations, dropped = coordinator(prev, cur, repair, inbox, silent, was_silent)
        logs.append(StepLog(cur.label, messages, explanations, dropped))
        prev_risks, was_silent = risks, silent
    return results, reports, logs

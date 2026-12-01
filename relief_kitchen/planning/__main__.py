"""Demo runner for Module M2 — Partial-Order Planning.

    python -m relief_kitchen.planning
    python -m relief_kitchen.planning --scenario configs/scenarios/base.yaml
"""

from __future__ import annotations

import argparse

from relief_kitchen.support.env.scenario import load_scenario
from .kitchen_plan import plan_for, problem
from .repair import run_timeline_repair
from .scheduler import STEP_DURATION


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Module M2: Partial-Order Planning")
    ap.add_argument("--scenario", default="configs/scenarios/base.yaml")
    args = ap.parse_args(argv)

    sc = load_scenario(args.scenario)
    _init, goal, _ops = problem(sc)

    print(f"\n=== Module M2: Partial-Order Planning ===")
    print(f"Scenario : {sc.name}")
    print(f"Stages   : {' -> '.join(s.name for s in sc.stages)}")
    print(f"Goal     : {goal}\n")

    plan, times = plan_for(sc)

    # Print execution schedule
    print(f"{'Step':<22} {'Start':>6}  {'Duration':>10}  {'Finish':>8}")
    print("-" * 52)
    for step in plan.sorted_steps():
        if step.id in ("Start", "Finish"):
            continue
        op = step.id.split("_")[0]
        dur = STEP_DURATION.get(op, 10)
        t = times.get(step.id, 0)
        print(f"  {step.id:<20} {t:>6}  {dur:>8} min  {t+dur:>6}")

    # Print causal links
    print(f"\nCausal links ({len(plan.links)}):")
    for lk in plan.links:
        print(f"  {lk.producer:>20} --[{lk.condition}]--> {lk.consumer}")

    # Print ordering constraints
    non_trivial = [(a, b) for a, b in sorted(plan.orderings)
                   if not (a == "Start" or b == "Finish")]
    if non_trivial:
        print(f"\nOrdering constraints (non-trivial, {len(non_trivial)}):")
        for a, b in non_trivial:
            print(f"  {a} < {b}")

    print_repairs(args.scenario)


def print_repairs(path: str) -> None:
    """Plan repair: for every disruption, which steps broke, why, and how much of the plan was kept."""
    results, reports = run_timeline_repair(path)
    print("\n=== Plan repair (one block per disruption event) ===")
    if not reports:
        print("This scenario has no disruption events, so there is nothing to repair.")
        print("Try: --scenario configs/scenarios/stove_failure.yaml")
    first = results[0]
    print(f"Initial plan: {len(first.accepted)} orders accepted "
          f"({', '.join(o.id for o in first.accepted) or 'none'})")
    for rep in reports:
        print(f"\n--- {rep.label} ---")
        if rep.reasons:
            print(f"  1. Old plan checked against the new world: {len(rep.reasons)} variables break a constraint")
            for var, why in list(rep.reasons.items())[:6]:
                print(f"       {var:<18} {why}")
            if len(rep.reasons) > 6:
                print(f"       ... and {len(rep.reasons) - 6} more")
        else:
            print("  1. Old plan checked against the new world: every step is still valid")
        print(f"  2. Repair region (broken steps + their successors): {len(rep.affected)} steps")
        for line in rep.log:
            print(f"  3. {line}")
        how = "FULL REPLAN (fallback)" if rep.fallback else "local repair"
        print(f"  => {how}: {rep.kept} steps kept, {rep.changed} changed, {rep.added} added "
              f"({rep.kept_share:.0%} of the old plan kept)")
        acc = ", ".join(o.id for o in rep.result.accepted) or "none"
        rej = ", ".join(rep.result.diagnoses) or "none"
        print(f"     accepted: {acc}   rejected: {rej}")


if __name__ == "__main__":
    main()

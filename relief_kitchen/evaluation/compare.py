"""Evaluation: coordinated vs uncoordinated, on every scenario, plus the M4 policy comparison.

Two setups per scenario:
  coordinated : the full system. M1 plans, M2 repairs the plan after every event, M3 tracks risk,
                and the M5 agents communicate and explain.
  fixed plan  : the initial plan is executed as it is and never revised. A step that the changed
                world breaks (failed stove, absent agent, closed road on its route, missing stock)
                fails, and its order is not delivered. Orders that arrive later are never served.

    python -m relief_kitchen.evaluation              # all scenarios + M4, writes docs/results.md
    python -m relief_kitchen.evaluation --quick      # skip the M4 training
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from ..algorithms.kitchen_csp import build_model
from ..support.csp_build import violated
from ..support.env.road_network import closed_roads
from ..support.env.scenario import total_stock
from ..genai.pipeline import run_agents
from .metrics import Served, compute

SCENARIO_DIR = Path("configs/scenarios")


def coordinated(path: str) -> dict:
    results, reports, logs = run_agents(path)
    final = results[-1]
    served = [Served(d.order, d.destination, d.meals, d.recipe, d.arrive)
              for d in (final.allocation.deliveries if final.allocation else [])]
    m = compute(final.scenario, served)
    m["kept"] = sum(r.kept_share for r in reports) / len(reports) if reports else 1.0
    m["fallbacks"] = sum(r.fallback for r in reports)
    m["messages"] = sum(len(lg.messages) for lg in logs) / max(1, len(final.scenario.orders))
    m["collisions"] = final.motion.collisions if final.motion else 0
    return m, results


def fixed_plan(results) -> dict:
    """Execute the initial plan in the final world, without any replanning."""
    first, final_sc = results[0], results[-1].scenario
    if first.allocation is None:
        return compute(final_sc, [])
    world = replace(final_sc, orders=[o for o in first.scenario.orders])  # same orders as planned
    model = build_model(world, first.accepted)
    old = first.allocation.result.solution
    broken = {v.split(".")[0] for c in violated(model.csp, old) if c.meta.get("kind") != "stock" for v in c.scope}
    closed = set(closed_roads(final_sc.roads))
    stock = total_stock(final_sc)
    served = []
    for d in sorted(first.allocation.deliveries, key=lambda d: d.depart):
        if d.order in broken or (d.route and closed & set(d.route.roads)):
            continue  # a broken step or a blocked road: this order is lost
        use = {i: q * d.meals for i, q in final_sc.recipes[d.recipe].per_meal.items()}
        if any(stock.get(i, 0.0) + 1e-6 < kg for i, kg in use.items()):
            continue  # the shelves ran out before this order was cooked
        for i, kg in use.items():
            stock[i] -= kg
        served.append(Served(d.order, d.destination, d.meals, d.recipe, d.arrive))
    return compute(final_sc, served)


def m4_table(episodes: int) -> str:
    from ..marl.__main__ import final_scenario
    from ..marl.policies import evaluate, train

    sc = final_scenario(str(SCENARIO_DIR / "demand_surge.yaml"))
    res = evaluate(sc, train(sc, episodes))
    rows = ["| policy | setting | orders on time | avg delay (min) | idle while work | duplicates | workload CV | team reward |",
            "|---|---|---|---|---|---|---|---|"]
    for name, by in res.items():
        for setting, m in by.items():
            rows.append(f"| {name} | {setting} | {m['on_time']:.0%} | {m['delay']:.0f} | {m['idle']:.0%} | "
                        f"{m['duplicates']:.1f} | {m['cv']:.2f} | {m['return']:.1f} |")
    return "\n".join(rows)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Evaluate coordinated vs uncoordinated setups")
    ap.add_argument("--quick", action="store_true", help="skip the M4 training")
    ap.add_argument("--episodes", type=int, default=2000, help="M4 training episodes")
    ap.add_argument("--out", default="docs/results.md")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    rows = ["| scenario | setup | completion | on time | avg delay | diet errors | fairness (Jain) | plan kept | "
            "full replans | messages / order | collisions |", "|---" * 11 + "|"]
    wins = 0
    paths = sorted(SCENARIO_DIR.glob("*.yaml"))
    for path in paths:
        print(f"running {path.stem} ...", flush=True)
        co, results = coordinated(str(path))
        fx = fixed_plan(results)
        wins += co["completion"] >= fx["completion"] - 1e-9
        name = results[0].scenario.name
        for setup, m in (("coordinated", co), ("fixed plan", fx)):
            extra = (f"{m['kept']:.0%} | {m['fallbacks']} | {m['messages']:.1f} | {m['collisions']}"
                     if setup == "coordinated" else "- | - | - | -")
            rows.append(f"| {name} | {setup} | {m['completion']:.0%} | {m['on_time']:.0%} | {m['delay']:.0f} min | "
                        f"{m['diet_errors']} | {m['fairness']:.2f} | {extra} |")
    table = "\n".join(rows)
    summary = f"Coordinated completion >= fixed plan in {wins} of {len(paths)} scenarios."

    parts = ["# Evaluation results", "",
             "Generated by `python -m relief_kitchen.evaluation`. See [09-evaluation.md](09-evaluation.md) for how "
             "each number is computed.", "", "## Coordinated system vs fixed (never revised) plan", "", table, "",
             summary, ""]
    print("\n" + table + "\n\n" + summary)
    if not args.quick:
        print(f"\ntraining M4 ({args.episodes} episodes) ...", flush=True)
        m4 = m4_table(args.episodes)
        print("\n" + m4)
        parts += ["## M4: learned task division vs baselines (demand-surge order book)", "", m4, ""]
    Path(args.out).write_text("\n".join(parts), encoding="utf-8")
    print(f"\nwritten to {args.out}")


if __name__ == "__main__":
    main()

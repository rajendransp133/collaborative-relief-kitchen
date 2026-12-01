"""Demo runner for Module M4 - cooperative MARL (independent Q-learning vs baselines).

    python -m relief_kitchen.marl
    python -m relief_kitchen.run --module m4 --scenario configs/scenarios/demand_surge.yaml

The scenario's events are applied first, so the agents face the busy end-of-day order book.
"""

from __future__ import annotations

import argparse

from ..support.env.scenario import apply_event, load_scenario
from .env import ACTIONS, STAGES, make_world
from .policies import evaluate, train
from .reward import WEIGHTS

COLUMNS = [("on_time", "orders on time", "{:.0%}"), ("delay", "avg delay (min)", "{:.0f}"),
           ("idle", "idle while work", "{:.0%}"), ("duplicates", "duplicates", "{:.1f}"),
           ("cv", "workload CV", "{:.2f}"), ("return", "team reward", "{:.1f}")]


def final_scenario(path: str):
    sc = load_scenario(path)
    for ev in sc.events:
        sc, _ = apply_event(sc, ev)
    return sc


def describe(obs: tuple) -> str:
    ready = [s if n == 1 else f"{s} x2+" for s, n in zip(STAGES, obs[:5]) if n]
    text = "ready: " + (", ".join(ready) or "nothing")
    if obs[5]:
        text += "; can help"
    return text + ("; disrupted" if obs[6] else "")


def explain_policy(sc, learner, limit: int = 4) -> list[str]:
    """The most-visited decision states of each agent and what the learned Q-values prefer there."""
    lines = []
    w = make_world(sc)
    for agent, table in learner.q.items():
        skills = ", ".join(sorted(w.skills[agent]))
        lines.append(f"  {agent} (skills: {skills})")
        shown = 0
        for obs, row in table.items():
            choices = sorted(((row[i], ACTIONS[i]) for i in range(len(ACTIONS)) if row[i] != 0.0), reverse=True)
            if len(choices) < 2 or shown >= limit:
                continue
            (q1, a1), (q2, a2) = choices[0], choices[1]
            lines.append(f"    when {describe(obs):<48} -> {a1} (Q {q1:.1f}) over {a2} (Q {q2:.1f})")
            shown += 1
    return lines


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Module M4: cooperative MARL")
    ap.add_argument("--scenario", default="configs/scenarios/demand_surge.yaml")
    ap.add_argument("--episodes", type=int, default=3000)
    args = ap.parse_args(argv)

    sc = final_scenario(args.scenario)
    w = make_world(sc)
    print("\n=== Module M4: Cooperative MARL (independent Q-learning) ===")
    print(f"Scenario : {sc.name} ({len(sc.orders)} orders, {len(w.batches)} batches of <= 50 meals)")
    print(f"Agents   : " + ", ".join(f"{a} [{'/'.join(sorted(s))}]" for a, s in w.skills.items()))
    print(f"Stations : " + ", ".join(f"{s} x{n}" for s, n in w.capacity.items()))
    print(f"Actions  : {', '.join(ACTIONS)}  (masked: only possible ones are offered)")
    print("Reward   : " + ", ".join(f"{k} {v:+g}" for k, v in WEIGHTS.items() if v))
    print(f"\nTraining {args.episodes} episodes (half of them with a stove failure and a cook leaving)...")
    learner = train(sc, args.episodes)
    states = sum(len(t) for t in learner.q.values())
    print(f"Learned {states} (agent, state) entries.\n")

    results = evaluate(sc, learner)
    for setting in ("normal", "disrupted"):
        print(f"--- {setting} episodes (mean of 50) ---")
        print(f"  {'policy':<15}" + "".join(f"{label:>17}" for _, label, _ in COLUMNS))
        for name, by_setting in results.items():
            m = by_setting[setting]
            print(f"  {name:<15}" + "".join(f"{fmt.format(m[k]):>17}" for k, _, fmt in COLUMNS))
        print()
    print("What the learned policy does (top Q-values per agent):")
    for line in explain_policy(sc, learner):
        print(line)
    d = {name: r["disrupted"] for name, r in results.items()}
    best = max(d, key=lambda n: d[n]["return"])
    print(f"\nReading the table (disrupted episodes): best team reward = {best}.")
    print(f"  fixed : {d['fixed']['on_time']:.0%} on time - roles never change, so a leaving cook starves their stage")
    print(f"  greedy: {d['greedy']['duplicates']:.0f} duplicates per episode - everyone rushes the same urgent batch")
    print(f"  random: {d['random']['on_time']:.0%} on time - no coordination at all")
    print(f"  IQL   : {d['IQL (learned)']['on_time']:.0%} on time, {d['IQL (learned)']['duplicates']:.0f} duplicates - "
          "the shared reward teaches the agents to spread out")


if __name__ == "__main__":
    main()

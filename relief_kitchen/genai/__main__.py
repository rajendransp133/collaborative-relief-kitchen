"""Demo runner for Module M5 - role agents, coordinator and explanations.

    python -m relief_kitchen.genai --scenario configs/scenarios/combined.yaml
    python -m relief_kitchen.run --module m5 --scenario configs/scenarios/infeasible.yaml
"""

from __future__ import annotations

import argparse

from .llm import llm_available
from .pipeline import run_agents


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Module M5: GenAI role agents")
    ap.add_argument("--scenario", default="configs/scenarios/combined.yaml")
    ap.add_argument("--json", action="store_true", help="print messages as JSON lines")
    args = ap.parse_args(argv)

    results, _reports, logs = run_agents(args.scenario)
    print("\n=== Module M5: role agents and coordinator ===")
    print(f"Scenario : {results[0].scenario.name}")
    print("Wording  : " + ("LLM rephrasing enabled (facts still come from M1-M4)" if llm_available()
                          else "templates (set ANTHROPIC_API_KEY and pip install anthropic to let an LLM reword them)"))
    total = 0
    for i, log in enumerate(logs):
        print(f"\n--- Step {i}: {log.label} ---")
        if not log.messages:
            print("  (nothing changed, so no agent sent a message)")
        for m in log.messages:
            print("  " + (m.to_json() if args.json else m.line()))
        if log.dropped:
            print(f"  [{log.dropped} message(s) lost: the sending team is out of radio contact]")
        for e in log.explanations:
            print(f"\n  EXPLANATION [{e.wording}] order {e.order}")
            print(f"    affected : {e.recipients}")
            print(f"    cause    : {e.cause}")
            print(f"    proposal : {e.alternative}")
            print(f"    notice   : {e.text}")
        total += len(log.messages)
    orders = len(results[-1].scenario.orders)
    print(f"\nCommunication: {total} messages over {len(logs)} steps ({total / max(1, orders):.1f} per order).")


if __name__ == "__main__":
    main()

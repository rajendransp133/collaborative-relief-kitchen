"""Command-line entry point.

    python -m relief_kitchen.run --scenario configs/scenarios/infeasible.yaml
    python -m relief_kitchen.run --scenario configs/scenarios/road_closure.yaml --gui
    python -m relief_kitchen.run --module m2
    python -m relief_kitchen.run --module m3 --scenario configs/scenarios/stove_failure.yaml
    python -m relief_kitchen.run --module m4            # MARL: independent Q-learning vs baselines
    python -m relief_kitchen.run --module m5 --scenario configs/scenarios/combined.yaml
    python -m relief_kitchen.run --module eval          # all scenarios, coordinated vs fixed plan
"""

from __future__ import annotations

import argparse
import sys

DEFAULT = "configs/scenarios/base.yaml"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Collaborative Relief Kitchen")
    ap.add_argument("--scenario", default=DEFAULT)
    ap.add_argument("--module", choices=["m1", "m2", "m3", "m4", "m5", "eval"], default="m1",
                    help="which module to run (default: m1); eval compares all scenarios")
    ap.add_argument("--gui", action="store_true", help="open the Pygame visualiser (M1 only)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # M2/M3 print arrows; the Windows default (cp1252) can't

    if args.module == "m1":
        if args.gui:
            from ..viz.app import main as gui_main

            gui_main(["--scenario", args.scenario])
            return
        from ..algorithms.planner import run_timeline
        from .report import format_result

        for r in run_timeline(args.scenario):
            print(format_result(r))
            print()
    elif args.module == "m2":
        from ..planning.__main__ import main as m2_main

        m2_main(["--scenario", args.scenario])
    elif args.module == "m3":
        from ..uncertainty.__main__ import main as m3_main

        m3_main(["--scenario", args.scenario])
    elif args.module == "m4":
        from ..marl.__main__ import main as m4_main

        m4_main(["--scenario", args.scenario if args.scenario != DEFAULT else "configs/scenarios/demand_surge.yaml"])
    elif args.module == "m5":
        from ..genai.__main__ import main as m5_main

        m5_main(["--scenario", args.scenario])
    elif args.module == "eval":
        from ..evaluation.compare import main as eval_main

        eval_main([])


if __name__ == "__main__":
    main()

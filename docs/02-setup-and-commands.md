# 2. Setup and every command

Run every command from the repository root.

## 2.1 Install

You need **Python 3.10 or newer**. The dependencies are PyYAML, Pygame and pytest.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

Optional, only for LLM rewording of M5 notices:

```bash
pip install anthropic
set ANTHROPIC_API_KEY=...         # Windows (Linux/macOS: export ANTHROPIC_API_KEY=...)
```

Without it everything still works, and the notices use their template wording.

## 2.2 All entry points

| Command | What it does |
|---|---|
| `python -m relief_kitchen.run` | Main CLI. `--module m1` (default), `m2`, `m3`, `m4`, `m5` or `eval`; `--scenario <file>`; `--gui` (M1 only) opens the visualiser |
| `python -m relief_kitchen.planning` | M2 on its own |
| `python -m relief_kitchen.uncertainty` | M3 on its own (defaults to `stove_failure.yaml`) |
| `python -m relief_kitchen.marl` | M4 on its own (defaults to `demand_surge.yaml`; `--episodes N`) |
| `python -m relief_kitchen.genai` | M5 on its own (defaults to `combined.yaml`; `--json` prints messages as JSON) |
| `python -m relief_kitchen.evaluation` | Full evaluation; writes `docs/results.md` (`--quick` skips M4, `--episodes N`, `--out FILE`) |
| `python -m relief_kitchen.viz` | Pygame visualiser (see [11-visualiser.md](11-visualiser.md)) |
| `pytest -q` | The test suite |

`run --scenario` defaults to `configs/scenarios/base.yaml`. Base has no events, so use a
scenario with events to see repair, Bayes updates and agent messages.

## 2.3 Module by module

### M1: search and CSP (text report)

```bash
python -m relief_kitchen.run --scenario configs/scenarios/base.yaml
python -m relief_kitchen.run --scenario configs/scenarios/infeasible.yaml
python -m relief_kitchen.run --scenario configs/scenarios/road_closure.yaml --gui
```

For the initial plan and after each event it prints:

- closed roads, failed stations and the total stock
- the A\* route to every destination
- accepted orders with menu, vehicle, departure, arrival and deadline
- the kitchen schedule: each task's agent, station and times, with carry-in, work and carry-out minutes
- the ingredient pick list, the stock left at the end of the day and the nearest working equipment
- CSP statistics and kitchen-motion statistics (collisions should always be 0)
- **INFEASIBLE ORDERS**, each with its cause categories, `[isolated]` or `[contention]`, and one sentence per cause
- the solver log

### M2: planning and plan repair

```bash
python -m relief_kitchen.run --module m2
python -m relief_kitchen.run --module m2 --scenario configs/scenarios/stove_failure.yaml
```

It prints the POP schedule, causal links and orderings, then one **repair block per event**:
the broken variables with reasons, the repair region, the repair log, and the steps kept,
changed and added.

### M3: uncertainty

```bash
python -m relief_kitchen.run --module m3 --scenario configs/scenarios/stove_failure.yaml
python -m relief_kitchen.run --module m3 --scenario configs/scenarios/rice_shortage.yaml
```

For each step it prints the Bayes updates, stock counts and the stock check, belief bars, Monte
Carlo and analytical risk, contingencies, every fact with its provenance tag, and each order's
success probability factor by factor.

### M4: cooperative MARL

```bash
python -m relief_kitchen.run --module m4                 # 3000 training episodes, about 20 s
python -m relief_kitchen.marl --episodes 1000            # faster
```

It prints the environment (agents, stations, actions, reward), trains, and shows a comparison
table for normal and disrupted episodes. It ends with what each agent learned (top Q-values).

### M5: generative-AI role agents

```bash
python -m relief_kitchen.run --module m5 --scenario configs/scenarios/combined.yaml
python -m relief_kitchen.genai --scenario configs/scenarios/infeasible.yaml --json
```

It prints the messages per step, lost messages, and the explanations (affected, cause, proposal,
notice), followed by a communication count.

### Evaluation

```bash
python -m relief_kitchen.evaluation            # about 1.5 min, writes docs/results.md
python -m relief_kitchen.evaluation --quick    # skip M4
python -m relief_kitchen.run --module eval     # same as the first line
```

## 2.4 Tests

```bash
pytest -q                          # everything (several minutes: whole scenarios are solved)
pytest -q tests/test_repair.py     # one file
pytest -q -k stove                 # tests whose name matches
pytest -q -x                       # stop at the first failure
```

| File | Covers |
|---|---|
| `test_astar.py` | Grid A\* shortest path, unreachable and blocked cells, BFS distances = A\*, space-time A\* waits for a reserved cell |
| `test_mapf.py` | Swap in an aisle is collision-free, naive paths would collide, an agent staying put is avoided, a case where prioritised planning fails |
| `test_routing.py` | Dijkstra = A\*, rerouting after a closure, unreachable places |
| `test_csp.py` | The generic solver on map colouring, AC-3, no mutation of the input |
| `test_allocation.py` | Kitchen CSP: every constraint, diets, stock, deadlines, no double booking |
| `test_diagnosis.py` | Infeasibility causes, isolated vs contention |
| `test_kitchen_flow.py` | Carry-in budgets, stock over time, batch journeys, agents on time |
| `test_pipeline.py` | Whole scenarios: reroute, stove failure, rice substitution, 0 collisions, events don't modify input |
| `test_planning_uncertainty.py` | POP order and schedule; Bayes beliefs, stock check, reproducible Monte Carlo |
| `test_repair.py` | Plan repair: broken steps, successors, keeping valid plans, fallback, urgent orders |
| `test_order_risk.py` | Stock-probability formula, provenance tags, order probabilities, demand forecast |
| `test_marl.py` | Action mask respects skills, reward arithmetic, reproducible training, IQL beats random |
| `test_genai.py` | Explanations with cause, recipients and alternative; change-only messages; communication failure; no LLM without a key |
| `test_evaluation.py` | Jain's index, metric ranges, coordination beats the fixed plan after a road closure |
| `test_imports.py` | Each module imports on its own (catches circular imports) |

## 2.5 Adding a scenario

Create `configs/scenarios/my_day.yaml`:

```yaml
extends: base.yaml
name: My day
description: One or two sentences.
events:
  - {kind: fail_station, station: C3, label: "Stove C3 fails"}
  - {kind: close_road, road: R1, label: "R1 flooded"}
```

Then run it with any command (`--scenario configs/scenarios/my_day.yaml`). The evaluation picks
it up automatically. The format and every event kind are in [03-world-and-scenarios.md](03-world-and-scenarios.md).

## 2.6 Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: relief_kitchen` | Run from the repository root with `python -m ...` |
| `ModuleNotFoundError: yaml` / `pygame` | Activate the virtual environment, then `pip install -r requirements.txt` |
| `FileNotFoundError` for a scenario | Paths are relative: use `configs/scenarios/<name>.yaml` from the root |
| Arrows or symbols print as `?` on Windows | The CLI switches stdout to UTF-8; if piping, set `PYTHONIOENCODING=utf-8` |
| M4 is slow | Use `--episodes 1000`; training is pure Python |
| The test suite takes minutes | Expected: many tests solve whole scenarios with several events. Run one file with `pytest -q tests/<file>` |
| M5 says `[template]` | Expected without `ANTHROPIC_API_KEY` and the `anthropic` package |

# 1. Project overview

## 1.1 The problem (from the project brief, Group 14)

A temporary relief kitchen operates after a cyclone or earthquake. Teams cook, monitor inventory
and deliver meals to shelters and a hospital. The brief's running example:

- An order for **200 meals** arrives.
- A shelter reports **80 more people**.
- **One cooking station fails.**
- **Rice runs short.**
- **A delivery road is blocked.**
- Some recipients need **allergen-free or diabetic-friendly** meals.
- **The hospital must be served before less urgent places.**

A fixed schedule breaks quickly under these conditions. Work also has hard dependencies:
ingredients are prepared before cooking, cooking finishes before packing, and a delivery leaves
only when enough *suitable* meals are ready. Stoves, counters, vehicles and corridors are shared.
The goal is not only "most meals". **Fairness, urgency, dietary correctness, food waste, delay,
workload balance and safety** count too.

The brief asks for five modules plus an evaluation:

| Module | The brief asks for |
|---|---|
| M1 Search and CSP | Spatial and task-dependency graphs; collision-free paths; locating ingredients and equipment; delivery routes; task and resource allocation as a CSP; detecting infeasible orders and saying *which* constraint category caused it |
| M2 Planning | Partial-order plans with preconditions, effects, durations and resources; parallel independent work; shared resources; revising *only the affected part* of the plan after a disruption |
| M3 Uncertainty | A probabilistic model of stock, equipment, durations, delivery time and demand; Bayesian updates; P(enough ingredients and equipment) per order; contingencies for risky tasks; separating confirmed shortages, uncertain estimates and demand predictions |
| M4 Cooperative MARL | Task division as cooperative MARL; a team reward; penalties for collisions, duplicates, waste, missed deadlines, idle resources; comparison with fixed allocation, greedy and independent agents |
| M5 Generative AI | Chef, inventory, packaging, logistics, delivery and coordinator agents; concise messages; decisions grounded in M1–M4; explanations of the cause, the affected recipients and a safe alternative |
| Evaluation | Demand surges, shortages, equipment failure, unavailable staff, blocked passages, road closures, urgent medical orders, diets, communication failures; coordinated vs uncoordinated; recovery when the plan becomes invalid |

## 1.2 What the system does, in one picture

```mermaid
flowchart TB
    Y[/"Scenario YAML<br/>kitchen grid, agents, recipes,<br/>roads, vehicles, orders, events"/] --> L[load_scenario]
    L --> M1["M1 Search + CSP<br/>routes, schedule, motion,<br/>diagnosis of rejected orders"]
    L --> M2a["M2 POP<br/>recipe as a partial-order plan"]
    EV(["Disruption event<br/>apply_event"]) --> REP
    M1 --> REP["M2 Plan repair<br/>keep valid steps, re-plan broken ones"]
    REP --> M3["M3 Uncertainty<br/>Bayes beliefs, order success P,<br/>provenance, demand forecast"]
    REP --> M5
    M3 --> M5["M5 Role agents + coordinator<br/>messages, explanations,<br/>safe alternatives"]
    L --> M4["M4 MARL<br/>task-division world,<br/>Q-learning vs baselines"]
    M5 --> OUT[/"Messages and notices<br/>for teams and recipients"/]
    REP --> EVAL["Evaluation<br/>coordinated vs fixed plan"]
    M4 --> EVAL
```

## 1.3 The data flow of one run, step by step

Take `python -m relief_kitchen.run --module m5 --scenario configs/scenarios/combined.yaml`:

1. **Load.** `support/env/scenario.py::load_scenario` reads the YAML (following `extends:`) into
   plain records: `KitchenGrid`, `RoadNetwork`, `Agent`, `Recipe`, `Order`, `Vehicle`, `Event`.
2. **Initial plan (M1).** `algorithms/planner.py::solve_scenario` sorts orders by urgency and adds
   them one by one to the CSP (`algorithms/kitchen_csp.py::build_model`). Each time it solves with
   `algorithms/csp.py::solve`. An order that does not fit is **rejected** and **diagnosed**
   (`algorithms/diagnosis.py`). The solution is decoded into tasks and deliveries, and the kitchen
   motion (collision-free paths, `support/motion.py`) and stock pick lists are computed.
3. **Each disruption.** `apply_event` returns a *new* scenario with, for example, stove C2 failed.
   `planning/repair.py::repair` checks the old plan against the new constraints, re-plans only
   the broken steps and their successors, and falls back to a full re-solve if it must.
4. **Beliefs (M3).** `uncertainty/timeline.py::belief_timeline` compares consecutive scenarios.
   A failed stove or a closed road is a report that goes through Bayes' rule, and a stock count is
   checked against M1's result. `uncertainty/order_risk.py` turns beliefs into a success
   probability per order and tags every fact as confirmed, estimated or forecast.
5. **Agents (M5).** `genai/pipeline.py::run_agents` calls each role agent with the previous and the
   current step. Each role sends messages only about changes. The coordinator drops messages from
   teams cut off by a communication failure, announces the replan, and writes explanations.
   The alternative in an explanation is re-checked with the M1 CSP.
6. **Output.** Messages and explanations are printed. The optional LLM may only reword the notices.

M4 is trained separately on the same scenario's agents, stations and orders. The evaluation runs
steps 1–5 for every scenario and compares the result with executing the initial plan unchanged.

## 1.4 Where every requirement of the brief is met

| Requirement | Where | How |
|---|---|---|
| Spatial graph of kitchen, storage, packaging | `support/env/kitchen_grid.py` | ASCII map → 4-connected grid of floor cells; stations used from access cells |
| Delivery network graph | `support/env/road_network.py` | Weighted undirected road graph; roads can close |
| Task-dependency graph | `support/task_graph.py` | Per order: batches × (fetch → prep → cook → pack) → dispatch |
| Collision-free paths | `algorithms/mapf.py`, `algorithms/grid_search.py`, `support/motion.py` | Prioritised planning with space-time A\*; 0 collisions in every scenario |
| Locate ingredients and equipment | `support/locate.py` | BFS distances, nearest shelf holding an ingredient, nearest working station |
| Delivery routes, rerouting | `algorithms/routing.py` | Dijkstra and A\* with an admissible straight-line heuristic; closed roads skipped |
| Allocation as a CSP | `algorithms/kitchen_csp.py`, `algorithms/csp.py` | Variables: menu, (agent, station, start) per task, (vehicle, departure) per order |
| Constraints: diet, stock, capacity, skills, deadlines, collisions, occupancy, food safety, priority | `algorithms/kitchen_csp.py` | Every constraint tagged with a category |
| Detect infeasible orders and the cause category | `algorithms/diagnosis.py`, `support/diagnosis_checks.py` | Direct checks per category, then relax one category at a time |
| Partial-order plans with preconditions, effects, durations | `planning/partial_order.py`, `planning/kitchen_plan.py`, `planning/scheduler.py` | Textbook POP with causal links and threat resolution |
| Revise only the affected part | `planning/repair.py` | Old plan checked against new constraints; broken steps + successors re-planned; the rest pinned |
| Bayesian updates | `uncertainty/belief.py`, `uncertainty/timeline.py` | Sensor model 0.90 / 0.05 for stove and road reports |
| P(order completes) | `uncertainty/order_risk.py` | P(ingredients) × P(stove) × P(road) |
| Contingencies for high-risk tasks | `uncertainty/contingency.py` | Backup actions per variable at P ≥ 0.40, and per order at P < 0.80 |
| Confirmed vs estimated vs forecast | `uncertainty/order_risk.py` | Provenance tag on every fact |
| Uncertain cooking duration, demand | `marl/env.py`, `uncertainty/order_risk.py` | Cooking takes an extra tick 30% of the time; head counts ±20% (Monte Carlo) |
| MARL formulation, team reward, penalties | `marl/env.py`, `marl/reward.py` | Masked actions, shared reward with penalties for duplicates, idling and missed deadlines |
| Learning method and baselines | `marl/policies.py` | Independent Q-learning vs fixed, greedy and random agents |
| Role agents and coordinator | `genai/agents.py` | chef, inventory, packaging, logistics, delivery, coordinator |
| Concise, grounded messages | `genai/messages.py`, `genai/agents.py` | One fact per message, its source module named; sent only on change |
| Explain cause, affected recipients, safe alternative | `genai/agents.py` | From M1's diagnosis, with the alternative re-checked by the CSP |
| Substitutions | `genai/agents.py::inventory`, M1 menu choice | The CSP picks another diet-safe recipe; the inventory agent reports it |
| Request assistance | `genai/agents.py::chef` | "Anu is unavailable; covered by Ravi" (request message) |
| Communication failure | `support/env/scenario.py` (`comm_failure`), `genai/agents.py::coordinator` | Messages from the silent team are dropped and the gap is reported |
| Evaluation scenarios and comparison | `evaluation/`, `configs/scenarios/` | 11 scenarios; coordinated vs fixed plan; M4 vs baselines |

## 1.5 Design principles (why it is easy to explain)

- **Written from scratch, small.** All algorithms are plain Python. The only libraries are PyYAML
  (scenarios), Pygame (visualiser) and pytest (tests). The Anthropic SDK is optional and used only
  for rewording.
- **Records plus functions.** Data are `@dataclass` records. Behaviour is in module-level
  functions such as `solve(csp)`, `apply_event(sc, ev)` and `repair(prev, sc)`. `apply_event`
  never modifies its input.
- **Every decision has a reason.** Constraints carry a category and a sentence. Repairs list the
  broken constraint for each step. Probabilities are printed factor by factor. Messages name
  their source module.
- **Deterministic.** Monte Carlo, Q-learning and motion restarts use fixed seeds, so every run
  prints the same numbers.
- **The LLM never decides.** Facts and decisions come from M1–M4. An LLM may only reword a
  finished notice, and the project runs fully offline without one.

## 1.6 Folder layout

```text
ai_project/
├── configs/scenarios/        # 11 YAML scenarios (base world + disruptions)
├── relief_kitchen/
│   ├── algorithms/           # M1: grid search, MAPF, routing, CSP solver, kitchen CSP, diagnosis, planner
│   ├── support/              # records, environment (env/), CSP building, motion, food flow, report, CLI
│   ├── planning/             # M2: POP, scheduler, plan repair
│   ├── uncertainty/          # M3: belief, risk, contingency, timeline, order risk
│   ├── marl/                 # M4: environment, reward, policies (IQL + baselines)
│   ├── genai/                # M5: messages, role agents, pipeline, optional LLM
│   ├── evaluation/           # metrics and the coordinated-vs-fixed comparison
│   └── viz/                  # Pygame visualiser (pages for M1–M3)
├── tests/                    # pytest suite (one file per area)
├── docs/                     # this documentation (+ img/ screenshots)
├── requirements.txt
└── README.md
```

Every file is described in [12-code-map.md](12-code-map.md).

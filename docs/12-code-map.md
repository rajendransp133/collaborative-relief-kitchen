# 12. Code map: every file

Paths are relative to the repository root.

## 12.1 Top level

| File | Purpose |
|---|---|
| `README.md` | Project front page: the problem, modules, commands, results summary |
| `requirements.txt` | `pyyaml`, `pygame`, `pytest` (`anthropic` is optional and not listed) |
| `Relief_Supply.pdf` | The project brief |
| `configs/scenarios/*.yaml` | The 11 scenarios ([03-world-and-scenarios.md](03-world-and-scenarios.md)) |
| `docs/` | This documentation; `docs/img/` holds visualiser screenshots; `docs/results.md` is generated |

## 12.2 `relief_kitchen/` entry points

| File | Purpose |
|---|---|
| `__init__.py` | Package marker |
| `run.py` | `python -m relief_kitchen.run`; forwards to `support/run.py` |
| `support/run.py` | The main CLI: `--scenario`, `--module m1/m2/m3/m4/m5/eval`, `--gui` |

## 12.3 `relief_kitchen/algorithms/` (M1: the code to present)

| File | Purpose | Key functions |
|---|---|---|
| `__init__.py` | Reading order of the M1 algorithms | |
| `grid_search.py` | A\*, BFS and space-time A\* on the kitchen grid | `astar`, `bfs_distances`, `space_time_astar`, `manhattan` |
| `mapf.py` | Collision-free movement of several agents (prioritised planning) | `prioritized_planning`, `plan_with_restarts`, `find_conflicts` |
| `routing.py` | Delivery routes: Dijkstra and A\* on the road graph; rerouting | `dijkstra`, `astar_route`, `depot_routes`, `reroute` |
| `csp.py` | A general CSP solver: node consistency, AC-3, backtracking with MRV/degree, LCV, forward checking | `solve` |
| `kitchen_csp.py` | The kitchen allocation as a CSP: variables, domains, every constraint with its category | `build_model`, `precedence`, `disjoint`, `stock_limit` |
| `diagnosis.py` | Why an order is infeasible: direct checks, then relax one category at a time | `diagnose_order` |
| `planner.py` | Greedy order acceptance by urgency; re-solve after each event | `solve_scenario`, `run_timeline` |

## 12.4 `relief_kitchen/support/` (helpers and environment)

| File | Purpose |
|---|---|
| `__init__.py` | Describes the support package |
| `records.py` | Plain dataclasses: `Constraint`, `CSP`, `SolveStats`, `SolveResult`, `Route`, `MAPFResult`, `ScheduledTask`, `Delivery`, `Allocation`, `KitchenModel`, `Cause`, `Diagnosis`, `M1Result` |
| `csp_build.py` | `constraint(...)` helper, `subset` (relax), `violated` (used by plan repair), `constraints_by_var`, `CATEGORIES` |
| `model_helpers.py` | Carry budgets, effective batch size, compatible recipes, `solve_model` (with `keep` and `pin`), `decode`, `phase_key`, `value_order`, `UNLOAD_MINUTES` |
| `task_graph.py` | The task DAG per order: `build_task_graph`, `topological_order`, `earliest_starts`, `critical_path_minutes`, `batch_sizes` |
| `diagnosis_checks.py` | Direct checks per category, `make_diagnosis`, `summary`, `relaxed_sentence`, `CATEGORY_ORDER` |
| `locate.py` | BFS station ranking, `nearest_station`, `locate_ingredients` (pick lists) |
| `motion.py` | Schedule → waypoints → collision-free motion with hand-offs: `plan_kitchen_motion`, `agent_position`, `agent_trail` |
| `kitchen_flow.py` | Stock withdrawals, `stock_at`, batch journeys, station and agent activity |
| `extras.py` | `enrich`: motion, pick lists, nearest equipment, withdrawals for an `M1Result` |
| `report.py` | The M1 plain-text report (`format_result`) |
| `env/__init__.py` | Re-exports the environment |
| `env/entities.py` | `Agent`, `Station`, `Stage`, `Recipe`, `Order`, `Vehicle`; `agent_available`, `recipe_satisfies`, `recipe_station`, `recipe_minutes` |
| `env/kitchen_grid.py` | ASCII map → `KitchenGrid`; `neighbors`, `walkable`, `stations_of`, `shared_access_pairs`; `WALK_SECONDS = 20`, `HANDLING_MINUTES = 1` |
| `env/road_network.py` | `Place`, `Road`, `RoadNetwork`; `road_neighbors`, `closed_roads`, `straight_line` |
| `env/scenario.py` | `Event`, `Scenario`; `load_scenario` (with `extends:`), `apply_event` (pure; includes `comm_failure`), `clock`, `total_stock` |

## 12.5 `relief_kitchen/planning/` (M2)

| File | Purpose |
|---|---|
| `__init__.py` | Package marker |
| `partial_order.py` | `Operator`, `Step`, `CausalLink`, `Plan`; the POP algorithm `pop` |
| `kitchen_plan.py` | Builds the POP problem from the scenario's stages: `build_operators`, `problem`, `plan_for` |
| `scheduler.py` | `STEP_DURATION`, `schedule`: greedy earliest start |
| `repair.py` | Local plan repair: `broken_steps`, `downstream`, `repair`, `RepairReport`, `run_timeline_repair` |
| `__main__.py` | M2 CLI: plan, schedule, links, orderings, repair blocks |

## 12.6 `relief_kitchen/uncertainty/` (M3)

| File | Purpose |
|---|---|
| `__init__.py` | Package marker |
| `belief.py` | `Belief`, the sensor model, `observe_disruption`, `observe_normal` |
| `risk.py` | `STEP_RISK`, `estimate_risk`, `monte_carlo_risk` |
| `contingency.py` | `THRESHOLD`, `CONTINGENCIES`, `suggest_contingency` |
| `timeline.py` | `observed_disruptions`, `stock_changes`, `stock_check`, `belief_timeline`, `BeliefStep`, `StockCheck` |
| `order_risk.py` | `provenance`, `order_success`, `p_stock_enough`, `demand_forecast`, `confirmed_ingredients`, `Fact`, `OrderRisk`, `Forecast` |
| `__main__.py` | M3 CLI |

## 12.7 `relief_kitchen/marl/` (M4)

| File | Purpose |
|---|---|
| `__init__.py` | Package marker |
| `env.py` | The task-division world: `Batch`, `Task`, `World`, `make_world`, `observe`, `mask`, `step`, `done`; constants `STAGES`, `SKILL`, `WORK`, `ACTIONS`, `DISRUPT_AT`, `SLOW_COOK` |
| `reward.py` | `WEIGHTS`, `team_reward` |
| `policies.py` | `IQL`, `train`, `random_policy`, `greedy_policy`, `make_fixed_policy`, `run_episode`, `episode_metrics`, `evaluate` |
| `__main__.py` | M4 CLI: `final_scenario`, `describe`, `explain_policy`, `main` |

## 12.8 `relief_kitchen/genai/` (M5)

| File | Purpose |
|---|---|
| `__init__.py` | Package marker |
| `messages.py` | `Message` with `line()` and `to_json()` |
| `agents.py` | The role agents, the coordinator, `safe_alternative`, `explain_rejection`, `explain_change`, `ESCALATE`, `Explanation`, `StepLog` |
| `pipeline.py` | `run_agents`: repair timeline + beliefs + order risks + agents per step |
| `llm.py` | Optional Claude rewording: `llm_available`, `rephrase` |
| `__main__.py` | M5 CLI |

## 12.9 `relief_kitchen/evaluation/`

| File | Purpose |
|---|---|
| `__init__.py` | Package marker |
| `metrics.py` | `Served`, `jain`, `compute` |
| `compare.py` | `coordinated`, `fixed_plan`, `m4_table`, `main` (writes `docs/results.md`) |
| `__main__.py` | Runs `compare.main()` |

## 12.10 `relief_kitchen/viz/` (visualiser)

| File | Purpose |
|---|---|
| `__init__.py`, `__main__.py` | Package marker; `python -m relief_kitchen.viz` |
| `app.py` | Window, event loop, key handling, headless screenshots, command-line options |
| `state.py` | `ViewState` and the functions that change it (load, add event, select) |
| `theme.py` | Every design token (ground, card and line colours, the three text greys, the turmeric `ACCENT`, `ERROR`, order and HACCP station colours), the fonts, and the shared drawing helpers (`card`, `pill`, `chip`, `caps`, `text`, lines, discs, hatching). See [11-visualiser.md](11-visualiser.md) §11.1 |
| `widgets.py` | Header (the turmeric pot mark, tabs, stats, plan steps), playback footer, help card, tooltips, meters |
| `page_scenarios.py` | Scenarios page |
| `page_kitchen.py` | Kitchen page |
| `page_delivery.py` | Delivery page |
| `page_overview.py` | Overview page |
| `page_planning.py` | Planning page (M2) |
| `page_uncertainty.py` | Uncertainty page (M3) |
| `fonts/` | IBM Plex Sans / Mono and their licence (`OFL.txt`) |

## 12.11 `tests/`

| File | Purpose |
|---|---|
| `conftest.py` | Adds the repo root to the import path; `SCENARIOS` folder |
| `test_*.py` | One file per area; the full list is in [02-setup-and-commands.md](02-setup-and-commands.md) §2.4 |

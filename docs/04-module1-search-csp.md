# 4. Module 1: Search and Constraint Satisfaction

Module 1 decides **who does what, on which station, by which path, with which vehicle, and when**.
It also decides whether each order can be met, and if not, **why**. Every technique is a standard
AI-course topic (search, CSPs) or basic graph theory, written from scratch.

> **How to explain this in 2 minutes.** "The kitchen is a grid graph and the delivery network is
> a weighted road graph. A* finds paths for one agent, space-time A* with a reservation table
> moves all agents without collisions, and A* on the road graph gives delivery routes that are
> recomputed when a road closes. The allocation is a CSP. Each batch task has a variable whose
> value is (agent, station, start slot), each order has a menu variable and a (vehicle, departure)
> variable, and constraints cover diets, stock, skills, shifts, stations, deadlines, food safety
> and collisions. The solver runs node consistency, AC-3, then backtracking with MRV and forward
> checking. Orders are added most urgent first. If one doesn't fit we diagnose it: first quick
> checks per category, then we drop one category of constraints at a time and see which one lets
> it through."

## 4.1 Code map

| File | Contents |
|---|---|
| `algorithms/grid_search.py` | `astar`, `bfs_distances`, `space_time_astar`, `manhattan`, `reconstruct` |
| `algorithms/mapf.py` | `prioritized_planning`, `plan_with_restarts`, `find_conflicts`, `verify_collision_free` |
| `algorithms/routing.py` | `dijkstra`, `astar_route`, `depot_routes`, `reroute` |
| `algorithms/csp.py` | Generic solver: `solve`, `node_consistency`, `ac3`, `backtrack`, `select_var`, `order_values`, `forward_check` |
| `algorithms/kitchen_csp.py` | The kitchen as a CSP: `build_model`, `order_constraints`, `pair_constraints`, constraint factories `precedence`, `disjoint`, `stock_limit` |
| `algorithms/diagnosis.py` | `diagnose_order`: why an order is infeasible |
| `algorithms/planner.py` | `solve_scenario` (greedy order acceptance), `run_timeline` (re-solve after each event) |
| `support/task_graph.py` | Task DAG per order, topological sort, earliest starts, critical path, batch sizes |
| `support/csp_build.py` | `constraint(...)` helper, `subset` (relax), `violated`, `constraints_by_var`, `CATEGORIES` |
| `support/model_helpers.py` | Transfer (carry) budgets, effective batch size, `solve_model`, `decode`, `phase_key`, `value_order` |
| `support/diagnosis_checks.py` | The direct checks per category and the wording of causes |
| `support/locate.py` | BFS ranking of stations, nearest station, ingredient pick lists |
| `support/motion.py` | Turns the schedule into collision-free motion with hand-offs |
| `support/kitchen_flow.py` | Stock withdrawals over time, batch journeys, station and agent activity |
| `support/extras.py` | `enrich`: motion, pick lists, nearest stations, withdrawals for a result |
| `support/report.py` | The text report |
| `support/records.py` | `CSP`, `Constraint`, `SolveResult`, `Route`, `MAPFResult`, `ScheduledTask`, `Delivery`, `Allocation`, `KitchenModel`, `Cause`, `Diagnosis`, `M1Result` |

## 4.2 The three graphs

| Graph | Nodes and edges | File |
|---|---|---|
| Kitchen grid | Floor cells, 4-connected (up, down, left, right). Station cells are not walkable; each station is used from its **access cell** (the floor cell in front of it). Cells blocked at run time are skipped. | `support/env/kitchen_grid.py` |
| Road network | Places (kitchen, junctions, shelters, hospital), undirected roads weighted by minutes; a road can be closed | `support/env/road_network.py` |
| Task DAG | Per order: batches of ≤ 50 meals, each `fetch → prep → cook → pack`; every pack feeds one `dispatch` node | `support/task_graph.py` |

Two stations that share an access cell cannot be used at the same time (`shared_access_pairs`).
This is the "collision" constraint inside the CSP.

## 4.3 Search on the kitchen grid (`grid_search.py`)

**A\*** (`astar`): graph search with the Manhattan heuristic, which is admissible because each
move costs 1 and there are no diagonals. It uses a priority queue ordered by f = g + h and lazy
deletion (a stale heap entry whose cost exceeds the best known g is skipped). It returns the full
path or `None`.

**BFS** (`bfs_distances`): steps from one cell to every reachable cell. It is used for:

- walking times for carry budgets
- ranking stations by distance (`locate.py`)
- an exact heuristic for space-time A\*

**Space-time A\*** (`space_time_astar`): the state is `(cell, t)`. The actions are the 4 moves or
**wait**, each taking one time step, so g = t. The caller passes `vertex_blocked(cell, t)` and
`edge_blocked(a, b, t)`, the reservations of agents already planned. The path ends at the goal
at some t ≥ `goal_busy_until`. Because every action costs 1, a state's first discovery is optimal,
so states are marked as seen when pushed. Ties prefer moving over waiting.

## 4.4 Multi-agent path finding (`mapf.py`)

**Prioritised planning.** Agents are planned one at a time. Each path is written into a
reservation table, and later agents treat reserved cells and moves as obstacles. Two conflicts are
ruled out:

- **vertex conflict:** two agents in the same cell at the same time
- **edge conflict:** two agents swap cells between t and t+1

Agents that stay put are planned first, so movers route around them. A parked agent blocks its
final cell from its arrival onwards. An agent stops at its goal only once nobody else passes
through it later.

The method is **fast but not complete**: a bad order can block a solvable case
(`test_prioritized_planning_is_not_complete`). `plan_with_restarts` therefore tries the given
order, its reverse, and up to 10 seeded shuffles. `find_conflicts` double-checks the result.

**In the kitchen** (`support/motion.py`), every task gives its agent waypoints:

| Task | Waypoints |
|---|---|
| fetch | walk to the shelf |
| prep / cook / pack | walk to the previous station of the same batch (pick it up), then carry it to the task's station |
| pack (last stage) | then carry the meals to the dispatch door |
| nothing next | walk home (keeps idle agents out of the way) |

At each waypoint time, all agents move together with prioritised planning. If two agents want the
same cell, the later one waits on the nearest free cell. Across all scenarios this gives
**0 collisions and 0 failures**, and every agent is at its station when its work starts
(`test_agents_reach_their_station_before_work_starts`).

## 4.5 Locating ingredients and equipment (`locate.py`)

- `rank_stations(grid, origin, type, ingredient=None)`: one BFS from the origin, then working,
  reachable stations of that type sorted by distance. With an ingredient, only shelves that still
  hold it are kept.
- `nearest_station`: the first of those, with an A\* path.
- `locate_ingredients(grid, origin, needs)`: a pick list. For each ingredient it takes from the
  nearest shelves until the need is covered (measured from the dispatch door). Example from base:
  `O2: rice: 10 kg @ S3, 5 kg @ S1`.

## 4.6 Delivery routing (`routing.py`)

One best-first search ordered by g + h:

- **Dijkstra / uniform-cost search** (`dijkstra`): h = 0.
- **A\*** (`astar_route`): h = straight-line distance × the smallest minutes-per-distance ratio of
  any road. No road is faster than that rate, so h never overestimates (it is admissible), and
  A\* returns the same cost as Dijkstra (`test_astar_matches_dijkstra`).
- Closed roads are skipped, so **rerouting is simply re-running the search**. `reroute(net, old,
  closed)` keeps the old route if it doesn't use the closed road.
- `include_closed=True` ignores closures. Diagnosis uses it to time a trip that is impossible
  right now.
- `depot_routes(net)` gives the route from the kitchen to every place.

Example: after R7 closes in `road_closure.yaml`, the hospital route changes from `depot > J1 > J4 >
hospital` (47 min) to `depot > J1 > J3 > hospital` over R14 (57 min).

## 4.7 The task DAG (`task_graph.py`)

`build_task_graph(order, stages, variants, batch_size, transfer)`:

- Split the meals into the fewest batches of at most `batch_size`, as evenly as possible
  (`batch_sizes`: 100 → 50 + 50, 60 → 30 + 30).
- Each batch gets one node per stage, with edges from `after`.
- All last-stage nodes feed one `dispatch` node.
- The station types of a stage are the union over the order's diet-safe recipes, and its duration
  is the maximum. The graph is therefore valid whichever recipe the CSP picks.
- Each node's duration = **carry-in** (walk to fetch the batch from the previous station) +
  **work** (+ **carry-out** to the door for the last stage).

`topological_order` (Kahn's algorithm), `earliest_starts` (ASAP with unlimited resources) and
`critical_path_minutes` (longest chain to the door) give a lower bound on any schedule. Diagnosis
uses it for the time check.

**Carry budgets** (`model_helpers.transfer_budgets`): for each stage, the worst-case walk is
"agent home → previous station → this station", using BFS distances at **20 s per grid step**
plus **1 minute handling**. The agent and the station are reserved for the whole task, so carrying
is covered by the same constraints. The tests check that every budget covers the real walk.

**Effective batch size** (`effective_batch_size`): the batch size is capped at the largest
*working* stove. When C1 and C2 have failed, O1 (40 meals) is split into 2 × 20 for C3.

## 4.8 The kitchen CSP (`kitchen_csp.py`)

Time is divided into **5-minute slots** (`slot_minutes`). The variables for each order `O` are:

| Variable | Domain | Meaning |
|---|---|---|
| `O.variant` | every recipe id | which menu O gets |
| `O.b<k>.<stage>` | `(agent, station, start slot)` | who does batch k's stage, where, and when |
| `O.dispatch` | `(vehicle, departure slot)` | which vehicle leaves when |

**Why one tuple per task?** Packing agent, station and start into one value keeps every resource
rule **binary**. For example, "two tasks on the same station don't overlap" involves just two
variables, which fits forward checking and AC-3 directly.

Domains are built **start-major** (sorted by start time). The precedence constraint's fast
`revise` relies on this order.

### Constraints, by category

Every constraint has a `category`, a `description` (the sentence used in explanations), and
`meta["orders"]` (the orders it concerns), which is what makes diagnosis possible.

| Category | Constraint | Kind (`meta`) |
|---|---|---|
| dietary | The chosen recipe satisfies the order's diet | `dietary` |
| ingredients | Total use of all chosen menus ≤ total stock (global, valid on partial assignments since use only grows) | `stock` |
| ingredients | The fetch shelf stocks the recipe's main ingredient | `located` |
| equipment | The station works | `working` |
| equipment | Station capacity ≥ batch meals | `capacity` |
| equipment | The station type suits the recipe (overrides) | `station-type` |
| equipment | One batch per station at a time | `occupancy` |
| staff | The agent has the skill | `skill` |
| staff | The task is inside the agent's shift | `shift` |
| staff | An agent does one task at a time | `agent-booking` |
| time | Arrival ≤ deadline | `deadline` |
| transport | An open route to the destination exists | `route` |
| transport | The vehicle carries all the meals | `vehicle-capacity` |
| transport | The vehicle is available | `vehicle-available` |
| transport | A vehicle makes one trip (there and back + 10 min unloading) at a time | `vehicle-booking` |
| safety | Cooked food is served within 150 minutes (cook end → arrival) | `holding` |
| collision | Stations sharing an access cell are not used together | `workspace` |
| priority | A more urgent order leaves first when sharing a vehicle | `priority` |
| structure | Precedence along the DAG; not before the order's release; trip ends within the day | `precedence`, `release`, `horizon` |

`structure` constraints are facts and are never relaxed by the diagnosis.

**Constraint factories** (closures, no class hierarchy):

- `precedence(pred, succ, dur)`: succ starts ≥ pred start + pred duration. Its `revise` does
  bounds propagation, so earliest and latest starts flow through the DAG during AC-3.
- `disjoint(t1, t2, d1, d2, clash, ...)`: if the two values compete for one resource (same agent,
  same station or a shared access cell), their intervals must not overlap. Its `revise` can prune
  only once the other task is down to one value.
- `stock_limit(...)`: the global ingredient constraint.

## 4.9 The CSP solver (`csp.py`)

A `CSP` record is `domains`, `constraints` and `priority` (a static tie-break). A constraint's
`check(assignment)` receives a **partial** assignment and returns True while it cannot decide yet.
One check therefore serves backtracking, forward checking and AC-3.

```text
solve(csp):
    1. node consistency: filter each domain with its unary constraints
    2. AC-3 on binary constraints (custom revise if given; generic revise only if |Di|·|Dj| ≤ 6000)
       - a wiped-out domain → "infeasible", and the culprit constraint is reported
    3. backtracking search:
         pick a variable: (phase key), MRV (fewest values), degree (most neighbours), static priority
         order values: LCV (fewest values ruled out for neighbours) or the problem's own order,
                       with the warm-start hint first
         for each value: consistent? → assign → forward check (prune neighbours, record a trail)
                         → recurse; on failure restore the trail
       - stop with "budget" after node_limit values tried
```

The search edits a working copy of the domains and restores it from a trail. **The CSP passed in
is never modified** (`test_solver_does_not_mutate_the_csp`). The same solver also solves map
colouring in the tests.

**Kitchen-specific knowledge** (`model_helpers.py`):

- `phase_key`: decide menus first, then kitchen tasks, then vehicles (like list scheduling).
- `value_order` replaces LCV, which would be too slow over hundreds of tuples:
  - tasks: earliest start, then the station nearest the work area (BFS ranking), then the
    least-busy agent
  - vehicles: earliest departure, then the smallest vehicle that fits
- `solve_model(model, hints, node_limit=3000, keep=None, pin=None)`: `keep` drops constraints
  (used by diagnosis), and `pin` fixes variables to one value (used by plan repair, M2).
- `decode(model, result)`: slots → minutes, giving `ScheduledTask`s and `Delivery`s (depart,
  arrive, back at the depot).

For `base.yaml` the last solve takes **26 nodes, 0 backtracks, 22,852 values pruned, about 56 ms**.

## 4.10 Order acceptance and the timeline (`planner.py`)

`solve_scenario(sc)`:

1. Sort orders by urgency: priority (higher first), then deadline.
2. For each order, build the CSP for the accepted orders plus this one and solve it, with the
   previous solution as **hints** (a warm start: accepted orders keep their slots unless the
   newcomer forces a change).
3. Solved → accept. Failed or over budget → **reject and diagnose**, then go on with the rest.
4. Decode the best solution and `enrich` it with motion, pick lists, nearest equipment and stock
   withdrawals.

`run_timeline(path)` solves the initial plan, then **re-solves from scratch** after each event
(events accumulate). M2's `run_timeline_repair` is the repair-based version (see
[05-module2-planning.md](05-module2-planning.md)).

## 4.11 Infeasibility diagnosis (`diagnosis.py`, `diagnosis_checks.py`)

**Step 1: direct checks, one per category, without search.** If one fails, the order is
**isolated** (impossible even on its own) and that check is a definite cause.

| Category | Necessary condition checked |
|---|---|
| dietary | Some recipe satisfies the diet |
| ingredients | Some diet-safe recipe fits the stock left after the accepted orders |
| equipment | Every stage of that recipe has a working station big enough |
| staff | Every needed skill has an agent on shift after the order's release |
| transport | An open road reaches the destination and a vehicle is big enough |
| time | release + critical path + fastest drive ≤ deadline |

**Step 2: relax one category at a time.** This runs if every check passes but the CSP still fails.

1. Solve the order **alone**. If that works, the order is in **contention**: it competes with
   accepted orders, so relax next to them. Otherwise it is isolated, so relax it alone.
2. For each category, drop *this order's* constraints of that category (`keep=`) and re-solve.
   Every category whose removal lets the order through is a cause.
3. If no single category helps, report "time: no schedule meets the deadline with the resources left".

Each cause gets a sentence (`relaxed_sentence`). Output of `infeasible.yaml`:

```text
O2 (Stadium Shelter C, 80 meals): transport  - no open road from the kitchen to Stadium Shelter C (closed: R12, R13)
O6 (School Shelter A, 100 meals): time       - deadline 09:00, but the earliest possible arrival is 10:19 (106 min of kitchen work + 33 min drive)
O4 (Temple Shelter B, 50 meals): ingredients - no diet-safe menu can be cooked: Millet khichdi (no shelf holds millet; millet 6.0 kg needed, 0.0 kg left)
O5 (School Shelter A, 60 meals): staff       - everyone who can 'cook' is off shift after the order arrives at 13:30 (Anu until 13:00, Ravi until 13:00)
```

Contention example: in `demand_surge` step 1, O2 (180 meals) fits alone but not next to the
hospital and Shelter B orders, so the causes are equipment + transport + safety.

## 4.12 The kitchen over time (`kitchen_flow.py`)

Pure functions over the schedule, used by the visualiser and the report:

- **Stock withdrawals:** each fetch takes its batch's ingredients from the chosen shelf, then from
  the nearest others. `stock_at(sc, withdrawals, minute)` gives the live kilograms on every shelf.
- **Batch journeys:** collected at a shelf → waits → carried → washed and cut → carried → cooked →
  carried → packed → carried to the door → on a vehicle → delivered. Each leg has a time, a place
  and an agent.
- **Activity:** what a station or an agent is doing at a given minute (for tooltips).

## 4.13 Example: the M1 report for `base.yaml` (shortened)

```text
Delivery routes (A* on the road graph)
District Hospital  depot > J1 > J4 > hospital        47 min
...
Accepted orders (CSP solution)
O1  District Hospital  40   diabetic,soft  Millet khichdi  V3  09:55  10:26  11:30  yes
O2  School Shelter A   100  -              Rice and dal    V1  10:35  11:24  12:30  yes
O3  Temple Shelter B   60   nut_free       Rice and dal    V2  11:15  12:21  13:00  yes

Kitchen schedule
O1.b1.fetch  Meena  S2  08:00  08:20  40  carry-in 7  work 10
O1.b1.prep   Ravi   P2  08:20  08:50  40  carry-in 8  work 20
O1.b1.cook   Anu    C2  08:50  09:30  40  carry-in 8  work 30
O1.b1.pack   R1     K1  09:30  09:55  40  carry-in 10 work 10  to door 3
...
CSP (last solve): 26 nodes, 0 backtracks, 22852 values pruned, 56 ms
Kitchen motion (prioritised planning): 30 multi-agent moves, 299 agent time-steps, collisions: 0, failures: 0
All orders are feasible.
```

## 4.14 Limitations

- Prioritised planning is not complete (restarts make failure unlikely; there are none in the scenarios).
- Order acceptance is greedy by urgency. A rejected order is not retried in a different order.
- 5-minute slots and worst-case carry budgets are conservative, so a real kitchen could be slightly faster.
- The CSP stops at 3000 search nodes. Hitting the limit counts as infeasible.

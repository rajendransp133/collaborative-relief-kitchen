# 5. Module 2: Planning (partial-order planning and plan repair)

Module 2 answers two questions:

- *In what order must the kitchen work happen, and why?* This is the partial-order plan.
- *When something breaks, which part of the plan must change?* This is plan repair.

> **How to explain this in 2 minutes.** "Each stage of the recipe is an operator with
> preconditions and effects: prep needs `fetch_done` and gives `prep_done`. POP starts from Start
> and Finish and repeatedly fixes an open precondition. It reuses a step that achieves it or adds
> a new one, records a causal link, and resolves threats by promotion or demotion. Only orderings
> that a link needs are added, so independent work stays parallel. After a disruption we don't
> throw the plan away. We check the old plan against the new constraints, and the steps that break
> plus everything after them in the causal chain are re-planned. Everything else is pinned. If that
> is impossible we widen the region, and only as a last resort do we re-plan from scratch."

## 5.1 Code map

| File | Contents |
|---|---|
| `planning/partial_order.py` | `Operator`, `Step`, `CausalLink`, `Plan` (`open_preconditions`, `before`, `sorted_steps`) and `pop(init, goal, operators, trace=None)` |
| `planning/kitchen_plan.py` | `build_operators(stages)`, `problem(sc)`, `plan_for(sc, trace=None)` |
| `planning/scheduler.py` | `STEP_DURATION`, `schedule(plan)`: greedy earliest start with one resource per operator type |
| `planning/repair.py` | `broken_steps`, `downstream`, `repair`, `RepairReport`, `run_timeline_repair` |
| `planning/__main__.py` | CLI: plan, schedule, links, orderings, then one repair block per event |
| `viz/page_planning.py` | The Planning page of the visualiser (key `L`) |

## 5.2 The planning problem

One **operator** per scenario stage. A stage `X` with `after: [Y]` has precondition `Y_done`,
add effect `X_done` and no delete effect. `fetch` gets the precondition `ingredients_available`,
so POP has something to link back to the initial state.

| Operator | Preconditions | Adds | Duration |
|---|---|---|---|
| fetch | `ingredients_available` | `fetch_done` | 10 min |
| prep | `fetch_done` | `prep_done` | 20 min |
| cook | `prep_done` | `cook_done` | 30 min |
| pack | `cook_done` | `pack_done` | 10 min |

The initial state is `{ingredients_available}`, the add effect of the dummy step **Start**. The
goal is `{pack_done}`, the precondition of the dummy step **Finish**. A **plan** is a set of steps,
a set of orderings `a < b`, and a list of causal links `producer --[condition]--> consumer`.

## 5.3 The POP algorithm

```text
plan = {Start, Finish}, orderings = {Start < Finish}, links = []
loop:
    agenda = open preconditions (step, condition) not yet supplied by a causal link
    if agenda is empty: return plan
    take the first (consumer, need)
    achiever = an existing step that adds `need` and is not after consumer      # reuse
               otherwise a new step from an operator that adds `need`           # add (Start < S < Finish)
    add causal link achiever --[need]--> consumer and ordering achiever < consumer
    for every other step T that deletes `need` (a threat to the link):
        demote:  consumer < T   if that creates no cycle
        promote: T < achiever   otherwise
```

- **Least commitment:** an ordering is added only when a link or a threat needs it.
- **Threat resolution:** a link `A --[c]--> B` breaks if a step deleting `c` runs between A and B.
  POP moves the threat after B (demotion) or before A (promotion).

**Real trace for `base.yaml`** (`trace=[]`):

| # | Open precondition | Choice | New link |
|---|---|---|---|
| 1 | Finish needs `pack_done` | add `pack_1` | pack_1 → Finish |
| 2 | pack_1 needs `cook_done` | add `cook_2` | cook_2 → pack_1 |
| 3 | cook_2 needs `prep_done` | add `prep_3` | prep_3 → cook_2 |
| 4 | prep_3 needs `fetch_done` | add `fetch_4` | fetch_4 → prep_3 |
| 5 | fetch_4 needs `ingredients_available` | **reuse Start** | Start → fetch_4 |

The result has 6 steps, 5 causal links and 12 orderings. Step numbers count down because POP works
**backwards** from the goal. No step deletes anything, so no threats arise. The promote and demote
code is written and traced, and would fire if, say, `cook` deleted `stove_free`.

## 5.4 Scheduling the plan (`scheduler.py`)

`schedule(plan)` visits steps in topological order (Kahn's algorithm in `Plan.sorted_steps`). Each
step starts at the earliest time that (1) is after every predecessor has finished, and (2) has its
resource free, with one task of each operator type at a time.

| Step | Start | Duration | Finish |
|---|---|---|---|
| fetch_4 | 0 | 10 | 10 |
| prep_3 | 10 | 20 | 30 |
| cook_2 | 30 | 30 | 60 |
| pack_1 | 60 | 10 | 70 |

**Makespan: 70 minutes.** This is the same kitchen chain M1's time check uses; M1 adds carrying on
top. In `infeasible.yaml`, O6 is due at 09:00, 60 minutes after the start, so the 70 minutes of
work alone already miss it.

**How M2 and M1 fit together.** The POP plan is the *logic* every batch follows. M1's CSP makes
the detailed per-order, per-station, per-agent schedule that obeys that logic, through the
precedence constraints of the task DAG. Plan repair (below) therefore works on M1's per-order
schedule, where the same causal chain fetch → prep → cook → pack → dispatch applies.

## 5.5 Plan repair (`repair.py`)

After a disruption, `repair(prev_result, new_scenario)` changes only what broke. It has four
steps, one small function each.

**Step 1: find the broken steps** (`broken_steps`). Build the CSP for the **new** world and check
the **old** solution against it with `violated(...)`. Every broken constraint marks its variables,
and its category and sentence become the reason:

```text
O1.b1.cook   equipment: O1.b1.cook needs a working station      (after stove C2 fails)
O2.dispatch  transport: vehicle carries 180 meals               (after the order grows)
```

An order whose size changed is re-planned as a whole ("order size changed"), because its batches
change.

**Step 2: add what depends on them** (`downstream`). Successors in the order's task graph are added
(the same causal links POP uses): if cooking moves, packing and dispatch must move too. A broken
menu (`.variant`) puts every step of its order in the region, because a new recipe changes
everything.

**Step 3: pin everything else and re-solve.** Every variable outside the region is fixed to its old
value. `solve_model(..., pin=...)` narrows its domain to one value, so the CSP only decides the
affected steps.

- If that has no solution, **widen once**: free every step of the affected orders, still pinning
  all other orders.
- New orders, and orders rejected before, are then added one by one without moving pinned steps.
  An order that doesn't fit is rejected and diagnosed.

**Step 4: fall back to a full replan** (`solve_scenario`) when:
- even the widened repair fails, or
- a **new** order has a **higher priority** than planned work and doesn't fit. Priority beats
  keeping the plan; otherwise an urgent hospital order could be blocked by less urgent pinned work.

**The report** (`RepairReport`) lists:

- `reasons`: each broken variable and why
- `affected`: the steps in the repair region
- `kept`: steps with the same agent, station and time as before
- `changed`: steps that exist in both plans but got a new value
- `added`: steps of new or enlarged orders
- `fallback`: whether the full replan was used
- `kept_share`: kept ÷ (kept + changed)
- `log`: what was tried

`run_timeline_repair(path)` is the repair-based timeline. M5 and the evaluation use it.

## 5.6 Real repair results

| Scenario / event | Broken | Outcome | Kept |
|---|---|---|---|
| road_closure: R7 closes | 0 (rerouted delivery still on time) | local repair | 100% |
| blocked_passage: cells blocked | 0 | local repair | 100% |
| stove_failure: C2 fails | 3 cook steps (one per order) | step region fails → order region works | 43% (10 of 23) |
| stove_failure: C1 fails too | 3 cook steps | both regions fail → **full replan** | 7% |
| combined: C2 fails | 2 cook steps | step region works (6 re-decided, 10 pinned) | 86% |
| combined: urgent O4 arrives | 0 | O4 has higher priority and doesn't fit pinned → **full replan** | 29% |
| staff_shortage: R2 breaks down | R2's task | local repair | 86% (12 of 14) |

CLI output (`--module m2 --scenario configs/scenarios/combined.yaml`):

```text
--- after: Stove C2 fails ---
  1. Old plan checked against the new world: 2 variables break a constraint
       O1.b1.cook         equipment: O1.b1.cook needs a working station
       O3.b2.cook         equipment: O3.b2.cook needs a working station
  2. Repair region (broken steps + their successors): 6 steps
  3. repair (steps): 6 variables re-decided, 10 pinned
  3. reject O2: O2 (School Shelter A, 180 meals): equipment
  => local repair: 12 steps kept, 2 changed, 0 added (86% of the old plan kept)
     accepted: O1, O3   rejected: O2
```

## 5.7 Limitations

- All scenarios share the same four stages, so the abstract POP plan is the same for every
  scenario. Disruptions change M1's per-order schedule, which is what repair works on.
- The operators have no delete effects, so threats never occur in practice (the code handles them).
- The POP scheduler has one resource per operator type, not per station. The real per-station
  schedule is M1's.
- "Kept" counts exact equality of (agent, station, start). A step moved by a single slot counts as
  changed.

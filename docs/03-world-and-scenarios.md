# 3. The world and the scenarios

Every scenario is a YAML file in `configs/scenarios/` describing one relief day: the kitchen,
staff, recipes, roads, vehicles, orders and a list of **events** (disruptions). All modules read
the same file. All numbers on this page come from real runs of the current code.

## 3.1 The records (`support/env/entities.py`, `kitchen_grid.py`, `road_network.py`, `scenario.py`)

Times are **minutes after the scenario start** (0 = 08:00). Quantities are **kilograms**.

| Record | Fields |
|---|---|
| `Agent` | `id`, `kind` (human / robot), `skills` (cook, prep, pack, carry), `home` cell, `shift_start`, `shift_end` |
| `Station` | `id` (S1, P1, C1, K1, D1, …), `type` (storage, prep, stove, packaging, dispatch), `cell`, `access` cell, `max_batch`, `failed`, `stock` (shelves only) |
| `Stage` | One step of the per-batch recipe DAG: `name`, `skill`, `station_type`, `minutes`, `after` |
| `Recipe` | `id`, `name`, `tags` (vegetarian, diabetic, soft, infant), `allergens` (nuts, gluten, …), `per_meal` kg per ingredient, `main_ingredient`, `overrides` (a stage that needs another station or time) |
| `Order` | `id`, `destination`, `meals`, `diet` (tags like `diabetic` or `nut_free`), `deadline`, `priority` (3 = hospital, most urgent), `release` (earliest start) |
| `Vehicle` | `id`, `capacity` (meals), `speed` (multiplier), `available_from` |
| `KitchenGrid` | ASCII `rows`, `width`, `height`, `stations`, `blocked` cells (spills added at run time) |
| `Place` / `Road` / `RoadNetwork` | Places (depot, junction, shelter, hospital, with x, y, label, people); roads (a, b, minutes, open) |
| `Event` | `kind`, `params`, `label` |
| `Scenario` | All of the above plus `start_clock`, `slot_minutes`, `horizon`, `batch_size`, `max_hold` (food safety), `silent` (teams cut off by a communication failure) |

Functions over these records:

- `agent_available(agent, start, end)`: the time window is inside the agent's shift.
- `recipe_satisfies(recipe, diet)`: every needed tag is present, and for every `X_free` tag the
  allergen `X` is absent.
- `recipe_station(recipe, stage)` and `recipe_minutes(recipe, stage)`: the station and duration,
  with recipe overrides applied.
- `clock(sc, minutes)`: minutes after the start as `HH:MM`.
- `total_stock(sc)`: kilograms of each ingredient summed over all shelves.

## 3.2 The YAML format

```yaml
extends: base.yaml               # optional: deep-merge this file over another (lists are replaced)
name: Base relief day
description: One or two sentences.
start: "08:00"                   # day start; times below may be "HH:MM" or minutes
end: "16:00"
slot_minutes: 5                  # CSP time resolution
batch_size: 50                   # max meals per batch
food_safety: {max_hold_minutes: 150}

kitchen:
  map: ["################", "#S.S.S.....K.K.#", ...]   # S shelf, P prep, C stove, K packing, D door, # wall, . floor
  stations:                      # ids are given in reading order: S1, S2, ... C1, C2, ...
    S1: {stock: {rice: 40, lentils: 15}}
    C3: {max_batch: 30}
  access: {}                     # optional override of a station's access cell

agents:
  Anu: {kind: human, skills: [cook, prep], home: [7, 1], shift: ["08:00", "13:00"]}   # shift optional

stages:                          # the per-batch DAG
  - {name: fetch, skill: carry, station: storage, minutes: 10}
  - {name: prep, skill: prep, station: prep, minutes: 20, after: [fetch]}

recipes:
  millet_khichdi: {name: Millet khichdi, tags: [vegetarian, diabetic, soft], per_meal: {millet: 0.12, lentils: 0.05}}

network:
  places: {depot: {kind: depot, xy: [8, 50], label: Kitchen}, hospital: {kind: hospital, xy: [95, 12], people: 40}}
  roads: {R1: [depot, J1, 12], R12: [J2, shelter_c, 20, closed]}   # [from, to, minutes, optional "closed"]

vehicles: {V1: {capacity: 120, speed: 1.0}}

orders:
  - {id: O1, destination: hospital, meals: 40, diet: [diabetic, soft], deadline: "11:30", priority: 3}

events:
  - {kind: fail_station, station: C2, label: "Stove C2 fails"}
```

## 3.3 Event kinds (`apply_event`)

`apply_event(scenario, event)` returns a **new** scenario (a deep copy) and a one-line text. The
input is never changed. Events accumulate over the timeline.

| Kind | Parameters | Effect | What reacts |
|---|---|---|---|
| `close_road` / `open_road` | `road` | Road closed / reopened | M1 reroutes; M3 `road_ok` Bayes update on closing |
| `fail_station` / `repair_station` | `station` | Station failed / repaired | M1/M2 move work; M3 `stove_ok` update when a stove fails |
| `set_stock` | `shelf`, `ingredient`, `kg` | A stock count | M1 substitutes menus; M3 stock check, fact becomes *confirmed* |
| `demand_surge` | `order`, `extra` | Order grows | M1/M2 re-plan the order |
| `add_order` | `order: {...}` | New order | Added (or rejected and explained) |
| `agent_off` | `agent` | Shift ends now | Tasks move to teammates; M5 chef asks for cover |
| `block_cell` | `cell` | A floor cell becomes impassable | MAPF paths go around it |
| `comm_failure` | `role` | A team goes silent | M5 drops that team's messages; the coordinator reports it |

## 3.4 The shared world (`base.yaml`)

Ten scenarios `extends: base.yaml`. `infeasible.yaml` is a complete file of its own.

**Day.** 08:00–16:00, 5-minute CSP slots, batches of at most 50 meals. Cooked food must be served
within **150 minutes** of cooking ending.

**Kitchen floor** (16 × 9):

```text
################      S  storage shelf      P  prep counter
#S.S.S.....K.K.#      C  stove              K  packing table
#..............#      D  dispatch door      #  wall / pillar
#.P.P.....###..#      .  walkable floor
#..............D
#.C.C.C........#      Stations are not walkable: each is used from its access
#......#.......#      cell, the floor cell next to it.
#..............#
################
```

| Station | Details |
|---|---|
| S1 | rice 40 kg, lentils 15 kg |
| S2 | millet 12, wheat 20, vegetables 30 kg |
| S3 | vegetables 20, cashew 3, rice 10, lentils 6 kg |
| C1, C2 | stoves, up to 60 meals per batch |
| C3 | small stove, up to 30 meals |
| P1, P2 | prep counters |
| K1, K2 | packing tables |
| D1 | dispatch door |

**Staff.**

| Agent | Kind | Skills |
|---|---|---|
| Anu | human | cook, prep |
| Ravi | human | cook, prep, pack |
| Meena | human | prep, pack, carry |
| R1 | robot | carry, pack |
| R2 | robot | carry |

**Stages** per batch: fetch 10 min (carry, shelf) → prep 20 (prep counter) → cook 30 (stove) →
pack 10 (packing table).

**Recipes.**

| Recipe | Tags | Allergens | Per meal |
|---|---|---|---|
| Rice and dal | vegetarian | | rice 0.15, lentils 0.05, vegetables 0.05 kg |
| Vegetable pulao with cashew | vegetarian | nuts | rice 0.15, vegetables 0.08, cashew 0.01 |
| Millet khichdi | vegetarian, diabetic, soft | | millet 0.12, lentils 0.05, vegetables 0.05 |
| Roti and sabzi | vegetarian, diabetic | gluten | wheat 0.12, vegetables 0.10 |
| Idli sambar | vegetarian, soft, infant | | rice 0.10, lentils 0.05 |

**Roads.** The places are the kitchen (depot), junctions J1–J5, District Hospital (40 people),
School Shelter A (100), Temple Shelter B (60) and Stadium Shelter C (80). There are 13 roads,
R1–R13, weighted in minutes. Base routes (A\*):

| Destination | Route | Time |
|---|---|---|
| District Hospital | depot > J1 > J4 > hospital | 47 min |
| School Shelter A | depot > J1 > J3 > shelter_a | 49 min |
| Temple Shelter B | depot > J2 > J3 > J5 > shelter_b | 53 min |
| Stadium Shelter C | depot > J2 > shelter_c | 34 min |

**Vehicles.** V1 120 meals ×1.0; V2 250 meals ×0.8 (slower); V3 40 meals ×1.5 (faster).

**Base orders (200 meals).**

| Order | Destination | Meals | Diet | Deadline | Priority |
|---|---|---|---|---|---|
| O1 | District Hospital | 40 | diabetic, soft | 11:30 | 3 |
| O2 | School Shelter A | 100 | none | 12:30 | 2 |
| O3 | Temple Shelter B | 60 | nut-free | 13:00 | 1 |

## 3.5 Summary of all 11 scenarios

| Scenario | Events | Main point | Outcome |
|---|---|---|---|
| `base` | none | The plan itself | All 3 served on time |
| `blocked_passage` | two kitchen cells blocked | MAPF around obstacles | All served, 0 collisions |
| `combined` | +80 people, stove C2 fails, rice re-counted to 8 kg on S1, R7 closes, urgent hospital order | Everything at once (the brief's story) | O2 (180 meals) rejected, with a "135 now + 45 later" proposal; O1, O3 and the urgent O4 served |
| `comm_failure` | radio to logistics lost, then R7 closes | Lost messages | All served; the coordinator reports the silent team |
| `demand_surge` | +80 people, urgent hospital order, stadium order | Priority and diagnosis | Hospital orders first; O2 (180 meals) and O5 rejected |
| `dietary` | none (5 diet-specific orders) | Dietary constraints | All 5 served with diet-safe menus |
| `infeasible` | none (broken from the start) | One rejection per cause | O1 served; 4 rejected: transport, ingredients, staff, time |
| `rice_shortage` | rice on S1, then S3, cut to 6 kg | Substitution | All served; menus switch to millet and roti |
| `road_closure` | R7, then R8, close | Rerouting | All served; two routes change |
| `staff_shortage` | cook Anu leaves, robot R2 breaks down | Unavailable staff | O3 rejected (time); the rest covered |
| `stove_failure` | C2, then C1, fail | Equipment failure | C2 out: all served. C1 out too: O2 rejected (equipment) |

## 3.6 Each scenario in detail

### `base.yaml`: base relief day

The first order of the day; nothing goes wrong. All orders are accepted. The last CSP solve takes
26 nodes and 0 backtracks (about 60 ms), and motion planning reports 0 collisions.

| Order | Menu | Vehicle | Leaves | Arrives | Deadline |
|---|---|---|---|---|---|
| O1 | Millet khichdi (the only diabetic + soft recipe) | V3 | 09:55 | 10:26 | 11:30 |
| O2 | Rice and dal | V1 | 10:35 | 11:24 | 12:30 |
| O3 | Rice and dal (nut-free rules out pulao) | V2 | 11:15 | 12:21 | 13:00 |

O2 is split into 2 × 50 meals and O3 into 2 × 30. Cooking uses C1, C2 and C3, and the hospital
order leaves first. M3 stays at the prior (all beliefs 0.05, analytical risk 0.115).

### `blocked_passage.yaml`: blocked passage

Kitchen cells (2, 6) and then (4, 8) are blocked by a fallen shelf and a spill. The schedule is
unchanged, and the MAPF paths go around the cells (299 → 301 agent time-steps) with 0 collisions.
Plan repair keeps 100% of the plan.

### `combined.yaml`: combined disaster day (the brief's full story)

| Step | Event | Result |
|---|---|---|
| 0 | none | O1, O2, O3 served |
| 1 | Shelter A reports 80 more people (O2: 100 → 180) | O2 no longer fits next to the others: **rejected**. M5 proposes "send 135 of the 180 meals (Rice and dal) by 12:30 and the remaining 45 in the next round" |
| 2 | Stove C2 fails | Local repair: 2 cook steps moved, 12 steps kept (86%) |
| 3 | Rice re-counted: only 8 kg on S1 | Every step still valid (100% kept); rice becomes a confirmed fact |
| 4 | R7 closes | Hospital route becomes R1-R3-R14 (57 min, was 47); plan kept |
| 5 | Urgent order O4: 30 soft meals for the hospital by 12:00 | Higher priority than planned work and does not fit with pins → full replan: O4 accepted; O3 now arrives 11:48 instead of 11:28, and M5 tells Temple Shelter B why |

The whole run is traced in [10-end-to-end-walkthrough.md](10-end-to-end-walkthrough.md).

### `comm_failure.yaml`: communication failure

Step 1: the radio link to logistics is lost. The coordinator broadcasts "logistics team: no
updates received (communication failure) | keep their last known plan; send a runner to confirm".
Step 2: R7 closes. The logistics agent's reroute messages are dropped (2 lost), and the delivery
agent still reports the at-risk orders. All orders are served.

### `demand_surge.yaml`: demand surge

| Step | Event | Result |
|---|---|---|
| 0 | none | Same as base |
| 1 | Shelter A +80 (O2 → 180 meals) | O1 and O3 served. **O2 rejected (contention)**: equipment + transport + safety. Stoves, counters and tables are booked by higher-priority orders, no free vehicle is big enough, and the food would wait more than 150 min |
| 2 | Urgent O4: 60 soft meals for the hospital by 11:15 (priority 3) | **O4 accepted first** (millet khichdi on V1, arrives 11:02); O1 now 11:06, O3 12:51; O2 still rejected |
| 3 | Stadium Shelter C asks for 120 meals by 11:30 | O5 rejected for **time** |

"Contention" means the order could be served alone, but not together with the more urgent
orders already accepted.

### `dietary.yaml`: dietary constraints

| Order | Destination | Meals | Diet | Menu chosen | Why |
|---|---|---|---|---|---|
| O1 | Hospital | 40 | diabetic, soft | Millet khichdi | the only diabetic + soft recipe |
| O5 | Stadium C | 30 | infant | Idli sambar | the only infant recipe |
| O3 | Shelter A | 40 | diabetic | Millet khichdi | roti is also allowed; the CSP picks khichdi |
| O2 | Shelter A | 60 | gluten-free, nut-free | Rice and dal | rules out roti (gluten) and pulao (nuts) |
| O4 | Shelter B | 50 | vegetarian | Rice and dal | |

All five are served on time (O2 six minutes before its deadline).

### `infeasible.yaml`: one rejection per cause

Built so that each problem order fails for a different reason. All causes are in the initial
state: R12 and R13 closed, millet 0 kg, cooks leave at 13:00, an impossible deadline.

| Order | Request | Result | Cause | M5 proposal |
|---|---|---|---|---|
| O1 | 40 diabetic, hospital, by 11:00 | **served** (Roti and sabzi, 10:26) | none | |
| O2 | 80 meals, Stadium C | rejected | **transport**: no open road (closed: R12, R13) | escalate: wait for the road to reopen or arrange an off-road / air drop |
| O4 | 50 diabetic + gluten-free, Shelter B | rejected | **ingredients**: only millet khichdi fits; no millet (6.0 kg needed, 0 left) | escalate: emergency delivery of the missing ingredient |
| O5 | 60 meals, released 13:30 | rejected | **staff**: every cook is off shift after 13:30 | escalate: call in reserve cooks or volunteers |
| O6 | 100 meals, Shelter A, by 09:00 | rejected | **time**: earliest arrival 10:19 (106 min kitchen work + 33 min drive) | send all 100 meals by 12:00 instead (CSP-checked) |

All four are *isolated* (impossible even alone) and found by the direct checks, without search.
M3: supply = 1.0 because M1 rejects O4 for lack of millet, so the analytical risk is 0.816 and the
supply contingency appears.

### `rice_shortage.yaml`: rice shortage

| Step | Event | Result |
|---|---|---|
| 0 | none | O1 millet khichdi; O2 and O3 rice and dal |
| 1 | S1 holds only 6 kg rice (total 16) | All served; **O3 switches to millet khichdi** (still nut-free) |
| 2 | S3 holds only 6 kg rice (total 12) | All served; **O2 switches to roti and sabzi** (arrives 11:46 / due 12:30); O3 back to rice and dal |

M3: a stock count is a fact, not a noisy report. M1 still cooks every order, so P(supply) stays
at 0.05. After step 2, rice is *confirmed* (both shelves re-counted). After step 1 the plan uses all
12 kg of millet, known only from a record, so P(millet enough) = 0.5 and the hospital order is
flagged high risk (0.46).

### `road_closure.yaml`: road closure

The scenario adds road R14 (J3 → hospital, 30 min).

| Step | Event | Result |
|---|---|---|
| 1 | R7 closes | Hospital route → depot > J1 > J3 > hospital via R14 (57 min); O1 arrives 10:33 instead of 10:26 |
| 2 | R8 closes | Shelter A route → depot > J1 > J4 > shelter_a; O2 arrives 11:28 instead of 11:24 |

The kitchen schedule doesn't change, and repair keeps 100% of the plan. M3: P(road) goes 0.05 →
0.486 → 0.945, and the analytical risk goes 0.115 → 0.395 → 0.689.

### `staff_shortage.yaml`: unavailable staff

Step 1: cook Anu is called away. M5 chef: "Anu is unavailable; 3 of their tasks need cover |
proposal: covered by Ravi". This needs a full replan (3 steps kept, 11 changed). O2 now arrives
12:04 instead of 11:24, and O3 no longer fits (**time**: "the 13:00 deadline is too tight once
higher-priority orders are scheduled"). M5 proposes "send 45 of the 60 meals by 13:00 and the
remaining 15 in the next round". Step 2: robot R2 breaks down; "covered by Meena", local repair
(12 kept, 2 changed). O1 and O2 are still served.

### `stove_failure.yaml`: stove failure

| Step | Event | Result |
|---|---|---|
| 1 | C2 fails | All served. Its 3 cook batches move; repair widens to whole orders and keeps 10 of 23 steps |
| 2 | C1 fails too | Only C3 (30 meals max) left: O1 split into 2 × 20, O3 2 × 30. **O2 rejected for equipment (isolated)**. Pinned repair is impossible → full replan |

M3: P(stove) 0.05 → 0.486 → 0.945; analytical risk 0.115 → 0.479 → 0.861. Every order drops
below 0.8 and gets the stove contingencies.

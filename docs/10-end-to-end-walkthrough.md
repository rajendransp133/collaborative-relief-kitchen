# 10. End-to-end walkthrough: `combined.yaml`

This page follows one scenario, the brief's whole story, through every module, showing what
each module receives, what it does and what it prints. All output is real (lightly shortened).

```bash
python -m relief_kitchen.run --scenario configs/scenarios/combined.yaml              # M1
python -m relief_kitchen.run --module m2 --scenario configs/scenarios/combined.yaml  # M2
python -m relief_kitchen.run --module m3 --scenario configs/scenarios/combined.yaml  # M3
python -m relief_kitchen.run --module m5 --scenario configs/scenarios/combined.yaml  # M5 (uses M1–M3)
```

## 10.1 The scenario

`combined.yaml` extends `base.yaml`, adds road R14 (J3 → hospital, 30 min) and scripts five events:

| Step | Event | Brief story |
|---|---|---|
| 0 | none: 200 meals ordered (O1 hospital 40 diabetic+soft, O2 Shelter A 100, O3 Shelter B 60 nut-free) | "An order for 200 meals" |
| 1 | Shelter A reports 80 more people (O2 → 180) | "80 additional people" |
| 2 | Stove C2 fails | "One cooking station stops functioning" |
| 3 | Rice re-counted: only 8 kg on S1 | "The supply of rice becomes insufficient" |
| 4 | Landslide blocks R7 (J4 – hospital) | "A road used by the delivery team is blocked" |
| 5 | Urgent medical order O4: 30 soft meals for the hospital by 12:00 | "A hospital must receive its order first" |

## 10.2 Step 0: the initial plan (M1)

1. `load_scenario` builds the records. The kitchen is parsed from ASCII, and roads become a graph.
2. `depot_routes` (A\*): hospital `depot > J1 > J4 > hospital` 47 min, Shelter A 49 min, Shelter B 53 min.
3. `solve_scenario` adds orders most urgent first: O1 (priority 3), O2 (2), O3 (1). Each addition
   builds the CSP and solves it with node consistency, AC-3 and backtracking, warm-started from
   the previous solution.
4. Result (same as base):

```text
O1  District Hospital  40   diabetic,soft  Millet khichdi  V3  09:55  10:26  11:30  yes
O2  School Shelter A   100  -              Rice and dal    V1  10:35  11:24  12:30  yes
O3  Temple Shelter B   60   nut_free       Rice and dal    V2  11:15  12:21  13:00  yes
Kitchen motion (prioritised planning): 30 multi-agent moves, 299 agent time-steps, collisions: 0
```

- **Why millet khichdi for O1?** The dietary constraint (diabetic + soft) leaves only that recipe.
- **Why no pulao for O3?** It contains nuts and O3 is nut-free.

M2 (POP) prints the recipe chain fetch → prep → cook → pack with a 70-minute makespan. M3 is at
the prior: every belief 0.05, risk 0.115 analytical / 0.190 Monte Carlo, every order P = 0.92.

M5, step 0:

```text
     chef -> coordinator [status/confirmed] cooking plan: 5 cook batches on C1, C2, C3  (M1 CSP)
inventory -> coordinator [status/estimated] stock records: 6 ingredients are known only from records (+-20%)
             | proposal: re-count before cooking  (M3 provenance)
packaging -> coordinator [status/confirmed] packing load: 5 batches to pack, last done by 11:15  (M1 CSP)
```

## 10.3 Step 1: +80 people at Shelter A

**Event:** `demand_surge` changes O2 from 100 to 180 meals.

**M2 repair:**

```text
1. Old plan checked against the new world: 18 variables break a constraint
     O2.dispatch        transport: vehicle carries 180 meals
     O2.variant         order size changed
     ...
3. repair (steps) failed with 18 variables free
3. repair (orders) failed with 18 variables free
3. pinned repair failed -> full replan
=> FULL REPLAN (fallback): 5 steps kept, 9 changed, 0 added (36% of the old plan kept)
   accepted: O1, O3   rejected: O2
```

**M1 diagnosis of O2 (contention):** equipment (stations booked by higher-priority orders) +
transport (every big-enough vehicle busy) + safety (food would wait more than 150 min).

**M5:**

```text
   chef -> coordinator [status/confirmed] cooking plan: 4 cook batches re-planned, 5 steps unchanged  (M2 repair)
logistics -> coordinator [status/confirmed] order O3: V1 leaves 10:35, arrives 11:28 (was V2, 12:21)  (M1 CSP)
coordinator -> all      [replan/confirmed] Shelter A reports 80 more people: full replan: 5 steps kept, 9 changed

EXPLANATION [template] order O2
  affected : School Shelter A: 180 regular meals
  cause    : equipment - ...; transport - ...; safety - ...
  proposal : send 135 of the 180 meals (Rice and dal) by 12:30 and the remaining 45 in the next round
```

The proposal was found by `safe_alternative`, which tried 75% of the meals with the M1 CSP and
found a schedule.

## 10.4 Step 2: stove C2 fails

**M2 repair (local):**

```text
1. Old plan checked against the new world: 2 variables break a constraint
     O1.b1.cook   equipment: O1.b1.cook needs a working station
     O3.b2.cook   equipment: O3.b2.cook needs a working station
2. Repair region (broken steps + their successors): 6 steps
3. repair (steps): 6 variables re-decided, 10 pinned
=> local repair: 12 steps kept, 2 changed, 0 added (86% of the old plan kept)
```

**M3:** `Bayes update stove_ok: 0.050 -> 0.486`. Risk goes 0.115 → 0.479 (analytical) and
0.190 → 0.548 (Monte Carlo). Each order's stove factor becomes `1 − 0.9 × 0.486 = 0.56`, so O1 and
O3 drop to 0.54 and are flagged HIGH RISK.

**M5:**

```text
    chef -> coordinator [alert/confirmed] station C2: C2 is out of order; 2 planned tasks used it
            | proposal: move its batches to working stations
    chef -> coordinator [status/confirmed] cooking plan: 2 cook batches re-planned, 12 steps unchanged  (M2 repair)
delivery -> coordinator [alert/estimated] order O1: P(success) = 0.54 | proposal: Split batch across remaining working stoves
delivery -> coordinator [alert/estimated] order O3: P(success) = 0.54 | proposal: Split batch across remaining working stoves
coordinator -> all      [replan/confirmed] Stove C2 fails: local repair: 12 steps kept, 2 changed, 0 added
```

## 10.5 Step 3: rice re-counted to 8 kg on S1

**M2 repair:** every step is still valid, so 100% of the plan is kept.

**M3:** `Stock count S1 rice: 40 -> 8 kg (a fact, not a guess)`. M1 still cooks every accepted
order, so supply stays at the prior. In the provenance list, rice stays *estimated* because shelf
S3's rice was not re-counted. Only a count on every shelf makes it *confirmed*.

**M5:**

```text
inventory -> coordinator [alert/confirmed] rice on S1: re-counted: 8 kg (record said 40 kg)  (stock count)
coordinator -> all       [replan/confirmed] Rice re-counted: only 8 kg on S1: local repair: 14 steps kept, 0 changed
```

## 10.6 Step 4: road R7 blocked

**M1 routing:** A\* skips R7, and the hospital route becomes `depot > J1 > J3 > hospital` via R14
(57 min instead of 47). O1 still arrives before its deadline, so no step breaks and 100% is kept.

**M3:** `Bayes update road_ok: 0.050 -> 0.486`. Analytical risk is 0.644, and each order is
`0.563 × 0.660 ≈ 0.37`.

**M5:**

```text
logistics -> coordinator [status/confirmed] route to District Hospital: now R1-R3-R14 (57 min, was 47)  (M1 routing (A*))
logistics -> coordinator [status/confirmed] order O1: V3 leaves 09:55, arrives 10:33 (was V3, 10:26)  (M1 CSP)
```

## 10.7 Step 5: urgent medical order O4

**M2 repair:** pinning the old plan leaves no room for O4. O4 has priority 3, higher than O3, so
repair refuses to block it and re-plans by priority:

```text
3. O4 has higher priority than planned work but does not fit -> full replan
=> FULL REPLAN (fallback): 4 steps kept, 10 changed, 5 added (29% of the old plan kept)
   accepted: O1, O4, O3   rejected: O2
```

**M5:**

```text
packaging -> coordinator [status/confirmed] packing load: 4 batches to pack, last done by 10:55
logistics -> coordinator [status/confirmed] order O3: V1 leaves 10:55, arrives 11:48 (was V1, 11:28)
 delivery -> coordinator [alert/estimated] order O4: P(success) = 0.37 | proposal: Split batch across remaining working stoves

EXPLANATION [template] order O3
  affected : Temple Shelter B: 60 nut_free meals
  notice   : Order O3 for Temple Shelter B: 60 nut_free meals: arrives 11:48 instead of 11:28,
             still before the 13:00 deadline. Reason: Urgent medical order: 30 soft meals for the hospital by 12:00.

Communication: 21 messages over 6 steps (5.2 per order).
```

## 10.8 The final result and its evaluation

| | Coordinated | Fixed (morning) plan |
|---|---|---|
| Orders served | O1, O3, O4 (O2 rejected with a checked proposal) | none: every planned delivery breaks (stove, road, size) |
| Completion | 42% of 310 meals | 0% |
| On time | 75% of orders | 0% |
| Diet errors / collisions | 0 / 0 | n/a |
| Plan kept over the day | 70% on average, 2 full replans | n/a |

## 10.9 What each module contributed

| Module | Contribution in this run |
|---|---|
| M1 | Every route (and the reroute around R7), every schedule, every menu choice (diet-safe), the diagnosis of O2, 0 collisions |
| M2 | The recipe logic; repairs that kept 86–100% of the plan for the stove, rice and road events; priority-driven replans for the surge and the urgent order |
| M3 | Stove and road beliefs (0.486 after each first report), risk rising 0.115 → 0.644, per-order probabilities, rice tagged estimated (not confirmed) |
| M4 | Trained separately on the same agents and stations: shows that learned task division beats fixed, greedy and random agents when a stove fails and a cook leaves |
| M5 | 21 short messages, the O2 explanation with a "135 now + 45 later" proposal, the O3 delay notice |

# 9. Evaluation

The evaluation asks the brief's central question: **does the system recover when its original
allocation or plan becomes invalid?** Every scenario is run twice, coordinated and uncoordinated,
and the M4 policy is compared with its baselines. The generated tables are in [results.md](results.md).

> **How to explain this in 2 minutes.** "For each disaster scenario we compare the full system,
> which repairs its plan after every event and communicates, against a team that keeps executing
> the morning plan no matter what. When the world changes, steps of the old plan break: a dead
> stove, a closed road, an absent cook. The fixed team loses those orders and the coordinated team
> re-plans and keeps serving. We measure meals delivered, deadlines met, delay, diet errors,
> fairness across shelters, how much of the plan repair kept, how many messages it took, and
> collisions. For task division, the learned agents are compared with fixed, greedy and random
> agents."

```bash
python -m relief_kitchen.evaluation          # all scenarios + M4 (about 1.5 min), writes docs/results.md
python -m relief_kitchen.evaluation --quick  # skip M4
```

## 9.1 Code map

| File | Contents |
|---|---|
| `evaluation/metrics.py` | `Served` record, `jain`, `compute(sc, served)` |
| `evaluation/compare.py` | `coordinated(path)`, `fixed_plan(results)`, `m4_table(episodes)`, `main` |
| `evaluation/__main__.py` | Runs `compare.main()` |

## 9.2 The two setups

| Setup | After each event |
|---|---|
| **coordinated** | The full system (`genai.pipeline.run_agents`): M2 repair over the M1 CSP, M3 beliefs and order risks, M5 messages and explanations. The final plan is what gets delivered |
| **fixed plan** | The initial plan is executed unchanged in the final world. A delivery is **lost** if any of its steps breaks a constraint of the final world (failed station, absent agent, deadline), if its route uses a closed road, or if the shelves run out before it is cooked (deliveries are taken in departure order). Orders that arrive later are never served |

## 9.3 Metrics (`metrics.py`)

| Metric | Formula |
|---|---|
| completion | valid meals delivered ÷ meals requested (final order book) |
| on time | orders delivered by their deadline ÷ orders |
| avg delay | mean lateness of delivered orders (the CSP never schedules a late delivery, so it is 0) |
| diet errors | delivered orders whose menu breaks the diet (target 0) |
| fairness | Jain's index over destinations, xᵢ = delivered ÷ needed (capped at 1): **J = (Σx)² / (n · Σx²)**. 1 = equal share; 1/n = everything to one place |
| plan kept | mean `kept_share` over the repairs (coordinated only) |
| full replans | events that needed the fallback |
| messages / order | M5 messages over the run ÷ orders (communication overhead) |
| collisions | collisions in the final kitchen motion |

## 9.4 Results: coordinated vs fixed plan

| Scenario | Coordinated completion | Fixed completion | Coordinated on time | Fixed on time | Fairness (coord / fixed) | Plan kept | Full replans | Msgs/order |
|---|---|---|---|---|---|---|---|---|
| Base relief day | 100% | 100% | 100% | 100% | 1.00 / 1.00 | 100% | 0 | 1.0 |
| Blocked passage | 100% | 100% | 100% | 100% | 1.00 / 1.00 | 100% | 0 | 1.7 |
| Combined disaster day | **42%** | 0% | 75% | 0% | 0.67 / 0.00 | 70% | 2 | 5.2 |
| Communication failure | **100%** | 80% | 100% | 67% | 1.00 / 0.67 | 100% | 0 | 3.0 |
| Demand surge | 35% | **43%** | 60% | 60% | 0.50 / 0.65 | 50% | 2 | 2.8 |
| Dietary constraints | 100% | 100% | 100% | 100% | 1.00 / 1.00 | 100% | 0 | 0.6 |
| Infeasible orders | 12% | 12% | 20% | 20% | 0.25 / 0.25 | 100% | 0 | 0.8 |
| Rice shortage | **100%** | 50% | 100% | 67% | 1.00 / 0.67 | 52% | 0 | 5.0 |
| Road closure | **100%** | 30% | 100% | 33% | 1.00 / 0.33 | 100% | 0 | 4.0 |
| Staff shortage | **70%** | 0% | 67% | 0% | 0.67 / 0.00 | 54% | 1 | 3.3 |
| Stove failure | **50%** | 0% | 67% | 0% | 0.67 / 0.00 | 25% | 1 | 5.3 |

Diet errors are 0 and collisions are 0 in every row. Average delay is 0 everywhere, because the CSP
never schedules a late delivery; lateness shows up as rejected orders instead.

**What the numbers say**

- **Coordinated ≥ fixed in 10 of 11 scenarios.** Where only the world changes, the fixed plan loses
  orders and the coordinated system keeps them.
- **Repair keeps most of the plan when it can**: 100% after road closures and blocked cells, 86%
  for a single stove failure in `combined`. It falls back to a full replan only when it must.
- **Infeasible orders:** both setups serve only O1. The other orders are impossible today, and M5
  explains each with its cause and an alternative (O6: all 100 meals by 12:00).
- **The exception is demand surge.** The fixed plan delivers more meals (43% vs 35%) because it
  keeps serving the original 100 meals to Shelter A. The coordinated system treats the enlarged
  180-meal order as one order. It doesn't fit, so it is rejected, and the urgent hospital orders
  get the capacity. Both reach 60% on time. M5 proposes "send 135 now, 45 later", but the proposal is
  not executed automatically. Executing checked partial-delivery proposals is the natural next step.

## 9.5 Results: M4 learned task division vs baselines

See [07-module4-marl.md](07-module4-marl.md) §7.7. In short: IQL has the **highest team reward**
in normal (87.3) and disrupted (72.0) episodes. It makes far fewer duplicate claims than greedy
(6 vs 35 per disrupted episode), while fixed allocation collapses when a cook leaves (0% on time).

## 9.6 Brief scenario → file

| The brief asks for | Scenario file |
|---|---|
| sudden increase in demand, urgent medical orders | `demand_surge.yaml`, `combined.yaml` |
| ingredient shortages | `rice_shortage.yaml`, `infeasible.yaml` |
| equipment failures | `stove_failure.yaml` |
| unavailable staff | `staff_shortage.yaml`, M4 disrupted episodes |
| blocked passages | `blocked_passage.yaml` |
| road closures | `road_closure.yaml` |
| dietary restrictions | `dietary.yaml` |
| communication failures | `comm_failure.yaml` |
| everything at once | `combined.yaml` |
| coordinated vs uncoordinated agents | this page (fixed plan) and M4 (random, greedy, fixed agents) |

## 9.7 Brief metrics → where measured

| Brief metric | Measured as |
|---|---|
| meal-completion rate | completion |
| deadline satisfaction | on time |
| average delivery time / delay | avg delay (here and in M4) |
| resource utilisation, agent idle time | M4 "idle while work" |
| workload balance | M4 workload CV |
| dietary-constraint violations | diet errors |
| collision rate | collisions |
| replanning efficiency | plan kept, full replans |
| communication overhead | messages / order |
| fairness of relief distribution | Jain's index |

Not measured: food wastage as a separate number. Cooked food is never held past 150 minutes (a
hard safety constraint), so no planned meal expires.

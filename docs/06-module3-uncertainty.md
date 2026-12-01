# 6. Module 3: Reasoning under uncertainty

Module 3 tracks **how sure we are** that stoves, roads and stock will hold, updates that with
**Bayes' rule** when reports arrive, estimates the **risk** of the plan and the **success
probability of each order**, suggests **contingencies**, and labels every fact as **confirmed,
estimated or forecast**.

> **How to explain this in 2 minutes.** "We keep three probabilities: a stove is down, a road is
> blocked, stock is short. They start at 5%. A report like 'stove C2 failed' might be a false
> alarm, so we apply Bayes with a 90% detection rate and a 5% false-alarm rate. One report takes the
> belief to about 49%, a second to about 95%. A stock count is a fact, so we don't Bayes it; we ask
> M1 whether the orders can still be cooked. For each order we multiply: the chance its ingredients
> are really there (old records count as ±20%) × the chance its stove holds × the chance its road
> holds. Anything under 80% gets a backup plan. We also tag every fact: seen today, from an old
> record, or a prediction."

## 6.1 Code map

| File | Contents |
|---|---|
| `uncertainty/belief.py` | `Belief` (the probabilities), sensor model `P_OBS_GIVEN_FAIL = 0.90`, `P_OBS_GIVEN_OK = 0.05`, `observe_disruption`, `observe_normal` |
| `uncertainty/risk.py` | `STEP_RISK` (stage → variable, weight), `estimate_risk` (analytical), `monte_carlo_risk` (sampling) |
| `uncertainty/contingency.py` | `THRESHOLD = 0.4`, `CONTINGENCIES` table, `suggest_contingency` |
| `uncertainty/timeline.py` | `observed_disruptions`, `stock_changes`, `stock_check`, `belief_timeline` (belief and risk at every step) |
| `uncertainty/order_risk.py` | `provenance`, `order_success`, `p_stock_enough`, `demand_forecast`, `confirmed_ingredients` |
| `uncertainty/__main__.py` | The CLI |
| `viz/page_uncertainty.py` | The Uncertainty page of the visualiser (key `U`) |

## 6.2 The belief

| Variable | Meaning (stored value = P(disrupted)) | Prior |
|---|---|---|
| `stove_ok` | a stove is disrupted | 0.05 |
| `road_ok` | a delivery road is disrupted | 0.05 |
| `supply_ok` | ingredient stock is short | 0.05 (set by the stock check, not Bayes) |

The names end in `_ok` for historical reasons; the number is the probability of disruption.

## 6.3 Bayesian update

Sensor model: `P(report | disrupted) = 0.90`, `P(report | ok) = 0.05` (false alarm).

```text
                         0.90 · p
P(disrupted | report) = ─────────────────────────────
                         0.90 · p + 0.05 · (1 − p)
```

Worked example (`stove_failure.yaml`):

- C2 fails: `0.90 × 0.05 / (0.90 × 0.05 + 0.05 × 0.95) = 0.045 / 0.0925 = 0.486`
- C1 fails as well: `0.90 × 0.486 / (0.90 × 0.486 + 0.05 × 0.514) = 0.945`

`observe_normal` is the matching "all fine" update (0.10 / 0.95). It is implemented but no
scenario uses it.

## 6.4 From events to observations (`timeline.py`)

`observed_disruptions(prev, sc)` compares two consecutive scenario states:

| Change | Observation |
|---|---|
| a stove that worked is now failed | `stove_ok` report → Bayes update |
| a road that was open is now closed | `road_ok` report → Bayes update |

**Stock is different.** A stock count is a fact, so it is not treated as a 90%-reliable report.
`stock_check(result, prev)` asks M1 instead:

| M1 at this step | `supply_ok` |
|---|---|
| some order is rejected with the `ingredients` cause | **1.0** |
| every order can still be cooked | the prior, 0.05 |

`belief_timeline(results, n=500, seed=0)` walks the M1 results (initial plan, then one per event).
At every step it records the probabilities, the Bayes updates (variable, prior, posterior), the
stock check, both risk values and the contingencies. Because it compares scenarios, disruptions
added live in the visualiser are picked up too.

## 6.5 Plan risk (`risk.py`)

| Stage | Depends on | Weight (how often a disruption breaks the stage) |
|---|---|---|
| fetch | `supply_ok` | 0.8 |
| prep | none | 0 |
| cook | `stove_ok` | 0.9 |
| pack | none | 0 |
| deliver | `road_ok` | 0.7 |

**Analytical risk:** `risk = 1 − Π (1 − wᵢ · pᵢ)` (stages assumed independent).
At the prior: `1 − 0.96 · 0.955 · 0.965 = 0.115`. After C2 fails: `0.479`.

**Monte Carlo risk:** sample 500 worlds, each variable disrupted with probability p. A world
fails if any stage depends on a disrupted variable. The seed is fixed (`random.Random(0)`).

*Why Monte Carlo reads higher:* the sampler ignores the weights. It estimates "≥ 1 resource
disrupted" (exactly 0.143 at the prior), while the formula estimates "≥ 1 stage actually fails"
(0.115). There is also sampling noise (about ±0.016), and seed 0 gives 0.190 at the prior.

## 6.6 Contingencies (`contingency.py`)

At P ≥ **0.40**:

| Variable | Backup actions |
|---|---|
| `stove_ok` | Split batches across the working stoves; notify the supervisor and delay the affected order |
| `road_ok` | Alternate route (re-run routing); dispatch earlier; use the faster vehicle V3 if capacity allows |
| `supply_ok` | Flag the shortage for emergency resupply; serve part now and the rest after resupply |

These mirror what M1 actually does: the CSP moves batches off a failed stove, and A\* finds the
alternate route.

## 6.7 Order success probability (`order_risk.py`)

```text
P(order succeeds) = Π P(enough of each ingredient) × P(stove holds) × P(road holds)

P(enough)  confirmed count:   1 if need ≤ stock, else 0
           estimated record:  true stock ~ Uniform[0.8, 1.2] × record
                              ⇒ P = (1.2 − need/record) / 0.4, clipped to [0, 1]
P(stove) = 1 − 0.9 × P(stove disrupted)     (weights from risk.py)
P(road)  = 1 − 0.7 × P(road disrupted)      (only if the route uses roads)
```

- The need is the total over **all** accepted orders, because they share the shelves.
- Each factor is printed with its reason, e.g. `millet enough 0.50  plan needs 12.0 kg, 12 kg
  (estimated record +-20%)`.
- An order below **0.8** is flagged HIGH RISK and gets the contingency of its weakest factor.

Example (`rice_shortage.yaml`, step 1): the plan uses all 12 kg of millet, known only from a
record, so P(millet enough) = 0.5 and the hospital order drops to **0.46**, with the supply
contingencies. Example (`stove_failure.yaml`, step 1): stove factor `1 − 0.9 × 0.486 = 0.56`, so
every order drops to about 0.54.

## 6.8 Provenance (`provenance`)

| Tag | Meaning | Example |
|---|---|---|
| `confirmed` | Observed today | "rice: 12 kg (re-counted today)"; "M1 cannot cook O4 from the stock left" |
| `estimated` | A record nobody re-counted | "millet: 12 kg (inventory record)" |
| `forecast` | A prediction of future demand | "Shelter A: about 99 meals needed, P(ordered meals are enough) = 0.53" |

An ingredient becomes `confirmed` only when **every** shelf holding it has been re-counted by a
`set_stock` event (`confirmed_ingredients`). Otherwise the total still includes an old record. In
`rice_shortage` rice is estimated, estimated, then confirmed.

## 6.9 Demand forecast (`demand_forecast`)

Shelters report approximate head counts. For each place with people, the true count is sampled
from Uniform[0.8, 1.2] × reported (500 seeded samples). This gives the **expected meals needed**
and **P(the meals already ordered are enough)**. Stadium Shelter C has 80 people and no order, so
P = 0.00: a request is probably coming. A shelter ordered exactly to its head count has P ≈ 0.5.

## 6.10 Results for every scenario

| Scenario | Step | P(stove) | P(road) | P(supply) | MC | Analytical |
|---|---|---|---|---|---|---|
| base, dietary, blocked_passage | 0 | 0.050 | 0.050 | 0.050 | 0.190 | 0.115 |
| infeasible | 0 | 0.050 | 0.050 | **1.000** | 1.000 | 0.816 |
| stove_failure | 1 C2 | **0.486** | 0.050 | 0.050 | 0.548 | 0.479 |
| | 2 C1 | **0.945** | 0.050 | 0.050 | 0.956 | 0.861 |
| road_closure | 1 R7 | 0.050 | **0.486** | 0.050 | 0.548 | 0.395 |
| | 2 R8 | 0.050 | **0.945** | 0.050 | 0.946 | 0.689 |
| rice_shortage | 1, 2 | 0.050 | 0.050 | 0.050 (M1 still cooks all) | 0.190 | 0.115 |
| combined | 2 C2 | 0.486 | 0.050 | 0.050 | 0.548 | 0.479 |
| | 4 R7 | 0.486 | **0.486** | 0.050 | 0.740 | 0.644 |

The stove rise is the largest (weight 0.9) and the road rise smaller (0.7): this is the weights at
work. In `combined` step 4, each order's probability is `0.563 (stove) × 0.660 (road) ≈ 0.37`.

## 6.11 Limitations

- Failures already in the scenario file are not observations. `infeasible.yaml` starts with two
  closed roads, so `road_ok` stays at the prior.
- Supply is all-or-nothing in the belief (1.0 or the prior). The per-order probability handles
  thin margins.
- Two stove failures update one shared `stove_ok` variable, not one per stove.
- Monte Carlo ignores the weights (see 6.5).
- Not built: Beta–Bernoulli equipment models and a Bayesian network for travel times.
- M3's CLI uses M1's `run_timeline` (full re-solve at each step), while M5 and the evaluation use
  the repair timeline. Stove and road beliefs are identical in both, because they depend only on
  the scenario changes. `supply_ok` can differ when the two timelines reject an order for different
  causes. In `combined`, the repair timeline blames O2's rejection on ingredients from step 3,
  while the full re-solve blames equipment.

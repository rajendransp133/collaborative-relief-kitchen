# 7. Module 4: Cooperative multi-agent reinforcement learning

Module 4 answers: *how should the agents divide the work, and switch tasks when things change,
without being told?* Each agent learns its own policy with **independent Q-learning (IQL)** from
one **shared team reward**. The learned policy is compared with the brief's baselines: fixed
allocation, greedy task selection and independent (random) agents.

> **How to explain this in 2 minutes.** "Every 10 minutes each free agent chooses: take a stage
> (fetch, prep, cook, pack or deliver), help a teammate, or wait. The action mask offers only what
> is possible right now (right skill, a ready batch, a free station), so unsafe moves are never
> learned. Everyone gets the same reward: points for progress and on-time deliveries (more for the
> hospital), penalties for missed deadlines, for two agents grabbing the same batch, and for idling
> while work waits. Each agent keeps a table of Q-values per situation and action and learns which
> choice pays off. In half the training episodes a stove fails and a cook leaves. After training,
> the agents collide on tasks far less than greedy agents and keep working when a cook leaves,
> unlike a fixed allocation."

## 7.1 Code map

| File | Contents |
|---|---|
| `marl/env.py` | The world: `Batch`, `Task`, `World`, `make_world`, `ready`, `station_free`, `helpable`, `observe`, `mask`, `step`, `done`, disruption |
| `marl/reward.py` | `WEIGHTS`, `team_reward(events)` |
| `marl/policies.py` | `IQL` (Q-tables, ε-greedy, update), `train`, baselines (`random_policy`, `greedy_policy`, `make_fixed_policy`), `run_episode`, `episode_metrics`, `evaluate` |
| `marl/__main__.py` | CLI: describes the world, trains, prints the comparison table and what was learned |

## 7.2 The environment (a small Dec-POMDP)

| Part | Definition |
|---|---|
| Time | 1 tick = 10 minutes; at most 48 ticks |
| Work | Each order → batches of 50 meals; each batch runs **fetch → prep → cook → pack → deliver** (M2's chain plus the drive) |
| Work units | fetch 1, prep 2, cook 3 (+1 with probability 0.3: uncertain cooking time), pack 1, deliver 2 |
| Resources | Shelves, prep counters, working stoves, packing tables (from the kitchen) and vehicles. A stage starts only if one is free |
| Agents | The scenario's agents and skills (carry is used for fetch and deliver) |
| Actions | `take_fetch`, `take_prep`, `take_cook`, `take_pack`, `take_deliver`, `help`, `wait` |
| Mask | `take_X` needs the skill, a ready batch and a free station; `help` needs a running kitchen task the agent is skilled for (with more than 1 unit left); `wait` is always allowed |
| Simultaneous moves | All free agents choose at once and execute in random order. If two take the last ready batch, the second wastes the tick (a **duplicate**) |
| Help | A helper joins the task, and each worker does 1 unit per tick, so two workers go twice as fast |
| Disruption | In a disrupted episode, at tick 4 a stove fails (if more cook tasks are running than stoves, the last loses its progress) and the first cook leaves (their task continues with any helpers, or is abandoned) |

**Observation (local):** `(ready-and-startable batches per stage, capped at 2) + can-help flag +
disrupted flag`. That is at most 3⁵ × 2 × 2 = 972 states per agent, small enough for a table.

The default order book is the end state of `demand_surge.yaml`: 5 orders, 12 batches, only two
cooks. That is tight enough for coordination to matter.

## 7.3 The team reward (`reward.py`)

| Event | Weight | Brief criterion |
|---|---|---|
| `stage_done` | +1 | meal completion |
| `delivered_on_time` | +5 × priority | timely delivery, support for high-priority recipients |
| `missed_deadline` | −2 × priority | missed deadlines |
| `duplicate` | −1 | duplicated actions |
| `idle_with_work` | −0.2 | idle resources |

Every agent receives the same reward, so helping a teammate pays as much as doing the work.
Dietary correctness and collisions are guaranteed by M1 (diet-safe menus, MAPF paths), so the
reward doesn't need to teach them.

## 7.4 Independent Q-learning (`policies.py`)

```text
one table per agent: Q[agent][observation][action]
choose: random allowed action with probability ε, else the allowed action with the highest Q
at the agent's next decision (k ticks later, reward R collected meanwhile, discounted):
    Q[s][a] ← Q[s][a] + α · (R + γ^k · max over allowed a' of Q[s'][a'] − Q[s][a])
```

- α = 0.1, γ = 0.95; ε decays linearly from 1.0 to 0.05 over the first 70% of episodes.
- **Semi-Markov update:** an agent busy for several ticks makes no decisions, and the reward of
  those ticks is credited to the decision that started the task. Long tasks like cooking are
  therefore not undervalued.
- Training alternates normal and disrupted episodes; everything is seeded and reproducible
  (`test_training_is_reproducible_and_beats_random`).
- "Independent" means each agent treats its teammates as part of the environment, so coordination
  comes only through the shared reward. It is the simplest method in the brief's list.

## 7.5 Baselines

| Baseline | Rule |
|---|---|
| fixed | At the start, bind each agent to the stage it can do that has the fewest agents so far; never switch |
| greedy | Take the stage holding the most urgent ready batch (priority, then deadline), else help, else wait; agents don't look at each other |
| random | Any allowed action (independent, uncoordinated) |

## 7.6 Metrics per episode

| Metric | Definition |
|---|---|
| orders on time | delivered by the deadline ÷ orders |
| avg delay | mean minutes past the deadline (undelivered orders count until the episode end) |
| idle while work | agent-ticks spent waiting while a useful action existed ÷ all agent-ticks |
| duplicates | duplicate claims per episode |
| workload CV | coefficient of variation (std ÷ mean) of busy ticks across present agents |
| team reward | the sum of `team_reward` over the episode |

## 7.7 Results (2000 training episodes, mean of 50 evaluation episodes)

| policy | setting | on time | avg delay | idle | duplicates | workload CV | team reward |
|---|---|---|---|---|---|---|---|
| IQL (learned) | normal | 60% | 33 | 14% | 3.8 | 0.25 | 87.3 |
| IQL (learned) | disrupted | 40% | 91 | 6% | 6.1 | 0.40 | **72.0** |
| greedy | normal | 60% | 23 | 0% | 22.1 | 0.23 | 74.0 |
| greedy | disrupted | 40% | 92 | 0% | 35.3 | 0.46 | 44.4 |
| fixed | normal | 42% | 72 | 27% | 0.0 | 0.46 | 71.7 |
| fixed | disrupted | 0% | 244 | 42% | 0.0 | 0.96 | −24.0 |
| random | normal | 38% | 63 | 22% | 9.8 | 0.29 | 61.3 |
| random | disrupted | 18% | 133 | 16% | 9.3 | 0.51 | 30.5 |

How to read it:

- **fixed** collapses when a cook leaves, because nobody else is allowed to cook.
- **greedy** is fast in quiet episodes but wastes many ticks on duplicates (22–35 per episode).
- **IQL** has the **highest team reward** in both settings, with far fewer duplicates than greedy.
  In quiet episodes greedy still has a slightly lower average delay.
- Numbers vary a little with the number of training episodes (`--episodes`).

The CLI also prints **what each agent learned**, for example
`R1: when ready: fetch x2+, prep -> take_fetch (Q 26.1) over wait (Q 17.0)`. The robots learn to
fetch, the cooks to keep cooking, and prep-skilled humans fill the gaps.

## 7.8 Limitations

- The world is abstract: M4 learns *who takes which stage*. Exact stations, minutes and paths stay
  with M1, which the action mask stands in for.
- Only tabular IQL; VDN, QMIX and MAPPO are not built.
- The learned policy is evaluated in its own environment and is not plugged back into M1's schedule.

# 13. Viva questions, limitations and glossary

## 13.1 Likely questions and answers

### General

**Q: What does the system do, in one sentence?**
It plans, repairs and explains a relief kitchen's day (who cooks what, where, when, and which
vehicle delivers it), keeps working when demand grows or equipment, stock, roads, staff or radios
fail, and says why any order can't be served.

**Q: Why not just use an LLM for everything?**
The brief requires decisions to come from search, CSP, planning, uncertainty and RL. An LLM can't
guarantee diet safety, stock limits or collision-free paths. Here every decision is made by an
algorithm with a checkable reason, and the LLM (optional) only rewords the final notice.

**Q: How do the modules connect?**
M1 builds and solves the plan. M2 repairs it after each event using M1's CSP. M3 compares
consecutive scenarios and M1 results to update beliefs and order probabilities. M5 reads the
outputs of M1–M3 and turns them into messages and explanations. M4 learns task division in its own
environment built from the same scenario. The evaluation runs the whole pipeline on every scenario.

### M1: search and CSP

**Q: Why is the Manhattan distance admissible for grid A\*?**
Moves are 4-connected and each costs 1, so no path can be shorter than the Manhattan distance.

**Q: Why is the road heuristic admissible?**
h = straight-line distance × the fastest minutes-per-distance rate of any road. No route can beat
that rate, so h never overestimates. The test checks that A\* returns Dijkstra's cost.

**Q: How do you avoid collisions between agents?**
Prioritised planning: agents are planned one by one with space-time A\* over (cell, time) states,
and each path reserves its cells and moves. Vertex conflicts (same cell, same time) and edge
conflicts (swaps) are forbidden. It is not complete, so we retry with other agent orders. We get 0
collisions in every scenario.

**Q: What are your CSP variables and why tuples?**
`O.variant` (menu), `O.b<k>.<stage>` = (agent, station, start slot), `O.dispatch` = (vehicle,
departure). Bundling agent, station and time into one value keeps every resource constraint binary
(two tasks on the same stove don't overlap), which forward checking and AC-3 handle directly.

**Q: Which CSP techniques do you use?**
Node consistency, AC-3 (with a bounds `revise` for precedence), backtracking with MRV, degree
tie-break, forward checking, and LCV on generic problems. For the kitchen the value order is
earliest start, then nearest station, then least-busy agent, because LCV over hundreds of values is
too slow. There are also warm-start hints and a 3000-node budget.

**Q: How do you find out *why* an order is infeasible?**
First, one quick necessary-condition check per category (diet, ingredients, equipment, staff,
transport, time). If one fails, the order is impossible on its own. Otherwise we drop one category
of this order's constraints at a time and re-solve. Every category whose removal makes it fit is a
cause. If it fits alone but not with others, it's "contention".

**Q: How is food safety modelled?**
A constraint: cooked food must arrive within 150 minutes of cooking ending (`holding`, category
safety).

**Q: How do you make sure diets are never violated?**
The dietary constraint is unary, so node consistency removes unsafe recipes before search. Every
alternative M5 proposes is re-solved with the same constraint in place. The evaluation counts diet
errors, and there are 0.

### M2: planning

**Q: What makes your plan "partial-order"?**
POP adds an ordering only when a causal link or a threat requires it (least commitment), so
independent steps stay unordered and can run in parallel.

**Q: What is a threat, and how is it resolved?**
A step that deletes condition c, placed between the producer and consumer of a link carrying c.
It is resolved by demotion (move it after the consumer) or promotion (move it before the producer).

**Q: How does plan repair decide what to change?**
It checks the old solution against the new world's constraints (`violated`). Broken variables and
their successors in the task graph form the repair region, and everything else is pinned to its old
value. If that fails, the region widens to the whole affected orders, then falls back to a full
replan. A new higher-priority order that doesn't fit also triggers a full replan.

**Q: How do you measure repair quality?**
The share of steps kept (same agent, station, time), the steps changed and added, and whether the
fallback was used. For example, 86% kept after a stove failure in `combined`.

### M3: uncertainty

**Q: Show the Bayes update.**
P(disrupted | report) = 0.9p / (0.9p + 0.05(1 − p)). From 0.05 it becomes 0.486, and a second
report makes it 0.945.

**Q: Why don't you apply Bayes to stock counts?**
A count is an observed fact, not a noisy report, and one inventory check shouldn't count as several
independent pieces of evidence. We tag it *confirmed* and ask M1 whether the orders can still be cooked.

**Q: How is P(order succeeds) computed?**
P(each ingredient enough) × P(stove holds) × P(road holds). An estimated record is ±20%
(uniform), so P = (1.2 − need/record)/0.4. Stove and road use 1 − weight × P(disrupted).

**Q: Why is Monte Carlo risk higher than analytical?**
The sampler counts any disrupted resource as a failure (ignoring the weights), and 500 samples are
noisy. The analytical formula multiplies by the weights.

**Q: Confirmed vs estimated vs forecast?**
Confirmed means observed today (a re-count, an M1 ingredient rejection). Estimated means an old
record. Forecast means predicted demand from approximate head counts.

### M4: MARL

**Q: What is the state, action and reward?**
State: ready batches per stage (capped at 2), a can-help flag and a disrupted flag. Actions: take
one of 5 stages, help, wait (masked to what is possible). Reward, shared: +1 per stage, +5 ×
priority on time, −2 × priority missed, −1 duplicate, −0.2 idle while work waits.

**Q: Why independent Q-learning?**
It is the simplest cooperative method in the brief's list. The state space is small (≤ 972 per
agent), so a table converges and can be inspected. Coordination comes from the shared reward.

**Q: How do you handle multi-tick tasks?**
A semi-Markov update: the reward collected while the agent works is credited to the decision that
started the task, discounted by γ^k.

**Q: Does learning beat the baselines?**
It gets the highest team reward in normal and disrupted episodes. It makes far fewer duplicate
claims than greedy (6 vs 35 per disrupted episode), and unlike fixed allocation it keeps working
when a cook leaves.

### M5: GenAI

**Q: How are the agents grounded?**
Each role function reads only module outputs and names the source module in every message. The
coordinator's alternatives are re-checked with the M1 CSP before being proposed.

**Q: How do you keep messages concise?**
One fact per message, and roles only speak when something in their area changed since the
previous step. An unchanged step produces no messages (tested).

**Q: What happens on a communication failure?**
That team's messages are dropped and counted, and the coordinator broadcasts once that the team is
silent: keep their last known plan and send a runner.

**Q: Where is the "generative" part?**
The agents generate structured messages and natural-language explanations from module outputs.
With an API key, Claude rewords each notice for recipients, keeping all facts. Without one, the
template wording is used.

### Evaluation

**Q: What does "uncoordinated" mean in your evaluation?**
The morning plan executed unchanged: any delivery whose step breaks in the changed world, whose
route uses a closed road, or whose ingredients run out is lost. In M4, "independent" agents act
randomly, and greedy agents don't look at each other.

**Q: Where does your system lose?**
In demand surge, on meal count (35% vs 43%). The enlarged order is rejected as a whole in favour
of the urgent hospital orders, and the checked "135 now + 45 later" proposal isn't executed
automatically.

**Q: How is fairness measured?**
Jain's index over destinations of delivered ÷ needed: J = (Σx)² / (n Σx²), where 1 is perfectly even.

### Visualiser

**Q: Why does the visualiser use so little colour?**
Colour is kept for meaning. One hue (turmeric) marks "now", the selection and what changed. Red
means a problem. Muted colours tell orders apart, and the station tiles keep standard HACCP kitchen
colours. With everything else grey, a failed stove or a rejected order is the first thing you see.

**Q: Why turmeric?**
It is taken from the subject, the dal and khichdi the kitchen cooks, rather than a generic console
blue. It is dark enough (5.4:1 on white) to be used for text as well as for marks.

**Q: Is it accessible?**
Every text grey passes 4.5:1 contrast. Meaning is never carried by colour alone: failed stations
are hatched and struck through, rejected orders say "rejected", and the belief bars print their value.

## 13.2 Limitations, all in one place

| Area | Limitation |
|---|---|
| M1 | Prioritised planning is not complete (restarts mitigate it). Order acceptance is greedy by urgency. Slots and carry budgets are conservative. The CSP stops at 3000 nodes |
| M2 | The abstract POP plan is the same for every scenario, and repair works on M1's schedule. No delete effects, so threats never fire in practice. "Kept" requires exact equality |
| M3 | Initial-state failures aren't observations. Supply is all-or-nothing in the belief. One shared variable per resource type. Monte Carlo ignores the weights. No Beta–Bernoulli models or travel-time Bayesian network |
| M4 | Abstract world. Tabular IQL only (no VDN, QMIX or MAPPO). The policy isn't plugged into M1 or M5 |
| M5 | Rule-based agents. Proposals aren't executed automatically. The road alert is global |
| Evaluation | No separate food-waste metric (holding time is a hard constraint). Ablations are not run. The test suite is slow (minutes) |

## 13.3 Glossary

| Term | Meaning |
|---|---|
| A\* | Best-first search ordered by g (cost so far) + h (estimate to the goal); optimal with an admissible h |
| Admissible heuristic | Never overestimates the true remaining cost |
| BFS | Breadth-first search; on unit-cost grids it gives exact step distances |
| Space-time A\* | A\* over (cell, time) states, with waiting allowed, avoiding reserved cells and moves |
| MAPF | Multi-agent path finding: paths for several agents without collisions |
| Prioritised planning | MAPF method: plan agents one by one, each avoiding the earlier agents' reservations |
| Dijkstra / UCS | Uniform-cost search: A\* with h = 0 |
| CSP | Constraint satisfaction problem: variables, domains, constraints |
| Node consistency | Removing values that break unary constraints |
| AC-3 | Arc consistency: removing values with no support in a neighbouring variable |
| MRV | Minimum remaining values: pick the variable with the fewest values left |
| LCV | Least constraining value: try the value that rules out the fewest neighbour values |
| Forward checking | After assigning, removing conflicting values from neighbours' domains |
| Isolated / contention | Infeasible on its own / infeasible only together with already-accepted orders |
| POP | Partial-order planning: a plan with only the necessary orderings |
| Causal link | `A --[c]--> B`: step A produces condition c that step B needs |
| Threat | A step that could delete c between A and B |
| Promotion / demotion | Ordering a threat before the producer / after the consumer |
| Makespan | Time from the first start to the last finish |
| Plan repair | Changing only the broken part of an existing plan |
| Pinning | Fixing a CSP variable to its old value during repair |
| Prior / posterior | Belief before / after an observation |
| Sensor model | P(report \| state): here 0.90 detection, 0.05 false alarm |
| Monte Carlo | Estimating a probability by random sampling |
| Provenance | Where a fact comes from: confirmed, estimated or forecast |
| Dec-POMDP | Decentralised partially observable MDP: the formal model of cooperative agents with local views |
| Q-learning | Learning action values Q(s, a) from rewards with the update Q ← Q + α(target − Q) |
| IQL | Independent Q-learning: each agent learns its own Q-table |
| ε-greedy | Explore randomly with probability ε, otherwise take the best known action |
| Action mask | The set of actions allowed in the current state |
| Semi-Markov update | A Q-update over a variable number of ticks, discounted by γ^k |
| Jain's index | Fairness measure (Σx)² / (n Σx²) |
| Workload CV | Coefficient of variation (std ÷ mean) of agents' busy time |

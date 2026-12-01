# 8. Module 5: Generative-AI role agents

Module 5 answers: *who needs to know what, and why did the plan change?* Six role agents (chef,
inventory, packaging, logistics, delivery and a coordinator) turn the outputs of M1–M4 into short
structured messages. When an order cannot be completed as requested, they write an explanation
with the **cause**, the **affected recipients** and a **safe alternative**.

> **How to explain this in 2 minutes.** "The agents don't invent decisions. Each one watches the
> module outputs for its area (the plan, routes, stock, risk) and speaks only when something
> changed, which keeps messages short. The coordinator merges them, notices conflicts and lost
> communication, announces the plan repair, and explains every rejected or changed order. The
> alternative it offers, like 'send 135 meals now and 45 later' or 'deliver by 12:00 instead', is
> re-checked by the CSP first, so it always respects the diet. If you set an API key, an LLM only
> rewords the final notice for the recipients. It never decides anything."

## 8.1 Code map

| File | Contents |
|---|---|
| `genai/messages.py` | `Message(sender, to, type, fact, status, detail, proposal, source)`, `line()`, `to_json()` |
| `genai/agents.py` | `chef`, `inventory`, `packaging`, `logistics`, `delivery`, `coordinator`, `safe_alternative`, `explain_rejection`, `explain_change`, `ESCALATE`, `Explanation`, `StepLog` |
| `genai/pipeline.py` | `run_agents(path)`: repair timeline (M1 + M2) + beliefs and order risks (M3) + agents, at every step |
| `genai/llm.py` | Optional rewording: `llm_available`, `rephrase` |
| `genai/__main__.py` | CLI (`--json` for JSON lines) |

## 8.2 The message format

One fact per message, with its provenance tag (M3) and the module it came from:

```text
inventory -> coordinator [proposal/confirmed] order O3: menu Rice and dal no longer fits the stock
            | proposal: substitute Millet khichdi (meets diet: nut_free)  (M1 CSP)
```

| Field | Values |
|---|---|
| `sender` / `to` | chef, inventory, packaging, logistics, delivery, coordinator, all |
| `type` | status, alert, request, proposal, replan |
| `fact` | what it is about: "station C2", "order O3", "route to District Hospital" |
| `status` | confirmed, estimated, forecast |
| `detail`, `proposal` | short text |
| `source` | the module the fact came from: "M1 CSP", "M2 repair", "M3 order risk", "M1 routing (A*)", "stock count", "message bus" |

## 8.3 The role agents

Each role function receives the previous and the current step and **only reports changes**. An
unchanged step produces no messages (`test_no_messages_when_nothing_changes`).

| Role | Reads | Example messages |
|---|---|---|
| **chef** | failed stations, absent agents, M2 repair report | `station C2: C2 is out of order; 2 planned tasks used it` · `agent Anu: Anu is unavailable; 3 of their tasks need cover \| proposal: covered by Ravi` (a **request** for help) · `cooking plan: 2 cook batches re-planned, 12 steps unchanged` |
| **inventory** | stock counts, M1 menu choices, M3 provenance | `rice on S1: re-counted: 8 kg (record said 40 kg)` · menu **substitution** proposals · `stock records: 6 ingredients are known only from records (+-20%) \| proposal: re-count before cooking` |
| **packaging** | packing tasks | `packing load: 4 batches to pack, last done by 10:55` |
| **logistics** | M1 routes and deliveries | `route to District Hospital: now R1-R3-R14 (57 min, was 47)` · `order O1: V3 leaves 09:55, arrives 10:33 (was V3, 10:26)` |
| **delivery** | M3 order success probabilities | `order O4: P(success) = 0.37 \| proposal: Split batch across remaining working stoves` |
| **coordinator** | all of the above | replan notices, urgent-order alerts, lost-team alerts, explanations |

## 8.4 The coordinator

1. **Communication failure:** messages from teams in `scenario.silent` are dropped and counted. The
   first time a team goes silent, it broadcasts `logistics team: no updates received
   (communication failure) | proposal: keep their last known plan; send a runner to confirm`.
2. **Replan notice:** for each event, `local repair` or `full replan`, with the steps kept, changed
   and added (from M2's `RepairReport`).
3. **Conflicts:** an alert when a high-priority (hospital) order newly cannot be served.
4. **Explanations** for every order that is newly rejected (or whose size changed), and for every
   accepted order whose menu changed or that now arrives at least 10 minutes later.

## 8.5 Explanations and safe alternatives

For a rejected order (`explain_rejection`):

- **affected:** destination, meals and diet, e.g. `Temple Shelter B: 50 diabetic, gluten_free meals`
- **cause:** M1's diagnosis categories and sentences
- **proposal** (`safe_alternative`): the first option the **M1 CSP can actually schedule**, with
  the order's diet constraint still in place:
  1. part of the meals (75%, 50%, 25%) by the deadline, the rest in the next round
  2. all meals 1, 2, 3 or 4 hours later
  3. otherwise an escalation matched to the main cause (`ESCALATE`):

| Main cause | Escalation |
|---|---|
| ingredients | request an emergency delivery of the missing ingredient |
| equipment | request a mobile stove or a neighbouring kitchen |
| staff | call in reserve cooks or volunteers |
| time | ask the recipient to accept a later delivery |
| transport | wait for the road to reopen or arrange an off-road / air drop |

For a changed order (`explain_change`): "menu changed from X to Y (still <diet>)" and/or "arrives
HH:MM instead of HH:MM, still before the deadline", with the event as the reason.

Real examples:

```text
EXPLANATION [template] order O2                                     (combined.yaml, step 1)
  affected : School Shelter A: 180 regular meals
  cause    : equipment - stoves, counters or packing tables are fully booked by higher-priority orders;
             transport - every vehicle big enough is busy ...; safety - food would wait more than 150 min ...
  proposal : send 135 of the 180 meals (Rice and dal) by 12:30 and the remaining 45 in the next round

EXPLANATION [template] order O6                                     (infeasible.yaml)
  affected : School Shelter A: 100 regular meals
  cause    : time - deadline 09:00, but the earliest possible arrival is 10:19 (106 min of kitchen work + 33 min drive)
  proposal : send all 100 meals (Rice and dal) by 12:00 instead

EXPLANATION [template] order O3                                     (combined.yaml, step 5)
  affected : Temple Shelter B: 60 nut_free meals
  notice   : Order O3 for Temple Shelter B: 60 nut_free meals: arrives 11:48 instead of 11:28,
             still before the 13:00 deadline. Reason: Urgent medical order: 30 soft meals for the hospital by 12:00.
```

Each explanation also has a **notice**: one paragraph for the recipients combining the parts above.

## 8.6 The optional LLM (`llm.py`)

- Used only when `ANTHROPIC_API_KEY` is set **and** `pip install anthropic` has been run.
- `rephrase(text)` asks Claude (`claude-opus-5-5`, low effort, with server-side refusal fallback)
  to reword the notice in 2–3 calm sentences, **keeping every number, name, time and diet, and
  adding no facts**.
- If the reply is a refusal or empty, or anything fails (network, API), the template text is used.
- Each explanation is labelled `[template]` or `[LLM]`.
- The project runs fully offline and gives the same output every time. No decision depends on the LLM.

## 8.7 Communication overhead

The CLI ends with `Communication: N messages over S steps (X per order)`. The evaluation reports
messages per order for every scenario (1.0 for `base`, about 5 for `combined` and `stove_failure`).

## 8.8 Limitations

- The agents are rule-based templates, not free LLM agents. This is deliberate: every message
  traces back to a module output, which is what the brief asks for.
- A proposed partial delivery is **not executed automatically**. It has been checked as feasible
  but stays a proposal, which is why `demand_surge` delivers fewer meals than the fixed plan in the
  evaluation.
- A road disruption raises one global belief, so the delivery agent flags every order that uses
  roads.
- M4's learned policy is not one of the M5 inputs. M5 uses the M1/M2 schedule.

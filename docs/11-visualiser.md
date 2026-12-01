# 11. The visualiser

A Pygame app that shows M1, M2 and M3 over the same plan. Text is set in IBM Plex Sans and IBM
Plex Mono, both shipped in `relief_kitchen/viz/fonts/` under the SIL Open Font License.
Everything is drawn on a 1440 × 860 logical canvas and scaled to the window. The window is
resizable, and `F11` toggles fullscreen.

```bash
python -m relief_kitchen.viz                                                   # opens road_closure.yaml
python -m relief_kitchen.viz --scenario configs/scenarios/base.yaml
python -m relief_kitchen.viz --scenario configs/scenarios/stove_failure.yaml --page uncertainty
python -m relief_kitchen.run --scenario configs/scenarios/road_closure.yaml --gui
```

M4, M5 and the evaluation are text-only (see [02-setup-and-commands.md](02-setup-and-commands.md)).

## 11.1 Pages

| Page (key) | Shows |
|---|---|
| **Scenarios** (`C`) | One row per scenario file: name, scripted disruptions, orders and meals. Click a row (or press `1`–`9`) to load and solve it |
| **Kitchen** (`K`) | The floor plan as one plain surface, with zones named in grey (Storage, Packing, Out, Prep, Cooking) rather than painted; only the station tiles carry their HACCP colour. Agents walk collision-free paths, and food batches are coloured squares (I ingredients, P prepped, C cooked, K packed). A busy station shows its order's colour and a progress bar; a failed station is hatched red. Right side: **Kitchen now** (what each station is doing), **Batches** (where each batch is, stage pips, ETA at the door, with a red "+N min" if later than the initial plan) and a **Stock** tab (kg left per shelf) |
| **Delivery** (`V`) | Road network with closures (dashed), A\* routes in each order's colour and vehicles moving. Deliveries card (arrival, vehicle, due time, or why not delivered) and Vehicles card (each vehicle's busy share as a turmeric meter) |
| **Overview** (`O`) | Small maps, the CSP schedule as a Gantt chart (lighter ends = carrying in/out), and the orders. The turmeric line and tag mark the current time. A changed menu is highlighted in turmeric ("Millet khichdi, was Rice and dal"). A selected rejected order shows its diagnosis, "Cannot be met on its own" (isolated) or "Does not fit next to more urgent orders" (contention), with its categories |
| **Planning** (`L`) | M2: the POP graph (steps and causal links), its schedule (pale station-coloured bars, with a thin black line at the makespan) and the trace "How POP built it". Hover a step for preconditions, effects, times and links |
| **Uncertainty** (`U`) | M3: belief bars with the 0.40 threshold (turmeric, red once above it); belief over the plan steps (line chart: Stove in turmeric, Road in black, Supply in grey); the Bayes formula filled in with this step's numbers; stock counts with M1's verdict; Monte Carlo and analytical risk with "was …"; the per-stage risk table; contingencies |

**PLAN step bar.** Under the tabs: step 0 is the initial plan and each later step is one event.
`Tab` / `N` / `P` or a click moves between steps. `R` (close a random road) and `F` (fail a random
stove) add a new step live and re-solve; M3 picks these up too.

**Hover** any station, agent, batch, place, road, vehicle, schedule bar, plan step, POP trace row or
belief row for details.

**Pinning (Kitchen page).** Click a station, agent or batch to pin its details at the top right.
- A station shows its schedule, and tasks moved there after a disruption are tagged ("moved from C2").
- A prep counter, stove or packing table has a **Mark … as failed at HH:MM** button that fails it
  now and re-solves.
- Click again or press × to unpin.

**Header and footer.** The header shows the mark (a turmeric cooking pot), the title, the scenario,
the clock, the CSP statistics as plain grey text split by thin rules, and one button per plan step
(the active one near-black). The footer has play/pause, the time slider, speed buttons (1×–16×) and **Reset day**.

**Design rules** (all colours and type are defined in `viz/theme.py`):

- **One hue.** Turmeric `#9A5B05`, the colour of the dal and khichdi the kitchen cooks. It marks
  "now" (the Gantt cursor), the selection, belief and vehicle meters, and anything that changed.
  It passes 5.4:1 on white, so it also works as text.
- **Red means a problem**: a failed station, a rejected order, a belief above threshold.
- **Order colours are identity, not status**: muted and well separated, with no red (red means a
  problem) and no ochre (ochre would read as the accent).
- **HACCP colours appear only on the station tiles**: brown stores, green prep, warm red stoves,
  yellow packing. The floor itself is one plain surface; zones are named, not painted.
- **Quiet chrome**: a neutral ground, white cards with a 1px border and an 8px radius, no shadows,
  sentence-case labels (no tracked capitals), plain-text header stats, and a near-black active
  plan step. Text greys all pass 4.5:1.
- **Type**: IBM Plex Sans for words, and IBM Plex Mono only for ids, clocks and times.

### What changed in the restyle, and why

The visualiser was restyled for a simpler, more minimal look. The layout, pages, keys and
behaviour are unchanged. The changes, with the rule behind each:

| Before | After | Why |
|---|---|---|
| Blue accent on selection and "now" | Turmeric `#9A5B05` | One hue, taken from the food the kitchen cooks rather than a generic console blue; still passes 5.4:1 on white |
| Eight bright order colours, one of them red | Muted identity colours, no red or ochre | Red is kept for problems; no colour competes with the accent |
| Floor painted in five zone tints, every cell a white tile | One plain floor; zones named, not painted | The floor reads as one space; colour stays on the stations and agents |
| Small tracked capital labels (PLAN, STORAGE, BATCH…) | Sentence-case grey labels | Tracked capitals read as decoration and are harder to scan |
| Header stats in grey mono boxes | Plain text with thin dividers | They are information, not controls |
| 12px card corners, rounded plan pills | 8px cards, 6px plan buttons | One tight radius family |
| Saturated full-colour bars on the planning schedule | Pale station tints with a thin edge and ink labels | One strong colour per chart at most |
| Makespan line in red | Thin black line | The makespan is a fact, not a problem |
| Belief lines in red, blue and brown | Turmeric, black and grey | Fewer hues; red stays for "above threshold" |
| Vehicle meters in green | Turmeric | Green is a status colour; a busy share is data |
| Black square logo | A turmeric cooking pot | The product's own mark |

### Changing the look

Every colour, font and shared drawing helper lives in `relief_kitchen/viz/theme.py`:

- `PAPER` (ground), `SURFACE` (cards), `HAIRLINE`/`DIVIDER` (lines), and `INK`, `SUBTLE`, `MUTED`,
  `FAINT` (text greys, each at least 4.5:1 on white).
- `ACCENT` (the one hue), `ERROR` (problems), `OK` (good status).
- `ORDER_COLORS` (order identity), and `STATION_STYLE`/`STATION_BUSY` (HACCP station tiles).
- `card()` (8px radius), `pill()` (plan-step buttons), `chip()` (header stats) and `caps()` (the
  small sentence-case label; its name is historical).

Changing a token there restyles every page. Page files only choose which token to use.

## 11.2 Keys

| Key | Action |
|---|---|
| `C` / `K` / `V` / `O` / `L` / `U` | Scenarios / Kitchen / Delivery / Overview / Planning / Uncertainty |
| `SPACE` | Play / pause |
| `←` / `→` | Move time (or click the time bar) |
| `↑` / `↓` | Faster / slower |
| `HOME` | Back to the start of the day |
| `TAB` or `N` / `P` | Next / previous plan step |
| `1`–`9` | Load scenario 1–9 in alphabetical order (the last two, `staff_shortage` and `stove_failure`, are loaded by clicking their row) |
| `R` | Close a random road and re-solve |
| `F` | Fail a random stove and re-solve |
| `D` | Select the next order |
| `S` | Save a screenshot `relief_<page>_<step>.png` |
| `F11` | Fullscreen |
| `H` | List of keys |
| `Q` / `ESC` | Quit |

## 11.3 Headless screenshots

`--screenshot` renders one frame to a PNG and exits (no window needed). The images in `docs/img/`
were made this way.

```bash
python -m relief_kitchen.viz --scenario configs/scenarios/base.yaml --page kitchen --at 09:10 \
    --pin station:C2 --screenshot kitchen.png
python -m relief_kitchen.viz --scenario configs/scenarios/infeasible.yaml --page overview --select O4 \
    --screenshot infeasible.png
```

| Option | Meaning | Default |
|---|---|---|
| `--page` | `scenarios`, `kitchen`, `delivery`, `overview`, `planning`, `uncertainty` | `scenarios` |
| `--at HH:MM` | Clock time | `09:20` |
| `--step N` | Plan step (0 = initial; negative counts from the end) | `-1` |
| `--select O2` | Select an order | none |
| `--pin` | `station:C2`, `agent:Anu` or `batch:O1:1` | none |
| `--tab` | Kitchen list: `batches` or `stock` | `batches` |
| `--hover x,y` | Show the tooltip at this logical point | none |
| `--scale` | Resolution multiplier | `2.0` |

## 11.4 Screenshots

| Kitchen | Delivery |
|---|---|
| ![Kitchen page](img/kitchen.png) | ![Delivery page](img/delivery.png) |

| Overview: infeasible orders | Overview: demand surge |
|---|---|
| ![Infeasible](img/infeasible.png) | ![Demand surge](img/demand_surge.png) |

| Planning (M2) | Uncertainty (M3) |
|---|---|
| ![Planning](img/planning.png) | ![Uncertainty](img/uncertainty.png) |

## 11.5 How it is built

One `ViewState` record (`viz/state.py`) holds everything. Plain functions update it
(`handle_event`, `tick`) or read it to draw a page. Each page is its own module (`page_*.py`).
Scenarios are solved in the background when loaded or after `R` / `F` ("Solving" shows briefly).
The visualiser uses M1's `run_timeline`, not the repair timeline.

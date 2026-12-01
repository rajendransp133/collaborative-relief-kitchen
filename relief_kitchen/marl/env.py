"""Module M4 - a small cooperative task-division world (the MARL environment).

What it models (one tick = 10 minutes):
  * Orders from a scenario are split into batches of 50 meals. Every batch goes through the M2
    chain fetch -> prep -> cook -> pack -> deliver; a stage can start only after the previous one.
  * Each stage needs an agent with the right skill (from the scenario) and a free station:
    shelves, prep counters, working stoves, packing tables, vehicles.
  * Every free agent picks one action per tick:
        take_<stage>  start the most urgent batch that is ready for that stage
        help          join a running kitchen task it has the skill for (2 workers = twice as fast)
        wait          do nothing
    The action mask only offers actions that are possible right now (skill + ready batch + free
    station), so the agents never learn unsafe or impossible moves; they learn *who takes what, when*.
  * Agents decide at the same time, so two agents can grab the last ready batch: the second one
    wastes the tick (a "duplicate").
  * Uncertainty (M3): cooking takes 3 ticks, sometimes 4. A disrupted episode loses a stove and
    an agent at tick DISRUPT_AT.

`step()` returns a list of events; `reward.team_reward(events)` turns them into one shared reward.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

STAGES = ("fetch", "prep", "cook", "pack", "deliver")
SKILL = {"fetch": "carry", "prep": "prep", "cook": "cook", "pack": "pack", "deliver": "carry"}
WORK = {"fetch": 1, "prep": 2, "cook": 3, "pack": 1, "deliver": 2}  # work units (ticks for one agent)
STATION = {"fetch": "storage", "prep": "prep", "cook": "stove", "pack": "packaging"}
ACTIONS = tuple(f"take_{s}" for s in STAGES) + ("help", "wait")
TICK_MINUTES = 10
MAX_TICKS = 48
DISRUPT_AT = 4
SLOW_COOK = 0.3  # P(a cook takes one extra tick)


@dataclass
class Batch:
    order: str
    priority: int
    deadline: int  # tick
    done: int = 0  # stages finished (5 = delivered)
    running: bool = False


@dataclass
class Task:
    batch: Batch
    stage: str
    left: int
    workers: list[str] = field(default_factory=list)


@dataclass
class World:
    agents: list[str]
    skills: dict[str, set[str]]
    batches: list[Batch]
    capacity: dict[str, int]
    disrupt: bool = False
    t: int = 0
    tasks: list[Task] = field(default_factory=list)
    off: set[str] = field(default_factory=set)
    busy: dict[str, Task] = field(default_factory=dict)
    delivered: dict[str, int] = field(default_factory=dict)  # order -> tick its last batch arrived
    missed: set[str] = field(default_factory=set)
    work_ticks: dict[str, int] = field(default_factory=dict)
    idle_ticks: int = 0  # agent-ticks spent waiting while work was possible
    duplicates: int = 0


def make_world(sc, disrupt: bool = False, batch_size: int = 50) -> World:
    """Build the world from a scenario's agents, stations, vehicles and orders."""
    batches = [Batch(o.id, o.priority, o.deadline // TICK_MINUTES)
               for o in sc.orders for _ in range(max(1, math.ceil(o.meals / batch_size)))]
    stations = sc.kitchen.stations.values()
    capacity = {s: sum(1 for st in stations if st.type == STATION[s] and not st.failed) for s in STATION}
    capacity["deliver"] = len(sc.vehicles)
    agents = list(sc.agents)
    return World(agents, {a: set(sc.agents[a].skills) for a in agents}, batches, capacity, disrupt,
                 work_ticks={a: 0 for a in agents})


def free_agents(w: World) -> list[str]:
    return [a for a in w.agents if a not in w.off and a not in w.busy]


def ready(w: World, stage: str) -> list[Batch]:
    """Batches whose previous stages are done and that nobody is working on, most urgent first."""
    i = STAGES.index(stage)
    out = [b for b in w.batches if b.done == i and not b.running]
    return sorted(out, key=lambda b: (-b.priority, b.deadline))


def station_free(w: World, stage: str) -> bool:
    return sum(1 for t in w.tasks if t.stage == stage) < w.capacity[stage]


def helpable(w: World, agent: str) -> list[Task]:
    return [t for t in w.tasks if t.stage != "deliver" and SKILL[t.stage] in w.skills[agent] and t.left > 1]


def observe(w: World, agent: str) -> tuple:
    """Local observation: ready-and-startable batches per stage (capped at 2), can-help flag, disrupted flag."""
    counts = tuple(min(2, len(ready(w, s))) if station_free(w, s) else 0 for s in STAGES)
    return counts + (int(bool(helpable(w, agent))), int(w.disrupt and w.t >= DISRUPT_AT))


def mask(w: World, agent: str) -> list[int]:
    """Indices of ACTIONS this agent may choose now."""
    ok = [i for i, s in enumerate(STAGES)
          if SKILL[s] in w.skills[agent] and station_free(w, s) and ready(w, s)]
    if helpable(w, agent):
        ok.append(ACTIONS.index("help"))
    return ok + [ACTIONS.index("wait")]


def done(w: World) -> bool:
    return all(b.done == len(STAGES) for b in w.batches) or w.t >= MAX_TICKS


def step(w: World, actions: dict[str, int], rng: random.Random) -> list[tuple[str, float]]:
    """Advance one tick. `actions` maps every free agent to an action index. Returns the events."""
    events: list[tuple[str, float]] = []
    if w.disrupt and w.t == DISRUPT_AT:
        _disrupt(w, events)
    order = list(actions)
    rng.shuffle(order)  # simultaneous moves: who gets there first is random
    for a in order:
        could_work = len(mask(w, a)) > 1
        name = ACTIONS[actions[a]]
        if name.startswith("take_"):
            stage = name[5:]
            batch = ready(w, stage)[0] if ready(w, stage) and station_free(w, stage) else None
            if batch is None:  # a teammate took it first
                w.duplicates += 1
                events.append(("duplicate", 1))
                continue
            batch.running = True
            left = WORK[stage] + (1 if stage == "cook" and rng.random() < SLOW_COOK else 0)
            task = Task(batch, stage, left, [a])
            w.tasks.append(task)
            w.busy[a] = task
        elif name == "help" and helpable(w, a):
            task = max(helpable(w, a), key=lambda t: t.left)
            task.workers.append(a)
            w.busy[a] = task
        elif could_work:
            w.idle_ticks += 1
            events.append(("idle_with_work", 1))
    for task in list(w.tasks):  # progress: every worker does one unit per tick
        task.left -= len(task.workers)
        for a in task.workers:
            w.work_ticks[a] += 1
        if task.left <= 0:
            _finish(w, task, events)
    w.t += 1
    for b in w.batches:  # an order passes its deadline undelivered
        if w.t > b.deadline and b.order not in w.delivered and b.order not in w.missed:
            w.missed.add(b.order)
            events.append(("missed_deadline", b.priority))
    return events


def _finish(w: World, task: Task, events) -> None:
    w.tasks.remove(task)
    for a in task.workers:
        w.busy.pop(a, None)
    b = task.batch
    b.done += 1
    b.running = False
    events.append(("stage_done", 1))
    if b.done == len(STAGES) and all(x.done == len(STAGES) for x in w.batches if x.order == b.order):
        w.delivered[b.order] = w.t + 1
        if w.t + 1 <= b.deadline:
            events.append(("delivered_on_time", b.priority))


def _disrupt(w: World, events) -> None:
    """A stove fails (its batch goes back to 'ready', work lost) and one cook leaves."""
    w.capacity["cook"] = max(1, w.capacity["cook"] - 1)
    cooking = [t for t in w.tasks if t.stage == "cook"]
    if len(cooking) > w.capacity["cook"]:
        lost = cooking[-1]
        w.tasks.remove(lost)
        lost.batch.running = False
        for a in lost.workers:
            w.busy.pop(a, None)
    leaver = next((a for a in w.agents if "cook" in w.skills[a]), w.agents[0])
    w.off.add(leaver)
    task = w.busy.pop(leaver, None)
    if task:
        task.workers.remove(leaver)
        if not task.workers:
            w.tasks.remove(task)
            task.batch.running = False
    events.append(("disruption", 0))

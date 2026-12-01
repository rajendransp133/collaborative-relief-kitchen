"""Module M4 - the policies: independent Q-learning (learned) and three baselines.

Independent Q-learning (IQL), one Q-table per agent:
    Q[obs][action] <- Q + alpha * (R + gamma^k * max_a' Q[obs'][a'] - Q)
  * obs is the agent's local observation (`env.observe`), and the max only ranges over allowed actions.
  * An agent busy on a task for several ticks makes no decisions. The team reward R collected
    since its last decision is credited to that decision, and k is the number of ticks it took.
  * Exploration is epsilon-greedy, with epsilon decaying from 1.0 to 0.05.

Baselines (from the brief):
  * fixed:  each agent is bound to one stage at the start and never switches
  * greedy: each agent takes the stage holding the most urgent ready batch, without looking at
            what its teammates pick (so they often collide)
  * random: independent agents picking any allowed action
"""

from __future__ import annotations

import random
from collections import defaultdict

from .env import ACTIONS, STAGES, SKILL, World, done, free_agents, make_world, mask, observe, ready, step
from .reward import team_reward

WAIT, HELP = ACTIONS.index("wait"), ACTIONS.index("help")


# ---- baselines ----------------------------------------------------------------------------------
def random_policy(w: World, agent: str, rng: random.Random) -> int:
    return rng.choice(mask(w, agent))


def greedy_policy(w: World, agent: str, rng: random.Random) -> int:
    allowed = mask(w, agent)
    takes = [i for i in allowed if i < len(STAGES)]
    if takes:
        return min(takes, key=lambda i: (-ready(w, STAGES[i])[0].priority, ready(w, STAGES[i])[0].deadline))
    return HELP if HELP in allowed else WAIT


def fixed_assignment(w: World) -> dict[str, str]:
    """Bind each agent to the stage it can do that has the fewest agents so far."""
    load = {s: 0 for s in STAGES}
    out = {}
    for a in w.agents:
        options = [s for s in STAGES if SKILL[s] in w.skills[a]] or [STAGES[0]]
        s = min(options, key=lambda s: (load[s], STAGES.index(s)))
        out[a], load[s] = s, load[s] + 1
    return out


def make_fixed_policy(w: World):
    role = fixed_assignment(w)

    def policy(world: World, agent: str, rng: random.Random) -> int:
        i = STAGES.index(role[agent])
        return i if i in mask(world, agent) else WAIT

    return policy


# ---- independent Q-learning -------------------------------------------------------------------
class IQL:
    def __init__(self, agents, alpha=0.1, gamma=0.95, seed=0):
        self.q = {a: defaultdict(lambda: [0.0] * len(ACTIONS)) for a in agents}
        self.alpha, self.gamma, self.eps = alpha, gamma, 1.0
        self.rng = random.Random(seed)

    def act(self, w: World, agent: str, explore: bool = False) -> int:
        allowed = mask(w, agent)
        if explore and self.rng.random() < self.eps:
            return self.rng.choice(allowed)
        row = self.q[agent][observe(w, agent)]
        return max(allowed, key=lambda i: (row[i], -i))

    def update(self, agent, obs, action, reward, k, next_obs, next_allowed) -> None:
        row = self.q[agent][obs]
        future = max(self.q[agent][next_obs][i] for i in next_allowed) if next_obs is not None else 0.0
        row[action] += self.alpha * (reward + self.gamma ** k * future - row[action])


def train(sc, episodes: int = 3000, seed: int = 0) -> IQL:
    """Train IQL on alternating normal and disrupted episodes (seeded, so it is reproducible)."""
    agents = list(sc.agents)
    learner = IQL(agents, seed=seed)
    rng = random.Random(seed)
    for ep in range(episodes):
        learner.eps = max(0.05, 1.0 - ep / (0.7 * episodes))
        w = make_world(sc, disrupt=ep % 2 == 1)
        pending = {}  # agent -> [obs, action, reward so far, ticks so far]
        while not done(w):
            acts = {}
            for a in free_agents(w):
                obs = observe(w, a)
                if a in pending:  # close the previous decision of this agent
                    o, act, r, k = pending.pop(a)
                    learner.update(a, o, act, r, k, obs, mask(w, a))
                acts[a] = learner.act(w, a, explore=True)
                pending[a] = [obs, acts[a], 0.0, 0]
            r = team_reward(step(w, acts, rng))
            for p in pending.values():
                p[2] += learner.gamma ** p[3] * r
                p[3] += 1
        for a, (o, act, r, k) in pending.items():
            learner.update(a, o, act, r, k, None, [])
    learner.eps = 0.0
    return learner


# ---- evaluation ---------------------------------------------------------------------------------
def run_episode(sc, policy_name: str, learner: IQL | None, disrupt: bool, seed: int) -> dict:
    rng = random.Random(seed)
    w = make_world(sc, disrupt=disrupt)
    fixed = make_fixed_policy(w)
    pick = {"random": random_policy, "greedy": greedy_policy, "fixed": fixed,
            "IQL (learned)": lambda world, a, _r: learner.act(world, a)}[policy_name]
    total = 0.0
    while not done(w):
        total += team_reward(step(w, {a: pick(w, a, rng) for a in free_agents(w)}, rng))
    return episode_metrics(sc, w, total)


def episode_metrics(sc, w: World, total: float) -> dict:
    orders = {o.id: o for o in sc.orders}
    on_time = [oid for oid, t in w.delivered.items() if t <= orders[oid].deadline // 10]
    delays = [max(0, w.delivered.get(oid, w.t) - o.deadline // 10) * 10 for oid, o in orders.items()]
    active = [w.work_ticks[a] for a in w.agents if a not in w.off] or [0]
    mean = sum(active) / len(active)
    cv = (sum((x - mean) ** 2 for x in active) / len(active)) ** 0.5 / mean if mean else 0.0
    return {"on_time": len(on_time) / len(orders), "delay": sum(delays) / len(delays),
            "idle": w.idle_ticks / max(1, w.t * len(w.agents)), "duplicates": w.duplicates, "cv": cv,
            "return": total, "ticks": w.t}


def evaluate(sc, learner: IQL, episodes: int = 50) -> dict[str, dict[str, dict]]:
    """Mean metrics per policy, for normal and disrupted episodes."""
    out = {}
    for name in ("IQL (learned)", "greedy", "fixed", "random"):
        out[name] = {}
        for disrupt in (False, True):
            runs = [run_episode(sc, name, learner, disrupt, seed) for seed in range(episodes)]
            out[name]["disrupted" if disrupt else "normal"] = {k: sum(r[k] for r in runs) / len(runs) for k in runs[0]}
    return out

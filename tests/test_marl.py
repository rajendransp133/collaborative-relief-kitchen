import random

from conftest import SCENARIOS
from relief_kitchen.marl.__main__ import final_scenario
from relief_kitchen.marl.env import ACTIONS, STAGES, SKILL, make_world, mask
from relief_kitchen.marl.policies import run_episode, train
from relief_kitchen.marl.reward import team_reward

SC = final_scenario(str(SCENARIOS / "demand_surge.yaml"))


def test_mask_respects_skills():
    w = make_world(SC)
    for agent in w.agents:
        for i in mask(w, agent):
            if i < len(STAGES):
                assert SKILL[STAGES[i]] in w.skills[agent]
        assert ACTIONS.index("wait") in mask(w, agent)


def test_team_reward_weights():
    assert team_reward([("delivered_on_time", 3), ("duplicate", 1)]) == 15 - 1


def test_training_is_reproducible_and_beats_random():
    a, b = train(SC, 400, seed=1), train(SC, 400, seed=1)
    assert dict(a.q["Ravi"]) == dict(b.q["Ravi"])
    learned = [run_episode(SC, "IQL (learned)", a, d, s)["return"] for d in (False, True) for s in range(10)]
    rand = [run_episode(SC, "random", a, d, s)["return"] for d in (False, True) for s in range(10)]
    assert sum(learned) > sum(rand)

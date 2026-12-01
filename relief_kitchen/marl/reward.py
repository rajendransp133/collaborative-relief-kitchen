"""Module M4 - the shared team reward.

Every agent gets the same number each tick, so helping a teammate is as good as doing the work
yourself. Each weight maps to one criterion from the project brief.
"""

from __future__ import annotations

WEIGHTS = {
    "stage_done": 1.0,  # progress on meal completion
    "delivered_on_time": 5.0,  # x priority: timely delivery, high-priority recipients count more
    "missed_deadline": -2.0,  # x priority: missed deadlines, worse for the hospital
    "duplicate": -1.0,  # duplicated action: two agents went for the same batch
    "idle_with_work": -0.2,  # idle resource: waiting while a useful action was possible
    "disruption": 0.0,  # marker only (a stove failed / an agent left)
}


def team_reward(events: list[tuple[str, float]]) -> float:
    """Sum of weight x value over this tick's events, e.g. ("delivered_on_time", priority 3) -> +15."""
    return sum(WEIGHTS[kind] * value for kind, value in events)

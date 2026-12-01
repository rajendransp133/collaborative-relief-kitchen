"""Evaluation metrics, computed from the final state of a scenario (after all its events).

Every metric is a plain formula over the delivered orders:
  completion  = valid meals delivered / meals requested
  on time     = orders delivered by their deadline / orders requested
  delay       = mean lateness per delivered order (minutes, 0 when on time)
  diet errors = delivered orders whose menu breaks the recipients' diet (target 0)
  fairness    = Jain's index over destinations of x_i = meals delivered / meals requested
                J = (sum x)^2 / (n * sum x^2): 1.0 = everyone gets the same share of their need
"""

from __future__ import annotations

from dataclasses import dataclass

from ..support.env.entities import recipe_satisfies


@dataclass
class Served:
    order: str
    destination: str
    meals: int  # meals actually delivered
    recipe: str
    arrive: float


def jain(xs: list[float]) -> float:
    if not xs or not any(xs):
        return 0.0
    return sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs))


def compute(sc, served: list[Served]) -> dict:
    """Metrics for what was actually delivered, against everything the final scenario asked for."""
    orders = {o.id: o for o in sc.orders}
    requested = sum(o.meals for o in orders.values())
    valid = [s for s in served if recipe_satisfies(sc.recipes[s.recipe], orders[s.order].diet)]
    on_time = [s for s in valid if s.arrive <= orders[s.order].deadline]
    delays = [max(0.0, s.arrive - orders[s.order].deadline) for s in valid]
    need: dict[str, int] = {}
    got: dict[str, int] = {}
    for o in orders.values():
        need[o.destination] = need.get(o.destination, 0) + o.meals
    for s in valid:
        got[s.destination] = got.get(s.destination, 0) + s.meals
    return {
        "completion": sum(s.meals for s in valid) / requested if requested else 1.0,
        "on_time": len(on_time) / len(orders) if orders else 1.0,
        "delay": sum(delays) / len(delays) if delays else 0.0,
        "diet_errors": len(served) - len(valid),
        "fairness": jain([min(1.0, got.get(d, 0) / n) for d, n in need.items()]),
    }

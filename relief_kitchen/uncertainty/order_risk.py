"""Module M3 - per-order success probability, provenance tags and a demand forecast.

Three small ideas:

1. Provenance: every fact carries one tag.
     confirmed  - observed: a stock count from an event, or an order M1 rejects for lack of stock
     estimated  - an inventory record nobody re-counted today (it may be stale)
     forecast   - a prediction of future demand (shelters only report approximate head counts)

2. P(order succeeds) = P(enough ingredients) x P(stove holds) x P(road holds), treated as independent.
     * ingredients: a confirmed count is exact. An estimated record can be off by +-20%, so the true
       stock is uniform on [0.8, 1.2] x record and P(stock >= need) = (1.2 - need/record) / 0.4, clipped.
     * stove / road: 1 - weight x P(disrupted), using the Bayesian belief from `belief.py` and the
       same weights as `risk.py`.

3. Demand forecast: the true number of people is uniform on [0.8, 1.2] x the reported count.
   Monte Carlo (seeded) estimates the expected need and P(the meals ordered are enough).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from ..support.env.scenario import total_stock
from .contingency import CONTINGENCIES
from .risk import STEP_RISK
from .timeline import stock_changes

RECORD_ERROR = 0.2  # an un-recounted record can be off by +-20%
HEADCOUNT_ERROR = 0.2  # a shelter's head count can be off by +-20%
HIGH_RISK = 0.8  # orders below this success probability get a contingency


@dataclass
class Fact:
    name: str
    status: str  # confirmed | estimated | forecast
    detail: str


@dataclass
class OrderRisk:
    order: str
    p_success: float
    factors: list[tuple[str, float, str]]  # (factor, probability, why)
    contingency: list[str]


def confirmed_ingredients(first_sc, sc) -> set[str]:
    """Ingredients re-counted by an event on *every* shelf that holds them (so the total is exact)."""
    counted = {(shelf, ing) for shelf, ing, _a, _b in stock_changes(first_sc, sc)}
    holders: dict[str, set[str]] = {}
    for sid, st in sc.kitchen.stations.items():
        for ing in st.stock:
            holders.setdefault(ing, set()).add(sid)
    return {ing for ing, shelves in holders.items() if all((sh, ing) in counted for sh in shelves)}


def p_stock_enough(need: float, record: float, confirmed: bool) -> float:
    if confirmed or need <= 0:
        return 1.0 if need <= record + 1e-9 else 0.0
    if record <= 0:
        return 0.0
    lo, hi = 1 - RECORD_ERROR, 1 + RECORD_ERROR
    return max(0.0, min(1.0, (hi - need / record) / (hi - lo)))


def provenance(first_sc, result) -> list[Fact]:
    """Tag the facts the plan relies on at this step."""
    sc = result.scenario
    counted = confirmed_ingredients(first_sc, sc)
    facts = [Fact(f"stock:{ing}", "confirmed" if ing in counted else "estimated",
                  f"{kg:g} kg on the shelves" + (" (re-counted today)" if ing in counted else " (inventory record)"))
             for ing, kg in sorted(total_stock(sc).items())]
    for oid, d in result.diagnoses.items():
        if "ingredients" in d.categories:
            facts.append(Fact(f"shortage:{oid}", "confirmed", f"M1 cannot cook {oid} from the stock left"))
    for f in demand_forecast(sc):
        facts.append(Fact(f"demand:{f.place}", "forecast",
                          f"about {f.expected:.0f} meals needed (reported {f.reported} people), "
                          f"P(ordered meals are enough) = {f.p_enough:.2f}"))
    return facts


def order_success(first_sc, result, probs: dict[str, float]) -> list[OrderRisk]:
    """Success probability of every accepted order, with one 'why' line per factor."""
    sc, alloc = result.scenario, result.allocation
    if alloc is None:
        return []
    counted = confirmed_ingredients(first_sc, sc)
    stock = total_stock(sc)
    need: dict[str, float] = {}  # ingredients are shared, so use the total need of the whole plan
    for o in result.accepted:
        for ing, q in sc.recipes[alloc.variants[o.id]].per_meal.items():
            need[ing] = need.get(ing, 0.0) + q * o.meals
    out = []
    for o in result.accepted:
        recipe = sc.recipes[alloc.variants[o.id]]
        factors = []
        for ing in recipe.per_meal:
            p = p_stock_enough(need[ing], stock.get(ing, 0.0), ing in counted)
            tag = "confirmed count" if ing in counted else "estimated record +-20%"
            factors.append((f"{ing} enough", p, f"plan needs {need[ing]:.1f} kg, {stock.get(ing, 0):g} kg ({tag})"))
        var, w = STEP_RISK["cook"]
        factors.append(("stove holds", 1 - w * probs.get(var, 0.0), f"P(stove disrupted) = {probs.get(var, 0):.2f}"))
        route = result.routes.get(o.destination)
        if route and route.roads:
            var, w = STEP_RISK["deliver"]
            factors.append(("road holds", 1 - w * probs.get(var, 0.0),
                            f"route {'-'.join(route.roads)}, P(road disrupted) = {probs.get(var, 0):.2f}"))
        p = 1.0
        for _name, pf, _why in factors:
            p *= pf
        weakest = min(factors, key=lambda f: f[1])[0]
        key = {"stove holds": "stove_ok", "road holds": "road_ok"}.get(weakest, "supply_ok")
        out.append(OrderRisk(o.id, round(p, 3), factors, CONTINGENCIES[key] if p < HIGH_RISK else []))
    return out


@dataclass
class Forecast:
    place: str
    reported: int
    ordered: int
    expected: float
    p_enough: float


def demand_forecast(sc, n: int = 500, seed: int = 0) -> list[Forecast]:
    """Monte Carlo: sample the true head count of every shelter and compare it with the meals ordered."""
    rng = random.Random(seed)
    out = []
    for pid, place in sc.roads.places.items():
        if place.people <= 0:
            continue
        ordered = sum(o.meals for o in sc.orders if o.destination == pid)
        samples = [place.people * rng.uniform(1 - HEADCOUNT_ERROR, 1 + HEADCOUNT_ERROR) for _ in range(n)]
        out.append(Forecast(place.label, place.people, ordered, sum(samples) / n,
                            sum(s <= ordered for s in samples) / n))
    return out

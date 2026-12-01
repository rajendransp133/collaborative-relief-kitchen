from conftest import SCENARIOS
from relief_kitchen.algorithms.planner import run_timeline
from relief_kitchen.uncertainty.order_risk import demand_forecast, order_success, p_stock_enough, provenance
from relief_kitchen.uncertainty.timeline import belief_timeline


def test_stock_probability_formula():
    assert p_stock_enough(5, 10, confirmed=False) == 1.0  # need 0.5 x record: always enough
    assert abs(p_stock_enough(10, 10, confirmed=False) - 0.5) < 1e-9  # need == record: a coin flip
    assert p_stock_enough(13, 10, confirmed=False) == 0.0
    assert p_stock_enough(10, 10, confirmed=True) == 1.0 and p_stock_enough(11, 10, confirmed=True) == 0.0


def test_a_recount_turns_an_estimate_into_a_confirmed_fact():
    results = run_timeline(str(SCENARIOS / "rice_shortage.yaml"))
    tag = lambda r: next(f.status for f in provenance(results[0].scenario, r) if f.name == "stock:rice")  # noqa: E731
    assert [tag(r) for r in results] == ["estimated", "estimated", "confirmed"]
    assert all(f.status == "forecast" for f in provenance(results[0].scenario, results[0]) if f.name.startswith("demand:"))


def test_order_probabilities_are_valid_and_drop_after_a_stove_failure():
    results = run_timeline(str(SCENARIOS / "stove_failure.yaml"))
    steps = belief_timeline(results)
    before = order_success(results[0].scenario, results[0], steps[0].probs)
    after = order_success(results[0].scenario, results[1], steps[1].probs)
    assert all(0.0 <= r.p_success <= 1.0 for r in before + after)
    assert max(r.p_success for r in after) < min(r.p_success for r in before)
    assert all(r.contingency for r in after if r.p_success < 0.8)


def test_shelter_without_an_order_is_forecast_as_unmet():
    results = run_timeline(str(SCENARIOS / "base.yaml"))
    f = {x.place: x for x in demand_forecast(results[0].scenario)}
    assert f["Stadium Shelter C"].p_enough == 0.0 and 0.3 < f["School Shelter A"].p_enough < 0.7

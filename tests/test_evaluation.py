from conftest import SCENARIOS
from relief_kitchen.evaluation.compare import coordinated, fixed_plan
from relief_kitchen.evaluation.metrics import jain


def test_jain_index():
    assert jain([1, 1, 1]) == 1.0 and abs(jain([1, 0, 0]) - 1 / 3) < 1e-9


def test_metrics_in_range_and_coordination_helps_after_a_road_closure():
    co, results = coordinated(str(SCENARIOS / "road_closure.yaml"))
    fx = fixed_plan(results)
    for m in (co, fx):
        assert 0 <= m["completion"] <= 1 and 0 <= m["fairness"] <= 1 and m["diet_errors"] == 0
    assert co["completion"] == 1.0 > fx["completion"]

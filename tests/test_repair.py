from conftest import SCENARIOS
from relief_kitchen.planning.repair import broken_steps, downstream, run_timeline_repair
from relief_kitchen.algorithms.kitchen_csp import build_model
from relief_kitchen.support.env.scenario import apply_event


def test_road_closure_keeps_the_whole_plan():
    _, reports = run_timeline_repair(str(SCENARIOS / "road_closure.yaml"))
    assert all(not r.fallback and r.changed == 0 and r.kept > 0 for r in reports)


def test_stove_failure_finds_the_broken_cook_steps_and_their_successors():
    results, reports = run_timeline_repair(str(SCENARIOS / "stove_failure.yaml"))
    first = results[0]
    sc, _ = apply_event(first.scenario, first.scenario.events[0])  # stove C2 fails
    model = build_model(sc, first.accepted)
    reasons = broken_steps(model, first.allocation.result.solution, set())
    on_c2 = {t.id for t in first.allocation.tasks if t.station == "C2"}
    assert set(reasons) == on_c2 and all("equipment" in r for r in reasons.values())
    region = downstream(model, set(reasons))
    assert all(v.replace(".cook", ".pack") in region for v in on_c2)  # packing must move too
    assert all(t.station != "C2" for t in reports[0].result.allocation.tasks)


def test_fallback_to_full_replan_when_repair_is_impossible():
    _, reports = run_timeline_repair(str(SCENARIOS / "stove_failure.yaml"))
    second = reports[1]  # two stoves down: no pinned repair fits
    assert second.fallback and second.result.allocation is not None


def test_new_urgent_order_is_not_blocked_by_pinned_work():
    results, _ = run_timeline_repair(str(SCENARIOS / "demand_surge.yaml"))
    assert "O4" in {o.id for o in results[2].accepted}  # the urgent hospital order gets in

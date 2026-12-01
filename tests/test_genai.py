from conftest import SCENARIOS
from relief_kitchen.genai import llm
from relief_kitchen.genai.agents import packaging
from relief_kitchen.genai.pipeline import run_agents


def test_infeasible_orders_are_explained_with_cause_recipients_and_alternative():
    _, _, logs = run_agents(str(SCENARIOS / "infeasible.yaml"))
    ex = {e.order: e for e in logs[0].explanations}
    assert set(ex) == {"O2", "O4", "O5", "O6"}
    assert "transport" in ex["O2"].cause and "Stadium Shelter C" in ex["O2"].recipients
    assert "ingredients" in ex["O4"].cause and "gluten_free" in ex["O4"].recipients
    assert "by 12:00" in ex["O6"].alternative  # the CSP found a later slot that works
    assert all(e.alternative and e.wording == "template" for e in ex.values())


def test_no_messages_when_nothing_changes():
    results, _, _ = run_agents(str(SCENARIOS / "base.yaml"))
    assert packaging(results[0], results[0]) == []


def test_communication_failure_drops_messages_and_is_reported():
    _, _, logs = run_agents(str(SCENARIOS / "comm_failure.yaml"))
    assert any("communication failure" in m.detail for m in logs[1].messages)
    assert logs[2].dropped > 0 and all(m.sender != "logistics" for m in logs[2].messages)


def test_without_a_key_no_llm_is_called(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm.rephrase("hello") == ("hello", "template")

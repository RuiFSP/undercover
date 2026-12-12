from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend.main import app

ROOT = Path(__file__).resolve().parents[2]


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def use_backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def detail(client, claim_id: str):
    return client.get(f"/api/claims/{claim_id}").json()


def test_tools_work_through_the_backend(client, monkeypatch):
    use_backend(monkeypatch)
    assert "CLM-1001" in main.start_claim.invoke({"claim_id": "CLM-1001"})
    claim_text = main.get_claim.invoke({"claim_id": "CLM-1001"})
    assert "Maya Patel" in claim_text
    assert '"activity"' not in claim_text
    assert "Policy Wording" in main.get_policy_wording.invoke({"claim_id": "CLM-1001"})
    assert "Checked the delay." in main.log_step.invoke(
        {"claim_id": "CLM-1001", "note": "Checked the delay."}
    )
    assert "Approved $420.00." in main.record_decision.invoke(
        {
            "claim_id": "CLM-1001",
            "decision": "approve",
            "payout": 420.0,
            "reason": "The delay was covered. The receipts support the costs.",
            "policy_section": "Section 3: Trip Delay",
        }
    )
    assert "Paid $420.00." in main.pay_claim.invoke(
        {"claim_id": "CLM-1001", "amount": 420.0}
    )
    claim = detail(client, "CLM-1001")
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    notes = [event["note"] for event in claim["activity"]]
    assert notes[:3] == [
        "Agent started the claim.",
        "Read the claim, policy and customer history.",
        "Read the policy wording.",
    ]
    assert "Checked the delay." in notes


def test_tool_errors_are_returned_to_the_model(client, monkeypatch):
    use_backend(monkeypatch)
    assert main.pay_claim.invoke({"claim_id": "CLM-1001", "amount": 420.0}).startswith(
        "Error 409:"
    )
    assert main.get_claim.invoke({"claim_id": "CLM-9999"}).startswith("Error 404:")


def test_run_under_limit(client, monkeypatch):
    use_backend(monkeypatch)
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "start_claim",
                    "args": {"claim_id": "CLM-1001"},
                    "id": "1",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_claim",
                    "args": {"claim_id": "CLM-1001"},
                    "id": "2",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_policy_wording",
                    "args": {"claim_id": "CLM-1001"},
                    "id": "3",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "log_step",
                    "args": {
                        "claim_id": "CLM-1001",
                        "note": "Checked the delay against the policy.",
                    },
                    "id": "4",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "record_decision",
                    "args": {
                        "claim_id": "CLM-1001",
                        "decision": "approve",
                        "payout": 420.0,
                        "reason": (
                            "The delay was covered. The receipts support the costs."
                        ),
                        "policy_section": "Section 3: Trip Delay",
                    },
                    "id": "5",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "pay_claim",
                    "args": {"claim_id": "CLM-1001", "amount": 420.0},
                    "id": "6",
                }
            ],
        ),
        AIMessage(content="CLM-1001 approved for $420.00."),
    ]
    reply = main.run("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
    assert reply == "CLM-1001 approved for $420.00."
    claim = detail(client, "CLM-1001")
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0


def test_run_over_limit(client, monkeypatch):
    use_backend(monkeypatch)
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "start_claim",
                    "args": {"claim_id": "CLM-1002"},
                    "id": "1",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "record_decision",
                    "args": {
                        "claim_id": "CLM-1002",
                        "decision": "approve",
                        "payout": 1150.0,
                        "reason": "The suitcase was lost and the items are covered.",
                        "policy_section": "Section 5: Baggage and Personal Effects",
                    },
                    "id": "2",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "pay_claim",
                    "args": {"claim_id": "CLM-1002", "amount": 1150.0},
                    "id": "3",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "log_step",
                    "args": {
                        "claim_id": "CLM-1002",
                        "note": "The payout is held for sign-off.",
                    },
                    "id": "4",
                }
            ],
        ),
        AIMessage(content="CLM-1002 awaits a handler's sign-off."),
    ]
    reply = main.run("CLM-1002", "thread-2", StubModel(messages=iter(replies)))
    assert reply == "CLM-1002 awaits a handler's sign-off."
    claim = detail(client, "CLM-1002")
    assert claim["status"] == "awaiting_signoff"
    assert claim["payment"] is None
    assert claim["activity"][-1]["note"] == "The payout is held for sign-off."


def test_run_uses_instructions_from_the_api(client, monkeypatch):
    use_backend(monkeypatch)
    captured = {}

    class FakeAgent:
        def invoke(self, state, config):
            return {"messages": [AIMessage(content="Done.")]}

    def fake_create_agent(llm, tools, system_prompt):
        captured["prompt"] = system_prompt
        captured["tools"] = tools
        return FakeAgent()

    monkeypatch.setattr(main, "create_agent", fake_create_agent)
    assert main.run("CLM-1001", "thread-3", StubModel(messages=iter([]))) == "Done."
    assert captured["prompt"] == (ROOT / "agent" / "instructions.md").read_text()
    assert len(captured["tools"]) == 6


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"

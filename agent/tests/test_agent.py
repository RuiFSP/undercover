from pathlib import Path
from typing import Any, cast

from langchain.tools import ToolRuntime
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import api, main, tools

ROOT = Path(__file__).resolve().parents[2]


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def use_backend(monkeypatch, client):
    monkeypatch.setattr(api, "backend", api.Backend(http_client=client))


def claim_runtime(claim_id: str = "CLM-1001") -> ToolRuntime[tools.ClaimContext]:
    return ToolRuntime(
        state={},
        context=tools.ClaimContext(claim_id=claim_id),
        config=cast(Any, {}),
        stream_writer=cast(Any, None),
        tool_call_id=None,
        store=None,
    )


def detail(client, claim_id: str):
    return client.get(f"/api/claims/{claim_id}").json()


def test_tools_work_through_the_backend(client, monkeypatch):
    use_backend(monkeypatch, client)
    client.post("/api/claims/CLM-1001/start")
    claim_text = tools.get_claim.invoke({"runtime": claim_runtime()})
    assert "Maya Patel" in claim_text
    assert '"activity"' not in claim_text
    sections = tools.list_document_sections.invoke({"document": "claims_manual"})
    assert "Interpretation notes" in sections
    search = tools.search_document_sections.invoke({"query": "wild animals"})
    assert '"section_id":"7"' in search
    assert "Interpretation notes" in search
    section = tools.read_document_section.invoke(
        {
            "runtime": claim_runtime(),
            "document": "claims_manual",
            "section_id": "7",
        }
    )
    assert "Wild animals" in section
    assert "Checked the delay." in tools.log_step.invoke(
        {"runtime": claim_runtime(), "note": "Checked the delay."}
    )
    assert "Approved $420.00." in tools.record_decision.invoke(
        {
            "runtime": claim_runtime(),
            "decision": "approve",
            "payout": 420.0,
            "reason": "The delay was covered. The receipts support the costs.",
            "policy_section": "Section 3: Trip Delay",
        }
    )
    assert "Paid $420.00." in tools.pay_claim.invoke(
        {"runtime": claim_runtime(), "amount": 420.0}
    )
    claim = detail(client, "CLM-1001")
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    assert claim["readings"][0]["document"] == "claims_manual"
    notes = [event["note"] for event in claim["activity"]]
    assert notes == [
        "Agent started the claim.",
        "Read the claim, policy and customer history.",
        "Read Claims manual section 7: Interpretation notes.",
        "Checked the delay.",
        "Approved $420.00.",
        "Paid $420.00.",
    ]


def test_only_section_tools_are_exposed():
    names = {tool.name for tool in tools.CLAIM_TOOLS}
    assert "get_policy_wording" not in names
    assert "start_claim" not in names
    assert {"list_document_sections", "search_document_sections"} <= names
    assert "read_document_section" in names
    assert {tool.name for tool in tools.QUEUE_TOOLS} == {
        "list_waiting_claims",
        "plan_run_todos",
    }


def test_tool_errors_are_returned_to_the_model(client, monkeypatch):
    use_backend(monkeypatch, client)
    assert tools.pay_claim.invoke(
        {"runtime": claim_runtime(), "amount": 420.0}
    ).startswith("Error 409:")
    assert tools.get_claim.invoke({"runtime": claim_runtime("CLM-9999")}).startswith(
        "Error 404:"
    )
    assert tools.read_document_section.invoke(
        {
            "runtime": claim_runtime(),
            "document": "other",
            "section_id": "1",
        }
    ).startswith("Error 404:")
    assert tools.list_document_sections.invoke({"document": "other"}).startswith(
        "Error 404:"
    )
    assert tools.read_document_section.invoke(
        {
            "runtime": claim_runtime(),
            "document": "claims_manual",
            "section_id": "99",
        }
    ).startswith("Error 404:")
    assert tools.read_document_section.invoke(
        {
            "runtime": claim_runtime("CLM-9999"),
            "document": "claims_manual",
            "section_id": "7",
        }
    ).startswith("Error 404:")


def test_run_under_limit(client, monkeypatch):
    use_backend(monkeypatch, client)
    client.post("/api/claims/CLM-1001/start")
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_claim",
                    "args": {},
                    "id": "1",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "search_document_sections",
                    "args": {"query": "trip delay"},
                    "id": "2",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "read_document_section",
                    "args": {
                        "document": "policy_wording",
                        "section_id": "3",
                    },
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
                    "args": {"amount": 420.0},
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
    assert claim["readings"][0]["section_id"] == "3"
    notes = [event["note"] for event in claim["activity"]]
    assert "Read Policy wording section 3: Trip Delay." in notes


def test_run_over_limit(client, monkeypatch):
    use_backend(monkeypatch, client)
    client.post("/api/claims/CLM-1002/start")
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "read_document_section",
                    "args": {
                        "document": "policy_wording",
                        "section_id": "5",
                    },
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
                    "args": {"amount": 1150.0},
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


def test_run_uses_instructions_from_the_api_and_fresh_messages(client, monkeypatch):
    use_backend(monkeypatch, client)
    captured = []
    states = []
    contexts = []

    class FakeAgent:
        def invoke(self, state, config, context):
            states.append(state)
            contexts.append(context)
            return {"messages": [AIMessage(content="Done.")]}

    def fake_create_agent(llm, tools, system_prompt, context_schema):
        captured.append((system_prompt, tools, context_schema))
        return FakeAgent()

    monkeypatch.setattr(main, "create_agent", fake_create_agent)
    assert main.run("CLM-1001", "thread-3", StubModel(messages=iter([]))) == "Done."
    assert main.run("CLM-1002", "thread-4", StubModel(messages=iter([]))) == "Done."
    expected = (ROOT / "agent" / "claim_instructions.md").read_text()
    assert [prompt for prompt, _tools, _schema in captured] == [expected, expected]
    assert all(
        tool_list == tools.CLAIM_TOOLS for _prompt, tool_list, _schema in captured
    )
    assert all(schema is tools.ClaimContext for _prompt, _tool_list, schema in captured)
    assert [len(state["messages"]) for state in states] == [1, 1]
    assert states[0]["messages"][0]["content"] == "Work claim CLM-1001."
    assert states[1]["messages"][0]["content"] == "Work claim CLM-1002."
    assert [context.claim_id for context in contexts] == ["CLM-1001", "CLM-1002"]


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    override = main.model()
    assert override.model_name == "openrouter/free"
    assert override.reasoning_effort is None

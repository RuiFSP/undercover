from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import harness, main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class RaisingModel(StubModel):
    """A model that fails like a provider timeout."""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise RuntimeError("provider timeout")


class ExhaustedModel(StubModel):
    """A model that fails after its scripted replies run out."""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        try:
            return super()._generate(messages, stop, run_manager, **kwargs)
        except StopIteration as error:
            raise RuntimeError("provider timeout") from error


def use_backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def call(name: str, args: dict[str, object], call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id}],
    )


def planner_model(claim_ids: list[str], list_first: bool = False) -> StubModel:
    items = [
        {"claim_id": claim_id, "title": f"Review {claim_id}"} for claim_id in claim_ids
    ]
    replies: list[AIMessage] = []
    if list_first:
        replies.append(call("list_waiting_claims", {}, "list"))
    replies.append(call("plan_run_todos", {"items": items}, "plan"))
    replies.append(AIMessage(content="Planned."))
    return StubModel(messages=iter(replies))


def claim_model(
    claim_id: str,
    decision: str = "approve",
    payout: float = 420.0,
    read: bool = False,
) -> StubModel:
    replies: list[AIMessage] = []
    if read:
        replies.append(
            call(
                "read_document_section",
                {
                    "claim_id": claim_id,
                    "document": "claims_manual",
                    "section_id": "7",
                },
                "read",
            )
        )
    if decision == "approve":
        replies.append(
            call(
                "record_decision",
                {
                    "claim_id": claim_id,
                    "decision": "approve",
                    "payout": payout,
                    "reason": "The policy and handbook cover this loss.",
                    "policy_section": "Section 3: Trip Delay",
                },
                "decision",
            )
        )
        replies.append(
            call(
                "pay_claim",
                {"claim_id": claim_id, "amount": payout},
                "pay",
            )
        )
    else:
        replies.append(
            call(
                "record_decision",
                {
                    "claim_id": claim_id,
                    "decision": decision,
                    "payout": 0.0,
                    "reason": "The policy does not cover this loss.",
                    "policy_section": "Section 9: General exclusions",
                },
                "decision",
            )
        )
    replies.append(AIMessage(content=f"{claim_id}: {decision}"))
    return StubModel(messages=iter(replies))


class Factory:
    """Give each fresh agent the next scripted model."""

    def __init__(self, models: Sequence[GenericFakeChatModel]) -> None:
        self.models = iter(models)
        self.calls = 0

    def __call__(self) -> GenericFakeChatModel:
        self.calls += 1
        return next(self.models)


def test_cap_and_planner_order(client, monkeypatch):
    use_backend(monkeypatch)
    planned = ["CLM-1005", "CLM-1004", "CLM-1003", "CLM-1002", "CLM-1001"]
    models = [planner_model(planned, list_first=True)] + [
        claim_model(claim_id) for claim_id in planned
    ]
    factory = Factory(models)
    result = harness.run_queue(cap=5, llm_factory=factory)
    assert result is not None
    assert factory.calls == 6
    assert result.lines == [f"{claim_id}: approve $420.00" for claim_id in planned]
    assert result.summary == (
        "Worked 5 claims: 5 approved, 0 declined, 0 referred, 0 left for handler."
    )
    run = client.get("/api/runs/current").json()
    assert run["status"] == "finished"
    assert run["summary"] == result.summary
    assert [todo["claim_id"] for todo in run["todos"]] == planned
    assert all(todo["status"] == "done" for todo in run["todos"])
    queue = client.get("/api/claims").json()
    statuses = {claim["claim_id"]: claim["status"] for claim in queue}
    assert all(statuses[claim_id] == "decided" for claim_id in planned)
    assert sum(status == "waiting" for status in statuses.values()) == 20


def test_claim_reads_a_section_and_reports_summary_mix(client, monkeypatch):
    use_backend(monkeypatch)
    planned = ["CLM-1001", "CLM-1002", "CLM-1003"]
    models = [
        planner_model(planned),
        claim_model("CLM-1001", read=True),
        claim_model("CLM-1002", decision="decline"),
        claim_model("CLM-1003", decision="refer"),
    ]
    result = harness.run_queue(cap=3, llm_factory=Factory(models))
    assert result is not None
    assert result.lines == [
        "CLM-1001: approve $420.00",
        "CLM-1002: decline",
        "CLM-1003: refer",
    ]
    assert result.summary == (
        "Worked 3 claims: 1 approved, 1 declined, 1 referred, 0 left for handler."
    )
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["readings"][0]["document"] == "claims_manual"
    assert "Read Claims manual section 7: Interpretation notes." in [
        event["note"] for event in detail["activity"]
    ]


def test_missed_waiting_claims_are_added_within_cap(client, monkeypatch):
    use_backend(monkeypatch)
    planned = ["CLM-1002", "CLM-1001"]
    models = [planner_model(planned)] + [
        claim_model(claim_id)
        for claim_id in ("CLM-1002", "CLM-1001", "CLM-1003", "CLM-1004", "CLM-1005")
    ]
    factory = Factory(models)
    result = harness.run_queue(cap=5, llm_factory=factory)
    assert result is not None
    assert factory.calls == 6
    assert len(result.lines) == 5
    run = client.get("/api/runs/current").json()
    assert [todo["claim_id"] for todo in run["todos"]] == [
        "CLM-1002",
        "CLM-1001",
        "CLM-1003",
        "CLM-1004",
        "CLM-1005",
    ]
    assert all(todo["status"] == "done" for todo in run["todos"])
    queue = client.get("/api/claims").json()
    assert sum(claim["status"] == "waiting" for claim in queue) == 20


def test_failed_claim_is_retried_with_a_fresh_subagent(client, monkeypatch):
    use_backend(monkeypatch)
    models = [
        planner_model(["CLM-1001", "CLM-1002"]),
        RaisingModel(messages=iter([])),
        claim_model("CLM-1001"),
        claim_model("CLM-1002"),
    ]
    factory = Factory(models)
    result = harness.run_queue(cap=2, llm_factory=factory)
    assert result is not None
    assert factory.calls == 4
    assert result.lines == [
        "CLM-1001: approve $420.00",
        "CLM-1002: approve $420.00",
    ]
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["status"] == "decided"
    assert detail["attempts"] == 1
    notes = [event["note"] for event in detail["activity"]]
    assert notes[1] == ("Attempt 1 failed: provider timeout Returned to the queue.")
    assert sum(note == "Approved $420.00." for note in notes) == 1
    assert sum(note == "Paid $420.00." for note in notes) == 1
    run = client.get("/api/runs/current").json()
    assert all(todo["status"] == "done" for todo in run["todos"])


def test_claim_failing_twice_is_left_for_handler(client, monkeypatch):
    use_backend(monkeypatch)
    models = [
        planner_model(["CLM-1001", "CLM-1002"]),
        RaisingModel(messages=iter([])),
        RaisingModel(messages=iter([])),
        claim_model("CLM-1002"),
    ]
    result = harness.run_queue(cap=2, llm_factory=Factory(models))
    assert result is not None
    assert result.lines[0] == ("CLM-1001: failed: provider timeout; left for handler")
    assert result.lines[1] == "CLM-1002: approve $420.00"
    assert result.summary == (
        "Worked 2 claims: 1 approved, 0 declined, 0 referred, 1 left for handler."
    )
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["status"] == "needs_handler"
    assert detail["attempts"] == 2
    assert detail["decision"] is None
    run = client.get("/api/runs/current").json()
    statuses = {todo["claim_id"]: todo["status"] for todo in run["todos"]}
    assert statuses == {"CLM-1001": "left_for_handler", "CLM-1002": "done"}
    queue = client.get("/api/claims").json()
    assert next(c for c in queue if c["claim_id"] == "CLM-1002")["status"] == (
        "decided"
    )


def test_recorded_decision_is_settled_without_redeciding(client, monkeypatch):
    use_backend(monkeypatch)
    models = [
        planner_model(["CLM-1001"]),
        ExhaustedModel(
            messages=iter(
                [
                    call(
                        "record_decision",
                        {
                            "claim_id": "CLM-1001",
                            "decision": "approve",
                            "payout": 420.0,
                            "reason": "The delay was covered.",
                            "policy_section": "Section 3: Trip Delay",
                        },
                        "decision",
                    )
                ]
            )
        ),
    ]
    factory = Factory(models)
    result = harness.run_queue(cap=1, llm_factory=factory)
    assert result is not None
    assert factory.calls == 2
    assert result.lines == ["CLM-1001: approve $420.00"]
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["status"] == "decided"
    assert detail["payment"]["amount"] == 420.0
    assert detail["attempts"] == 0
    notes = [event["note"] for event in detail["activity"]]
    assert sum(note == "Approved $420.00." for note in notes) == 1
    assert sum(note == "Paid $420.00." for note in notes) == 1


def test_recorded_payment_is_not_paid_twice(client, monkeypatch):
    use_backend(monkeypatch)
    models = [
        planner_model(["CLM-1001"]),
        ExhaustedModel(
            messages=iter(
                [
                    call(
                        "record_decision",
                        {
                            "claim_id": "CLM-1001",
                            "decision": "approve",
                            "payout": 420.0,
                            "reason": "The delay was covered.",
                            "policy_section": "Section 3: Trip Delay",
                        },
                        "decision",
                    ),
                    call(
                        "pay_claim",
                        {"claim_id": "CLM-1001", "amount": 420.0},
                        "pay",
                    ),
                ]
            )
        ),
    ]
    factory = Factory(models)
    result = harness.run_queue(cap=1, llm_factory=factory)
    assert result is not None
    assert factory.calls == 2
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["status"] == "decided"
    notes = [event["note"] for event in detail["activity"]]
    assert sum(note == "Paid $420.00." for note in notes) == 1
    assert sum(note == "Approved $420.00." for note in notes) == 1


def test_named_claim_runs_with_a_one_item_run(client, monkeypatch):
    use_backend(monkeypatch)
    factory = Factory([claim_model("CLM-1001")])
    result = harness.run_queue(claim_id="CLM-1001", llm_factory=factory)
    assert result is not None
    assert result.lines == ["CLM-1001: approve $420.00"]
    assert result.summary == (
        "Worked 1 claim: 1 approved, 0 declined, 0 referred, 0 left for handler."
    )
    run = client.get("/api/runs/current").json()
    assert run["cap"] == 1
    assert run["status"] == "finished"
    assert [todo["claim_id"] for todo in run["todos"]] == ["CLM-1001"]
    assert run["todos"][0]["status"] == "done"


def test_named_claim_refusals(client, monkeypatch):
    use_backend(monkeypatch)
    client.post("/api/claims/CLM-1001/start")
    with pytest.raises(RuntimeError, match="cannot be worked"):
        harness.run_queue(claim_id="CLM-1001")
    with pytest.raises(Exception, match="404"):
        harness.run_queue(claim_id="CLM-9999")
    with pytest.raises(ValueError, match="at least 1"):
        harness.run_queue(cap=0)


def test_no_waiting_claims_returns_none(client, monkeypatch):
    use_backend(monkeypatch)
    monkeypatch.setattr(harness, "_waiting_claims", lambda: [])
    assert harness.run_queue() is None
    assert client.get("/api/runs/current").status_code == 404


def test_default_cap_is_the_number_waiting(client, monkeypatch):
    use_backend(monkeypatch)
    waiting = client.get("/api/claims").json()[:2]
    monkeypatch.setattr(harness, "_waiting_claims", lambda: waiting)
    planned = [claim["claim_id"] for claim in waiting]
    models = [planner_model(planned)] + [claim_model(claim_id) for claim_id in planned]
    result = harness.run_queue(llm_factory=Factory(models))
    assert result is not None
    run = client.get("/api/runs/current").json()
    assert run["cap"] == 2
    assert run["status"] == "finished"
    assert len(result.lines) == 2
    queue = client.get("/api/claims").json()
    assert sum(claim["status"] == "waiting" for claim in queue) == 23

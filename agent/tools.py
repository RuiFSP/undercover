"""Tools and runtime context for the queue and claim agents."""

from __future__ import annotations

import json
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import BaseModel

from agent import api
from agent.api import ApiError


@dataclass(frozen=True)
class QueueContext:
    """The run the queue planner is working on."""

    run_id: int


@dataclass(frozen=True)
class ClaimContext:
    """The claim the claim agent is working on."""

    claim_id: str


class TodoItemInput(BaseModel):
    """One item the queue planner writes to the run."""

    claim_id: str
    title: str


def _json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


@tool
def list_waiting_claims(runtime: ToolRuntime[QueueContext]) -> str:
    """List the waiting claims with their summaries."""
    fields = (
        "claim_id",
        "customer_name",
        "claim_type",
        "summary",
        "amount_claimed",
        "submitted_on",
    )
    try:
        claims = api.backend.list_claims()
    except ApiError as error:
        return str(error)
    rows = [
        {key: claim[key] for key in fields}
        for claim in claims
        if claim["status"] == "waiting"
    ]
    return _json(rows)


@tool
def plan_run_todos(
    items: list[TodoItemInput], runtime: ToolRuntime[QueueContext]
) -> str:
    """Set the ordered to-do items for this run."""
    try:
        result = api.backend.plan_run_todos(
            runtime.context.run_id, [item.model_dump() for item in items]
        )
    except ApiError as error:
        return str(error)
    return _json(result)


@tool
def get_claim(runtime: ToolRuntime[ClaimContext]) -> str:
    """Read this claim, its policy, customer history and plan."""
    claim_id = runtime.context.claim_id
    try:
        claim = api.backend.get_claim(claim_id)
    except ApiError as error:
        return str(error)
    claim.pop("activity", None)
    with suppress(ApiError):
        api.backend.add_claim_activity(
            claim_id, "Read the claim, policy and customer history."
        )
    return _json(claim)


@tool
def list_document_sections(document: str) -> str:
    """List the sections of `policy_wording` or `claims_manual`."""
    try:
        return _json(api.backend.list_document_sections(document))
    except ApiError as error:
        return str(error)


@tool
def search_document_sections(query: str) -> str:
    """Search the policy wording and claims manual for sections."""
    try:
        return _json(api.backend.search_document_sections(query))
    except ApiError as error:
        return str(error)


@tool
def read_document_section(
    document: str, section_id: str, runtime: ToolRuntime[ClaimContext]
) -> str:
    """Read a `policy_wording` or `claims_manual` section for this claim."""
    try:
        section = api.backend.get_document_section(document, section_id)
        api.backend.record_claim_reading(runtime.context.claim_id, document, section_id)
    except ApiError as error:
        return str(error)
    return _json(section)


@tool
def log_step(note: str, runtime: ToolRuntime[ClaimContext]) -> str:
    """Record one step in the activity feed for this claim."""
    try:
        result = api.backend.add_claim_activity(runtime.context.claim_id, note)
    except ApiError as error:
        return str(error)
    return _json(result)


@tool
def record_decision(
    decision: str,
    payout: float,
    reason: str,
    policy_section: str,
    runtime: ToolRuntime[ClaimContext],
) -> str:
    """Record the decision, payout, reason and policy section for this claim."""
    try:
        result = api.backend.record_claim_decision(
            runtime.context.claim_id, decision, payout, reason, policy_section
        )
    except ApiError as error:
        return str(error)
    return _json(result)


@tool
def pay_claim(amount: float, runtime: ToolRuntime[ClaimContext]) -> str:
    """Pay this approved claim and return the backend's reply."""
    try:
        result = api.backend.pay_claim(runtime.context.claim_id, amount)
    except ApiError as error:
        return str(error)
    return _json(result)


QUEUE_TOOLS = [list_waiting_claims, plan_run_todos]
CLAIM_TOOLS = [
    get_claim,
    list_document_sections,
    search_document_sections,
    read_document_section,
    log_step,
    record_decision,
    pay_claim,
]

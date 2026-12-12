"""The UnderCover backend."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend import claims, db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Seed the database when the backend starts."""
    db.init_db()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


class ActivityBody(BaseModel):
    """One step in a claim's activity."""

    note: str = Field(min_length=1, max_length=500)


class ReleaseBody(BaseModel):
    """A note explaining why a claim returned to the queue."""

    note: str = Field(min_length=1, max_length=500)


class DecisionBody(BaseModel):
    """The agent's decision on a claim."""

    decision: Literal["approve", "decline", "refer"]
    payout: float
    reason: str = Field(min_length=1, max_length=1000)
    policy_section: str = Field(min_length=1, max_length=200)


class PaymentBody(BaseModel):
    """A payment for an approved claim."""

    amount: float


class SignOffBody(BaseModel):
    """A handler's sign-off for an over-limit payout."""

    handler_id: str = Field(min_length=1)


def _detail_or_404(claim_id: str) -> dict[str, Any]:
    detail = db.get_claim_detail(claim_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    return detail


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims in the queue."""
    return db.list_claims()


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Return one claim in full."""
    return _detail_or_404(claim_id)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Return the agent's instructions."""
    return {"instructions": (db.ROOT / "agent" / "instructions.md").read_text()}


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Return the policy wording and its version."""
    text = (db.DATA_DIR / "policy_wording.md").read_text()
    match = re.search(r"^Version ([0-9.]+)", text, re.MULTILINE)
    return {"version": match.group(1) if match else "", "text": text}


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    return db.get_handlers()


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> dict[str, Any]:
    """Start work on a waiting claim."""
    return claims.start(claim_id)


@app.post("/api/claims/{claim_id}/activity", operation_id="add_claim_activity")
def add_claim_activity(claim_id: str, body: ActivityBody) -> dict[str, Any]:
    """Record one step on a claim."""
    return claims.add_activity(claim_id, body.note)


@app.post("/api/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str, body: ReleaseBody) -> dict[str, Any]:
    """Return an undecided claim in progress to the queue."""
    return claims.release(claim_id, body.note)


@app.post("/api/claims/{claim_id}/decision", operation_id="record_claim_decision")
def record_claim_decision(claim_id: str, body: DecisionBody) -> dict[str, Any]:
    """Record the agent's decision on a claim."""
    return claims.record_decision(
        claim_id, body.decision, body.payout, body.reason, body.policy_section
    )


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, body: PaymentBody) -> dict[str, Any]:
    """Pay an approved claim."""
    return claims.pay(claim_id, body.amount)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, body: SignOffBody) -> dict[str, Any]:
    """Sign off an over-limit approval and pay it."""
    return claims.sign_off(claim_id, body.handler_id)

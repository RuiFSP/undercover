"""The UnderCover backend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from backend import claims, db, documents, runs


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


class ReadingBody(BaseModel):
    """A document section read for a claim."""

    document: str = Field(min_length=1)
    section_id: str = Field(min_length=1)


class FailureBody(BaseModel):
    """A note explaining why a claim attempt failed."""

    note: str = Field(min_length=1, max_length=500)


class StartRunBody(BaseModel):
    """The cap for a new run."""

    cap: int = Field(ge=1)


class TodoItemBody(BaseModel):
    """One planned item in a run."""

    claim_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=200)


class PlanTodosBody(BaseModel):
    """The ordered to-do items for a run."""

    items: list[TodoItemBody] = Field(min_length=1)


class TodoTitleBody(BaseModel):
    """The title of one added to-do item."""

    title: str = Field(min_length=1, max_length=200)


class TodoStatusBody(BaseModel):
    """The status of a to-do item."""

    status: Literal["todo", "in_progress", "done", "left_for_handler"]


class FinishRunBody(BaseModel):
    """The summary for a finished run."""

    summary: str = Field(min_length=1, max_length=1000)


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
    """Return the queue and claim instructions for the agent."""
    return {
        "queue": (db.ROOT / "agent" / "queue_instructions.md").read_text(),
        "claim": (db.ROOT / "agent" / "claim_instructions.md").read_text(),
    }


@app.get("/api/documents/search", operation_id="search_document_sections")
def search_document_sections(
    query: Annotated[str, Query(min_length=1)],
) -> dict[str, Any]:
    """Find document sections matching a query."""
    return documents.search_sections(query)


@app.get(
    "/api/documents/{document}/sections",
    operation_id="list_document_sections",
)
def list_document_sections(document: str) -> dict[str, Any]:
    """List the sections of a document."""
    result = documents.list_sections(document)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Document {document} not found.")
    return result


@app.get(
    "/api/documents/{document}/sections/{section_id}",
    operation_id="get_document_section",
)
def get_document_section(document: str, section_id: str) -> dict[str, Any]:
    """Return one section of a document."""
    if document not in documents.FILES:
        raise HTTPException(status_code=404, detail=f"Document {document} not found.")
    section = documents.get_section(document, section_id)
    if section is None:
        raise HTTPException(
            status_code=404,
            detail=f"Section {section_id} not found in {document}.",
        )
    return section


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


@app.post("/api/claims/{claim_id}/readings", operation_id="record_claim_reading")
def record_claim_reading(claim_id: str, body: ReadingBody) -> dict[str, Any]:
    """Record that a claim read one document section."""
    return claims.record_reading(claim_id, body.document, body.section_id)


@app.post("/api/claims/{claim_id}/failure", operation_id="record_claim_failure")
def record_claim_failure(claim_id: str, body: FailureBody) -> dict[str, Any]:
    """Count a failed attempt before a decision."""
    return claims.record_failure(claim_id, body.note)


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


@app.post("/api/runs", operation_id="start_run")
def start_run(body: StartRunBody) -> dict[str, Any]:
    """Start a new run with a cap."""
    return runs.start(body.cap)


@app.get("/api/runs/current", operation_id="get_current_run")
def get_current_run() -> dict[str, Any]:
    """Return the latest run with its to-do items."""
    return runs.current()


@app.post("/api/runs/{run_id}/todos", operation_id="plan_run_todos")
def plan_run_todos(run_id: int, body: PlanTodosBody) -> dict[str, Any]:
    """Set the ordered to-do items for a run."""
    return runs.plan_todos(run_id, [item.model_dump() for item in body.items])


@app.post("/api/runs/{run_id}/todos/{claim_id}", operation_id="add_run_todo")
def add_run_todo(run_id: int, claim_id: str, body: TodoTitleBody) -> dict[str, Any]:
    """Add one missed waiting claim to a run."""
    return runs.add_todo(run_id, claim_id, body.title)


@app.post(
    "/api/runs/{run_id}/todos/{claim_id}/status",
    operation_id="update_run_todo",
)
def update_run_todo(run_id: int, claim_id: str, body: TodoStatusBody) -> dict[str, Any]:
    """Set the status of one to-do item in a run."""
    return runs.update_todo(run_id, claim_id, body.status)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, body: FinishRunBody) -> dict[str, Any]:
    """Store a run's summary and finish it."""
    return runs.finish(run_id, body.summary)

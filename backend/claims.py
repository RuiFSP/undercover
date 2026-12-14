"""The claim lifecycle."""

from __future__ import annotations

from contextlib import closing
from typing import Any

from fastapi import HTTPException

from backend import db, documents

DECISIONS = ("approve", "decline", "refer")
MAX_ATTEMPTS = 2


def _claim_or_404(connection: Any, claim_id: str) -> dict[str, Any]:
    row = connection.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    return dict(row)


def _event(connection: Any, claim_id: str, note: str) -> None:
    connection.execute(
        "INSERT INTO activity (claim_id, at, note) VALUES (?, ?, ?)",
        (claim_id, db.utc_now(), note),
    )


def _detail(claim_id: str) -> dict[str, Any]:
    detail = db.get_claim_detail(claim_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    return detail


def _money(amount: float) -> str:
    return f"${amount:,.2f}"


def start(claim_id: str) -> dict[str, Any]:
    """Start work on a waiting claim."""
    with closing(db.connect()) as connection, connection:
        _claim_or_404(connection, claim_id)
        updated = connection.execute(
            "UPDATE claims SET status = 'in_progress' "
            "WHERE claim_id = ? AND status = 'waiting'",
            (claim_id,),
        )
        if updated.rowcount == 0:
            raise HTTPException(status_code=409, detail="Claim is not waiting.")
        _event(connection, claim_id, "Agent started the claim.")
    return {"claim_id": claim_id, "status": "in_progress"}


def add_activity(claim_id: str, note: str) -> dict[str, Any]:
    """Record one step on a claim."""
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] == "decided":
            raise HTTPException(
                status_code=409,
                detail="Claim is decided, so it cannot take activity.",
            )
        _event(connection, claim_id, note)
    return _detail(claim_id)


def record_reading(claim_id: str, document: str, section_id: str) -> dict[str, Any]:
    """Record that a claim read one document section."""
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] == "decided":
            raise HTTPException(
                status_code=409,
                detail="Claim is decided, so it cannot take a reading.",
            )
        if document not in documents.FILES:
            raise HTTPException(
                status_code=404, detail=f"Document {document} not found."
            )
        section = documents.get_section(document, section_id)
        if section is None:
            raise HTTPException(
                status_code=404,
                detail=f"Section {section_id} not found in {document}.",
            )
        existing = connection.execute(
            "SELECT id FROM readings WHERE claim_id = ? AND document = ? "
            "AND section_id = ?",
            (claim_id, document, section_id),
        ).fetchone()
        if existing is None:
            connection.execute(
                """
                INSERT INTO readings
                (claim_id, document, section_id, title, version, read_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    claim_id,
                    document,
                    section_id,
                    section["title"],
                    section["version"],
                    db.utc_now(),
                ),
            )
            _event(
                connection,
                claim_id,
                f"Read {documents.label(document)} section {section_id}: "
                f"{section['title']}.",
            )
    return _detail(claim_id)


def release(claim_id: str, note: str) -> dict[str, Any]:
    """Return an undecided claim in progress to the queue."""
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] != "in_progress" or row["decision"]:
            raise HTTPException(
                status_code=409,
                detail="Only an undecided claim in progress can be released.",
            )
        connection.execute(
            "UPDATE claims SET status = 'waiting' WHERE claim_id = ?", (claim_id,)
        )
        _event(connection, claim_id, f"Returned to the queue. {note}")
    return _detail(claim_id)


def record_failure(claim_id: str, note: str) -> dict[str, Any]:
    """Count a failed attempt before a decision."""
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] != "in_progress":
            raise HTTPException(
                status_code=409,
                detail=f"Claim is {row['status']}, so it cannot take a failure.",
            )
        if row["decision"]:
            raise HTTPException(status_code=409, detail="Claim already has a decision.")
        attempts = int(row["attempts"] or 0) + 1
        if attempts >= MAX_ATTEMPTS:
            status = "needs_handler"
            outcome = "Left for a handler."
        else:
            status = "waiting"
            outcome = "Returned to the queue."
        connection.execute(
            "UPDATE claims SET status = ?, attempts = ? WHERE claim_id = ?",
            (status, attempts, claim_id),
        )
        _event(
            connection,
            claim_id,
            f"Attempt {attempts} failed: {note} {outcome}",
        )
    return _detail(claim_id)


def record_decision(
    claim_id: str,
    decision: str,
    payout: float,
    reason: str,
    policy_section: str,
) -> dict[str, Any]:
    """Record the agent's decision on a claim."""
    if decision not in DECISIONS:
        raise HTTPException(status_code=422, detail="Unknown decision.")
    if decision == "approve" and payout <= 0:
        raise HTTPException(
            status_code=422, detail="An approval needs a payout above zero."
        )
    if decision != "approve" and payout != 0:
        raise HTTPException(status_code=422, detail="Only an approval has a payout.")
    limit = db.get_company()["payout_approval_limit"]
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] != "in_progress":
            raise HTTPException(
                status_code=409,
                detail=f"Claim is {row['status']}, so it cannot take a decision.",
            )
        if row["decision"]:
            raise HTTPException(status_code=409, detail="Claim already has a decision.")
        if decision == "approve" and payout > limit:
            status = "awaiting_signoff"
            note = f"Approved {_money(payout)}. Payment held for handler sign-off."
        elif decision == "approve":
            status = "in_progress"
            note = f"Approved {_money(payout)}."
        else:
            status = "decided"
            note = (
                "Declined the claim."
                if decision == "decline"
                else "Referred the claim."
            )
        connection.execute(
            """
            UPDATE claims
            SET status = ?, decision = ?, payout = ?, reason = ?,
                policy_section = ?, decided_at = ?
            WHERE claim_id = ?
            """,
            (
                status,
                decision,
                payout,
                reason,
                policy_section,
                db.utc_now(),
                claim_id,
            ),
        )
        _event(connection, claim_id, note)
    return _detail(claim_id)


def pay(claim_id: str, amount: float) -> dict[str, Any]:
    """Pay an approved claim."""
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] == "awaiting_signoff":
            raise HTTPException(
                status_code=409, detail="Payment needs handler sign-off."
            )
        if row["status"] != "in_progress":
            raise HTTPException(
                status_code=409,
                detail=f"Claim is {row['status']}, so it cannot be paid.",
            )
        if row["decision"] != "approve":
            raise HTTPException(status_code=409, detail="Claim has no approval to pay.")
        if amount != row["payout"]:
            raise HTTPException(
                status_code=409,
                detail="Payment amount must match the approved payout.",
            )
        limit = db.get_company()["payout_approval_limit"]
        if row["payout"] > limit:
            raise HTTPException(
                status_code=409, detail="Payment needs handler sign-off."
            )
        connection.execute(
            """
            UPDATE claims
            SET status = 'decided', paid_amount = ?, paid_at = ?
            WHERE claim_id = ?
            """,
            (amount, db.utc_now(), claim_id),
        )
        _event(connection, claim_id, f"Paid {_money(amount)}.")
    return _detail(claim_id)


def sign_off(claim_id: str, handler_id: str) -> dict[str, Any]:
    """Sign off an over-limit approval and pay it."""
    handlers = {handler["handler_id"]: handler for handler in db.get_handlers()}
    if handler_id not in handlers:
        raise HTTPException(status_code=404, detail=f"Handler {handler_id} not found.")
    with closing(db.connect()) as connection, connection:
        row = _claim_or_404(connection, claim_id)
        if row["status"] != "awaiting_signoff":
            raise HTTPException(
                status_code=409, detail="Claim is not waiting for sign-off."
            )
        now = db.utc_now()
        connection.execute(
            """
            UPDATE claims
            SET status = 'decided', signed_off_by = ?, signed_off_at = ?,
                paid_amount = ?, paid_at = ?
            WHERE claim_id = ?
            """,
            (handler_id, now, row["payout"], now, claim_id),
        )
        _event(
            connection,
            claim_id,
            "Signed off by "
            f"{handlers[handler_id]['name']}. Paid {_money(row['payout'])}.",
        )
    return _detail(claim_id)

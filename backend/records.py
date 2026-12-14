"""Shared record lookups and HTTP errors for backend services."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import HTTPException

from backend import db


def claim_row_or_404(connection: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim row on an open connection or raise 404."""
    row = db.claim_row(connection, claim_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    return row


def run_row_or_404(connection: sqlite3.Connection, run_id: int) -> dict[str, Any]:
    """Return a run row on an open connection or raise 404."""
    row = db.run_row(connection, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found.")
    return row


def claim_detail_or_404(claim_id: str) -> dict[str, Any]:
    """Return a claim in full or raise 404."""
    detail = db.get_claim_detail(claim_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    return detail


def run_detail_or_404(run_id: int) -> dict[str, Any]:
    """Return a run in full or raise 404."""
    detail = db.run_detail(run_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found.")
    return detail

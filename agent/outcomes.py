"""Settle decided claims and describe their outcomes."""

from __future__ import annotations

from typing import Any

from agent import api
from agent.api import ApiError

CONFLICT = 409


def settle(claim_id: str) -> dict[str, Any]:
    """Pay an approved under-limit claim if it has not been paid yet."""
    detail = api.backend.get_claim(claim_id)
    decision = detail["decision"]
    if (
        decision is None
        or decision["decision"] != "approve"
        or decision["payout"] > detail["approval_limit"]
        or detail["payment"] is not None
    ):
        return detail
    try:
        api.backend.pay_claim(claim_id, float(decision["payout"]))
    except ApiError as error:
        if error.status_code != CONFLICT:
            raise
    return api.backend.get_claim(claim_id)


def outcome_line(claim_id: str, detail: dict[str, Any]) -> str:
    """Format a claim's decision and payout for the run output."""
    decision = detail["decision"]
    kind = decision["decision"]
    if kind == "approve":
        line = f"{claim_id}: approve ${decision['payout']:,.2f}"
        if detail["status"] == "awaiting_signoff":
            line = f"{line} (awaiting sign-off)"
        return line
    return f"{claim_id}: {kind}"

"""Run the UnderCover Agent from the command line."""

from __future__ import annotations

import sys
from typing import Any

from agent import main


def waiting_claims() -> list[str]:
    """Return the waiting claim ids in queue order."""
    with main.backend() as client:
        response = client.get("/api/claims")
        response.raise_for_status()
        return [
            claim["claim_id"]
            for claim in response.json()
            if claim["status"] == "waiting"
        ]


def claim_detail(claim_id: str) -> dict[str, Any]:
    """Return one claim in full."""
    with main.backend() as client:
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        return response.json()


def claim_summary(claim_id: str) -> str:
    """Return a short summary of a claim's decision."""
    detail = claim_detail(claim_id)
    decision = detail["decision"]
    if decision is None:
        return "no decision"
    return f"{decision['decision']} ${decision['payout']:,.2f}"


def release(claim_id: str) -> None:
    """Return an undecided claim to the queue."""
    with main.backend() as client:
        response = client.post(
            f"/api/claims/{claim_id}/release",
            json={"note": "The agent stopped before recording a decision."},
        )
        response.raise_for_status()


def run_all(arguments: list[str]) -> None:
    """Run one claim, or every waiting claim."""
    claim_ids = arguments or waiting_claims()
    if not claim_ids:
        print("No waiting claims.")
        return
    for claim_id in claim_ids:
        try:
            reply = main.run(claim_id, claim_id)
        except Exception as error:
            print(f"{claim_id}: failed: {error}")
            try:
                release(claim_id)
            except Exception as release_error:
                print(f"{claim_id}: release failed: {release_error}")
            continue
        detail = claim_detail(claim_id)
        if detail["status"] == "in_progress" and detail["decision"] is None:
            print(f"{claim_id}: no decision; returned to the queue")
            try:
                release(claim_id)
            except Exception as release_error:
                print(f"{claim_id}: release failed: {release_error}")
            continue
        print(f"{claim_id}: {claim_summary(claim_id)}")
        print(reply)


if __name__ == "__main__":
    run_all(sys.argv[1:])

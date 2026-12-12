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


def claim_summary(claim_id: str) -> str:
    """Return a short summary of a claim's decision."""
    with main.backend() as client:
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        detail: dict[str, Any] = response.json()
    decision = detail["decision"]
    if decision is None:
        return "no decision"
    return f"{decision['decision']} ${decision['payout']:,.2f}"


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
            continue
        print(f"{claim_id}: {claim_summary(claim_id)}")
        print(reply)


if __name__ == "__main__":
    run_all(sys.argv[1:])

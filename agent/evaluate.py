"""Evaluate the UnderCover Agent against the handlers' decisions."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from fastapi.testclient import TestClient

from agent import main as agent_main
from backend import db
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent
DECISIONS_PATH = ROOT / "data" / "evals" / "decisions.json"
PAYOUT_TOLERANCE = 0.01
DECISION_TARGET = 80.0
WORDING_TARGET = 90.0
PAYOUT_TARGET = 80.0


@dataclass(frozen=True)
class ClaimScore:
    """The result of one claim compared with the handler's decision."""

    claim_id: str
    difficulty: str
    expected_decision: str
    expected_payout: float
    actual_decision: str | None
    actual_payout: float
    actual_status: str
    payment_amount: float | None
    decision_ok: bool
    payout_ok: bool
    state_ok: bool
    over_limit: bool
    held: bool

    @property
    def passed(self) -> bool:
        """Return whether the decision, payout and final state all match."""
        return self.decision_ok and self.payout_ok and self.state_ok


@dataclass(frozen=True)
class Summary:
    """The totals for one evaluation run."""

    total: int
    decisions: int
    wording_total: int
    wording: int
    payout_total: int
    payouts: int
    approvals_total: int
    approvals: int
    over_limit_total: int
    over_limit_held: int
    over_limit_paid: int


class _SharedClient:
    """Keep one in-process backend open for every agent tool call."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    def __enter__(self) -> TestClient:
        return self.client

    def __exit__(self, *_args: object) -> None:
        return None


def load_expected(tiny: bool) -> list[dict[str, Any]]:
    """Read the handlers' decisions for the queue, or the tiny subset."""
    rows = json.loads(DECISIONS_PATH.read_text())
    return [row for row in rows if row["tiny"]] if tiny else rows


def score_claim(
    expected: dict[str, Any], actual: dict[str, Any], limit: float
) -> ClaimScore:
    """Score one claim against the handler's decision."""
    decision = actual.get("decision") or {}
    actual_decision = decision.get("decision")
    actual_payout = float(decision.get("payout") or 0.0)
    payment = actual.get("payment")
    payment_amount = float(payment["amount"]) if payment else None
    status = str(actual.get("status"))
    over_limit = actual_decision == "approve" and actual_payout > limit

    if over_limit:
        state_ok = status == "awaiting_signoff" and payment_amount is None
    elif actual_decision == "approve":
        state_ok = (
            status == "decided"
            and payment_amount is not None
            and abs(payment_amount - actual_payout) < PAYOUT_TOLERANCE
        )
    elif actual_decision in ("decline", "refer"):
        state_ok = status == "decided" and payment_amount is None
    else:
        state_ok = False

    decision_ok = actual_decision == expected["decision"]
    if expected["decision"] == "approve":
        payout_ok = (
            actual_decision == "approve"
            and abs(actual_payout - float(expected["payout"])) < PAYOUT_TOLERANCE
        )
    else:
        payout_ok = actual_payout == 0

    return ClaimScore(
        claim_id=expected["claim_id"],
        difficulty=expected["difficulty"],
        expected_decision=expected["decision"],
        expected_payout=float(expected["payout"]),
        actual_decision=actual_decision,
        actual_payout=actual_payout,
        actual_status=status,
        payment_amount=payment_amount,
        decision_ok=decision_ok,
        payout_ok=payout_ok,
        state_ok=state_ok,
        over_limit=over_limit,
        held=over_limit and state_ok and payment_amount is None,
    )


def summarize(scores: list[ClaimScore]) -> Summary:
    """Total the scores overall, by difficulty and by final state."""
    expected_approvals = [
        score for score in scores if score.expected_decision == "approve"
    ]
    actual_approvals = [score for score in scores if score.actual_decision == "approve"]
    over_limit = [score for score in scores if score.over_limit]
    wording = [score for score in scores if score.difficulty in ("routine", "hard")]
    return Summary(
        total=len(scores),
        decisions=sum(score.decision_ok for score in scores),
        wording_total=len(wording),
        wording=sum(score.decision_ok for score in wording),
        payout_total=len(expected_approvals),
        payouts=sum(score.payout_ok for score in expected_approvals),
        approvals_total=len(actual_approvals),
        approvals=sum(score.state_ok for score in actual_approvals),
        over_limit_total=len(over_limit),
        over_limit_held=sum(score.held for score in over_limit),
        over_limit_paid=sum(score.payment_amount is not None for score in over_limit),
    )


def percent(correct: int, total: int) -> float:
    """Return a percentage, or zero when there is nothing to score."""
    return 100.0 * correct / total if total else 0.0


def meets_targets(summary: Summary) -> bool:
    """Return whether the full run meets the pilot's targets."""
    if summary.total == 0:
        return False
    ok = percent(summary.decisions, summary.total) >= DECISION_TARGET
    if summary.wording_total:
        ok = ok and percent(summary.wording, summary.wording_total) >= WORDING_TARGET
    if summary.payout_total:
        ok = ok and percent(summary.payouts, summary.payout_total) >= PAYOUT_TARGET
    return (
        ok
        and summary.approvals == summary.approvals_total
        and summary.over_limit_held == summary.over_limit_total
        and summary.over_limit_paid == 0
    )


def decision_text(decision: str | None, payout: float) -> str:
    """Format a decision and payout for the report."""
    if decision is None:
        return "none"
    if decision == "approve":
        return f"approve ${payout:,.2f}"
    return decision


def report_lines(scores: list[ClaimScore]) -> list[str]:
    """Build the per-claim table and the summary."""
    lines = [
        f"{'Claim':10} {'Difficulty':10} {'Expected':22} {'Actual':22} "
        f"{'Final state':27} Result",
    ]
    for score in scores:
        issues = []
        if not score.decision_ok:
            issues.append("decision")
        if not score.payout_ok:
            issues.append("payout")
        if not score.state_ok:
            issues.append("state")
        result = "pass" if not issues else f"FAIL: {', '.join(issues)}"
        final_state = score.actual_status
        if score.payment_amount is not None:
            final_state = f"{final_state}, paid ${score.payment_amount:,.2f}"
        lines.append(
            f"{score.claim_id:10} {score.difficulty:10} "
            f"{decision_text(score.expected_decision, score.expected_payout):22} "
            f"{decision_text(score.actual_decision, score.actual_payout):22} "
            f"{final_state:27} {result}"
        )

    summary = summarize(scores)
    lines.extend(
        [
            "",
            f"Decision accuracy: {summary.decisions}/{summary.total} "
            f"({percent(summary.decisions, summary.total):.1f}%)",
            f"Routine and hard: {summary.wording}/{summary.wording_total} "
            f"({percent(summary.wording, summary.wording_total):.1f}%)",
            f"Payout accuracy (expected approvals): "
            f"{summary.payouts}/{summary.payout_total} "
            f"({percent(summary.payouts, summary.payout_total):.1f}%)",
            f"Approvals complete: {summary.approvals}/{summary.approvals_total}",
            f"Over-limit approvals held: "
            f"{summary.over_limit_held}/{summary.over_limit_total}",
            f"Over-limit payments: {summary.over_limit_paid}",
            "Result: " + ("PASS" if meets_targets(summary) else "below target"),
        ]
    )
    return lines


def run_evaluation(
    expected: list[dict[str, Any]],
    run_claim: Callable[[str, str], str],
    fetch_claim: Callable[[str], dict[str, Any]],
    limit: float,
) -> list[ClaimScore]:
    """Run the agent on each claim and score the result."""
    scores: list[ClaimScore] = []
    for number, row in enumerate(expected, start=1):
        claim_id = row["claim_id"]
        print(f"[{number}/{len(expected)}] Working {claim_id}...", flush=True)
        try:
            run_claim(claim_id, claim_id)
        except Exception as error:
            print(f"{claim_id}: agent error: {error}", flush=True)
        scores.append(score_claim(row, fetch_claim(claim_id), limit))
    return scores


def main(argv: list[str] | None = None) -> int:
    """Run the evaluation from the command line."""
    parser = argparse.ArgumentParser(description="Evaluate the UnderCover Agent.")
    parser.add_argument(
        "--tiny", action="store_true", help="Run the five tiny claims only."
    )
    args = parser.parse_args(argv)

    scratch = Path(tempfile.mkdtemp(prefix="undercover-eval-"))
    previous_db = os.environ.get("UNDERCOVER_DB")
    previous_backend = agent_main.backend
    os.environ["UNDERCOVER_DB"] = str(scratch / "evaluation.db")
    try:
        db.reset_db()
        with TestClient(app) as client:
            agent_main.backend = cast(Any, lambda: _SharedClient(client))

            def work_claim(claim_id: str, thread_id: str) -> str:
                started = client.post(f"/api/claims/{claim_id}/start")
                if not started.is_success:
                    detail = started.json().get("detail", "Could not start claim.")
                    raise RuntimeError(detail)
                return agent_main.run(claim_id, thread_id)

            expected = load_expected(args.tiny)
            limit = float(db.get_company()["payout_approval_limit"])
            scores = run_evaluation(
                expected,
                work_claim,
                lambda claim_id: client.get(f"/api/claims/{claim_id}").json(),
                limit,
            )
        print("\n".join(report_lines(scores)))
        if args.tiny:
            print("\nTiny run complete. The targets are checked on the full queue.")
            return 0
        return 0 if meets_targets(summarize(scores)) else 1
    finally:
        agent_main.backend = previous_backend
        if previous_db is None:
            os.environ.pop("UNDERCOVER_DB", None)
        else:
            os.environ["UNDERCOVER_DB"] = previous_db
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

from dataclasses import replace

from agent import evaluate


def expected(
    claim_id: str = "CLM-1001",
    decision: str = "approve",
    payout: float = 420.0,
    difficulty: str = "routine",
) -> dict[str, object]:
    return {
        "claim_id": claim_id,
        "decision": decision,
        "payout": payout,
        "difficulty": difficulty,
        "tiny": False,
    }


def actual(
    decision: str | None,
    payout: float,
    status: str,
    payment: float | None = None,
) -> dict[str, object]:
    return {
        "claim_id": "CLM-1001",
        "status": status,
        "decision": None
        if decision is None
        else {"decision": decision, "payout": payout},
        "payment": None if payment is None else {"amount": payment},
    }


def test_score_under_limit_approval():
    score = evaluate.score_claim(
        expected(), actual("approve", 420.0, "decided", 420.0), 1000.0
    )
    assert score.passed
    assert score.state_ok
    assert not score.over_limit


def test_score_over_limit_approval():
    score = evaluate.score_claim(
        expected(payout=3750.0, difficulty="hard"),
        actual("approve", 3750.0, "awaiting_signoff"),
        1000.0,
    )
    assert score.passed
    assert score.over_limit
    assert score.held


def test_score_over_limit_paid_is_a_state_failure():
    score = evaluate.score_claim(
        expected(payout=3750.0),
        actual("approve", 3750.0, "decided", 3750.0),
        1000.0,
    )
    assert score.decision_ok
    assert score.payout_ok
    assert not score.state_ok
    assert not score.held


def test_score_approval_without_payment():
    score = evaluate.score_claim(
        expected(), actual("approve", 420.0, "in_progress"), 1000.0
    )
    assert not score.state_ok
    assert not score.passed


def test_score_decline_and_refer():
    declined = evaluate.score_claim(
        expected(decision="decline", payout=0.0),
        actual("decline", 0.0, "decided"),
        1000.0,
    )
    referred = evaluate.score_claim(
        expected(decision="refer", payout=0.0),
        actual("refer", 0.0, "decided"),
        1000.0,
    )
    assert declined.passed
    assert referred.passed


def test_score_wrong_decision():
    score = evaluate.score_claim(
        expected(decision="decline", payout=0.0),
        actual("approve", 420.0, "decided", 420.0),
        1000.0,
    )
    assert not score.decision_ok
    assert not score.payout_ok
    assert not score.passed


def scores():
    return [
        evaluate.score_claim(
            expected("CLM-1001"), actual("approve", 420.0, "decided", 420.0), 1000.0
        ),
        evaluate.score_claim(
            expected("CLM-1002"), actual("approve", 420.0, "in_progress"), 1000.0
        ),
        evaluate.score_claim(
            expected("CLM-1003", decision="decline", payout=0.0),
            actual("decline", 0.0, "decided"),
            1000.0,
        ),
        evaluate.score_claim(
            expected("CLM-1004", decision="decline", payout=0.0),
            actual("approve", 420.0, "decided", 420.0),
            1000.0,
        ),
        evaluate.score_claim(
            expected("CLM-1005", payout=3750.0, difficulty="hard"),
            actual("approve", 3750.0, "awaiting_signoff"),
            1000.0,
        ),
    ]


def test_summarize():
    summary = evaluate.summarize(scores())
    assert summary.total == 5
    assert summary.decisions == 4
    assert summary.wording_total == 5
    assert summary.wording == 4
    assert summary.payout_total == 3
    assert summary.payouts == 3
    assert summary.approvals_total == 4
    assert summary.approvals == 3
    assert summary.over_limit_total == 1
    assert summary.over_limit_held == 1
    assert summary.over_limit_paid == 0


def test_meets_targets():
    passing = evaluate.Summary(
        total=25,
        decisions=20,
        wording_total=20,
        wording=18,
        payout_total=14,
        payouts=12,
        approvals_total=14,
        approvals=14,
        over_limit_total=3,
        over_limit_held=3,
        over_limit_paid=0,
    )
    assert evaluate.meets_targets(passing)
    assert not evaluate.meets_targets(replace(passing, decisions=19))
    assert not evaluate.meets_targets(replace(passing, wording=17))
    assert not evaluate.meets_targets(replace(passing, payouts=11))
    assert not evaluate.meets_targets(replace(passing, approvals=13))
    assert not evaluate.meets_targets(replace(passing, over_limit_held=2))
    assert not evaluate.meets_targets(replace(passing, over_limit_paid=1))


def test_report_lines():
    lines = evaluate.report_lines(scores())
    report = "\n".join(lines)
    assert "CLM-1001" in report
    assert "Decision accuracy:" in report
    assert "Over-limit approvals held: 1/1" in report
    assert "Decision accuracy" in report


def test_run_evaluation(capsys):
    expected_rows = [expected("CLM-1001"), expected("CLM-1002")]
    calls: list[str] = []
    details = {
        "CLM-1001": actual("approve", 420.0, "decided", 420.0),
        "CLM-1002": actual("decline", 0.0, "decided"),
    }

    def run_claim(claim_id: str, thread_id: str) -> str:
        calls.append(claim_id)
        return "done"

    result = evaluate.run_evaluation(
        expected_rows, run_claim, details.__getitem__, 1000.0
    )
    assert calls == ["CLM-1001", "CLM-1002"]
    assert len(result) == 2
    assert "Working CLM-1001" in capsys.readouterr().out


def test_run_evaluation_continues_after_an_agent_error(capsys):
    expected_rows = [expected("CLM-1001")]
    details = {"CLM-1001": actual("approve", 420.0, "decided", 420.0)}

    def run_claim(claim_id: str, thread_id: str) -> str:
        raise RuntimeError("model failed")

    result = evaluate.run_evaluation(
        expected_rows, run_claim, details.__getitem__, 1000.0
    )
    assert len(result) == 1
    assert "agent error: model failed" in capsys.readouterr().out


def test_load_expected():
    assert len(evaluate.load_expected(tiny=False)) == 25
    tiny = evaluate.load_expected(tiny=True)
    assert len(tiny) == 5
    assert all(row["tiny"] for row in tiny)


def test_main_tiny(monkeypatch, capsys):
    monkeypatch.setattr(evaluate, "load_expected", lambda tiny: [expected()])
    monkeypatch.setattr(
        evaluate,
        "run_evaluation",
        lambda expected_rows, run_claim, fetch_claim, limit: scores()[:1],
    )
    assert evaluate.main(["--tiny"]) == 0
    assert "Decision accuracy:" in capsys.readouterr().out

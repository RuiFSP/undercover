from fastapi.testclient import TestClient

from agent import __main__ as cli
from agent import main
from backend.main import app


def use_backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def test_waiting_claims(client, monkeypatch):
    use_backend(monkeypatch)
    assert cli.waiting_claims() == [f"CLM-{number}" for number in range(1001, 1026)]


def test_claim_summary(client, monkeypatch):
    use_backend(monkeypatch)
    assert cli.claim_summary("CLM-1001") == "no decision"
    client.post("/api/claims/CLM-1001/start")
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "approve",
            "payout": 420.0,
            "reason": "The delay was covered. The receipts support the costs.",
            "policy_section": "Section 3: Trip Delay",
        },
    )
    assert cli.claim_summary("CLM-1001") == "approve $420.00"


def test_run_all_reports_no_waiting_claims(monkeypatch, capsys):
    monkeypatch.setattr(cli, "waiting_claims", lambda: [])
    cli.run_all([])
    assert capsys.readouterr().out == "No waiting claims.\n"


def test_run_all_reports_a_failure_and_continues(client, monkeypatch, capsys):
    use_backend(monkeypatch)
    client.post("/api/claims/CLM-1001/start")
    monkeypatch.setattr(cli, "waiting_claims", lambda: ["CLM-1001", "CLM-1002"])

    def fake_run(claim_id: str, thread_id: str) -> str:
        if claim_id == "CLM-1001":
            raise RuntimeError("model failed")
        return "Done."

    monkeypatch.setattr(cli.main, "run", fake_run)
    cli.run_all([])
    output = capsys.readouterr().out
    assert "CLM-1001: failed: model failed" in output
    assert "CLM-1002: no decision" in output
    assert "Done." in output
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_run_all_releases_a_claim_left_without_a_decision(client, monkeypatch, capsys):
    use_backend(monkeypatch)
    monkeypatch.setattr(cli, "waiting_claims", lambda: ["CLM-1002"])

    def fake_run(claim_id: str, thread_id: str) -> str:
        client.post(f"/api/claims/{claim_id}/start")
        return "I need more time."

    monkeypatch.setattr(cli.main, "run", fake_run)
    cli.run_all([])
    output = capsys.readouterr().out
    assert "CLM-1002: no decision; returned to the queue" in output
    detail = client.get("/api/claims/CLM-1002").json()
    assert detail["status"] == "waiting"
    assert (
        detail["activity"][-1]["note"]
        == "Returned to the queue. The agent stopped before recording a decision."
    )


def test_run_all_takes_claim_ids_from_the_command_line(client, monkeypatch, capsys):
    use_backend(monkeypatch)
    monkeypatch.setattr(cli.main, "run", lambda claim_id, thread_id: "Done.")
    cli.run_all(["CLM-1001"])
    assert "CLM-1001: no decision" in capsys.readouterr().out

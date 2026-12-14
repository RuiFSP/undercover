import sys

import pytest

from agent import __main__ as cli
from agent.harness import RunResult


def test_no_waiting_claims(monkeypatch, capsys):
    monkeypatch.setattr(cli.harness, "run_queue", lambda **_kwargs: None)
    assert cli.main([]) == 0
    assert capsys.readouterr().out == "No waiting claims.\n"


def test_prints_lines_and_summary(monkeypatch, capsys):
    captured = {}

    def fake_run_queue(claim_id=None, cap=None):
        captured["claim_id"] = claim_id
        captured["cap"] = cap
        return RunResult(
            run_id=1,
            lines=["CLM-1001: approve $420.00"],
            summary=(
                "Worked 1 claims: 1 approved, 0 declined, 0 referred, "
                "0 left for handler."
            ),
        )

    monkeypatch.setattr(cli.harness, "run_queue", fake_run_queue)
    assert cli.main(["--cap", "5"]) == 0
    assert captured == {"claim_id": None, "cap": 5}
    output = capsys.readouterr().out
    assert "CLM-1001: approve $420.00" in output
    assert "Worked 1 claims" in output


def test_parses_a_named_claim(monkeypatch):
    captured = {}

    def fake_run_queue(claim_id=None, cap=None):
        captured["claim_id"] = claim_id
        captured["cap"] = cap

    monkeypatch.setattr(cli.harness, "run_queue", fake_run_queue)
    assert cli.main(["CLM-1002"]) == 0
    assert captured == {"claim_id": "CLM-1002", "cap": None}


def test_rejects_bad_arguments():
    with pytest.raises(SystemExit):
        cli.parse_args(["--cap", "5", "CLM-1001"])
    with pytest.raises(SystemExit):
        cli.parse_args(["--cap", "0"])
    with pytest.raises(SystemExit):
        cli.parse_args(["--cap", "many"])


def test_main_reads_sys_argv(monkeypatch):
    captured = {}

    def fake_run_queue(claim_id=None, cap=None):
        captured["claim_id"] = claim_id
        captured["cap"] = cap

    monkeypatch.setattr(cli.harness, "run_queue", fake_run_queue)
    monkeypatch.setattr(sys, "argv", ["agent", "--cap", "5"])
    assert cli.main() == 0
    assert captured == {"claim_id": None, "cap": 5}

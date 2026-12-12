from pathlib import Path

from backend import db

ROOT = Path(__file__).resolve().parents[2]


def test_queue(client):
    response = client.get("/api/claims")
    assert response.status_code == 200
    claims = response.json()
    assert len(claims) == 25
    assert [claim["claim_id"] for claim in claims] == sorted(
        claim["claim_id"] for claim in claims
    )
    assert all(claim["status"] == "waiting" for claim in claims)
    assert "CLM-1901" not in {claim["claim_id"] for claim in claims}
    first = claims[0]
    assert first["claim_id"] == "CLM-1001"
    assert first["customer_name"] == "Maya Patel"
    assert first["claim_type"] == "trip_delay"
    assert first["amount_claimed"] == 420.0
    assert (
        first["summary"]
        == "Flight home canceled by the airline, rebooked the next morning"
    )


def test_claim_detail(client):
    response = client.get("/api/claims/CLM-1001")
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "waiting"
    assert claim["claim"]["story"].startswith("My flight home from Rome")
    assert len(claim["claim"]["items"]) == 3
    assert len(claim["claim"]["documents"]) == 4
    assert claim["policy"]["policy_id"] == "POL-2001"
    assert claim["policy"]["plan"] == "premium"
    assert claim["customer"]["name"] == "Maya Patel"
    assert len(claim["customer"]["previous_claims"]) == 1
    assert claim["plan"]["name"] == "UnderCover Premium"
    assert claim["approval_limit"] == 1000.0
    assert claim["currency"] == "USD"
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["activity"] == []


def test_unknown_claim(client):
    response = client.get("/api/claims/CLM-9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Claim CLM-9999 not found."


def test_instructions(client):
    response = client.get("/api/instructions")
    assert response.status_code == 200
    expected = (ROOT / "agent" / "instructions.md").read_text()
    assert response.json()["instructions"] == expected


def test_policy_wording(client):
    response = client.get("/api/policy-wording")
    assert response.status_code == 200
    wording = response.json()
    assert wording["version"] == "2026.1"
    assert "Trip Cancellation and Interruption" in wording["text"]
    assert wording["text"] == (db.DATA_DIR / "policy_wording.md").read_text()


def test_handlers(client):
    response = client.get("/api/handlers")
    assert response.status_code == 200
    handlers = response.json()
    assert len(handlers) == 3
    assert handlers[0]["handler_id"] == "HND-01"
    assert handlers[0]["name"] == "Dana Whitfield"


def test_operations_are_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    operations = {
        method["operationId"]: method
        for path in paths.values()
        for method in path.values()
    }
    assert set(operations) == {
        "health",
        "list_claims",
        "get_claim",
        "get_instructions",
        "get_policy_wording",
        "list_handlers",
        "start_claim",
        "add_claim_activity",
        "release_claim",
        "record_claim_decision",
        "pay_claim",
        "sign_off_claim",
    }
    assert all(method.get("description") for method in operations.values())

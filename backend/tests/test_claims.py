from pathlib import Path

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
    assert claim["readings"] == []


def test_unknown_claim(client):
    response = client.get("/api/claims/CLM-9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Claim CLM-9999 not found."


def test_instructions(client):
    response = client.get("/api/instructions")
    assert response.status_code == 200
    body = response.json()
    assert body["queue"] == (ROOT / "agent" / "queue_instructions.md").read_text()
    assert body["claim"] == (ROOT / "agent" / "claim_instructions.md").read_text()
    assert "data/evals" not in body["claim"]
    assert "claims manual" in body["claim"]


def test_document_sections(client):
    manual = client.get("/api/documents/claims_manual/sections")
    assert manual.status_code == 200
    body = manual.json()
    assert body["version"] == "2026.2"
    assert len(body["sections"]) == 14
    assert body["sections"][6] == {
        "section_id": "7",
        "title": "Interpretation notes",
    }
    wording = client.get("/api/documents/policy_wording/sections").json()
    assert wording["version"] == "2026.1"
    assert len(wording["sections"]) == 12
    assert client.get("/api/documents/unknown/sections").status_code == 404


def test_document_section(client):
    response = client.get("/api/documents/claims_manual/sections/7")
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Interpretation notes"
    assert "Wild animals" in body["text"]
    assert body["version"] == "2026.2"
    assert client.get("/api/documents/claims_manual/sections/99").status_code == 404
    assert client.get("/api/documents/unknown/sections/1").status_code == 404


def test_document_search(client):
    wild = client.get("/api/documents/search", params={"query": "wild animals"}).json()[
        "matches"
    ]
    assert wild[0]["document"] == "claims_manual"
    assert wild[0]["section_id"] == "7"
    assert len(wild) <= 8
    meals = client.get(
        "/api/documents/search", params={"query": "meals without receipts"}
    ).json()["matches"]
    assert any(
        match["document"] == "claims_manual" and match["section_id"] == "10"
        for match in meals
    )
    delay = client.get("/api/documents/search", params={"query": "trip delay"}).json()
    assert any(
        match["document"] == "policy_wording" and match["section_id"] == "3"
        for match in delay["matches"]
    )
    assert (
        client.get("/api/documents/search", params={"query": "zzzzzz"}).json()[
            "matches"
        ]
        == []
    )
    assert (
        client.get("/api/documents/search", params={"query": "!!!"}).json()["matches"]
        == []
    )
    assert client.get("/api/documents/search", params={"query": ""}).status_code == 422
    assert client.get("/api/documents/search").status_code == 422


def test_claim_reading_is_recorded_once(client):
    payload = {"document": "policy_wording", "section_id": "3"}
    first = client.post("/api/claims/CLM-1001/readings", json=payload)
    assert first.status_code == 200
    second = client.post("/api/claims/CLM-1001/readings", json=payload)
    assert second.status_code == 200
    detail = client.get("/api/claims/CLM-1001").json()
    assert len(detail["readings"]) == 1
    reading = detail["readings"][0]
    assert reading["document"] == "policy_wording"
    assert reading["section_id"] == "3"
    assert reading["title"] == "Trip Delay"
    assert reading["version"] == "2026.1"
    notes = [event["note"] for event in detail["activity"]]
    assert notes == ["Read Policy wording section 3: Trip Delay."]


def test_claim_reading_refusals(client):
    payload = {"document": "claims_manual", "section_id": "7"}
    assert client.post("/api/claims/CLM-9999/readings", json=payload).status_code == 404
    assert (
        client.post(
            "/api/claims/CLM-1001/readings",
            json={"document": "other", "section_id": "1"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/claims/CLM-1001/readings",
            json={"document": "claims_manual", "section_id": "99"},
        ).status_code
        == 404
    )
    client.post("/api/claims/CLM-1003/start")
    client.post(
        "/api/claims/CLM-1003/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "The treatment can wait.",
            "policy_section": "Section 7: Emergency Medical",
        },
    )
    assert client.post("/api/claims/CLM-1003/readings", json=payload).status_code == 409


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
        "list_document_sections",
        "get_document_section",
        "search_document_sections",
        "record_claim_reading",
        "list_handlers",
        "start_claim",
        "add_claim_activity",
        "release_claim",
        "record_claim_decision",
        "pay_claim",
        "sign_off_claim",
        "record_claim_failure",
        "start_run",
        "get_current_run",
        "plan_run_todos",
        "add_run_todo",
        "update_run_todo",
        "finish_run",
    }
    assert all(method.get("description") for method in operations.values())

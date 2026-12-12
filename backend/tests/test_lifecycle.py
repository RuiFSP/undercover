def start(client, claim_id: str):
    response = client.post(f"/api/claims/{claim_id}/start")
    assert response.status_code == 200
    return response.json()


def decide(client, claim_id: str, **changes: object):
    payload: dict[str, object] = {
        "decision": "approve",
        "payout": 420.0,
        "reason": "The delay was covered. The receipts support the costs.",
        "policy_section": "Section 3: Trip Delay",
    }
    payload.update(changes)
    return client.post(f"/api/claims/{claim_id}/decision", json=payload)


def test_start_twice(client):
    first = start(client, "CLM-1002")
    assert first["status"] == "in_progress"
    detail = client.get("/api/claims/CLM-1002").json()
    assert detail["activity"][0]["note"] == "Agent started the claim."
    second = client.post("/api/claims/CLM-1002/start")
    assert second.status_code == 409
    assert second.json()["detail"] == "Claim is not waiting."


def test_activity_is_allowed_before_the_start(client):
    response = client.post(
        "/api/claims/CLM-1001/activity", json={"note": "Read the claim."}
    )
    assert response.status_code == 200
    assert response.json()["activity"][0]["note"] == "Read the claim."


def test_activity_is_kept_in_order(client):
    start(client, "CLM-1001")
    response = client.post(
        "/api/claims/CLM-1001/activity", json={"note": "Checked the delay length."}
    )
    assert response.status_code == 200
    notes = [event["note"] for event in response.json()["activity"]]
    assert notes == [
        "Agent started the claim.",
        "Checked the delay length.",
    ]


def test_activity_is_allowed_while_waiting_for_sign_off(client):
    start(client, "CLM-1002")
    assert (
        decide(client, "CLM-1002", payout=1150.0).json()["status"] == "awaiting_signoff"
    )
    response = client.post(
        "/api/claims/CLM-1002/activity",
        json={"note": "The payout is held for sign-off."},
    )
    assert response.status_code == 200
    assert response.json()["activity"][-1]["note"] == "The payout is held for sign-off."


def test_over_limit_payout_is_blocked_until_sign_off(client):
    start(client, "CLM-1002")
    decision = decide(
        client,
        "CLM-1002",
        payout=1150.0,
        reason="The suitcase was lost and the items are covered.",
        policy_section="Section 5: Baggage and Personal Effects",
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "awaiting_signoff"
    assert decision.json()["decision"]["payout"] == 1150.0

    payment = client.post("/api/claims/CLM-1002/payment", json={"amount": 1150.0})
    assert payment.status_code == 409
    assert payment.json()["detail"] == "Payment needs handler sign-off."

    sign_off = client.post(
        "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-01"}
    )
    assert sign_off.status_code == 200
    detail = sign_off.json()
    assert detail["status"] == "decided"
    assert detail["payment"]["amount"] == 1150.0
    assert detail["payment"]["signed_off_by"] == "HND-01"
    assert detail["payment"]["signed_off_by_name"] == "Dana Whitfield"
    assert (
        detail["activity"][-1]["note"]
        == "Signed off by Dana Whitfield. Paid $1,150.00."
    )


def test_under_limit_payout_is_paid_and_decided(client):
    start(client, "CLM-1001")
    decision = decide(client, "CLM-1001")
    assert decision.status_code == 200
    assert decision.json()["status"] == "in_progress"

    payment = client.post("/api/claims/CLM-1001/payment", json={"amount": 420.0})
    assert payment.status_code == 200
    detail = payment.json()
    assert detail["status"] == "decided"
    assert detail["payment"]["amount"] == 420.0
    assert detail["payment"]["signed_off_by"] is None
    assert detail["activity"][-1]["note"] == "Paid $420.00."
    queue = client.get("/api/claims").json()
    assert (
        next(claim for claim in queue if claim["claim_id"] == "CLM-1001")["status"]
        == "decided"
    )


def test_decline_and_refer_are_decided_without_payment(client):
    start(client, "CLM-1003")
    declined = decide(
        client,
        "CLM-1003",
        decision="decline",
        payout=0,
        reason="The treatment can reasonably wait until the customer is home.",
        policy_section="Section 7: Emergency Medical",
    )
    assert declined.status_code == 200
    assert declined.json()["status"] == "decided"
    assert declined.json()["decision"]["decision"] == "decline"
    assert declined.json()["payment"] is None

    start(client, "CLM-1004")
    referred = decide(
        client,
        "CLM-1004",
        decision="refer",
        payout=0,
        reason="The delayed baggage report is missing.",
        policy_section="Section 4: Baggage Delay",
    )
    assert referred.status_code == 200
    assert referred.json()["status"] == "decided"
    assert referred.json()["decision"]["decision"] == "refer"
    assert referred.json()["payment"] is None


def test_payment_refusals(client):
    response = client.post("/api/claims/CLM-1001/payment", json={"amount": 420.0})
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim is waiting, so it cannot be paid."

    start(client, "CLM-1005")
    response = client.post("/api/claims/CLM-1005/payment", json={"amount": 420.0})
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim has no approval to pay."

    assert decide(client, "CLM-1005", decision="decline", payout=0).status_code == 200
    response = client.post("/api/claims/CLM-1005/payment", json={"amount": 420.0})
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim is decided, so it cannot be paid."

    start(client, "CLM-1006")
    assert decide(client, "CLM-1006", payout=425.0).status_code == 200
    response = client.post("/api/claims/CLM-1006/payment", json={"amount": 400.0})
    assert response.status_code == 409
    assert response.json()["detail"] == "Payment amount must match the approved payout."

    start(client, "CLM-1007")
    assert decide(client, "CLM-1007", payout=1099.0).status_code == 200
    assert (
        client.post("/api/claims/CLM-1007/payment", json={"amount": 1099.0}).status_code
        == 409
    )
    assert (
        client.post(
            "/api/claims/CLM-1007/sign-off", json={"handler_id": "HND-02"}
        ).status_code
        == 200
    )
    response = client.post("/api/claims/CLM-1007/payment", json={"amount": 1099.0})
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim is decided, so it cannot be paid."


def test_sign_off_refusals(client):
    response = client.post(
        "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim is not waiting for sign-off."

    start(client, "CLM-1002")
    assert decide(client, "CLM-1002", payout=1150.0).status_code == 200
    response = client.post(
        "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-99"}
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Handler HND-99 not found."


def test_decision_refusals(client):
    response = decide(client, "CLM-1001")
    assert response.status_code == 409
    assert (
        response.json()["detail"] == "Claim is waiting, so it cannot take a decision."
    )

    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", decision="approve", payout=0).status_code == 422
    assert decide(client, "CLM-1001", decision="decline", payout=10).status_code == 422

    assert decide(client, "CLM-1001").status_code == 200
    response = decide(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim already has a decision."


def test_release_returns_an_undecided_claim_to_the_queue(client):
    start(client, "CLM-1004")
    response = client.post(
        "/api/claims/CLM-1004/release",
        json={"note": "The agent stopped before recording a decision."},
    )
    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "waiting"
    assert detail["decision"] is None
    assert (
        detail["activity"][-1]["note"]
        == "Returned to the queue. The agent stopped before recording a decision."
    )

    again = client.post(
        "/api/claims/CLM-1004/release",
        json={"note": "The agent stopped before recording a decision."},
    )
    assert again.status_code == 409
    assert (
        again.json()["detail"] == "Only an undecided claim in progress can be released."
    )


def test_release_refuses_a_claim_with_a_decision(client):
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001").status_code == 200
    response = client.post(
        "/api/claims/CLM-1001/release",
        json={"note": "The agent stopped before recording a decision."},
    )
    assert response.status_code == 409


def test_release_unknown_claim(client):
    response = client.post(
        "/api/claims/CLM-9999/release",
        json={"note": "The agent stopped before recording a decision."},
    )
    assert response.status_code == 404


def test_activity_after_decision_is_refused(client):
    start(client, "CLM-1003")
    assert (
        decide(
            client, "CLM-1003", decision="decline", payout=0, policy_section="Section 9"
        ).status_code
        == 200
    )
    response = client.post("/api/claims/CLM-1003/activity", json={"note": "Done."})
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim is decided, so it cannot take activity."


def test_unknown_claims(client):
    assert client.post("/api/claims/CLM-9999/start").status_code == 404
    assert (
        client.post(
            "/api/claims/CLM-9999/activity", json={"note": "Read the claim."}
        ).status_code
        == 404
    )
    assert decide(client, "CLM-9999").status_code == 404
    assert (
        client.post("/api/claims/CLM-9999/payment", json={"amount": 1.0}).status_code
        == 404
    )
    assert (
        client.post(
            "/api/claims/CLM-9999/sign-off", json={"handler_id": "HND-01"}
        ).status_code
        == 404
    )


def test_the_four_queue_states(client):
    start(client, "CLM-1001")
    start(client, "CLM-1002")
    assert decide(client, "CLM-1002", payout=1150.0).status_code == 200
    start(client, "CLM-1003")
    assert decide(client, "CLM-1003", decision="decline", payout=0).status_code == 200
    queue = client.get("/api/claims").json()
    statuses = {claim["status"] for claim in queue}
    assert statuses == {"waiting", "in_progress", "awaiting_signoff", "decided"}

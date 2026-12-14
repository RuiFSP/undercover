def start_run(client, cap: int = 5):
    response = client.post("/api/runs", json={"cap": cap})
    assert response.status_code == 200
    return response.json()


def waiting_items(count: int):
    ids = [f"CLM-{number}" for number in range(1001, 1001 + count)]
    return [{"claim_id": claim_id, "title": f"Review {claim_id}"} for claim_id in ids]


def test_no_current_run(client):
    response = client.get("/api/runs/current")
    assert response.status_code == 404
    assert response.json()["detail"] == "No run has been started."


def test_start_run_is_current(client):
    run = start_run(client)
    assert run["cap"] == 5
    assert run["status"] == "running"
    assert run["summary"] is None
    assert run["finished_at"] is None
    assert run["todos"] == []
    current = client.get("/api/runs/current").json()
    assert current["run_id"] == run["run_id"]
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422


def test_plan_run_todos_validates_cap_and_claims(client):
    run = start_run(client)
    run_id = run["run_id"]
    too_many = client.post(
        f"/api/runs/{run_id}/todos", json={"items": waiting_items(6)}
    )
    assert too_many.status_code == 422
    duplicate = client.post(
        f"/api/runs/{run_id}/todos",
        json={
            "items": [
                {"claim_id": "CLM-1001", "title": "One"},
                {"claim_id": "CLM-1001", "title": "Again"},
            ]
        },
    )
    assert duplicate.status_code == 422
    unknown = client.post(
        f"/api/runs/{run_id}/todos",
        json={"items": [{"claim_id": "CLM-9999", "title": "Missing"}]},
    )
    assert unknown.status_code == 404
    client.post("/api/claims/CLM-1003/start")
    not_waiting = client.post(
        f"/api/runs/{run_id}/todos",
        json={"items": [{"claim_id": "CLM-1003", "title": "Started"}]},
    )
    assert not_waiting.status_code == 409
    assert (
        client.post(f"/api/runs/{run_id}/todos", json={"items": []}).status_code == 422
    )


def test_plan_run_todos_sets_order(client):
    run = start_run(client)
    run_id = run["run_id"]
    items = [
        {"claim_id": "CLM-1005", "title": "Review CLM-1005"},
        {"claim_id": "CLM-1001", "title": "Review CLM-1001"},
        {"claim_id": "CLM-1003", "title": "Review CLM-1003"},
    ]
    response = client.post(f"/api/runs/{run_id}/todos", json={"items": items})
    assert response.status_code == 200
    todos = response.json()["todos"]
    assert [todo["claim_id"] for todo in todos] == [
        "CLM-1005",
        "CLM-1001",
        "CLM-1003",
    ]
    assert [todo["position"] for todo in todos] == [1, 2, 3]
    assert all(todo["status"] == "todo" for todo in todos)


def test_add_todo_checks_cap_and_duplicates(client):
    run = start_run(client, cap=2)
    run_id = run["run_id"]
    assert (
        client.post(
            f"/api/runs/{run_id}/todos",
            json={"items": waiting_items(2)},
        ).status_code
        == 200
    )
    over_cap = client.post(
        f"/api/runs/{run_id}/todos/CLM-1003", json={"title": "Extra"}
    )
    assert over_cap.status_code == 409
    duplicate = client.post(
        f"/api/runs/{run_id}/todos/CLM-1001", json={"title": "Again"}
    )
    assert duplicate.status_code == 409

    second_run = start_run(client, cap=2)["run_id"]
    added = client.post(
        f"/api/runs/{second_run}/todos/CLM-1004", json={"title": "Review CLM-1004"}
    )
    assert added.status_code == 200
    assert added.json()["todos"][0]["position"] == 1
    client.post("/api/claims/CLM-1005/start")
    not_waiting = client.post(
        f"/api/runs/{second_run}/todos/CLM-1005", json={"title": "Started"}
    )
    assert not_waiting.status_code == 409


def test_update_todo_statuses(client):
    run = start_run(client)
    run_id = run["run_id"]
    client.post(
        f"/api/runs/{run_id}/todos",
        json={"items": waiting_items(1)},
    )
    for status in ("in_progress", "done", "left_for_handler", "todo"):
        updated = client.post(
            f"/api/runs/{run_id}/todos/CLM-1001/status",
            json={"status": status},
        )
        assert updated.status_code == 200
        assert updated.json()["todos"][0]["status"] == status
    invalid = client.post(
        f"/api/runs/{run_id}/todos/CLM-1001/status",
        json={"status": "finished"},
    )
    assert invalid.status_code == 422
    missing = client.post(
        f"/api/runs/{run_id}/todos/CLM-1002/status",
        json={"status": "done"},
    )
    assert missing.status_code == 404


def test_finish_run_and_supersede(client):
    first = start_run(client)
    finished = client.post(
        f"/api/runs/{first['run_id']}/finish",
        json={"summary": "Worked 1 claim."},
    )
    assert finished.status_code == 200
    detail = finished.json()
    assert detail["status"] == "finished"
    assert detail["summary"] == "Worked 1 claim."
    assert detail["finished_at"] is not None
    assert (
        client.post(
            f"/api/runs/{first['run_id']}/finish",
            json={"summary": "Again."},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/runs/{first['run_id']}/todos/CLM-1001/status",
            json={"status": "done"},
        ).status_code
        == 409
    )

    running = start_run(client)
    superseded = client.post("/api/runs", json={"cap": 3}).json()
    assert superseded["run_id"] != running["run_id"]
    current = client.get("/api/runs/current").json()
    assert current["run_id"] == superseded["run_id"]
    old = client.post(
        f"/api/runs/{running['run_id']}/todos/CLM-1001/status",
        json={"status": "done"},
    )
    assert old.status_code == 409
    old_run = client.get("/api/runs/current").json()
    assert old_run["run_id"] == superseded["run_id"]


def test_failure_returns_to_queue_then_left_for_handler(client):
    client.post("/api/claims/CLM-1001/start")
    first = client.post(
        "/api/claims/CLM-1001/failure", json={"note": "Provider timeout."}
    )
    assert first.status_code == 200
    detail = first.json()
    assert detail["status"] == "waiting"
    assert detail["attempts"] == 1
    assert detail["activity"][-1]["note"] == (
        "Attempt 1 failed: Provider timeout. Returned to the queue."
    )
    client.post("/api/claims/CLM-1001/start")
    second = client.post(
        "/api/claims/CLM-1001/failure", json={"note": "Provider timeout."}
    )
    assert second.status_code == 200
    detail = second.json()
    assert detail["status"] == "needs_handler"
    assert detail["attempts"] == 2
    assert detail["activity"][-1]["note"] == (
        "Attempt 2 failed: Provider timeout. Left for a handler."
    )
    queue = client.get("/api/claims").json()
    assert next(c for c in queue if c["claim_id"] == "CLM-1001")["status"] == (
        "needs_handler"
    )
    third = client.post("/api/claims/CLM-1001/failure", json={"note": "Again."})
    assert third.status_code == 409
    assert client.post("/api/claims/CLM-1001/start").status_code == 409


def test_failure_refusals_and_no_duplicate_decision(client):
    assert (
        client.post(
            "/api/claims/CLM-1001/failure", json={"note": "Not started."}
        ).status_code
        == 409
    )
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
    assert (
        client.post(
            "/api/claims/CLM-1001/failure", json={"note": "After decision."}
        ).status_code
        == 409
    )
    assert (
        client.post("/api/claims/CLM-1001/payment", json={"amount": 420.0}).status_code
        == 200
    )
    assert (
        client.post("/api/claims/CLM-1001/payment", json={"amount": 420.0}).status_code
        == 409
    )
    assert (
        client.post(
            "/api/claims/CLM-1001/decision",
            json={
                "decision": "approve",
                "payout": 420.0,
                "reason": "Again.",
                "policy_section": "Section 3: Trip Delay",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/claims/CLM-9999/failure", json={"note": "Missing."}
        ).status_code
        == 404
    )

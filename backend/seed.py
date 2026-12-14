"""Seed the UnderCover database from the business data files."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend import db


def _load(name: str) -> Any:
    return json.loads((db.DATA_DIR / name).read_text())


def seed(connection: sqlite3.Connection) -> int:
    """Load the queue and reference data into an empty database."""
    claims = _load("claims.json")
    for claim in claims:
        payload = {key: value for key, value in claim.items() if key != "status"}
        connection.execute(
            "INSERT OR REPLACE INTO claims "
            "(claim_id, payload, status) VALUES (?, ?, ?)",
            (claim["claim_id"], json.dumps(payload), "waiting"),
        )
    for policy in _load("policies.json"):
        connection.execute(
            "INSERT OR REPLACE INTO policies (policy_id, payload) VALUES (?, ?)",
            (policy["policy_id"], json.dumps(policy)),
        )
    for customer in _load("customers.json"):
        connection.execute(
            "INSERT OR REPLACE INTO customers (customer_id, payload) VALUES (?, ?)",
            (customer["customer_id"], json.dumps(customer)),
        )
    for plan in _load("plans.json")["plans"]:
        connection.execute(
            "INSERT OR REPLACE INTO plans (plan, payload) VALUES (?, ?)",
            (plan["plan"], json.dumps(plan)),
        )
    connection.execute(
        "INSERT OR REPLACE INTO company (id, payload) VALUES (1, ?)",
        (json.dumps(_load("company.json")),),
    )
    for handler in _load("handlers.json"):
        connection.execute(
            "INSERT OR REPLACE INTO handlers (handler_id, payload) VALUES (?, ?)",
            (handler["handler_id"], json.dumps(handler)),
        )
    return len(claims)

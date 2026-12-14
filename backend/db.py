"""SQLite storage for the UnderCover backend."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DEFAULT_DB_PATH = ROOT / "backend" / "undercover.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    decision TEXT,
    payout REAL,
    reason TEXT,
    policy_section TEXT,
    decided_at TEXT,
    signed_off_by TEXT,
    signed_off_at TEXT,
    paid_amount REAL,
    paid_at TEXT
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    at TEXT NOT NULL,
    note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    document TEXT NOT NULL,
    section_id TEXT NOT NULL,
    title TEXT NOT NULL,
    version TEXT NOT NULL,
    read_at TEXT NOT NULL,
    UNIQUE(claim_id, document, section_id)
);
CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plans (
    plan TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS company (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handlers (
    handler_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    status TEXT NOT NULL,
    summary TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS run_todos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    claim_id TEXT NOT NULL,
    title TEXT NOT NULL,
    position INTEGER NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(run_id, claim_id)
);
"""


def db_path() -> Path:
    """Return the path of the SQLite database."""
    return Path(os.environ.get("UNDERCOVER_DB", DEFAULT_DB_PATH))


def connect() -> sqlite3.Connection:
    """Open a connection to the database."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def utc_now() -> str:
    """Return the current UTC time as an ISO string."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def _load(name: str) -> Any:
    return json.loads((DATA_DIR / name).read_text())


def init_db() -> int:
    """Create the schema and seed it when the queue is empty."""
    with closing(connect()) as connection, connection:
        connection.executescript(SCHEMA)
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(claims)")
        }
        if "attempts" not in columns:
            connection.execute(
                "ALTER TABLE claims ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0"
            )
        count = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
        if count:
            return 0
        _seed(connection)
        return len(_load("claims.json"))


def reset_db() -> int:
    """Delete the database and seed it again."""
    path = db_path()
    for suffix in ("", "-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)
    return init_db()


def _seed(connection: sqlite3.Connection) -> None:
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


def _query_one(statement: str, params: tuple[Any, ...]) -> dict[str, Any] | None:
    with closing(connect()) as connection:
        row = connection.execute(statement, params).fetchone()
    return dict(row) if row else None


def _query_all(statement: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    with closing(connect()) as connection:
        rows = connection.execute(statement, params).fetchall()
    return [dict(row) for row in rows]


def get_claim_row(claim_id: str) -> dict[str, Any] | None:
    """Return one claim's mutable row."""
    return _query_one("SELECT * FROM claims WHERE claim_id = ?", (claim_id,))


def get_policy(policy_id: str) -> dict[str, Any] | None:
    """Return one policy."""
    row = _query_one("SELECT payload FROM policies WHERE policy_id = ?", (policy_id,))
    return json.loads(row["payload"]) if row else None


def get_customer(customer_id: str) -> dict[str, Any] | None:
    """Return one customer."""
    row = _query_one(
        "SELECT payload FROM customers WHERE customer_id = ?", (customer_id,)
    )
    return json.loads(row["payload"]) if row else None


def get_plan(plan: str) -> dict[str, Any] | None:
    """Return one plan."""
    row = _query_one("SELECT payload FROM plans WHERE plan = ?", (plan,))
    return json.loads(row["payload"]) if row else None


def get_company() -> dict[str, Any]:
    """Return the company settings."""
    row = _query_one("SELECT payload FROM company WHERE id = 1", ())
    return json.loads(row["payload"]) if row else {}


def get_handlers() -> list[dict[str, Any]]:
    """Return the handlers."""
    rows = _query_all("SELECT payload FROM handlers ORDER BY handler_id", ())
    return [json.loads(row["payload"]) for row in rows]


def get_activity(claim_id: str) -> list[dict[str, Any]]:
    """Return a claim's activity in order."""
    return _query_all(
        "SELECT at, note FROM activity WHERE claim_id = ? ORDER BY id", (claim_id,)
    )


def get_run(run_id: int) -> dict[str, Any] | None:
    """Return one run row."""
    return _query_one("SELECT * FROM runs WHERE run_id = ?", (run_id,))


def get_latest_run() -> dict[str, Any] | None:
    """Return the most recent run row."""
    return _query_one("SELECT * FROM runs ORDER BY run_id DESC LIMIT 1", ())


def get_run_todos(run_id: int) -> list[dict[str, Any]]:
    """Return a run's to-do items in order."""
    return _query_all(
        "SELECT claim_id, title, position, status, updated_at "
        "FROM run_todos WHERE run_id = ? ORDER BY position, id",
        (run_id,),
    )


def run_detail(run_id: int) -> dict[str, Any] | None:
    """Return a run with its ordered to-do items."""
    row = get_run(run_id)
    if row is None:
        return None
    return {
        **row,
        "todos": get_run_todos(run_id),
    }


def get_readings(claim_id: str) -> list[dict[str, Any]]:
    """Return the document sections a claim has read."""
    return _query_all(
        "SELECT document, version, section_id, title, read_at FROM readings "
        "WHERE claim_id = ? ORDER BY id",
        (claim_id,),
    )


def list_claim_rows() -> list[dict[str, Any]]:
    """Return every claim row in queue order."""
    return _query_all("SELECT * FROM claims ORDER BY claim_id", ())


def list_claims() -> list[dict[str, Any]]:
    """Return the queue with the fields the dashboard needs."""
    customers = {
        row["customer_id"]: row
        for row in _query_all("SELECT customer_id, payload FROM customers", ())
    }
    claims: list[dict[str, Any]] = []
    for row in list_claim_rows():
        claim = json.loads(row["payload"])
        customer = json.loads(customers[claim["customer_id"]]["payload"])
        claims.append(
            {
                "claim_id": row["claim_id"],
                "customer_name": customer["name"],
                "claim_type": claim["claim_type"],
                "summary": claim["summary"],
                "amount_claimed": claim["amount_claimed"],
                "submitted_on": claim["submitted_on"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": row["payout"],
            }
        )
    return claims


def get_claim_detail(claim_id: str) -> dict[str, Any] | None:
    """Return a claim with everything the dashboard and the agent need."""
    row = get_claim_row(claim_id)
    if row is None:
        return None
    claim = json.loads(row["payload"])
    company = get_company()
    handlers = {handler["handler_id"]: handler["name"] for handler in get_handlers()}
    policy = get_policy(claim["policy_id"])
    decision = None
    if row["decision"]:
        decision = {
            "decision": row["decision"],
            "payout": row["payout"],
            "reason": row["reason"],
            "policy_section": row["policy_section"],
            "decided_at": row["decided_at"],
        }
    payment = None
    if row["paid_at"]:
        payment = {
            "amount": row["paid_amount"],
            "paid_at": row["paid_at"],
            "signed_off_by": row["signed_off_by"],
            "signed_off_by_name": handlers.get(row["signed_off_by"]),
            "signed_off_at": row["signed_off_at"],
        }
    return {
        "claim_id": row["claim_id"],
        "status": row["status"],
        "claim": claim,
        "policy": policy,
        "customer": get_customer(claim["customer_id"]),
        "plan": get_plan(policy["plan"]) if policy else None,
        "approval_limit": company["payout_approval_limit"],
        "currency": company["currency"],
        "decision": decision,
        "payment": payment,
        "activity": get_activity(claim_id),
        "readings": get_readings(claim_id),
        "attempts": row["attempts"],
    }

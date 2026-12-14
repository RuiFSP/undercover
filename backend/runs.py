"""Runs and their to-do lists."""

from __future__ import annotations

from contextlib import closing
from typing import Any

from fastapi import HTTPException

from backend import db

TODO_STATUSES = ("todo", "in_progress", "done", "left_for_handler")


def _run_or_404(connection: Any, run_id: int) -> dict[str, Any]:
    row = connection.execute(
        "SELECT * FROM runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found.")
    return dict(row)


def _detail(run_id: int) -> dict[str, Any]:
    detail = db.run_detail(run_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found.")
    return detail


def _waiting_claim_or_error(connection: Any, claim_id: str, action: str) -> None:
    row = connection.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    if row["status"] != "waiting":
        raise HTTPException(
            status_code=409,
            detail=f"Claim {claim_id} is not waiting, so it cannot {action}.",
        )


def start(cap: int) -> dict[str, Any]:
    """Start a new run and make it the current run."""
    with closing(db.connect()) as connection, connection:
        now = db.utc_now()
        connection.execute(
            "UPDATE runs SET status = 'finished', "
            "summary = COALESCE(summary, 'Superseded by a new run.'), "
            "finished_at = ? WHERE status = 'running'",
            (now,),
        )
        cursor = connection.execute(
            "INSERT INTO runs (cap, status, started_at) VALUES (?, 'running', ?)",
            (cap, now),
        )
        run_id = int(cursor.lastrowid or 0)
    return _detail(run_id)


def current() -> dict[str, Any]:
    """Return the latest run with its to-do items."""
    row = db.get_latest_run()
    if row is None:
        raise HTTPException(status_code=404, detail="No run has been started.")
    return _detail(int(row["run_id"]))


def plan_todos(run_id: int, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Set the ordered to-do items for a run."""
    with closing(db.connect()) as connection, connection:
        run = _run_or_404(connection, run_id)
        if run["status"] != "running":
            raise HTTPException(status_code=409, detail="Run is not running.")
        if len(items) > run["cap"]:
            raise HTTPException(
                status_code=422,
                detail=f"A run capped at {run['cap']} cannot have {len(items)} items.",
            )
        claim_ids = [item["claim_id"] for item in items]
        if len(set(claim_ids)) != len(claim_ids):
            raise HTTPException(
                status_code=422, detail="A claim appears more than once in the run."
            )
        for claim_id in claim_ids:
            _waiting_claim_or_error(connection, claim_id, "join the run")
        now = db.utc_now()
        connection.execute("DELETE FROM run_todos WHERE run_id = ?", (run_id,))
        for position, item in enumerate(items, start=1):
            connection.execute(
                """
                INSERT INTO run_todos
                (run_id, claim_id, title, position, status, updated_at)
                VALUES (?, ?, ?, ?, 'todo', ?)
                """,
                (run_id, item["claim_id"], item["title"], position, now),
            )
    return _detail(run_id)


def add_todo(run_id: int, claim_id: str, title: str) -> dict[str, Any]:
    """Add one missed waiting claim to a run."""
    with closing(db.connect()) as connection, connection:
        run = _run_or_404(connection, run_id)
        if run["status"] != "running":
            raise HTTPException(status_code=409, detail="Run is not running.")
        existing = connection.execute(
            "SELECT id FROM run_todos WHERE run_id = ? AND claim_id = ?",
            (run_id, claim_id),
        ).fetchone()
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Claim {claim_id} is already in this run.",
            )
        count = connection.execute(
            "SELECT COUNT(*) FROM run_todos WHERE run_id = ?", (run_id,)
        ).fetchone()[0]
        if count >= run["cap"]:
            raise HTTPException(
                status_code=409,
                detail=f"Run is at its cap of {run['cap']}.",
            )
        _waiting_claim_or_error(connection, claim_id, "join the run")
        connection.execute(
            """
            INSERT INTO run_todos
            (run_id, claim_id, title, position, status, updated_at)
            VALUES (?, ?, ?, ?, 'todo', ?)
            """,
            (run_id, claim_id, title, int(count) + 1, db.utc_now()),
        )
    return _detail(run_id)


def update_todo(run_id: int, claim_id: str, status: str) -> dict[str, Any]:
    """Set the status of one to-do item in a run."""
    if status not in TODO_STATUSES:
        raise HTTPException(status_code=422, detail="Unknown to-do status.")
    with closing(db.connect()) as connection, connection:
        run = _run_or_404(connection, run_id)
        if run["status"] != "running":
            raise HTTPException(status_code=409, detail="Run is not running.")
        updated = connection.execute(
            "UPDATE run_todos SET status = ?, updated_at = ? "
            "WHERE run_id = ? AND claim_id = ?",
            (status, db.utc_now(), run_id, claim_id),
        )
        if updated.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail=f"Claim {claim_id} is not in run {run_id}.",
            )
    return _detail(run_id)


def finish(run_id: int, summary: str) -> dict[str, Any]:
    """Store a run's summary and finish it."""
    with closing(db.connect()) as connection, connection:
        run = _run_or_404(connection, run_id)
        if run["status"] != "running":
            raise HTTPException(status_code=409, detail="Run is already finished.")
        connection.execute(
            "UPDATE runs SET status = 'finished', summary = ?, finished_at = ? "
            "WHERE run_id = ?",
            (summary, db.utc_now(), run_id),
        )
    return _detail(run_id)

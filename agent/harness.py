"""Run the UnderCover Agent across a queue of claims."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from pydantic import BaseModel

from agent import main

ModelFactory = Callable[[], BaseChatModel]
ATTEMPTS_PER_CLAIM = 2


@dataclass(frozen=True)
class RunResult:
    """The outcome of one queue run."""

    run_id: int
    lines: list[str]
    summary: str


class TodoItemInput(BaseModel):
    """One item the queue planner writes to the run."""

    claim_id: str
    title: str


def _get(path: str) -> Any:
    with main.backend() as client:
        return client.get(path)


def _post(path: str) -> Any:
    with main.backend() as client:
        return client.post(path)


def _post_json(path: str, payload: dict[str, Any]) -> Any:
    with main.backend() as client:
        return client.post(path, json=payload)


def _waiting_claims() -> list[dict[str, Any]]:
    response = _get("/api/claims")
    response.raise_for_status()
    return [claim for claim in response.json() if claim["status"] == "waiting"]


def _claim_detail(claim_id: str) -> dict[str, Any]:
    response = _get(f"/api/claims/{claim_id}")
    response.raise_for_status()
    return response.json()


def _current_run() -> dict[str, Any]:
    response = _get("/api/runs/current")
    response.raise_for_status()
    return response.json()


def _set_todo(run_id: int, claim_id: str, status: str) -> None:
    response = _post_json(
        f"/api/runs/{run_id}/todos/{claim_id}/status", {"status": status}
    )
    response.raise_for_status()


def _planner_tools(run_id: int) -> list[Any]:
    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims with their summaries."""
        fields = (
            "claim_id",
            "customer_name",
            "claim_type",
            "summary",
            "amount_claimed",
            "submitted_on",
        )
        rows = [{key: claim[key] for key in fields} for claim in _waiting_claims()]
        return json.dumps(rows)

    @tool
    def plan_run_todos(items: list[TodoItemInput]) -> str:
        """Set the ordered to-do items for this run."""
        payload = {"items": [item.model_dump() for item in items]}
        response = _post_json(f"/api/runs/{run_id}/todos", payload)
        return main._result(response)

    return [list_waiting_claims, plan_run_todos]


def _run_planner(run_id: int, cap: int, llm_factory: ModelFactory | None) -> None:
    try:
        llm = llm_factory() if llm_factory else main.model()
        agent = create_agent(
            llm,
            tools=_planner_tools(run_id),
            system_prompt=main.instructions("queue"),
        )
        agent.invoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            f"Plan run {run_id} for at most {cap} waiting claims."
                        ),
                    }
                ]
            },
            config={"configurable": {"thread_id": f"run-{run_id}-plan"}},
        )
    except Exception:
        return


def _settle(claim_id: str) -> dict[str, Any]:
    detail = _claim_detail(claim_id)
    decision = detail["decision"]
    if decision is None or decision["decision"] != "approve":
        return detail
    if decision["payout"] > detail["approval_limit"]:
        return detail
    if detail["payment"] is not None:
        return detail
    response = _post_json(
        f"/api/claims/{claim_id}/payment", {"amount": decision["payout"]}
    )
    if response.status_code not in (200, 409):
        response.raise_for_status()
    return _claim_detail(claim_id)


def _outcome_line(claim_id: str, detail: dict[str, Any]) -> str:
    decision = detail["decision"]
    kind = decision["decision"]
    if kind == "approve":
        line = f"{claim_id}: approve ${decision['payout']:,.2f}"
        if detail["status"] == "awaiting_signoff":
            line = f"{line} (awaiting sign-off)"
        return line
    return f"{claim_id}: {kind}"


def _finish_decided(
    run_id: int, claim_id: str, detail: dict[str, Any]
) -> tuple[str, str]:
    try:
        detail = _settle(claim_id)
    except Exception as error:
        _set_todo(run_id, claim_id, "left_for_handler")
        return (
            "left_for_handler",
            f"{claim_id}: failed: {error}; left for handler",
        )
    kind = detail["decision"]["decision"]
    _set_todo(run_id, claim_id, "done")
    return kind, _outcome_line(claim_id, detail)


def _refused_start(run_id: int, claim_id: str, response: Any) -> tuple[str, str]:
    detail = _claim_detail(claim_id)
    if detail["decision"] is not None:
        return _finish_decided(run_id, claim_id, detail)
    reason = response.json().get("detail", response.text)
    _set_todo(run_id, claim_id, "left_for_handler")
    return "left_for_handler", f"{claim_id}: failed: {reason}; left for handler"


def _work_one(
    run_id: int, claim_id: str, llm_factory: ModelFactory | None
) -> tuple[str, str]:
    _set_todo(run_id, claim_id, "in_progress")
    last_error = ""
    for attempt in range(ATTEMPTS_PER_CLAIM):
        last_error = ""
        start = _post(f"/api/claims/{claim_id}/start")
        if not start.is_success:
            return _refused_start(run_id, claim_id, start)
        try:
            llm = llm_factory() if llm_factory else None
            main.run(claim_id, f"{run_id}-{claim_id}-{attempt}", llm=llm)
        except Exception as error:
            last_error = str(error) or error.__class__.__name__
        detail = _claim_detail(claim_id)
        if detail["decision"] is not None:
            return _finish_decided(run_id, claim_id, detail)
        if not last_error:
            last_error = "The claim agent finished without a decision."
        failure = _post_json(
            f"/api/claims/{claim_id}/failure", {"note": last_error[:450]}
        )
        failure.raise_for_status()
        detail = failure.json()
        if detail["status"] != "waiting":
            _set_todo(run_id, claim_id, "left_for_handler")
            return (
                "left_for_handler",
                f"{claim_id}: failed: {last_error}; left for handler",
            )
    _set_todo(run_id, claim_id, "left_for_handler")
    return (
        "left_for_handler",
        f"{claim_id}: failed: {last_error}; left for handler",
    )


def _add_missed_claims(run: dict[str, Any]) -> bool:
    todos = run["todos"]
    todo_ids = {todo["claim_id"] for todo in todos}
    pending = [
        claim for claim in _waiting_claims() if claim["claim_id"] not in todo_ids
    ]
    slots = int(run["cap"]) - len(todos)
    if not pending or slots <= 0:
        return False
    for claim in pending[:slots]:
        title = f"Review {claim['claim_id']}: {claim['summary']}"[:200]
        response = _post_json(
            f"/api/runs/{run['run_id']}/todos/{claim['claim_id']}",
            {"title": title},
        )
        response.raise_for_status()
    return True


def _execute_run(
    run_id: int, llm_factory: ModelFactory | None
) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    while True:
        run = _current_run()
        pending = [todo for todo in run["todos"] if todo["status"] == "todo"]
        if pending:
            for todo in pending:
                results.append(_work_one(run_id, todo["claim_id"], llm_factory))
            continue
        if not _add_missed_claims(run):
            return results


def _summary(results: list[tuple[str, str]]) -> str:
    counts = {
        kind: sum(result_kind == kind for result_kind, _line in results)
        for kind in ("approve", "decline", "refer", "left_for_handler")
    }
    noun = "claim" if len(results) == 1 else "claims"
    return (
        f"Worked {len(results)} {noun}: {counts['approve']} approved, "
        f"{counts['decline']} declined, {counts['refer']} referred, "
        f"{counts['left_for_handler']} left for handler."
    )


def _create_run(cap: int) -> dict[str, Any]:
    response = _post_json("/api/runs", {"cap": cap})
    response.raise_for_status()
    return response.json()


def _plan_named_claim(run_id: int, claim_id: str) -> None:
    response = _post_json(
        f"/api/runs/{run_id}/todos",
        {"items": [{"claim_id": claim_id, "title": f"Review {claim_id}"}]},
    )
    response.raise_for_status()


def run_queue(
    claim_id: str | None = None,
    cap: int | None = None,
    llm_factory: ModelFactory | None = None,
) -> RunResult | None:
    """Run the queue, or one named claim, and return the outcome."""
    if cap is not None and cap < 1:
        raise ValueError("Run cap must be at least 1.")
    if claim_id is not None:
        detail = _claim_detail(claim_id)
        if detail["status"] != "waiting":
            raise RuntimeError(
                f"Claim {claim_id} is {detail['status']}, so it cannot be worked."
            )
        run = _create_run(1)
        run_id = int(run["run_id"])
        _plan_named_claim(run_id, claim_id)
    else:
        waiting = _waiting_claims()
        if not waiting:
            return None
        cap_value = len(waiting) if cap is None else cap
        run = _create_run(cap_value)
        run_id = int(run["run_id"])
        _run_planner(run_id, cap_value, llm_factory)
    results = _execute_run(run_id, llm_factory)
    summary = _summary(results)
    finished = _post_json(f"/api/runs/{run_id}/finish", {"summary": summary})
    finished.raise_for_status()
    return RunResult(
        run_id=run_id,
        lines=[line for _kind, line in results],
        summary=summary,
    )

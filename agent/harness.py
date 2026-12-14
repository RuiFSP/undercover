"""Run the UnderCover Agent across a queue of claims."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel

from agent import api, main, outcomes, tools
from agent.api import ApiError

ModelFactory = Callable[[], BaseChatModel]
ATTEMPTS_PER_CLAIM = 2


@dataclass(frozen=True)
class RunResult:
    """The outcome of one queue run."""

    run_id: int
    lines: list[str]
    summary: str


def _waiting_claims() -> list[dict[str, Any]]:
    return [
        claim for claim in api.backend.list_claims() if claim["status"] == "waiting"
    ]


def _set_todo(run_id: int, claim_id: str, status: str) -> None:
    api.backend.update_run_todo(run_id, claim_id, status)


def _run_planner(run_id: int, cap: int, llm_factory: ModelFactory | None) -> None:
    try:
        llm = llm_factory() if llm_factory else main.model()
        agent = create_agent(
            llm,
            tools=tools.QUEUE_TOOLS,
            system_prompt=main.instructions("queue"),
            context_schema=tools.QueueContext,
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
            context=tools.QueueContext(run_id=run_id),
            config={"configurable": {"thread_id": f"run-{run_id}-plan"}},
        )
    except Exception:
        return


def _finish_decided(run_id: int, claim_id: str) -> tuple[str, str]:
    try:
        detail = outcomes.settle(claim_id)
    except Exception as error:
        _set_todo(run_id, claim_id, "left_for_handler")
        return (
            "left_for_handler",
            f"{claim_id}: failed: {error}; left for handler",
        )
    kind = detail["decision"]["decision"]
    _set_todo(run_id, claim_id, "done")
    return kind, outcomes.outcome_line(claim_id, detail)


def _refused_start(run_id: int, claim_id: str, error: ApiError) -> tuple[str, str]:
    detail = api.backend.get_claim(claim_id)
    if detail["decision"] is not None:
        return _finish_decided(run_id, claim_id)
    _set_todo(run_id, claim_id, "left_for_handler")
    return (
        "left_for_handler",
        f"{claim_id}: failed: {error.detail}; left for handler",
    )


def _work_one(
    run_id: int, claim_id: str, llm_factory: ModelFactory | None
) -> tuple[str, str]:
    _set_todo(run_id, claim_id, "in_progress")
    last_error = ""
    for attempt in range(ATTEMPTS_PER_CLAIM):
        last_error = ""
        try:
            api.backend.start_claim(claim_id)
        except ApiError as error:
            return _refused_start(run_id, claim_id, error)
        try:
            llm = llm_factory() if llm_factory else None
            main.run(claim_id, f"{run_id}-{claim_id}-{attempt}", llm=llm)
        except Exception as error:
            last_error = str(error) or error.__class__.__name__
        detail = api.backend.get_claim(claim_id)
        if detail["decision"] is not None:
            return _finish_decided(run_id, claim_id)
        if not last_error:
            last_error = "The claim agent finished without a decision."
        detail = api.backend.record_claim_failure(claim_id, last_error[:450])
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
        api.backend.add_run_todo(int(run["run_id"]), claim["claim_id"], title)
    return True


def _execute_run(
    run_id: int, llm_factory: ModelFactory | None
) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    while True:
        run = api.backend.get_current_run()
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


def _plan_named_claim(run_id: int, claim_id: str) -> None:
    api.backend.plan_run_todos(
        run_id, [{"claim_id": claim_id, "title": f"Review {claim_id}"}]
    )


def run_queue(
    claim_id: str | None = None,
    cap: int | None = None,
    llm_factory: ModelFactory | None = None,
) -> RunResult | None:
    """Run the queue, or one named claim, and return the outcome."""
    if cap is not None and cap < 1:
        raise ValueError("Run cap must be at least 1.")
    if claim_id is not None:
        detail = api.backend.get_claim(claim_id)
        if detail["status"] != "waiting":
            raise RuntimeError(
                f"Claim {claim_id} is {detail['status']}, so it cannot be worked."
            )
        run = api.backend.start_run(1)
        run_id = int(run["run_id"])
        _plan_named_claim(run_id, claim_id)
    else:
        waiting = _waiting_claims()
        if not waiting:
            return None
        cap_value = len(waiting) if cap is None else cap
        run = api.backend.start_run(cap_value)
        run_id = int(run["run_id"])
        _run_planner(run_id, cap_value, llm_factory)
    results = _execute_run(run_id, llm_factory)
    summary = _summary(results)
    api.backend.finish_run(run_id, summary)
    return RunResult(
        run_id=run_id,
        lines=[line for _kind, line in results],
        summary=summary,
    )

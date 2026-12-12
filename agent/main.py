"""The UnderCover Agent."""

from __future__ import annotations

import json
import os

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def _result(response: httpx.Response) -> str:
    if response.is_success:
        return response.text
    detail = response.json().get("detail", response.text)
    return f"Error {response.status_code}: {detail}"


def _get(path: str) -> str:
    with backend() as client:
        response = client.get(path)
    return _result(response)


def _post(path: str, payload: dict[str, object] | None = None) -> str:
    with backend() as client:
        response = client.post(path, json=payload)
    return _result(response)


def _note(claim_id: str, note: str) -> None:
    with backend() as client:
        client.post(f"/api/claims/{claim_id}/activity", json={"note": note})


@tool
def get_claim(claim_id: str) -> str:
    """Read a claim, its policy, customer history and plan."""
    text = _get(f"/api/claims/{claim_id}")
    if text.startswith("Error "):
        return text
    data = json.loads(text)
    data.pop("activity", None)
    _note(claim_id, "Read the claim, policy and customer history.")
    return json.dumps(data)


@tool
def get_policy_wording(claim_id: str) -> str:
    """Read the policy wording and record that it was read for a claim."""
    text = _get("/api/policy-wording")
    if text.startswith("Error "):
        return text
    _note(claim_id, "Read the policy wording.")
    return text


@tool
def start_claim(claim_id: str) -> str:
    """Start work on a waiting claim."""
    return _post(f"/api/claims/{claim_id}/start")


@tool
def log_step(claim_id: str, note: str) -> str:
    """Record one step in the activity feed for a claim."""
    return _post(f"/api/claims/{claim_id}/activity", {"note": note})


@tool
def record_decision(
    claim_id: str,
    decision: str,
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision, payout, reason and policy section for a claim."""
    return _post(
        f"/api/claims/{claim_id}/decision",
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim and return the backend's reply."""
    return _post(f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [
    start_claim,
    get_claim,
    get_policy_wording,
    log_step,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def instructions() -> str:
    """Return the agent's instructions from the backend."""
    with backend() as client:
        response = client.get("/api/instructions")
        response.raise_for_status()
        return response.json()["instructions"]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions())
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    return result["messages"][-1].text

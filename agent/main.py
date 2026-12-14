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
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def _result(response: httpx.Response) -> str:
    if response.is_success:
        return response.text
    detail = response.json().get("detail", response.text)
    return f"Error {response.status_code}: {detail}"


def _get(path: str, params: dict[str, str] | None = None) -> str:
    with backend() as client:
        response = client.get(path, params=params)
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
def list_document_sections(document: str) -> str:
    """List the sections of `policy_wording` or `claims_manual`."""
    return _get(f"/api/documents/{document}/sections")


@tool
def search_document_sections(query: str) -> str:
    """Search the policy wording and claims manual for sections."""
    return _get("/api/documents/search", params={"query": query})


@tool
def read_document_section(claim_id: str, document: str, section_id: str) -> str:
    """Read a `policy_wording` or `claims_manual` section for a claim."""
    section = _get(f"/api/documents/{document}/sections/{section_id}")
    if section.startswith("Error "):
        return section
    recorded = _post(
        f"/api/claims/{claim_id}/readings",
        {"document": document, "section_id": section_id},
    )
    if recorded.startswith("Error "):
        return recorded
    return section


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
    get_claim,
    list_document_sections,
    search_document_sections,
    read_document_section,
    log_step,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the default DeepSeek model or the model named in MODEL_NAME."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=60,
        max_retries=0,
    )


def instructions(kind: str) -> str:
    """Return the queue or claim instructions from the backend."""
    with backend() as client:
        response = client.get("/api/instructions")
        response.raise_for_status()
        return response.json()[kind]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one started claim with a fresh agent and return its final reply."""
    agent = create_agent(
        llm or model(), tools=TOOLS, system_prompt=instructions("claim")
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    return result["messages"][-1].text

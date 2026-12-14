"""Model and claim agent setup for the UnderCover Agent."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent import api, tools

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"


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
    return api.backend.get_instructions()[kind]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one started claim with a fresh agent and return its final reply."""
    agent = create_agent(
        llm or model(),
        tools=tools.CLAIM_TOOLS,
        system_prompt=instructions("claim"),
        context_schema=tools.ClaimContext,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        context=tools.ClaimContext(claim_id=claim_id),
        config={"configurable": {"thread_id": thread_id}},
    )
    return result["messages"][-1].text

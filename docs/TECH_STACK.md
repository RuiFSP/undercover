# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. It stores the claim queue, document sections and what each claim read, runs and their to-do lists, failure counts and the left-for-handler state.
- `agent/`: LangChain's `create_agent` on OpenRouter inside our own plain Python harness, split into `api.py` (the single backend API boundary), `tools.py` (the queue and claim tools with runtime context), `main.py` (model and claim run setup), `outcomes.py` (claim settlement and outcome wording) and `harness.py` (queue orchestration). Instructions for running the queue and working a claim are goal-based. The queue planner chooses the order and writes the to-do list; each claim is worked by a fresh claim subagent with a clean message list. It reaches claims, document sections and its instructions only through the backend's API. The default model is `deepseek/deepseek-v4.1-flash` with low reasoning effort, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript. It shows the current run's to-do list and summary, the claim in full with the sections read, and both instruction sets.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from, including the policy wording and claims manual. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.

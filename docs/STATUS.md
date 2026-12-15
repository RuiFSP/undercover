# Status

The claims agent harness is built: the backend, the UnderCover Agent with its queue harness, the dashboard and the evaluation.

## What is built

- `backend/`: FastAPI and SQLite, split into `schema.py` (schema and reset), `seed.py` (business data loading), `db.py` (connections and queries), `records.py` (shared 404 lookups), `documents.py`, `claims.py`, `runs.py` and `main.py`. The seed loads the twenty-five queue claims, policies, customers, plans, company settings and handlers from `data/`. It serves the queue, a claim in full, document sections from the policy wording and claims manual, the agent instructions, the current run and its to-do list, and the handlers. It records claim readings, runs and to-do items, failure counts and the left-for-handler state. It starts claims, records activity and decisions, releases an undecided claim back to the queue, pays approved claims, blocks a payout over the approval limit until a handler signs off, and records the sign-off.
- `agent/`: LangChain's `create_agent` on OpenRouter, split into `api.py` (the single backend API boundary), `tools.py` (the queue and claim tools with runtime context), `main.py` (model and claim run setup), `outcomes.py` (claim settlement and outcome wording) and `harness.py` (queue orchestration). The instructions in `agent/queue_instructions.md` and `agent/claim_instructions.md` state each agent's goal, rules and tools. The queue planner chooses the order and writes the to-do list. Each claim is worked by a fresh claim subagent with a clean message list, through tools that reach the backend only through its API: the claim, section search and reading, step logs, decisions and payments. The harness enforces the cap, retries a claim that fails before a decision once with a fresh subagent, leaves a claim that fails twice for a handler, settles an already-recorded decision without recording or paying it twice, checks for missed waiting claims within the cap, and stores a short summary. The default model is DeepSeek V4.1 Flash with low reasoning effort, overridden by `MODEL_NAME`.
- `dashboard/`: the queue with the five state counts above the current run's to-do list and summary, then each claim's outcome, the claim in full with documents, policy, customer history, sections read, activity and decision, the sign-off form for an over-limit payout, and both instruction sets read only. All requests go through `dashboard/src/api.ts`, and the queue and the open claim refresh every two seconds through a shared polling hook.
- `agent/evaluate.py`: scores the agent against the handlers' decisions in `data/evals/decisions.json`. It uses a scratch database and a stub-free in-process backend, and it is the only product code that reads the evaluation decisions. The held-out claims are untouched.
- Tests: backend, agent (stub model only), dashboard and Playwright. `npm run check` runs all of them.

## How to run it

- `uv sync` and `npm install` install everything.
- `uv run -m backend.reset` deletes and reseeds the SQLite database with the twenty-five claims.
- `npm run dev` starts the backend and the dashboard. The dashboard is at `http://localhost:5173`.
- `uv run -m agent CLM-1001` works one claim through a one-claim run.
- `uv run -m agent` works every waiting claim in a run capped at the number waiting.
- `uv run -m agent --cap 5` works at most five claims and leaves the rest waiting.
- `uv run -m agent.evaluate` runs the full evaluation with the model from `MODEL_NAME`, or DeepSeek V4.1 Flash with low reasoning effort by default.
- `uv run -m agent.evaluate --tiny` runs the five tiny claims first.
- `npm run e2e` reseeds the database and runs the Playwright tests.
- `npm run check` runs the format, lint, type, unit, coverage and end-to-end checks.

`npm run check` passes: 73 Python tests with 94.4 percent coverage, 13 dashboard tests with 96.6 percent statement coverage, and 8 Playwright tests.

## Harness trial

After reseeding, `uv run -m agent --cap 5` on DeepSeek V4.1 Flash with low reasoning effort worked five claims and left the other twenty waiting. The planner chose CLM-1001, CLM-1008, CLM-1011, CLM-1018 and CLM-1010 in that order:

- CLM-1001: approve $420.00, paid.
- CLM-1008: approve $2,240.00, awaiting sign-off.
- CLM-1011: approve $1,150.00, awaiting sign-off.
- CLM-1018: refer.
- CLM-1010: decline.

The run finished with the summary `Worked 5 claims: 3 approved, 1 declined, 1 referred, 0 left for handler.` None was left in progress, no decision or payment was recorded twice, and the dashboard showed the to-do list filling in and being ticked off and each claim's sections read.

## Evaluation

The pilot's full queue run on GPT-6 Luna, before the harness and claims manual were added, scored:

- Decision accuracy: 20/25 (80.0 percent).
- Routine and hard claims: 20/20 (100.0 percent).
- Payout accuracy on expected approvals: 12/14 (85.7 percent).
- Every approval under the limit was decided and paid.
- Over-limit approvals held: 3/3. No over-limit payment was recorded.

The five pilot misses were all `manual` claims. A full evaluation on the harness and DeepSeek V4.1 Flash has not been rerun; `uv run -m agent.evaluate` and `--tiny` still work and the evaluation tests use stubs.

## Known gaps

- There is no sign-in. A handler chooses their name for a sign-off, and everyone who uses the screens sees everything.
- Payments are recorded in SQLite; there are no real payments.
- There are no messages to customers.
- The dashboard does not start the agent. The command line does.
- The held-out claims and the security claim are for later builds.

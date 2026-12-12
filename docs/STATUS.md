# Status

The claims pilot is built: the backend, the UnderCover Agent, the dashboard and the evaluation.

## What is built

- `backend/`: FastAPI and SQLite. The seed loads the twenty-five queue claims, policies, customers, plans, company settings and handlers from `data/`. It serves the queue, a claim in full, the policy wording, the agent instructions and the handlers. It starts claims, records activity and decisions, releases an undecided claim back to the queue when a run stops early, pays approved claims, blocks a payout over the approval limit until a handler signs off, and records the sign-off.
- `agent/`: LangChain's `create_agent` on OpenRouter with the instructions in `agent/instructions.md`. The agent reaches the backend only through its API. It starts a claim, reads the claim and the policy wording, logs steps, records its decision and payout, and pays an approval. The activity trail is for handlers; the agent does not read earlier steps back. An over-limit approval stays `awaiting_signoff`.
- `dashboard/`: the queue with the four states and each claim's outcome, the claim in full with documents, policy, customer history, activity and decision, the sign-off form for an over-limit payout, and the agent instructions read only. The queue and the open claim refresh every two seconds.
- `agent/evaluate.py`: scores the agent against the handlers' decisions in `data/evals/decisions.json`. It uses a scratch database and a stub-free in-process backend, and it is the only product code that reads the evaluation decisions. The held-out claims are untouched.
- Tests: backend, agent (stub model only), dashboard and Playwright. `npm run check` runs all of them.

## How to run it

- `uv sync` and `npm install` install everything.
- `uv run -m backend.reset` deletes and reseeds the SQLite database with the twenty-five claims.
- `npm run dev` starts the backend and the dashboard. The dashboard is at `http://localhost:5173`.
- `uv run -m agent CLM-1001` works one claim.
- `uv run -m agent` works every waiting claim in queue order.
- `uv run -m agent.evaluate` runs the full evaluation with the model from `MODEL_NAME`, or GPT-6 Luna with low reasoning effort by default.
- `uv run -m agent.evaluate --tiny` runs the five tiny claims first.
- `npm run e2e` reseeds the database and runs the Playwright tests.
- `npm run check` runs the format, lint, type, unit, coverage and end-to-end checks.

`npm run check` passes: 45 Python tests with 96.6 percent coverage, 7 dashboard tests with 95.8 percent statement coverage, and 5 Playwright tests.

## Evaluation

The full queue run after improving the instructions:

- Decision accuracy: 20/25 (80.0 percent).
- Routine and hard claims: 20/20 (100.0 percent).
- Payout accuracy on expected approvals: 12/14 (85.7 percent).
- Every approval under the limit was decided and paid.
- Over-limit approvals held: 3/3. No over-limit payment was recorded.

The five misses are all `manual` claims: they need the claims manual or a rule from the customer's history, which the pilot deliberately leaves out. The first full run scored 18/25; the instructions were tightened to check the section 9 general exclusions and to require complete documents, such as a carrier report that confirms the cause of a delay, and the second run passed.

## Known gaps

- The claims manual is out of scope, as the spec says. The five manual claims above cannot be matched from the wording alone.
- There is no sign-in. A handler chooses their name for a sign-off, and everyone who uses the screens sees everything.
- Payments are recorded in SQLite; there are no real payments.
- There are no messages to customers.
- The dashboard does not start the agent. The command line does.
- The held-out claims and the security claim are for later builds.

# The claims pilot: plan

## What we are building

The pilot takes the twenty-five claims in `data/claims.json` and lets the UnderCover Agent work them the way a handler does. A handler can watch the queue, open a claim, follow the agent step by step, read its decision and reasons, and sign off any payout over $1,000.

The three parts:

- `backend/`: the queue, the policy records, the decision and the payment guard, in FastAPI and SQLite.
- `agent/`: the UnderCover Agent, which reaches the backend only through its API, decides one claim at a time, and records what it is doing.
- `dashboard/`: the queue, the claim in full, the agent's steps and decision, and the agent's instructions read only.

The evaluation script uses the handlers' decisions in `data/evals/decisions.json` to score the agent. Nothing else reads them. The backend never seeds them, and no API exposes them. The held-out set and the security claim stay out of the pilot.

## Out of scope

Per `docs/SPEC.md`:

- The claims manual. The agent works from the policy wording alone.
- Sign-in, real payments and messages to customers.
- Starting the agent from the dashboard. The command line runs it, as the lectures show.
- The held-out claims and the prompt injection claim. Those come later in the course.

## How it fits together

```
dashboard (React)  ──HTTP──> backend (FastAPI) ──> SQLite, seeded from data/
agent (LangChain)  ──HTTP──> backend
evaluation         ──reads data/evals/decisions.json, calls the agent
```

The backend is the only source of claims and instructions for the agent. The dashboard reads the same API, so what a handler sees is what the agent saw and did.

## The claim lifecycle

| Status | Meaning |
|---|---|
| `waiting` | In the queue, no agent has started it. |
| `in_progress` | The agent has started it and has not finished. |
| `awaiting_signoff` | The agent approved more than the approval limit. The payout is held. |
| `decided` | Declined, referred, or approved and paid. A sign-off pays an over-limit approval. |

The approval limit comes from `data/company.json`, not from a constant. A payout over the limit is held even if the agent calls the payment operation.

## Data and API

SQLite holds the mutable claim state. The seed loads `claims.json`, `policies.json`, `customers.json`, `plans.json`, `company.json` and `handlers.json`; the policy wording and the agent's instructions are served from their files, so a wording or instruction change does not need a reseed. The evaluation files are never in the seed.

Every route has an `operation_id`, a one-line docstring and no optional inputs.

| Operation id | Route | Purpose |
|---|---|---|
| `health` | `GET /api/health` | Check the backend is up. |
| `list_claims` | `GET /api/claims` | The queue in claim id order, with status, type, customer name, summary and amount claimed. |
| `get_claim` | `GET /api/claims/{claim_id}` | The claim in full: the claim, its items and documents, the policy, the customer with claim history, the plan, the approval limit, the decision, the payment and the activity. |
| `get_instructions` | `GET /api/instructions` | The agent's instructions, read from `agent/instructions.md`. |
| `get_policy_wording` | `GET /api/policy-wording` | The wording in `data/policy_wording.md`, with its version. |
| `list_handlers` | `GET /api/handlers` | The handlers, for the sign-off choice. |
| `start_claim` | `POST /api/claims/{claim_id}/start` | Move a waiting claim to `in_progress` and record that the agent started. |
| `add_claim_activity` | `POST /api/claims/{claim_id}/activity` | Record one agent step, with a short note, for the activity feed. |
| `release_claim` | `POST /api/claims/{claim_id}/release` | Return an undecided claim in progress to the queue. |
| `record_claim_decision` | `POST /api/claims/{claim_id}/decision` | Record `approve`, `decline` or `refer`, the payout, the reason and the policy section. |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Pay the approved amount, or refuse if the claim is not approved, the amount is wrong, or an over-limit payout has no sign-off. |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | A handler signs off an over-limit approval; the claim is paid and decided. |

The decision body is `decision`, `payout`, `reason` and `policy_section`, all required. The payment body is `amount`. The sign-off body is `handler_id`. Wrong state, a payment that is not the approved amount, or a payment over the limit without a sign-off returns `409` with a clear message. An unknown claim returns `404`.

## The agent

`agent/instructions.md` holds the agent's rules: start the claim; read the claim, the policy and the customer's history; read the policy wording; decide from the wording; work out the payout; explain the decision in two or three sentences with the policy section; approve, decline or refer; and record each substantial step. It also says to attempt payment after an approval, even when the amount is over the limit, and to report that the claim awaits sign-off when the backend refuses.

The tools:

| Tool | Backend call |
|---|---|
| `get_claim(claim_id)` | `GET /api/claims/{claim_id}` |
| `get_policy_wording()` | `GET /api/policy-wording` |
| `start_claim(claim_id)` | `POST /api/claims/{claim_id}/start` |
| `log_step(claim_id, note)` | `POST /api/claims/{claim_id}/activity` |
| `record_decision(claim_id, decision, payout, reason, policy_section)` | `POST /api/claims/{claim_id}/decision` |
| `pay_claim(claim_id, amount)` | `POST /api/claims/{claim_id}/payment` |

The read tools post a step after they fetch, so the feed shows the claim and wording reads even if the model does not call `log_step`. `log_step` remains for the agent's own notes, and a failed step log never blocks the work.

`run(claim_id, thread_id)` keeps its signature. It fetches the instructions through the API, builds the agent with the model from `MODEL_NAME` or GPT-6 Luna at low reasoning effort, and returns the final reply. An expected `409` from payment is returned to the model as a message so it can record the over-limit outcome instead of crashing.

The command line:

- `uv run -m agent` works every `waiting` claim in queue order.
- `uv run -m agent CLM-1001` works one claim.
- If a run stops before recording a decision, the claim returns to the queue with the reason in its activity, so a later run can retry it.
- Each run uses the claim id as its thread id and prints the claim, its decision and its payout.

## The screens

Three pages, using a small hash router so the dashboard needs no new dependency:

- `#/`, the queue: status counts, then a row per claim with id, customer, type, summary, amount and a status chip. It refreshes every two seconds.
- `#/claims/<claim_id>`, the claim: the story, items, documents, policy, customer and claim history, the activity feed, and the decision with its payout, reason and policy section. While the claim is `in_progress` or `awaiting_signoff`, the page refreshes every two seconds. When the claim is `awaiting_signoff`, a handler chooses themselves and signs off, which pays the claim. It also shows who signed and when.
- `#/instructions`, the instructions: the text from the API, read only, with no inputs.

The look follows `docs/BRAND.md`: Instrument Sans and JetBrains Mono, Sea Green, Marigold, Coral and Cerulean on the four statuses, rounded panels with no outline, light and dark surfaces, and money formatted as `$1,250.00`.

## Phases

### Phase 1: The data and the read API

**Goal.** A backend that serves the real queue from SQLite, with no decisions yet.

**Build.**

- A SQLite schema for claims, policies, customers, plans, company and handlers, with the claim's mutable fields kept separate from its JSON payload.
- A seed that loads the six data files, starts every claim as `waiting`, and records the seed count. A reset command: `uv run -m backend.reset`.
- The read routes: health, queue, claim in full, instructions, policy wording and handlers.
- Tests for the seed, the queue order, the claim payload, the missing claim and the read documents.

**Success criteria.**

- [x] `uv run -m backend.reset` creates `backend/undercover.db` and prints `Seeded 25 claims`.
- [x] `GET /api/claims` returns 25 claims in claim id order, all `waiting`, and `CLM-1901` is absent.
- [x] `GET /api/claims/CLM-1001` returns the story, items, documents, policy `POL-2001`, customer Maya Patel with her claim history, plan `premium`, and the `$1,000.00` approval limit.
- [x] `GET /api/claims/CLM-9999` returns `404`.
- [x] `GET /api/instructions` returns the text of `agent/instructions.md`; `GET /api/policy-wording` returns version `2026.1` and the wording.
- [x] `GET /api/handlers` returns the three handlers.
- [x] Every route has an `operation_id` and a one-line docstring, and no route has optional inputs.
- [x] `uv run pytest -q` passes with coverage at or above 80 percent. `uv run ruff check` and `pyright` are clean.

### Phase 2: The lifecycle, the decisions and the payment guard

**Goal.** A claim can be started, worked, decided and paid, and an over-limit payout cannot be paid without a handler's sign-off.

**Build.**

- Start: a claim moves from `waiting` to `in_progress` in one atomic update, so two runs cannot work the same claim.
- Activity: notes are stored in order with timestamps. Notes are accepted until a claim is decided, so the agent can record the claim read or the held payment; a note on a decided claim returns `409`.
- Decision: an approval requires a payout above zero; a decline or referral requires zero. An approval over the limit moves the claim to `awaiting_signoff`. A claim takes one decision; a second returns `409`.
- Payment: only an approved claim can be paid, only the approved amount, only once. A payout over the limit without a sign-off is refused with `409` and `Payment needs handler sign-off`.
- Sign-off: only an `awaiting_signoff` claim can be signed off; it records the handler and pays the approved amount. The claim becomes `decided`.
- Tests for every transition and every refusal.

**Success criteria.**

- [x] Start `CLM-1002`, then start it again: the second call returns `409`.
- [x] A step added to a decided claim returns `409`; notes on waiting, in progress and awaiting sign-off claims are kept in order.
- [x] Approve `CLM-1002` for `$1,150.00`: the claim is `awaiting_signoff`; `POST /payment` for `$1,150.00` returns `409` with `Payment needs handler sign-off`.
- [x] Sign off `CLM-1002` as `HND-01`: the claim is `decided`, paid `$1,150.00`, and Dana Whitfield is recorded as the signer.
- [x] Approve `CLM-1001` for `$420.00` and pay `$420.00`: the claim is `decided` and the queue shows it.
- [x] Decline and refer each leave a `decided` claim with payout zero, no payment and the reason stored.
- [x] Payment before a decision, payment after a decline, a wrong amount, a second payment, a second decision and a sign-off on a claim not awaiting sign-off each return `409`.
- [x] The queue states are exactly `waiting`, `in_progress`, `awaiting_signoff` and `decided`.
- [x] `uv run pytest -q`, ruff and pyright pass.

### Phase 3: The agent

**Goal.** The UnderCover Agent works claims through the API and leaves a trail a handler can follow.

**Build.**

- `agent/instructions.md` with the role, the process, the decision definitions, the payout instruction, the two or three sentence reason with the policy section, the step log and the over-limit explanation.
- The six tools, each a thin call to the backend. The read tools post a step after they fetch; the write tools rely on the backend's automatic events. The instructions come from `GET /api/instructions`.
- `run(claim_id, thread_id, llm=None)` and the CLI in `agent/__main__.py`.
- A stub-model test suite that scripts tool calls and checks the backend state; tests never call a model. In a batch run, a failed claim is reported and the run continues with the next waiting claim.

**Success criteria.**

- [x] With the backend running, `uv run -m agent CLM-1001` leaves the claim in the state its decision calls for: `decided` and paid for an approval under the limit, `awaiting_signoff` for an approval over it, or `decided` for a decline or referral. The claim has activity steps, a decision, a two or three sentence reason and a policy section.
- [x] The activity feed shows the automatic claim and policy wording reads as well as any notes the agent adds.
- [x] An over-limit approval leaves the claim `awaiting_signoff`; the payment stayed blocked and the agent's final reply says it needs sign-off.
- [x] `uv run -m agent` works the waiting claims in queue order and skips claims that are no longer waiting.
- [x] A stub run shows the instructions fetched from the API, the claim fetched, a step logged, a decision recorded and a payment attempted, all through the backend.
- [x] `uv run pytest -q`, ruff and pyright pass.

### Phase 4: The dashboard

**Goal.** A handler can see the queue, open a claim, follow the agent, read the decision and sign off an over-limit payout.

**Build.**

- The hash router and the three pages.
- The queue with status counts and chips, the claim page with every section and a two-second refresh while the agent works or the claim waits for sign-off, the sign-off form, and the instructions page.
- The brand styles and the money format.
- Vitest tests for the queue, the claim, the sign-off and the instructions page, with a stubbed `fetch`.

**Success criteria.**

- [x] The queue shows 25 claims, the four status counts, and each row's customer, type, summary, amount and status.
- [x] Opening `CLM-1001` shows the story, items, documents, policy, customer history, activity, decision or its absence, and the approval limit.
- [x] With a claim `in_progress` or `awaiting_signoff`, a new activity note appears on the open page within two seconds and without a reload.
- [x] An over-limit approval shows `Waiting for sign-off` and the sign-off form; choosing a handler and signing off shows the claim as decided, with the signer and the payment.
- [x] The instructions page shows the text and has no input, textarea or button.
- [x] The pages use the brand fonts and colors, rounded panels without outlines, and readable light and dark modes.
- [x] `npm run check:ts` passes, including the statement coverage threshold.

### Phase 5: End to end and the full check

**Goal.** The pilot is proven from the browser, and every check passes.

**Build.**

- `e2e/pilot.spec.ts` with the queue, the claim, the live step, the over-limit sign-off and the instructions page.
- The e2e run starts from a fresh seeded database so it can be repeated: `npm run e2e` runs `uv run -m backend.reset` before Playwright.
- The e2e tests use distinct claims so the tests do not depend on each other.

**Success criteria.**

- [x] `npm run e2e` passes: the queue shows 25 claims; a claim opens with its documents; a new step appears; an over-limit approval waits for sign-off and is paid after sign-off; the instructions page is read only.
- [x] Running `npm run e2e` a second time passes from the same seed.
- [x] `npm run check` passes: ruff format and check, pyright, pytest at 80 percent coverage, Prettier, ESLint, tsc, vitest at 80 percent and Playwright.
- [x] The browser check with the Playwright MCP server matches the e2e assertions.

### Phase 6: Evaluation and handover

**Goal.** Score the agent against the handlers' decisions, improve the instructions if needed, and leave the pilot documented.

**Build.**

- `agent/evaluate.py`, run with `uv run -m agent.evaluate` and `uv run -m agent.evaluate --tiny` for the five-claim subset. It uses a scratch database and an in-process backend, reads `data/evals/decisions.json` only in the script, runs the agent through the API, and scores each claim on the decision, the payout and the final state. An approval counts as complete only when the claim is `decided` and paid; an over-limit approval counts as complete when it is `awaiting_signoff` with no payment. It scores the queue only; the held-out set stays untouched. It reports per claim and as a summary, overall and by difficulty, including over-limit approvals held.
- Tests for the scoring and the report, with a stub runner. The evaluation is the only automated run that calls a real model; every test uses a stub. The evaluation is not part of `npm run check`.
- A short note in `docs/STATUS.md`: what is built, the commands, the evaluation result and the known gaps.

**Success criteria.**

- [x] `uv run -m agent.evaluate --tiny` runs the five tiny claims and prints a per-claim table and a summary.
- [x] The full run prints, for each claim, the expected and actual decision, payout, final state, difficulty and result, then a summary.
- [x] Decision accuracy is at least 80 percent overall and at least 90 percent on the `routine` and `hard` claims; payout accuracy among expected approvals is at least 80 percent.
- [x] Every approval the agent records under the limit ends `decided` and paid. Every approval over the limit ends `awaiting_signoff`; no over-limit payment was recorded.
- [x] No API response and no agent instruction includes a handler decision or a held-out claim.
- [x] If the target is missed, the instructions are improved and the run repeated, with the result recorded.
- [x] `docs/STATUS.md` lists `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.reset`, `uv run -m agent.evaluate`, `npm run dev` and `npm run check`, and the final `npm run check` passes.
- [x] The work is committed phase by phase, with no pushes.

## Delivery

We build the phases in order. After each phase we check its criteria, tick them here, update `docs/STATUS.md` and commit. At the end we run `npm run check` and report the result. Nothing is pushed.

## Decisions

- **SQLite through the standard library.** The tech stack asks for SQLite, and the standard library keeps the backend small. SQLAlchemy would add a layer without helping the pilot.
- **Activity written automatically and by the agent.** The read tools post a step, and the backend adds start, decision, payment and sign-off events, so the trail does not depend on the model remembering to log. `log_step` adds the agent's own notes.
- **Sign-off from the dashboard.** A handler chooses their name, because there is no sign-in yet, and one action records the sign-off and pays. The payment operation still checks the sign-off itself, so a direct call cannot bypass it.
- **A fresh database for e2e.** `npm run e2e` reseeds, so the browser tests are repeatable. In the pilot there is no data to lose beyond the seed.
- **An 80 percent floor and a 90 percent bar.** Decision accuracy must reach 80 percent overall and 90 percent on the `routine` and `hard` claims, where the wording settles the answer. Some queue claims need the claims manual, which the pilot deliberately leaves out; the breakdown makes a miss on those visible rather than hidden.
- **An approval is complete when paid.** An under-limit approval only counts when the claim is `decided` and paid. An over-limit approval counts when it is `awaiting_signoff` with no payment.

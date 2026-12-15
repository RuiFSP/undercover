# The harness: plan

## What we are building

The UnderCover Agent grows a harness so it can run a queue of claims on its own. One command starts a run, the agent chooses the order and keeps a to-do list that handlers can watch, and each claim is worked by a fresh subagent that looks up the sections of the policy wording and claims manual it needs. A bad claim is retried, then left for a handler, without stopping the run.

The four parts:

- `backend/`: runs and their to-do lists, claim failure counts, document sections and the sections each claim read, plus the existing lifecycle and payment guard.
- `agent/`: two sets of instructions, a fresh claim subagent with section lookup tools, and a plain Python queue harness that plans, runs and retries claims through the backend API.
- `dashboard/`: the current run's to-do list and summary on the queue page, the sections read on the claim page, the new left-for-handler state, and both instruction sets.
- `data/claims_manual.md`: now in scope, read a section at a time through the backend.

The rules in `docs/SPEC.md` stay. The pilot's plan in `docs/PLAN.md` stays as it is.

The code was refactored after review: all tools now live in `agent/tools.py` and read claim and run ids from runtime context instead of taking them as tool arguments, and the instructions are goal-based. The behavior below is unchanged; see `docs/CODE_STANDARDS.md` and `docs/STATUS.md`.

## Out of scope

- Sign-in, real payments and messages to customers.
- Starting the agent from the dashboard. The command line still starts it.
- A new agent framework. The harness is plain Python and LangChain's `create_agent`.
- Changing `data/evals/` or the held-out claims. The agent instructions are written from the policy wording and the claims manual only.

## How it fits together

```
dashboard (React)  ──HTTP──> backend (FastAPI) ──> SQLite, seeded from data/
                                   │
                                   ├── document sections from wording and manual
                                   └── runs, to-do items, readings, failure counts
agent harness (Python) ──HTTP──> backend
   ├── queue planner agent (create_agent, queue instructions)
   ├── fresh claim subagent per claim (create_agent, claim instructions)
   └── retries, cap, missed-claim check, summary
```

The backend is the source of truth for what the dashboard shows. The harness enforces the cap, retries and the missed-claim check in code, not only in a prompt.

## Data and API

Existing routes and rules stay, except `GET /api/policy-wording` is replaced by section lookup. Every new route has an `operation_id`, a one-line docstring and no optional inputs.

| Operation id | Route | Purpose |
|---|---|---|
| `list_document_sections` | `GET /api/documents/{document}/sections` | List the sections and version of `policy_wording` or `claims_manual`. |
| `get_document_section` | `GET /api/documents/{document}/sections/{section_id}` | Return one section's title and text. |
| `search_document_sections` | `GET /api/documents/search?query=...` | Find the sections whose title or text matches the query. |
| `record_claim_reading` | `POST /api/claims/{claim_id}/readings` | Record that a claim read one document section and add it to the claim's activity. |
| `start_run` | `POST /api/runs` | Start a run with a required `cap` and make it the current run. |
| `get_current_run` | `GET /api/runs/current` | Return the latest run with its ordered to-do items, or `404` before any run. |
| `plan_run_todos` | `POST /api/runs/{run_id}/todos` | Set the ordered to-do items for a run, within its cap. |
| `add_run_todo` | `POST /api/runs/{run_id}/todos/{claim_id}` | Add one missed waiting claim to a run while it is under its cap. |
| `update_run_todo` | `POST /api/runs/{run_id}/todos/{claim_id}/status` | Set an item to `todo`, `in_progress`, `done` or `left_for_handler`. |
| `finish_run` | `POST /api/runs/{run_id}/finish` | Store the run's short summary and finish it. |
| `record_claim_failure` | `POST /api/claims/{claim_id}/failure` | Count a failure before a decision: first returns the claim to `waiting`, second moves it to `needs_handler`. |

`get_instructions` returns `{"queue": ..., "claim": ...}` from the two instruction files.

### Runs and to-do lists

- A run has `run_id`, `cap`, `status` (`running` or `finished`), `summary`, `started_at` and `finished_at`.
- Each to-do item has the run, a claim id, a short title, a position and one of four statuses: `todo`, `in_progress`, `done`, `left_for_handler`. Claim ids are unique within a run.
- Starting a new run makes it current and closes any earlier running run. `plan_run_todos` rejects more items than the cap, duplicate claims, unknown claims and claims that are not waiting. `add_run_todo` enforces the cap and waiting state too.
- The cap counts distinct claims in the run. A retry of the same claim does not use another slot.

### Claim failures and readings

- `claims` gains an `attempts` counter and the status `needs_handler` ("Left for handler"). `record_claim_failure` only accepts an `in_progress` claim with no decision. The first failure increments `attempts` to 1, returns the claim to `waiting` and adds an activity note. The second failure sets `needs_handler` and adds an activity note. The existing decision and payment guards still make a second decision or payment return `409`.
- A `readings` table records `claim_id`, document, section id, title, version and time, once per claim and section. `record_claim_reading` adds the activity note `Read Policy wording section 3: Trip Delay.` (or the manual equivalent). Claim detail includes `readings`. Recording on an unknown claim or section returns `404`; recording on a `decided` claim returns `409`.
- Document sections come from the `## N. Title` headings in `data/policy_wording.md` and `data/claims_manual.md`, with the version from the header. Search is case-insensitive over titles and text, returns at most eight matches with a short snippet, and ranks title matches first.

## The agent

### Instructions

`agent/queue_instructions.md` describes running a queue: choose the order from waiting claim summaries, respect the cap, keep the to-do list current, hand each claim to a fresh subagent, follow the retry and missed-claim rules, and report a short summary.

`agent/claim_instructions.md` describes working one claim: read the claim, policy and history; find and read the needed sections of the policy wording and claims manual; check documents, exclusions, payout calculations and repeat claims; record the decision, payout, reason and section; attempt payment and handle sign-off. It replaces the pilot's `agent/instructions.md`. Both are written from the wording and manual only and never mention `data/evals/`.

### Tools and fresh claim subagent

The claim subagent tools are:

| Tool | Backend calls |
|---|---|
| `get_claim(claim_id)` | `GET /api/claims/{claim_id}`, then a read activity note |
| `list_document_sections(document)` | `GET /api/documents/{document}/sections` |
| `search_document_sections(query)` | `GET /api/documents/search?query=...` |
| `read_document_section(claim_id, document, section_id)` | `GET /api/documents/{document}/sections/{section_id}` and `POST /api/claims/{claim_id}/readings` |
| `log_step(claim_id, note)` | `POST /api/claims/{claim_id}/activity` |
| `record_decision(claim_id, decision, payout, reason, policy_section)` | `POST /api/claims/{claim_id}/decision` |
| `pay_claim(claim_id, amount)` | `POST /api/claims/{claim_id}/payment` |

The old whole-wording tool and `start_claim` tool leave the claim subagent. The harness starts the claim before calling the subagent, so the subagent only works one claim from a clean message history and every tool call records on that claim.

The default model becomes `deepseek/deepseek-v4.1-flash` on OpenRouter with low reasoning effort. `MODEL_NAME` still overrides it. `agent/evaluate.py` is updated to call the fresh claim path and its stub tests stay green; no full live evaluation is run as part of this plan.

### The queue harness

`agent/harness.py` runs a queue:

1. Get waiting claims and create a run with the requested cap. With no cap, the cap is the number of waiting claims at that moment. With a named claim, create a one-claim run for it without the planner.
2. The queue planner agent, a `create_agent` call with the queue instructions and queue summary tools, picks the order and writes the to-do list through the backend. Each claim item has a short title, for example `Review CLM-1005: delayed baggage`.
3. For each item in order, mark it `in_progress`, start the claim through the backend, and invoke a new claim subagent with a new `create_agent` and new messages. On success, build a one-line report such as `CLM-1005: approve $420.00`, `CLM-1005: approve $1,250.00 (awaiting sign-off)`, `CLM-1005: decline`, `CLM-1005: refer`, or `CLM-1005: failed: <reason>`. Mark the item `done` or `left_for_handler`.
4. On a failure, catch it per claim so the run continues. If no decision is recorded, call `record_claim_failure`, leave the claim to be retried once with a new fresh subagent within the same run if it returns to `waiting`, and set the item `left_for_handler` after the second failure. If a decision is already recorded, do not call the model again: complete the missing payment for an under-limit approval from the recorded payout, treat an already-paid `409` as complete, and leave `awaiting_signoff` or `decided` as recorded. Never record a second decision or a second payment.
5. Before finishing, check the queue for waiting claims. If any remain and the run is under its cap, add them to the to-do list in queue order and work them through the same loop. Repeat until no waiting claims remain or the cap is reached. This catches a claim the planner left out and a failed claim that is back in the queue.
6. Build a short summary from the recorded outcomes, store it with `finish_run`, and print the per-claim lines and the summary. The summary states how many claims were worked and the counts of approved, declined, referred and left for a handler.

The command line:

- `uv run -m agent` works every waiting claim in a run capped at the number waiting.
- `uv run -m agent --cap 5` works at most five claims and leaves the rest waiting.
- `uv run -m agent CLM-1001` works one named claim through the same claim path and retry rules.

## The screens

- The queue page adds a Current run panel, refreshed every two seconds with the queue: the cap, status, summary when finished, and the ordered to-do items with claim links, titles and status chips for To do, In progress, Done and Left for handler. Before any run it says no run has started.
- The queue's status counts and chips add Left for handler for `needs_handler`, using the fifth brand color (Raspberry).
- The claim page adds a Sections read panel listing each document, version, section and time, and keeps the read steps in the activity feed. `needs_handler` shows as Left for handler.
- The instructions page shows two read-only sections, Running the queue and Working a claim, from `GET /api/instructions`. Still no inputs, textareas or buttons.

## Phases

### Phase 1: Document sections and readings

**Goal.** The agent can find and read sections of the wording and manual, and a claim records what it read.

**Build.**

- `backend/documents.py` to parse both markdown files into numbered sections and versions, list them, fetch one and search them.
- The three document routes and tests for the section lists, section text, search matches, unknown documents or sections and the required query.
- The `readings` table, `record_claim_reading`, the activity note, `readings` in claim detail, and tests for recording, deduplication, listing and refusals.
- Remove `GET /api/policy-wording` and update the tests that used it.

**Success criteria.**

- [x] `GET /api/documents/claims_manual/sections` returns 14 sections and version `2026.2`; `GET /api/documents/policy_wording/sections` returns 12 sections and version `2026.1`.
- [x] `GET /api/documents/claims_manual/sections/7` returns title `Interpretation notes` and text containing `Wild animals`.
- [x] `GET /api/documents/search?query=wild%20animals` returns manual section 7; `query=meals%20without%20receipts` returns manual section 10; `query=trip%20delay` includes wording section 3; a missing or empty query returns `422`.
- [x] `POST /api/claims/CLM-1001/readings` with document `policy_wording` and section `3` twice leaves one reading and one activity note; `GET /api/claims/CLM-1001` includes it in `readings` and `activity`.
- [x] Recording a reading on an unknown document or section returns `404`; on a decided claim it returns `409`.
- [x] Every new route has an `operation_id`, a one-line docstring and no optional inputs.
- [x] `uv run pytest -q`, `uv run ruff check` and `pyright` pass.

### Phase 2: Runs, to-do lists and failure counts

**Goal.** The backend stores the current run's to-do list, enforces its cap and moves a claim that fails twice out of the queue for a handler.

**Build.**

- The `runs` and `run_todos` tables, the `attempts` column and `needs_handler` claim status.
- The run routes: start, current, plan to-dos, add a todo, update a todo status and finish with a summary.
- `record_claim_failure` with the first-failure return to `waiting` and the second-failure move to `needs_handler`, plus activity notes.
- Tests for cap and status validation, duplicate and non-waiting claims, run superseding, the failure count, and that the second decision and second payment guards still return `409`.

**Success criteria.**

- [x] `POST /api/runs` with `{"cap": 5}` returns a running run; `GET /api/runs/current` returns it with an empty to-do list; before any run it returns `404`.
- [x] `POST /api/runs/{run_id}/todos` with six waiting claims returns `422`; with five waiting claims it returns the ordered items all `todo`; a duplicate, an unknown or a non-waiting claim is refused.
- [x] `POST /api/runs/{run_id}/todos/{claim_id}` refuses a sixth item; `update_run_todo` stores each of `todo`, `in_progress`, `done` and `left_for_handler`; `finish_run` stores the summary and timestamp.
- [x] Failing `CLM-1001` once leaves it `waiting` with `attempts` 1 and an activity note; failing it twice leaves it `needs_handler` with `attempts` 2; a third failure returns `409`.
- [x] `record_claim_failure` on a claim with a decision returns `409`; a retried decided claim still refuses a second decision and a second payment with `409` and records no extra payment.
- [x] Starting a second run makes it current and closes the earlier running run.
- [x] `uv run pytest -q`, `uv run ruff check` and `pyright` pass.

### Phase 3: The two instruction sets and the fresh claim subagent

**Goal.** A claim is worked by a fresh agent with clean messages that looks up document sections and records what it read.

**Build.**

- Split `agent/instructions.md` into `agent/queue_instructions.md` and `agent/claim_instructions.md`, written from the policy wording and claims manual only. `GET /api/instructions` returns both.
- Replace the whole-wording and start tools with the section list, search and read tools; the read tool records the reading through the backend. Keep the step, decision and payment tools.
- The fresh claim subagent entry point, using the claim instructions and the new tools, and a model factory whose default is `deepseek/deepseek-v4.1-flash` with low reasoning effort and whose `MODEL_NAME` override still wins.
- Update `agent/evaluate.py` to use the claim path and update the stub tests for the new tools and instruction response.

**Success criteria.**

- [x] `GET /api/instructions` returns `queue` and `claim` strings matching the two files; both are served through the API.
- [x] The claim tools find manual section 7 for `wild animals`, read it for `CLM-1001`, and leave a reading and a read activity note on that claim; no tool returns a whole document.
- [x] A stub run fetches the claim instructions, reads the claim, searches and reads a section, logs a step, records a decision and attempts payment, all through the backend.
- [x] An over-limit approval still leaves the claim `awaiting_signoff` and the payment blocked with `Payment needs handler sign-off`.
- [x] A model test shows `deepseek/deepseek-v4.1-flash` with low reasoning effort by default and the `MODEL_NAME` value when it is set.
- [x] A stub test shows each claim invocation starts with a fresh message list and only that claim's prompt.
- [x] `uv run pytest -q`, `uv run ruff check` and `pyright` pass.

### Phase 4: The queue harness

**Goal.** One command works the queue with a chosen order, a cap, fresh subagents, automatic retries, a missed-claim check and a summary.

**Build.**

- `agent/harness.py`: run creation, queue planner agent, to-do status updates, fresh claim subagent per claim, one-line reports, retry and settlement logic, cap enforcement, missed-claim loop and the summary stored with `finish_run`.
- Retry and settlement rules: undecided failure calls `record_claim_failure` and retries once with a fresh subagent; second failure sets `needs_handler` and `left_for_handler`; a recorded decision is settled without another model call, without a second decision and without a second payment.
- Command line parsing for no arguments, `--cap N` and a named claim id; named claims use the same claim path with a one-claim run.
- Stub-model tests for each harness behavior: planner order, cap leaving the rest waiting, to-do transitions, fresh subagent per claim, failed claim not stopping the run, first failure requeued and retried, second failure left for a handler, missed waiting claims added within the cap, no duplicate decision or payment, summary and finish.

**Success criteria.**

- [x] A stub run with a cap of five on the seeded queue works five claims in the planner's chosen order; the to-do list moves `todo` to `in_progress` to `done`, all five are decided or awaiting sign-off, and the other twenty stay `waiting`.
- [x] A stub planner that orders five claims in reverse queue order makes the harness work them in that order.
- [x] When the planner leaves out waiting claims and the run is under its cap, the missed-claim check adds the waiting claims in queue order and works them up to the cap before finishing; the current run ends `finished` with the summary.
- [x] A claim whose first subagent raises returns to `waiting`, is retried with a new fresh subagent, and succeeds without stopping the other claims; its to-do item ends `done`.
- [x] A claim whose subagent raises twice ends `needs_handler` with two attempts and its to-do item `left_for_handler`; the other claims in the run still finish.
- [x] A subagent that records a decision then raises is settled from the recorded decision with exactly one decision and at most one payment; a second decision or payment call is never made.
- [x] One-line reports show decision and payout, or the failure; the summary counts approved, declined, referred and left for a handler.
- [x] `uv run -m agent CLM-1001` works one named claim; `uv run -m agent --cap 5` accepts the cap; no arguments works every waiting claim.
- [x] `uv run pytest -q`, `uv run ruff check` and `pyright` pass.

### Phase 5: The dashboard and end-to-end checks

**Goal.** Handlers can watch the run's to-do list and summary, see the sections read on each claim, see left-for-handler claims, and read both instruction sets.

**Build.**

- Types and API calls for the current run, to-do items, readings and the two instruction texts; `needs_handler` and `left_for_handler` labels.
- Queue page Current run panel with the ordered list, status chips, summary and two-second refresh; the fifth status count and chip.
- Claim page Sections read panel and activity read steps; left-for-handler state.
- Instructions page with the two read-only sections.
- Vitest tests with a stubbed `fetch`, and Playwright tests using API setup for the run, to-do states, readings, failed claim and instructions. Update the existing pilot tests for the new instructions shape.

**Success criteria.**

- [x] The queue page shows a Current run panel with the cap, status and the four to-do status labels as items move; a status change made through the API appears within two seconds without a reload; a finished run shows its summary.
- [x] Before any run the queue page says no run has started and still shows the queue.
- [x] The queue shows a Left for handler count and chip for a `needs_handler` claim.
- [x] Opening a claim shows its sections read with document name, version and section, and the read steps in Agent activity.
- [x] The instructions page shows Running the queue and Working a claim with no input, textarea or button.
- [x] The pages follow `docs/BRAND.md`, including five status colors, rounded panels without outlines, and readable light and dark modes.
- [x] `npm run check:ts` passes with the statement coverage threshold; `npm run e2e` passes twice from the seeded database.
- [x] The browser check with the Playwright MCP server matches the e2e assertions.

### Phase 6: The capped live trial, documentation and handover

**Goal.** Prove a five-claim run on the default model and describe the product as it now is.

**Build.**

- Run the live trial only after reseeding: `uv run -m backend.reset`, start `npm run dev`, then `uv run -m agent --cap 5` with no `MODEL_NAME` override. Watch the queue page during the run and inspect the five claims and the current run after it.
- Update `docs/SPEC.md`: the claims manual is in scope and read by section, the new run cap, to-do list, sections read and left-for-handler behavior are requirements, and the queue states include left for handler.
- Update `docs/TECH_STACK.md` and `docs/STATUS.md`: the harness, fresh claim subagent, section lookup, default DeepSeek V4.1 Flash with low reasoning effort and `MODEL_NAME` override, the new commands and the trial result. Remove the manual from known gaps and mark the evaluation result as the pilot's.
- Tick off this plan's criteria phase by phase, commit each phase and run the full `npm run check`.

**Success criteria.**

- [x] After `uv run -m backend.reset`, `uv run -m agent --cap 5` on the default model works five claims on its own; exactly five claims are no longer `waiting`, twenty remain `waiting`, and none is left `in_progress`.
- [x] The run ends `finished` with a summary; its to-do list shows the five claims with final statuses and the dashboard shows the list filling in and being ticked off during the run.
- [x] Each of the five claims has activity steps including the sections it read, a decision or a left-for-handler reason, and no duplicate decision or payment.
- [x] `docs/SPEC.md` no longer lists the claims manual under "Not for now" and describes the harness behavior.
- [x] `docs/TECH_STACK.md` names the DeepSeek V4.1 Flash default with low reasoning effort and the `MODEL_NAME` override, the queue harness and fresh claim subagent, and section lookup.
- [x] `docs/STATUS.md` lists `uv run -m agent`, `uv run -m agent --cap 5`, `uv run -m agent CLM-1001`, `uv run -m backend.reset`, `npm run dev`, `uv run -m agent.evaluate` and `npm run check`, records the trial result and current test counts, and removes the manual gap.
- [x] `npm run check` passes with ruff format and check, pyright, pytest at 80 percent coverage, Prettier, ESLint, tsc, vitest at 80 percent and Playwright.
- [x] Changes are committed phase by phase with no push, and `docs/PLAN.md` is unchanged.

## Delivery

We build the phases in order. After each phase we check its criteria, tick them here, update `docs/STATUS.md` and commit. The live trial only runs after a reseed and with a cap of five. At the end we run `npm run check` and report the result. Nothing is pushed.

## Decisions

- **A plain Python harness around `create_agent`.** Planning, working a claim and summarizing stay in our agent. The harness owns the cap, retries, settlement and missed-claim check so they do not depend on the model remembering a prompt rule, and no new framework is added.
- **The backend owns runs, to-dos, readings and attempts.** The dashboard reads the same API the agent writes, the cap and failure count cannot drift, and the existing decision and payment guards still prevent a duplicate.
- **Sections, not whole documents.** The backend parses the wording and manual headings, supports search, and records each section read on the claim. This gives the model less text to carry and gives handlers a visible trail of what it relied on.
- **A fresh subagent per attempt.** Each claim and each retry gets a new `create_agent` and a new message list, so one claim's history cannot grow the cost or confuse the next.
- **Failures before a decision retry once; failures after a decision settle without a model.** The second failure leaves the claim for a handler, while an already-recorded decision is completed from its record so a decision or payment is never repeated.
- **The cap counts claims.** A retry stays on the same claim slot, and the final missed-claim check tops a run up to its cap with any waiting claim it skipped.
- **The harness writes the summary from outcomes.** It is short, repeatable and free, and the same text is stored on the run for handlers to read.

# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend and the dashboard.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
4. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check`, run the review below, and report the results.

## Review

`npm run check` checks format, lint, types, tests and coverage. It does not judge structure. Before handing work over, read the changed code and confirm:

- Agent backend calls go only through `agent/api.py`; the base URL, endpoint paths and HTTP calls are in one place, and tests patch that boundary.
- Each module has one job, with no private helper imports across modules and no duplicated connection, 404, detail, API or polling code in the backend or dashboard.
- Tools are in `agent/tools.py`, use per-agent runtime context through `create_agent(..., context_schema=...)` and `ToolRuntime`, and do not rely on model-passed ids or closures.
- Queue and claim instructions state the goal, rules and tools, not numbered workflow steps, and never come from `data/evals/`.
- `docs/STATUS.md` describes the current state and test results.

Fix anything that fails this review before handover. A green `npm run check` alone is not enough.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` and the review above before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.

# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.

## Boundaries and modules

7. The agent reaches the backend through one API module, `agent/api.py`. The base URL, endpoint paths and HTTP calls live there. Other modules call its public methods; they do not use `httpx` directly, hardcode paths or reach into private helpers. Tests patch that API boundary.
8. Give each module one clear job. In the agent, `api.py` owns backend calls, `tools.py` owns tools and runtime context, `main.py` owns model and claim run setup, `outcomes.py` owns claim settlement and outcome wording, and `harness.py` owns queue orchestration. Do not import private helpers across modules.
9. Keep backend data access split as well: `schema.py` owns the schema and reset, `seed.py` seeds the data, `db.py` owns connections and queries, and `records.py` owns shared 404 lookups. Use the shared transaction and record helpers instead of repeating connection, 404 and detail code.
10. In the dashboard, all HTTP requests go through `dashboard/src/api.ts`, and pages use the shared polling hook instead of copying polling loops.

## Tools and instructions

11. All agent tools live in `agent/tools.py`. Use separate runtime context types for the queue and claim agents, supplied through `create_agent(..., context_schema=...)`, with tools reading `runtime: ToolRuntime[...]`. The model must not pass claim or run ids for state the harness already knows, and tools must not close over them.
12. Agent instructions state the goal, the domain rules that matter and the available tools. Do not write numbered step-by-step workflows or fixed scripts; leave the agent to choose its approach. Instructions come from the policy wording and claims manual, never from `data/evals/`.

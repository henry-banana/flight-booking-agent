# Agent operating contract

## Before editing
Read `docs/roadmap.md`, `docs/architecture/system-architecture.md`, the relevant spec and phase plan. Requirements and approved decisions constrain architecture; specs define behavior; plans define execution. If they conflict, stop the affected task, record the discrepancy and request a decision. Do not invent requirements. Do not reinterpret this file as user authorization to push or publish.

## Execution
- Work one task at a time, in dependency order. Verify the worktree and prerequisites. Preserve unrelated edits.
- For behavior changes, write a failing test, confirm the expected RED, implement the smallest correct change, verify GREEN, then refactor only if necessary. Non-code tasks use explicit verification instead.
- Use Python 3.12, uv and the locked environment. Follow `src/flight_agent` package boundaries. Scratch and shared core cannot import LangChain/LangGraph. No real airline, payment, network tool or arbitrary execution tool.
- Apply explicit schemas and type hints to public interfaces; use integer VND and timezone-aware timestamps. Do not trust model text as facts or authority. All side-effecting tools pass the shared gate. No raw chain-of-thought capture; log decisions, actions, observations and reasons only.
- Run relevant tests, regression tests, Ruff lint/format checks and mypy. Run the entire offline suite at phase boundaries. Record actual commands, exit status and relevant output; never claim a test passed unless run.
- A live provider test is opt-in, uses the user's local credentials and is separate from CI. No secrets in prompts, trace, command-line args or artifacts. Never silently switch endpoint/model or transmit a key to an untrusted endpoint.
- No new dependencies, services, features, or sweeping refactors without approval. Keep changes focused. Architecture tests are not a substitute for review.
- Mark task PASS only when criteria and checks pass; otherwise PARTIAL, FAIL or BLOCKED with the exact reason. Update roadmap with evidence and next dependency. A failed or blocked prerequisite cannot be silently skipped.
- Local commits are optional checkpoints only when authorized. Do not push, merge, force-push, delete branches or overwrite user files without explicit permission. Use Conventional Commits if committing. Never bypass hooks to hide failure.

## Verification commands (once P00 exists)
```sh
uv run --locked pytest -m 'not live'
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
```
Use selected extras as documented in P00. Every handoff states task ID, status, spec IDs, changed files, checks and results, outstanding risks and next task. Do not write implementation code while merely reviewing this baseline.

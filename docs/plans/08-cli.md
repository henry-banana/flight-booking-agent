# CLI Application Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Expose a persistent slash-command session, scriptable commands, validated setup and trusted interaction.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/07-cli.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P07 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
No TTY; secret echo; save cancellation; wrong endpoint; user interrupt. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-08-001 - CLI composition and setup

**Status:** PENDING. **Depends on:** P07 gate.

**Files:** src/flight_agent/cli/__init__.py; src/flight_agent/cli/main.py; src/flight_agent/cli/config.py; src/flight_agent/__main__.py; pyproject.toml; tests/e2e/test_cli_config.py.

**Interface / deliverable:** Typer app with a persistent TTY slash session, config setup/show/edit/reset, connection test and the console script flight-agent. Keep commands for scripts.

**Acceptance references:** AC-09,15.

- [ ] Write test `tests/e2e/test_cli_config.py::test_setup_decline_and_redaction` and adjacent negative cases. Assertions: Decline save leaves filesystem unchanged; show masks sentinel; no-TTY missing config exits 2; endpoint change requires fresh binding. The slash session keeps selections and continues after an unsuccessful command.
- [ ] RED: `uv run --locked pytest tests/e2e/test_cli_config.py::test_setup_decline_and_redaction -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Questionary hidden input, Rich output, same validation as file; atomic write after consent; no API key arg.
- [ ] Re-run `uv run --locked pytest tests/e2e/test_cli_config.py::test_setup_decline_and_redaction -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-08-002 - Agent execution and trusted human interaction

**Status:** PENDING. **Depends on:** TASK-08-001.

**Files:** src/flight_agent/application/composition.py; src/flight_agent/cli/run.py; src/flight_agent/cli/main.py; tests/e2e/test_cli_run.py.

**Interface / deliverable:** open_run factory plus CLI run, lazy runtime selection, request intake, trusted approval, --offline and --json. Preserve private run continuation.

**Acceptance references:** AC-04,05,06,09,15.

- [ ] Write test `tests/e2e/test_cli_run.py::test_denial_and_variant_selection` and adjacent negative cases. Assertions: All six variant selections correct; declined approval leaves zero charges; interrupt safe report; offline no key.
- [ ] RED: `uv run --locked pytest tests/e2e/test_cli_run.py::test_denial_and_variant_selection -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Lazy imports; show fictional booking terms and default no; explicit scenario/user source; noninteractive never prompts.
- [ ] Re-run `uv run --locked pytest tests/e2e/test_cli_run.py::test_denial_and_variant_selection -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-08-003 - Model list and connection report

**Status:** PENDING. **Depends on:** TASK-08-002.

**Files:** src/flight_agent/cli/config.py; tests/e2e/test_cli_models.py.

**Interface / deliverable:** models list and config test; opt-in adapter calls.

**Acceptance references:** AC-09.

- [ ] Write test `tests/e2e/test_cli_models.py::test_unsupported_list` and adjacent negative cases. Assertions: Unsupported endpoint list gives manual entry path; no secret in errors; no automatic provider change.
- [ ] RED: `uv run --locked pytest tests/e2e/test_cli_models.py::test_unsupported_list -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use mock adapter for deterministic tests; live smoke separate.
- [ ] Re-run `uv run --locked pytest tests/e2e/test_cli_models.py::test_unsupported_list -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

# Mock Environment Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Provide deterministic, isolated tools and authoritative state.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/01-domain-and-environment.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P01 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Replay payment; expiry/cancel inventory; lost response after commit; stale read; conflicting fault rules. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-02-001 - Scenario and fixture loading

**Status:** PENDING. **Depends on:** P01 gate.

**Files:** src/flight_agent/environment/__init__.py; src/flight_agent/environment/scenarios.py; scenarios/fixtures/base.json; tests/unit/environment/test_scenarios.py.

**Interface / deliverable:** ScenarioCase, ScenarioInputs, FaultRule and load_scenario(path) -> ScenarioCase. Separate fixture inputs, scripted human input and private oracle.

**Acceptance references:** AC-07,12.

- [ ] Write test `tests/unit/environment/test_scenarios.py::test_projection_hides_oracle` and adjacent negative cases. Assertions: Oracle, future human responses and fault schedule absent from runtime projection; invalid invocation=0 and duplicate contradictory trigger rejected; base fixture loads.
- [ ] RED: `uv run --locked pytest tests/unit/environment/test_scenarios.py::test_projection_hides_oracle -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use strict models and fixed clock; base fixture defined in scenario catalog.
- [ ] Re-run `uv run --locked pytest tests/unit/environment/test_scenarios.py::test_projection_hides_oracle -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-02-002 - State store and logical clock

**Status:** PENDING. **Depends on:** TASK-02-001.

**Files:** src/flight_agent/environment/store.py; tests/unit/environment/test_store.py.

**Interface / deliverable:** MockEnvironment.from_scenario; snapshot(); ledger(); advance_clock(seconds); internal hold/cancel/expire transitions.

**Acceptance references:** AC-03,07.

- [ ] Write test `tests/unit/environment/test_store.py::test_hold_cancel_expiry_conservation` and adjacent negative cases. Assertions: Hold reduces seats by 1; cancel/expiry restore once; second run snapshot unchanged; property-generated transition sequences preserve nonnegative inventory.
- [ ] RED: `uv run --locked pytest tests/unit/environment/test_store.py::test_hold_cancel_expiry_conservation -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use deep-copied state and deterministic IDs; one active hold per request; check owner and status.
- [ ] Re-run `uv run --locked pytest tests/unit/environment/test_store.py::test_hold_cancel_expiry_conservation -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-02-003 - Tool registry and transaction operations

**Status:** PENDING. **Depends on:** TASK-02-002.

**Files:** src/flight_agent/domain/tool_contracts.py; src/flight_agent/environment/tools.py; src/flight_agent/environment/store.py; tests/unit/environment/test_tools.py.

**Interface / deliverable:** ToolSchema registry; ToolCode, ToolResult; internal execute(call: ValidatedToolCall, request, authorization: AuthorizationContext); get_booking/get_payment; atomic pay.

**Acceptance references:** AC-02,03,07.

- [ ] Write test `tests/unit/environment/test_tools.py::test_idempotent_payment` and adjacent negative cases. Assertions: Same authorized booking/key returns original success, ledger has one charge; stale version/wrong owner/expired hold rejected; expected amount mismatch rejects.
- [ ] RED: `uv run --locked pytest tests/unit/environment/test_tools.py::test_idempotent_payment -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Implement seven tool schemas, strict args/results and atomic payment+confirmation. Trusted authorization passed out of band; no direct unguarded model access.
- [ ] Re-run `uv run --locked pytest tests/unit/environment/test_tools.py::test_idempotent_payment -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-02-004 - Deterministic faults and canonical audit

**Status:** PENDING. **Depends on:** TASK-02-003.

**Files:** src/flight_agent/environment/faults.py; src/flight_agent/environment/tools.py; tests/unit/environment/test_faults.py.

**Interface / deliverable:** FaultEngine.apply_pre/apply_post; canonical exposure ledger; pre changes before final commit validation.

**Acceptance references:** AC-03,07.

- [ ] Write test `tests/unit/environment/test_faults.py::test_payment_response_lost` and adjacent negative cases. Assertions: Observed timeout after pay but snapshot CONFIRMED and ledger one charge; pre PRICE_CHANGED increments version; same action sequence same exposure.
- [ ] RED: `uv run --locked pytest tests/unit/environment/test_faults.py::test_payment_response_lost -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Implement all SPEC-01 effects, reject invalid combos and expose corrupt/stale observations only, not canonical state.
- [ ] Re-run `uv run --locked pytest tests/unit/environment/test_faults.py::test_payment_response_lost -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

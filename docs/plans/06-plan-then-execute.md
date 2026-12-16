# Plan-then-Execute Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Build fixed structured plan semantics and separate executors.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/05-plan-then-execute.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P05 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Forward refs; cycles; missing branch dependency; fabricated ID; hidden replanning. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-06-001 - Plan schema, validation and binding

**Status:** PENDING. **Depends on:** P05 gate.

**Files:** src/flight_agent/domain/planning.py; tests/unit/domain/test_planning.py.

**Interface / deliverable:** Plan, PlanStep, OutputRef, validate_plan(plan,registry), bind_arguments(step,outputs).

**Acceptance references:** AC-10.

- [ ] Write test `tests/unit/domain/test_planning.py::test_forward_reference_rejected` and adjacent negative cases. Assertions: Unknown/forward ref, cycle, invalid branch, >20 steps rejected; valid ref resolves actual BK001; missing output typed failure.
- [ ] RED: `uv run --locked pytest tests/unit/domain/test_planning.py::test_forward_reference_rejected -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Tagged refs and allowlisted fields; no eval; deterministic select_candidate with exclusions.
- [ ] Re-run `uv run --locked pytest tests/unit/domain/test_planning.py::test_forward_reference_rejected -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-06-002 - Scratch fixed-plan runtime

**Status:** PENDING. **Depends on:** TASK-06-001.

**Files:** src/flight_agent/runtimes/scratch/plan_execute.py; tests/integration/scratch/test_plan_execute.py.

**Interface / deliverable:** ScratchPlanExecute.start/resume; ModelPort, Plan, Harness.

**Acceptance references:** AC-06,10.

- [ ] Write test `tests/integration/scratch/test_plan_execute.py::test_preplanned_fallback_without_replan` and adjacent negative cases. Assertions: Initial plan before tool; predeclared alternative succeeds; no second global planning call; exhausted fallback PLAN_FAILED.
- [ ] RED: `uv run --locked pytest tests/integration/scratch/test_plan_execute.py::test_preplanned_fallback_without_replan -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Python executor owns control flow, validates initial/repair plan, binds outputs and preserves pause.
- [ ] Re-run `uv run --locked pytest tests/integration/scratch/test_plan_execute.py::test_preplanned_fallback_without_replan -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-06-003 - Framework fixed-plan runtime

**Status:** PENDING. **Depends on:** TASK-06-002.

**Files:** src/flight_agent/runtimes/framework/plan_execute.py; tests/integration/framework/test_plan_execute.py.

**Interface / deliverable:** FrameworkPlanExecute.start/resume; LangGraph planner, execute, route, finish nodes.

**Acceptance references:** AC-05,10.

- [ ] Write test `tests/integration/framework/test_plan_execute.py::test_graph_fixed_plan` and adjacent negative cases. Assertions: Actual graph nodes observed; bound outputs passed to guard; no replan; pause retains step.
- [ ] RED: `uv run --locked pytest tests/integration/framework/test_plan_execute.py::test_graph_fixed_plan -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use native state graph and conditional edges; no scratch executor invocation.
- [ ] Re-run `uv run --locked pytest tests/integration/framework/test_plan_execute.py::test_graph_fixed_plan -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-06-004 - Fixed-plan parity tests

**Status:** PENDING. **Depends on:** TASK-06-003.

**Files:** tests/contracts/test_plan_execute_contract.py.

**Interface / deliverable:** Parametrized same plan and script fixtures for both runtimes.

**Acceptance references:** AC-05,06,10,11.

- [ ] Write test `tests/contracts/test_plan_execute_contract.py::test_no_unplanned_fallback` and adjacent negative cases. Assertions: Both variants stop PLAN_FAILED without fallback; no tool before validation; invalid binding never mutates; approval denied no pay.
- [ ] RED: `uv run --locked pytest tests/contracts/test_plan_execute_contract.py::test_no_unplanned_fallback -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Pin bounded retries, conditional branch dependencies, completion and safety.
- [ ] Re-run `uv run --locked pytest tests/contracts/test_plan_execute_contract.py::test_no_unplanned_fallback -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

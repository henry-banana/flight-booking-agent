# ReAct Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Implement both genuine ReAct runtimes and shared behavioral tests.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/04-react.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P04 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Multi-call rejection; hallucinated completion; denied approval; tool errors; framework bypass. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-05-001 - Scratch ReAct

**Status:** PENDING. **Depends on:** P04 gate.

**Files:** src/flight_agent/runtimes/__init__.py; src/flight_agent/runtimes/scratch/__init__.py; src/flight_agent/runtimes/scratch/react.py; tests/integration/scratch/test_react.py.

**Interface / deliverable:** ScratchReAct.start/resume; neutral model, Harness; one action per cycle.

**Acceptance references:** AC-02,05,06,10.

- [ ] Write test `tests/integration/scratch/test_react.py::test_react_observes_fault` and adjacent negative cases. Assertions: Scripted sold-out observation leads to alternative; no initial plan; completion verified; unauthorized payment never executes.
- [ ] RED: `uv run --locked pytest tests/integration/scratch/test_react.py::test_react_observes_fault -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Custom Python loop; feedback correlated; bound corrective turns; no framework imports.
- [ ] Re-run `uv run --locked pytest tests/integration/scratch/test_react.py::test_react_observes_fault -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-05-002 - Framework ReAct

**Status:** PENDING. **Depends on:** TASK-05-001.

**Files:** src/flight_agent/runtimes/framework/__init__.py; src/flight_agent/runtimes/framework/react.py; tests/integration/framework/test_react.py.

**Interface / deliverable:** FrameworkReAct.start/resume; native LangChain agent and guarded tools.

**Acceptance references:** AC-05,03,10.

- [ ] Write test `tests/integration/framework/test_react.py::test_framework_react_uses_guard` and adjacent negative cases. Assertions: Framework model double drives real agent graph; guard spy sees calls; multi-call rejection executes none; resume retained.
- [ ] RED: `uv run --locked pytest tests/integration/framework/test_react.py::test_framework_react_uses_guard -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use create_agent if the P03 proof passes. Otherwise implement the approved LangGraph ReAct graph with the LangChain model. Verify both paths against the same contract.
- [ ] Re-run `uv run --locked pytest tests/integration/framework/test_react.py::test_framework_react_uses_guard -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-05-003 - ReAct parity tests

**Status:** PENDING. **Depends on:** TASK-05-002.

**Files:** tests/contracts/test_react_contract.py; tests/contracts/conftest.py.

**Interface / deliverable:** Parametrized ScratchReAct and FrameworkReAct fixtures; common scripted decisions.

**Acceptance references:** AC-05,06,10,11.

- [ ] Write test `tests/contracts/test_react_contract.py::test_false_completion` and adjacent negative cases. Assertions: Both variants reject false completion, pause on missing grant, respect budgets and feed observation.
- [ ] RED: `uv run --locked pytest tests/contracts/test_react_contract.py::test_false_completion -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Cover SPEC-04 all rules; architecture tests ensure no cross-runtime import.
- [ ] Re-run `uv run --locked pytest tests/contracts/test_react_contract.py::test_false_completion -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

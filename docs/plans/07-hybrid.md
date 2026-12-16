# Hybrid Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Add bounded adaptive replanning without duplicating committed effects.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/06-hybrid.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P06 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Unproductive replan; approval triggers; stale evidence; exhausted replan budget; paid effect replay. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-07-001 - Invalidation and replan decision policy

**Status:** PENDING. **Depends on:** P06 gate.

**Files:** src/flight_agent/domain/planning.py; src/flight_agent/harness/replanning.py; tests/unit/harness/test_replanning.py.

**Interface / deliverable:** Invalidation; detect_invalidation; validate_replan_proposal(plan,state,evidence,limits).

**Acceptance references:** AC-08,10.

- [ ] Write test `tests/unit/harness/test_replanning.py::test_only_material_invalidation` and adjacent negative cases. Assertions: Price/availability invalidation triggers; transient retry/approval/completed/budget exhausted do not; fabricated evidence rejected.
- [ ] RED: `uv run --locked pytest tests/unit/harness/test_replanning.py::test_only_material_invalidation -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Shared pure policy and evidence checks, not shared orchestration; preserve completed outputs.
- [ ] Re-run `uv run --locked pytest tests/unit/harness/test_replanning.py::test_only_material_invalidation -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-07-002 - Scratch adaptive runtime

**Status:** PENDING. **Depends on:** TASK-07-001.

**Files:** src/flight_agent/runtimes/scratch/hybrid.py; tests/integration/scratch/test_hybrid.py.

**Interface / deliverable:** ScratchHybrid.start/resume; initial plan and k=2 review window; bounded replan.

**Acceptance references:** AC-06,10.

- [ ] Write test `tests/integration/scratch/test_hybrid.py::test_replan_preserves_side_effects` and adjacent negative cases. Assertions: Material fault -> revised valid plan; existing committed payment not repeated; 4th replan blocked at default 3.
- [ ] RED: `uv run --locked pytest tests/integration/scratch/test_hybrid.py::test_replan_preserves_side_effects -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Python loop with review points and immediate invalidation, no mandatory extra evaluator call per tool.
- [ ] Re-run `uv run --locked pytest tests/integration/scratch/test_hybrid.py::test_replan_preserves_side_effects -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-07-003 - Framework adaptive runtime

**Status:** PENDING. **Depends on:** TASK-07-002.

**Files:** src/flight_agent/runtimes/framework/hybrid.py; tests/integration/framework/test_hybrid.py.

**Interface / deliverable:** FrameworkHybrid.start/resume; LangGraph planner/execute/review/replan/route/finish.

**Acceptance references:** AC-05,10.

- [ ] Write test `tests/integration/framework/test_hybrid.py::test_graph_replans_on_material_fault` and adjacent negative cases. Assertions: Native graph replan node reached only eligible event; revised plan valid; every mutation guarded.
- [ ] RED: `uv run --locked pytest tests/integration/framework/test_hybrid.py::test_graph_replans_on_material_fault -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Conditional edges, independent routing and same budget semantics; no scratch calls.
- [ ] Re-run `uv run --locked pytest tests/integration/framework/test_hybrid.py::test_graph_replans_on_material_fault -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-07-004 - Hybrid and all-runtime parity

**Status:** PENDING. **Depends on:** TASK-07-003.

**Files:** tests/contracts/test_hybrid_contract.py; tests/contracts/test_agent_contract.py.

**Interface / deliverable:** All six variant fixtures; common safety tests plus Hybrid-specific assertions.

**Acceptance references:** AC-02,03,05,06,10,11.

- [ ] Write test `tests/contracts/test_agent_contract.py::test_all_variants_block_unauthorized_payment` and adjacent negative cases. Assertions: Six variants no unauthorized charge or false completion; Hybrid no replan on approval; regular success no mandatory replan.
- [ ] RED: `uv run --locked pytest tests/contracts/test_agent_contract.py::test_all_variants_block_unauthorized_payment -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Parameterize common tests, use framework-native doubles, run entire offline suite.
- [ ] Re-run `uv run --locked pytest tests/contracts/test_agent_contract.py::test_all_variants_block_unauthorized_payment -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

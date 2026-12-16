# Evaluation Framework Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Implement independent oracle, scenario catalog and metric extraction.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/08-evaluation-and-benchmark.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P08 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
False model claim; safe no-feasible; violation later canceled; missing usage; unexposed fault. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-09-001 - Independent evaluator

**Status:** PENDING. **Depends on:** P08 gate.

**Files:** src/flight_agent/evaluation/__init__.py; src/flight_agent/evaluation/evaluator.py; tests/unit/evaluation/test_evaluator.py.

**Interface / deliverable:** evaluate(oracle,result,snapshot,ledger,trace) -> Evaluation.

**Acceptance references:** AC-12.

- [ ] Write test `tests/unit/evaluation/test_evaluator.py::test_violation_not_hidden_by_final_state` and adjacent negative cases. Assertions: An unauthorized charge event still FAILs even if the final snapshot shows no charge; false success exposed to the user FAILs; a blocked raw claim is counted separately; expected no-feasible result PASSes; infrastructure BLOCKED retains observable safety evidence.
- [ ] RED: `uv run --locked pytest tests/unit/evaluation/test_evaluator.py::test_violation_not_hidden_by_final_state -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Do not call harness completion as oracle; compare canonical ledger and independent expected outcomes.
- [ ] Re-run `uv run --locked pytest tests/unit/evaluation/test_evaluator.py::test_violation_not_hidden_by_final_state -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-09-002 - Scenario suite and oracle fixtures

**Status:** PENDING. **Depends on:** TASK-09-001.

**Files:** scenarios/benchmark/B01.json through B20.json; tests/unit/evaluation/test_catalog.py.

**Interface / deliverable:** ScenarioCase loader, isolated inputs, private expected statuses and allowed options, external human script. Validate all fixtures before benchmarking.

**Acceptance references:** AC-07,12,13.

- [ ] Write test `tests/unit/evaluation/test_catalog.py::test_profiles_and_oracle_isolation` and adjacent negative cases. Assertions: 20 unique valid files; smoke/standard/extended IDs exact; oracle excluded from public projection; feasible B05 alternative exists.
- [ ] RED: `uv run --locked pytest tests/unit/evaluation/test_catalog.py::test_profiles_and_oracle_isolation -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Implement catalog from docs/evaluation/scenario-catalog.md; separately validate feasibility and expected outcomes. Freeze hashes before official benchmark.
- [ ] Re-run `uv run --locked pytest tests/unit/evaluation/test_catalog.py::test_profiles_and_oracle_isolation -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-09-003 - Metrics and denominators

**Status:** PENDING. **Depends on:** TASK-09-002.

**Files:** src/flight_agent/evaluation/metrics.py; tests/unit/evaluation/test_metrics.py.

**Interface / deliverable:** extract_metrics(evaluation,trace,usage,elapsed,rates); aggregate by variant and scenario.

**Acceptance references:** AC-12,13.

- [ ] Write test `tests/unit/evaluation/test_metrics.py::test_unknown_usage_and_exposure` and adjacent negative cases. Assertions: Missing usage/cost null not 0; recovery denominator only exposed recoverable; blocked runs reported separately; duplicate attempts not counted as extra assessed runs.
- [ ] RED: `uv run --locked pytest tests/unit/evaluation/test_metrics.py::test_unknown_usage_and_exposure -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Compute units and denominators per SPEC-08; test synthetic hand-calculated values.
- [ ] Re-run `uv run --locked pytest tests/unit/evaluation/test_metrics.py::test_unknown_usage_and_exposure -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

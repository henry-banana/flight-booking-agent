# Benchmark Runner Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Execute reproducible, resumable experiments with sanitized output.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/08-evaluation-and-benchmark.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P09 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Checkpoint interrupted write; hash mismatch; quota stop; duplicate aggregation; order bias. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-10-001 - Experiment manifest and profiles

**Status:** PENDING. **Depends on:** P09 gate.

**Files:** src/flight_agent/evaluation/manifest.py; tests/unit/evaluation/test_manifest.py.

**Interface / deliverable:** ExperimentConfig, Manifest, RunKey, build_manifest(config).

**Acceptance references:** AC-13.

- [ ] Write test `tests/unit/evaluation/test_manifest.py::test_profiles_and_seed` and adjacent negative cases. Assertions: 18/360/1200 unique keys; each standard block has six variants; same seed same order; changed fixture hash changes manifest identity.
- [ ] RED: `uv run --locked pytest tests/unit/evaluation/test_manifest.py::test_profiles_and_seed -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Hash canonical config without secrets, lock and fixtures; record Git and versions; shuffle blocks and within blocks.
- [ ] Re-run `uv run --locked pytest tests/unit/evaluation/test_manifest.py::test_profiles_and_seed -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-10-002 - Runner, checkpoint and resume

**Status:** PENDING. **Depends on:** TASK-10-001.

**Files:** src/flight_agent/evaluation/runner.py; src/flight_agent/evaluation/artifacts.py; tests/integration/test_benchmark_resume.py.

**Interface / deliverable:** BenchmarkRunner.run(manifest), resume(experiment_id,config); atomic markers and attempt history. Compose each case through open_run, drive human responses outside the runtime and supply private oracle only to evaluate.

**Acceptance references:** AC-13.

- [ ] Write test `tests/integration/test_benchmark_resume.py::test_resume_skips_assessed_runs` and adjacent negative cases. Assertions: Interrupted run retried from pristine state; assessed run not repeated; mismatch refused; prior attempt retained; no duplicate result.
- [ ] RED: `uv run --locked pytest tests/integration/test_benchmark_resume.py::test_resume_skips_assessed_runs -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Single runner lock; classify infra separately; stop on quota/auth; preserve raw cost across attempts; redact every artifact.
- [ ] Re-run `uv run --locked pytest tests/integration/test_benchmark_resume.py::test_resume_skips_assessed_runs -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-10-003 - Aggregation, analysis and reporting

**Status:** PENDING. **Depends on:** TASK-10-002.

**Files:** src/flight_agent/evaluation/reporting.py; src/flight_agent/evaluation/metrics.py; tests/unit/evaluation/test_reporting.py.

**Interface / deliverable:** aggregate_experiment; render_report; write CSV/JSON/charts/report.

**Acceptance references:** AC-13,14.

- [ ] Write test `tests/unit/evaluation/test_reporting.py::test_summary_denominators` and adjacent negative cases. Assertions: Given 6 planned, 4 assessed, 2 PASS, 1 blocked, 1 unstarted: assessed rate 0.5, all-planned lower sensitivity 2/6; no hidden failures.
- [ ] RED: `uv run --locked pytest tests/unit/evaluation/test_reporting.py::test_summary_denominators -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Mean/median/SD/p95, strata, paired scenario-cluster intervals if meaningful; charts label real vs offline.
- [ ] Re-run `uv run --locked pytest tests/unit/evaluation/test_reporting.py::test_summary_denominators -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-10-004 - Benchmark CLI and offline end-to-end

**Status:** PENDING. **Depends on:** TASK-10-003.

**Files:** src/flight_agent/cli/benchmark.py; src/flight_agent/cli/main.py; tests/e2e/test_benchmark.py.

**Interface / deliverable:** benchmark profiles, filters, seed, concurrency, --resume, --offline.

**Acceptance references:** AC-13,15.

- [ ] Write test `tests/e2e/test_benchmark.py::test_offline_smoke` and adjacent negative cases. Assertions: 18 offline assessed attempts with scripted model and no key; outputs label offline; resume unchanged; no prompt in automation.
- [ ] RED: `uv run --locked pytest tests/e2e/test_benchmark.py::test_offline_smoke -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Default concurrency 1; validate custom selection and opt-in real benchmark. Do not generate synthetic results as real.
- [ ] Re-run `uv run --locked pytest tests/e2e/test_benchmark.py::test_offline_smoke -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

# Final Verification and Delivery Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Verify clean-clone software and produce genuine experimental report.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../requirements/acceptance-criteria.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P10 offline gate. TASK-11-002 requires G03 compatibility before its live pilot. Offline verification and report preparation may proceed while G03 is blocked.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Missing key; backend drift; incomplete coverage; secret scan; reporting selection bias. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-11-001 - Offline quality and architecture audit

**Status:** PENDING. **Depends on:** P10 gate.

**Files:** tests/unit/test_boundaries.py; docs/requirements/traceability-matrix.md; docs/roadmap.md; README.md.

**Interface / deliverable:** All offline tests, lint, format, typing, coverage, scratch-only environment.

**Acceptance references:** AC-01-13,15.

- [ ] Verify prerequisites and current evidence. Do not mark PASS before checks.
- [ ] Execute: Run full offline checks and isolated scratch smoke; audit secrets, raw artifacts and boundaries; update docs from actual behavior.
- [ ] Checkable result: Record exact commands/exit statuses; offline ACs map to evidence; AC-14 and the live part of AC-15 stay pending until measured; report safety or coverage gaps; clean clone verified.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-11-002 - Live pilot and official experiment

**Status:** PENDING. **Depends on:** TASK-11-001.

**Files:** docs/evaluation/benchmark-protocol.md; artifacts/experiments/<experiment-id>/; docs/roadmap.md.

**Interface / deliverable:** Opt-in G03 compatibility report; pilot resource estimate; frozen manifest; standard profile or justified approved revision.

**Acceptance references:** AC-14.

- [ ] Verify prerequisites and current evidence. Do not mark PASS before checks.
- [ ] Execute: Use user local key, obey quota/backoff; record timestamps, model alias/backend metadata; resume if necessary. If no key, do not mark research PASS.
- [ ] Checkable result: PASS requires actual G03 success, a recorded pilot, a frozen protocol and completed official runs with reconciled counts. If access or compatibility prevents progress, record BLOCKED and the available evidence.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-11-003 - Academic report and reproducibility handoff

**Status:** PENDING. **Depends on:** TASK-11-001 for report preparation; TASK-11-002 for measured results and final delivery.

**Files:** docs/evaluation/report-template.md; docs/evaluation/final-report.md; README.md; docs/requirements/traceability-matrix.md; docs/roadmap.md.

**Interface / deliverable:** Report based on actual evidence; Python source and report submission package per instructor.

**Acceptance references:** AC-14,15.

- [ ] Verify prerequisites and current evidence. Do not mark PASS before checks.
- [ ] Execute: Fill report from verified experiment; do not manufacture success target. Report may be Vietnamese if required; technical docs English.
- [ ] Checkable result: RQ answers supported by artifacts; uncertainty and limitations disclosed; sanitized reproduction guide; no credential or fabricated data; grading format confirmed or explicitly unverified. A report with pending measurements remains a draft.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

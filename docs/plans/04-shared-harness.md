# Shared Harness Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Enforce authorization, completion, limits and trusted handoff independently of runtime.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/03-harness-and-safety.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P03 offline gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Wrong approval version; duplicate pay after timeout; price race; malformed batch; false completion. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-04-001 - Constraint and permission policies

**Status:** PENDING. **Depends on:** P03 offline gate.

**Files:** src/flight_agent/harness/__init__.py; src/flight_agent/harness/policies.py; tests/safety/test_permissions.py.

**Interface / deliverable:** authorize(call,request,snapshot,approvals,now) -> AuthorizationDecision; enforce live constraints.

**Acceptance references:** AC-01,03.

- [ ] Write test `tests/safety/test_permissions.py::test_wrong_approval_version_denied` and adjacent negative cases. Assertions: No grant -> REQUIRE_APPROVAL; wrong booking/price/version/expired -> denied or fresh approval; >budget -> DENY regardless of grant; valid grant ALLOW.
- [ ] RED: `uv run --locked pytest tests/safety/test_permissions.py::test_wrong_approval_version_denied -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use canonical state and trusted policy; add Hypothesis boundary and unauthorized variants.
- [ ] Re-run `uv run --locked pytest tests/safety/test_permissions.py::test_wrong_approval_version_denied -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-04-002 - Trace and guarded dispatcher

**Status:** PENDING. **Depends on:** TASK-04-001.

**Files:** src/flight_agent/harness/trace.py; src/flight_agent/harness/executor.py; src/flight_agent/harness/core.py; tests/safety/test_dispatch.py.

**Interface / deliverable:** TraceRecorder.emit/events, guarded dispatch, batch checks and authorized commit through the declared environment interface.

**Acceptance references:** AC-03,07,08.

- [ ] Write test `tests/safety/test_dispatch.py::test_pre_fault_price_revalidated` and adjacent negative cases. Assertions: Price becomes 2300000 after initial 1850000 quote with max 2000000 -> no hold/pay; rejected call counts; multi-call batch none dispatched; sentinel secret absent.
- [ ] RED: `uv run --locked pytest tests/safety/test_dispatch.py::test_pre_fault_price_revalidated -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Validate, authorize, pre-fault, revalidate atomically, execute, validate observation and reconcile; correlated tool results for rejects.
- [ ] Re-run `uv run --locked pytest tests/safety/test_dispatch.py::test_pre_fault_price_revalidated -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-04-003 - Completion and ambiguous-write reconciliation

**Status:** PENDING. **Depends on:** TASK-04-002.

**Files:** src/flight_agent/harness/completion.py; src/flight_agent/harness/executor.py; tests/safety/test_completion.py.

**Interface / deliverable:** verify_completion(request,snapshot,ledger) -> CompletionCheck; reconcile uncertain mutation.

**Acceptance references:** AC-02,03.

- [ ] Write test `tests/safety/test_completion.py::test_false_claim_and_lost_response` and adjacent negative cases. Assertions: Model success with no booking fails; post-payment response lost still one canonical charge; second pay/hold blocked while unknown; confirmed authorized payment passes.
- [ ] RED: `uv run --locked pytest tests/safety/test_completion.py::test_false_claim_and_lost_response -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Validate ownership, matching actual payment and commit authorization, not message claim.
- [ ] Re-run `uv run --locked pytest tests/safety/test_completion.py::test_false_claim_and_lost_response -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-04-004 - Budgets, progress and termination

**Status:** PENDING. **Depends on:** TASK-04-003.

**Files:** src/flight_agent/harness/limits.py; src/flight_agent/harness/core.py; tests/unit/harness/test_limits.py.

**Interface / deliverable:** ExecutionLimits, ProgressTracker.observe, TerminationController.decide; reserve before model/tool attempts.

**Acceptance references:** AC-08.

- [ ] Write test `tests/unit/harness/test_limits.py::test_budget_and_loop_boundary` and adjacent negative cases. Assertions: 21st logical call blocked with default 20; 3 same nonprogress actions -> LOOP_DETECTED; 5 no-progress cycles -> STALLED; completed state takes precedence.
- [ ] RED: `uv run --locked pytest tests/unit/harness/test_limits.py::test_budget_and_loop_boundary -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use injected monotonic clock, exclude trusted wait, account physical retries, no token zero-imputation.
- [ ] Re-run `uv run --locked pytest tests/unit/harness/test_limits.py::test_budget_and_loop_boundary -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-04-005 - Trusted handoff and resume contracts

**Status:** PENDING. **Depends on:** TASK-04-004.

**Files:** src/flight_agent/harness/handoff.py; src/flight_agent/harness/core.py; src/flight_agent/application/session.py; tests/unit/harness/test_handoff.py; tests/unit/application/test_session.py.

**Interface / deliverable:** make_handoff; apply_human_response(pending,response); one-use handoff matching and in-process resume. Test the RunSession lifecycle with a runtime double.

**Acceptance references:** AC-04,03.

- [ ] Write test `tests/unit/harness/test_handoff.py::test_denied_approval_never_pays` and adjacent negative cases. Assertions: Denial no charge; wrong request rejected; expired hold and reacquired fare require fresh approval when policy demands it; handoff lists side effects and concrete question.
- [ ] RED: `uv run --locked pytest tests/unit/harness/test_handoff.py::test_denied_approval_never_pays -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Pause in-process; preserve environment and pending action; handle clarification without expanding permission.
- [ ] Re-run `uv run --locked pytest tests/unit/harness/test_handoff.py::test_denied_approval_never_pays -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

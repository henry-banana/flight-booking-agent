# Domain Models Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Define validated booking and execution contracts before mutation logic.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/01-domain-and-environment.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P00 gate.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Boolean-as-int; invalid airport/date; exact price/time boundary; expired approval; missing required inputs. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-01-001 - Strict request and fare schemas

**Status:** PENDING. **Depends on:** P00 gate.

**Files:** src/flight_agent/domain/__init__.py; src/flight_agent/domain/models.py; tests/unit/domain/test_models.py.

**Interface / deliverable:** Flight, Fare, BookingConstraints, BookingRequest, RequestDraft, Clarification, PermissionPolicy, Approval, Booking, Payment, BookingStatus, PaymentStatus; validate_request(draft).

**Acceptance references:** AC-01,03.

- [ ] Write test `tests/unit/domain/test_models.py::test_strict_money_and_missing_request` and adjacent negative cases. Assertions: Fare(price_vnd=True or 1.5 or 0) rejected; missing date returns Clarification; invalid airport pair rejected; valid integer 2000000 accepted.
- [ ] RED: `uv run --locked pytest tests/unit/domain/test_models.py::test_strict_money_and_missing_request -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Implement exact SPEC-01 fields, strict validation and explicit parsing for ISO JSON dates/times. No LLM dependency.
- [ ] Re-run `uv run --locked pytest tests/unit/domain/test_models.py::test_strict_money_and_missing_request -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-01-002 - Eligibility and ranking

**Status:** PENDING. **Depends on:** TASK-01-001.

**Files:** src/flight_agent/domain/models.py; tests/unit/domain/test_eligibility.py.

**Interface / deliverable:** matches_constraints(flight, fare, constraints) -> bool; rank_candidates(flights, constraints, preferred_airline) -> list[Flight].

**Acceptance references:** AC-01,03.

- [ ] Write test `tests/unit/domain/test_eligibility.py::test_price_time_boundaries` and adjacent negative cases. Assertions: 2_000_000 and 11:59 eligible; 2_000_001 or 12:00 ineligible; preferred carrier only ranks valid choices; Hypothesis positive prices compare inclusive max.
- [ ] RED: `uv run --locked pytest tests/unit/domain/test_eligibility.py::test_price_time_boundaries -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Implement pure eligibility and deterministic rank; include invalid dates and ties.
- [ ] Re-run `uv run --locked pytest tests/unit/domain/test_eligibility.py::test_price_time_boundaries -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-01-003 - Neutral run contracts

**Status:** PENDING. **Depends on:** TASK-01-002.

**Files:** src/flight_agent/domain/contracts.py; tests/unit/domain/test_contracts.py.

**Interface / deliverable:** RunStatus, RunResult, Handoff, HumanResponse and the domain-facing AgentRuntime start/resume protocol. Keep runtime state and dependencies outside domain.

**Acceptance references:** AC-04,05,06,08.

- [ ] Write test `tests/unit/domain/test_contracts.py::test_pause_is_not_terminal` and adjacent negative cases. Assertions: AWAITING_APPROVAL and NEEDS_CLARIFICATION classified paused; COMPLETED terminal; Handoff missing question rejected.
- [ ] RED: `uv run --locked pytest tests/unit/domain/test_contracts.py::test_pause_is_not_terminal -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Define contracts in SPEC-03; do not introduce actual orchestration.
- [ ] Re-run `uv run --locked pytest tests/unit/domain/test_contracts.py::test_pause_is_not_terminal -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

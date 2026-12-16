# Configuration and LLM Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Implement neutral model contracts, approved credential resolution and both offline-ready adapters.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../specs/02-configuration-and-llm.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** P02 gate for phase completion. TASK-03-002 can start after P00/P01; G01 is closed.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Credential endpoint mismatch; hidden retry; missing token usage; invalid JSON; partial config writes; framework hook coverage. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-03-001 - Review Pi reference and resolve G01

**Status:** PASS (documentation only). **Depends on:** Pi reference and approved design.

**Files:** docs/architecture/adr/003-configuration.md; docs/specs/02-configuration-and-llm.md; docs/specs/07-cli.md.

**Interface / deliverable:** Approved profile layout, credential binding and selection order.

**Acceptance references:** AC-09 (design only).

- [x] Reviewed local Pi source at d4259fac8 and MIT license; recorded relevant source paths and adopted decisions in ADR 003.
- [x] Recorded the approved storage and resolution contract in SPEC-02. No runtime test was required for this design task.

### TASK-03-002 - Neutral model contract and scripted doubles

**Status:** PENDING. **Depends on:** P00 and P01 gates.

**Files:** src/flight_agent/llm/__init__.py; src/flight_agent/llm/contracts.py; src/flight_agent/llm/scripted.py; tests/unit/test_scripted_model.py.

**Interface / deliverable:** Message, ToolCall, ModelReply, Usage, ModelPort.invoke; ScriptedModel; neutral tool schemas.

**Acceptance references:** AC-06,11.

- [ ] Write test `tests/unit/test_scripted_model.py::test_script_exhaustion` and adjacent negative cases. Assertions: Ordered replies returned; input messages captured; exhausted script raises typed error; missing usage is None.
- [ ] RED: `uv run --locked pytest tests/unit/test_scripted_model.py::test_script_exhaustion -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: No network; support scripted errors and invalid/multiple tool calls. Independent of G01.
- [ ] Re-run `uv run --locked pytest tests/unit/test_scripted_model.py::test_script_exhaustion -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-03-003 - Validated configuration and redaction

**Status:** PENDING. **Depends on:** TASK-03-002.

**Files:** src/flight_agent/configuration/__init__.py; src/flight_agent/configuration/models.py; src/flight_agent/configuration/loader.py; src/flight_agent/configuration/storage.py; src/flight_agent/configuration/redaction.py; tests/unit/test_config.py.

**Interface / deliverable:** LLMConfig, FakeConfig, ConfigSources, resolve_config; redact(value,secrets). G01 is closed; implement the approved source and binding rules.

**Acceptance references:** AC-09.

- [ ] Write test `tests/unit/test_config.py::test_endpoint_override_cannot_reuse_key` and adjacent negative cases. Assertions: Old credential not sent to a changed connection; model-only change works; selected source cannot fall through; invalid URL and partial save handled; redacted output omits the sentinel.
- [ ] RED: `uv run --locked pytest tests/unit/test_config.py::test_endpoint_override_cannot_reuse_key -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Implement config.json, auth.json, source selection, endpoint binding and redaction under SPEC-02. Use explicit save and safe writes; prove a failed profile save leaves the old binding usable.
- [ ] Re-run `uv run --locked pytest tests/unit/test_config.py::test_endpoint_override_cannot_reuse_key -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-03-004 - Native adapter and bounded provider retries

**Status:** PENDING. **Depends on:** TASK-03-003.

**Files:** src/flight_agent/llm/native.py; src/flight_agent/llm/retry.py; tests/unit/test_native_adapter.py.

**Interface / deliverable:** OpenAICompatibleModel.invoke; classify_provider_error; retry policy with attempt callback.

**Acceptance references:** AC-06,08,09.

- [ ] Write test `tests/unit/test_native_adapter.py::test_rate_limit_bounded` and adjacent negative cases. Assertions: Retryable 429 respects backoff and max 2 retries; quota/auth stop; physical calls counted; missing usage None; mock SDK receives correct endpoint/model.
- [ ] RED: `uv run --locked pytest tests/unit/test_native_adapter.py::test_rate_limit_bounded -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Use injected SDK client; disable implicit retry if own policy used; no credentials in exceptions.
- [ ] Re-run `uv run --locked pytest tests/unit/test_native_adapter.py::test_rate_limit_bounded -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-03-005 - Framework model adapter and offline API check

**Status:** PENDING. **Depends on:** TASK-03-004.

**Files:** src/flight_agent/llm/framework.py; tests/integration/framework/test_model_adapter.py; tests/providers/test_live_compatibility.py; docs/architecture/decision-log.md.

**Interface / deliverable:** Framework model factory, framework scripted model double, adapter equivalence and locked-API hook proof. G03 live evidence is tracked separately under TASK-11-002.

**Acceptance references:** AC-05,09,11.

- [ ] Write test `tests/integration/framework/test_model_adapter.py::test_framework_tool_message_roundtrip` and adjacent negative cases. Assertions: Framework double emits tool call and accepts correlated observation; usage normalized; no native secret in logs.
- [ ] RED: `uv run --locked pytest tests/integration/framework/test_model_adapter.py::test_framework_tool_message_roundtrip -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Verify the locked framework APIs offline using a small graph with a fake model and tool. Check whole-batch rejection before mutation, verified termination override and in-process pause/resume. Record create_agent support or the approved LangGraph route. Prepare the opt-in live matrix in SPEC-02; its execution belongs to G03.
- [ ] Re-run `uv run --locked pytest tests/integration/framework/test_model_adapter.py::test_framework_tool_message_roundtrip -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
Offline gate for P04: adapter tests and locked-API evidence must pass. G03 only gates the live pilot and experiment. For the offline gate run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.

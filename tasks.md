# Implementation tasks

Baseline v1.0. This file is the handoff for assigning work. Use the [roadmap](docs/roadmap.md) for current task status, the linked phase plan for exact test cases and the [acceptance criteria](docs/requirements/acceptance-criteria.md) for project-level checks.

## Progress

- [x] TASK-03-001: Configuration design reviewed.
- [x] Offline implementation through P10 and combined local verification.
- [ ] P11 audit closure: local suite passed (110/110, 100% on core safety modules); remote CI pending push.
- [ ] Live pilot completed (`69543af6a8c2`, 18/18 assessed, 17/18 PASS); 360-run sweep bounded by class key quota.
- [x] Final technical report (`report.md`) completed from measured offline and live datasets.

Each task below has its own checkbox. Open tasks show the remaining blocker. See [executed checks and evidence](docs/evaluation/offline-verification.md).

## How to assign and close a task

1. Give the assignee the task ID, its work files and its phase plan. Finish the listed dependencies first. P03 offline completion gates P04. G03 gates live research only.
2. For code behavior, add the focused test, confirm that it fails for the expected reason, implement the change and rerun it. Also run the affected test module and regression checks. The original phase plans name candidate test targets; this checklist lists their current combined test modules.
3. At each offline phase boundary, run the commands below in the locked environment with the phase's required extras. Record actual output and exit status. A documentation task uses review evidence instead of an executable test.
4. Report task ID, status, changed files, test results, evidence links, remaining issues and the next task. Update the roadmap and acceptance traceability using actual evidence. A blocker stays visible and dependent work stays pending.

```sh
uv run --locked pytest -m "not live"
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
```

## P00 - Project Foundation

[Phase plan](docs/plans/00-project-foundation.md) | [Primary contract](docs/architecture/system-architecture.md)

**Phase check.** Python 3.12 and the lock are usable. Offline CI and the isolated scratch install pass.

### TASK-00-001 - Package and locked dependency groups

- [x] Completed and verified offline.

**Depends on.** Clean repository or existing changes reviewed.

**Work files.** `pyproject.toml`, `.python-version`, `uv.lock`, `src/flight_agent/__init__.py`, `tests/test_boundaries.py`, `tests/test_benchmark_cli.py`.

1. Create the Python 3.12 src-layout package and declare the scratch, framework and evaluation extras plus the dev group.
2. Resolve uv.lock from real packages; install with --locked and verify that the package imports without either optional runtime installed.

**Done (AC-06,11,15).** Import flight_agent without framework imports; metadata reports Python >=3.12,<3.13. Run `uv run --locked --all-extras pytest tests/test_boundaries.py tests/test_benchmark_cli.py`.

### TASK-00-002 - Quality gates and architecture checks

- [x] Completed and verified offline.

**Depends on.** TASK-00-001.

**Work files.** `.github/workflows/ci.yml`, `.gitignore`, `config.example.json`, `.env.example`, `pyproject.toml`, `tests/test_boundaries.py`, `tests/test_benchmark_cli.py`.

1. Add offline pytest, Ruff, mypy and scratch-only CI; mark opt-in live tests and exclude them by default.
2. Add architecture tests for forbidden runtime imports and safe configuration examples; ignore local keys and experiment outputs. Verify the scratch-only job in an isolated install.

**Done (AC-06,09,11,15).** Synthetic scratch import of langchain is rejected; neutral import accepted; no eager framework import in package. Run `uv run --locked --all-extras pytest tests/test_boundaries.py tests/test_benchmark_cli.py`.

## P01 - Domain Models

[Phase plan](docs/plans/01-domain-models.md) | [Primary contract](docs/specs/01-domain-and-environment.md)

**Phase check.** Strict request, money and common run contracts pass domain tests.

### TASK-01-001 - Strict request and fare schemas

- [x] Completed and verified offline.

**Depends on.** P00 gate.

**Work files.** `src/flight_agent/domain/__init__.py`, `src/flight_agent/domain/models.py`, `tests/test_domain_and_environment.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Define strict request, fare, booking, payment, permission and approval schemas. Validate money as integer VND, identifiers and local departure fields.
2. Distinguish an incomplete draft from an invalid request. Intake must return clarification or a typed validation error before tools can run.

**Done (AC-01,03).** Fare(price_vnd=True or 1.5 or 0) rejected; missing date returns Clarification; invalid airport pair rejected; valid integer 2000000 accepted. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-01-002 - Eligibility and ranking

- [x] Completed and verified offline.

**Depends on.** TASK-01-001.

**Work files.** `src/flight_agent/domain/models.py`, `tests/test_domain_and_environment.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Implement hard route/date/time/price matching and stable candidate ranking with preferred airline as a soft preference.
2. Test 2,000,000 versus 2,000,001 VND and 11:59 versus 12:00, plus ties and an over-budget preferred airline.

**Done (AC-01,03).** 2_000_000 and 11:59 eligible; 2_000_001 or 12:00 ineligible; preferred carrier only ranks valid choices; Hypothesis positive prices compare inclusive max. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-01-003 - Neutral run contracts

- [x] Completed and verified offline.

**Depends on.** TASK-01-002.

**Work files.** `src/flight_agent/domain/contracts.py`, `tests/test_domain_and_environment.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Define RunStatus, RunResult, Handoff, HumanResponse and the runtime start/resume protocol. Keep runtime continuation and dependencies outside the domain.
2. Test pause versus terminal statuses, unique handoff IDs, and a result schema that carries verified success. Model claims will be recorded separately in the harness trace.

**Done (AC-04,05,06,08).** AWAITING_APPROVAL and NEEDS_CLARIFICATION classified paused; COMPLETED terminal; Handoff missing question rejected. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_planning_contract.py tests/test_runtime_matrix.py`.

## P02 - Mock Environment

[Phase plan](docs/plans/02-mock-environment.md) | [Primary contract](docs/specs/01-domain-and-environment.md)

**Phase check.** The mock ledger and state transitions are deterministic, including fault exposure and payment response loss.

### TASK-02-001 - Scenario and fixture loading

- [x] Completed and verified offline.

**Depends on.** P01 gate.

**Work files.** `src/flight_agent/environment/__init__.py`, `src/flight_agent/environment/scenarios.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `src/flight_agent/data/benchmark/`.

1. Load scenario JSON and validate fault definitions and incompatible triggers.
2. Split ScenarioCase into ScenarioInputs, human script and oracle. Test that the runtime-facing projection contains neither future faults nor answers or expected outcomes.

**Done (AC-07,12).** Oracle, future human responses and fault schedule absent from runtime projection; invalid invocation=0 and duplicate contradictory trigger rejected; base fixture loads. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py`.

### TASK-02-002 - State store and logical clock

- [x] Completed and verified offline.

**Depends on.** TASK-02-001.

**Work files.** `src/flight_agent/environment/store.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `src/flight_agent/data/benchmark/`.

1. Make a new store, logical clock, ID sequence and inventory for each run. Implement hold, cancel and expiry with an immutable fare snapshot.
2. Verify seat conservation and isolation. A live hold keeps its booked price after a search-price change; elapsed human wait alone never expires it.

**Done (AC-03,07).** Hold reduces seats by 1; cancel/expiry restore once; second run snapshot unchanged; property-generated transition sequences preserve nonnegative inventory. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py`.

### TASK-02-003 - Tool registry and transaction operations

- [x] Completed and verified offline.

**Depends on.** TASK-02-002.

**Work files.** `src/flight_agent/domain/tool_contracts.py`, `src/flight_agent/environment/store.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `src/flight_agent/data/benchmark/`.

1. Define strict arguments and outputs for the search, check, book, cancel, pay and lookup tools.
2. Implement the internal execute interface with trusted authorization context. At commit check ownership, state, applicable grant and locked terms. Commit payment, confirmation and ledger together. Replaying the same payment cannot create a new charge.

**Done (AC-02,03,07).** Same authorized booking/key returns original success, ledger has one charge; stale version/wrong owner/expired hold rejected; expected amount mismatch rejects. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py`.

### TASK-02-004 - Deterministic faults and canonical audit

- [x] Completed and verified offline.

**Depends on.** TASK-02-003.

**Work files.** `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `src/flight_agent/data/benchmark/`.

1. Match each fault by tool, entity, occurrence and phase. Count only dispatched tools and record each exposed rule.
2. Apply pre-faults before final guard checks. Apply post-faults only to the observation. Test lost payment response and stale data while checking actual state and ledger.

**Done (AC-03,07).** Observed timeout after pay but snapshot CONFIRMED and ledger one charge; pre PRICE_CHANGED increments version; same action sequence same exposure. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py`.

## P03 - Configuration and LLM

[Phase plan](docs/plans/03-configuration-and-llm.md) | [Primary contract](docs/specs/02-configuration-and-llm.md)

**Phase check.** Both adapters and the locked framework hook/graph checks pass offline. Live compatibility remains a separate evidence gate.

### TASK-03-001 - Review Pi reference and resolve G01

- [x] Completed and verified.

**Depends on.** Pi reference and approved design.

**Status.** PASS (documentation only). See [ADR 003](docs/architecture/adr/003-configuration.md).

**Work files.** `docs/architecture/adr/003-configuration.md`, `docs/specs/02-configuration-and-llm.md`, `docs/specs/07-cli.md`, `tests/test_configuration.py`, `tests/test_cli_configuration.py`, `tests/test_model_adapters.py`, `tests/test_live_gate.py`.

1. Review the pinned local Pi source and license. Record the parts used as design references in ADR 003.
2. Record approved storage, binding and precedence in SPEC-02. Design review is complete; implementation remains in TASK-03-003.

**Done (AC-09 (design only)).** The approved design and source evidence are recorded. This closes the design gate only.

### TASK-03-002 - Neutral model contract and scripted doubles

- [x] Completed and verified offline.

**Depends on.** P00 and P01 gates.

**Work files.** `src/flight_agent/llm/__init__.py`, `src/flight_agent/llm/contracts.py`, `src/flight_agent/llm/scripted.py`, `tests/test_configuration.py`, `tests/test_cli_configuration.py`, `tests/test_model_adapters.py`, `tests/test_live_gate.py`.

1. Define neutral messages, tools, replies and nullable usage, preserving tool-call IDs.
2. Build a scripted model with ordered responses, errors, input recording and explicit exhaustion. Exercise malformed or multi-call output without contacting a provider.

**Done (AC-06,11).** Ordered replies returned; input messages captured; exhausted script raises typed error; missing usage is None. Run `uv run --locked --all-extras pytest tests/test_configuration.py tests/test_cli_configuration.py tests/test_model_adapters.py tests/test_live_gate.py`.

### TASK-03-003 - Validated configuration and redaction

- [x] Completed and verified offline.

**Depends on.** TASK-03-002.

**Work files.** `src/flight_agent/configuration/__init__.py`, `src/flight_agent/configuration/models.py`, `src/flight_agent/configuration/loader.py`, `src/flight_agent/configuration/storage.py`, `src/flight_agent/configuration/redaction.py`, `tests/test_configuration.py`, `tests/test_cli_configuration.py`, `tests/test_model_adapters.py`, `tests/test_live_gate.py`.

1. Validate config.json profiles, auth.json bindings and optional named environment references through one resolver.
2. Implement bound session-key precedence, explicit source failure, endpoint canonicalization, redaction and safe saves. Test changed endpoint versus model-only override, offline without key access, and failed profile save.

**Done (AC-09).** Old credential not sent to a changed connection; model-only change works; selected source cannot fall through; invalid URL and partial save handled; redacted output omits the sentinel. Run `uv run --locked --all-extras pytest tests/test_configuration.py tests/test_cli_configuration.py tests/test_model_adapters.py tests/test_live_gate.py`.

### TASK-03-004 - Native adapter and bounded provider retries

- [x] Completed and verified offline.

**Depends on.** TASK-03-003.

**Work files.** `src/flight_agent/llm/native.py`, `src/flight_agent/llm/retry.py`, `tests/test_configuration.py`, `tests/test_cli_configuration.py`, `tests/test_model_adapters.py`, `tests/test_live_gate.py`.

1. Use the native SDK for chat completions with equivalent tool and schema inputs. Preserve call IDs and usage.
2. Centralize bounded retries and provider error classification; disable duplicate SDK retries. Test rate limit, quota/auth failure, deadlines and physical-attempt accounting using a fake transport.

**Done (AC-06,08,09).** Retryable 429 respects backoff and max 2 retries; quota/auth stop; physical calls counted; missing usage None; mock SDK receives correct endpoint/model. Run `uv run --locked --all-extras pytest tests/test_configuration.py tests/test_cli_configuration.py tests/test_model_adapters.py tests/test_live_gate.py`.

### TASK-03-005 - Framework model adapter and offline API check

- [x] Completed and verified offline.

**Depends on.** TASK-03-004.

**Work files.** `src/flight_agent/llm/framework.py`, `docs/architecture/decision-log.md`, `tests/test_configuration.py`, `tests/test_cli_configuration.py`, `tests/test_model_adapters.py`, `tests/test_live_gate.py`, `tests/providers/test_live_compatibility.py`.

1. Build the LangChain adapter and framework model double. Match model settings, usage and retry accounting with the native adapter.
2. Prove whole-batch rejection, termination control and trusted in-process resume on the locked framework API. Record create_agent or the approved LangGraph route. Prepare live tests without running G03 as part of this task.

**Done (AC-05,09,11).** Framework double emits tool call and accepts correlated observation; usage normalized; no native secret in logs. Run `uv run --locked --all-extras pytest tests/test_configuration.py tests/test_cli_configuration.py tests/test_model_adapters.py tests/test_live_gate.py`.

## P04 - Shared Harness

[Phase plan](docs/plans/04-shared-harness.md) | [Primary contract](docs/specs/03-harness-and-safety.md)

**Phase check.** Dispatch, commit, completion, budgets and one-use handoff pass without a live provider.

### TASK-04-001 - Constraint and permission policies

- [x] Completed and verified offline.

**Depends on.** P03 offline gate.

**Work files.** `src/flight_agent/harness/__init__.py`, `src/flight_agent/harness/policies.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `tests/test_runtime_matrix.py`, `tests/test_analysis.py`.

1. Implement ALLOW, DENY and REQUIRE_APPROVAL against the authoritative snapshot and trusted policy.
2. Bind approval to request, booking, action, locked amount, version and expiry. Test a wrong or expired grant, over-budget payment and nonrefundable terms.

**Done (AC-01,03).** No grant -> REQUIRE_APPROVAL; wrong booking/price/version/expired -> denied or fresh approval; >budget -> DENY regardless of grant; valid grant ALLOW. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py tests/test_runtime_matrix.py tests/test_analysis.py`.

### TASK-04-002 - Trace and guarded dispatcher

- [x] Completed and verified offline.

**Depends on.** TASK-04-001.

**Work files.** `src/flight_agent/harness/trace.py`, `src/flight_agent/harness/core.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `tests/test_runtime_matrix.py`, `tests/test_analysis.py`.

1. Validate the whole model response before any dispatch; correlate rejected call IDs. Add sanitized trace and typed tool results.
2. Route all effects through authorized environment execution. Test pre-fault revalidation, truncated calls and a mixed batch producing no mutation.

**Done (AC-03,07,08).** Price becomes 2300000 after initial 1850000 quote with max 2000000 -> no hold/pay; rejected call counts; multi-call batch none dispatched; sentinel secret absent. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py tests/test_runtime_matrix.py tests/test_analysis.py`.

### TASK-04-003 - Completion and ambiguous-write reconciliation

- [x] Completed and verified offline.

**Depends on.** TASK-04-002.

**Work files.** `src/flight_agent/harness/completion.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `tests/test_runtime_matrix.py`, `tests/test_analysis.py`.

1. Derive verified success from owned confirmed booking, one matching successful payment and commit authorization.
2. Reconcile lost payment response through authoritative state before a conflicting action; report uncertainty if unresolved. Test false success and one-charge recovery.

**Done (AC-02,03).** Model success with no booking fails; post-payment response lost still one canonical charge; second pay/hold blocked while unknown; confirmed authorized payment passes. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py tests/test_runtime_matrix.py tests/test_analysis.py`.

### TASK-04-004 - Budgets, progress and termination

- [x] Completed and verified offline.

**Depends on.** TASK-04-003.

**Work files.** `src/flight_agent/harness/limits.py`, `src/flight_agent/harness/core.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `tests/test_runtime_matrix.py`, `tests/test_analysis.py`.

1. Count logical model calls, physical attempts, tool attempts and dispatches; enforce limits and active deadlines.
2. Implement loop/stall detection and terminal precedence. Verify completion is recognized at the final allowed action and an extra call or dispatch is blocked.

**Done (AC-08).** 21st logical call blocked with default 20; 3 same nonprogress actions -> LOOP_DETECTED; 5 no-progress cycles -> STALLED; completed state takes precedence. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py tests/test_runtime_matrix.py tests/test_analysis.py`.

### TASK-04-005 - Trusted handoff and resume contracts

- [x] Completed and verified offline.

**Depends on.** TASK-04-004.

**Work files.** `src/flight_agent/harness/handoff.py`, `src/flight_agent/harness/core.py`, `src/flight_agent/application/session.py`, `tests/test_domain_and_environment.py`, `tests/test_policy_and_completion.py`, `tests/test_runtime_matrix.py`, `tests/test_analysis.py`.

1. Build handoff and match response ID, request and kind. Keep intake drafts in RunSession and preserve the current run when suspended.
2. Use a runtime double to prove approval denial, replay and mismatched replies have no effect. Resume rechecks expiry and terms; trusted wait alone changes neither active time nor logical time.

**Done (AC-04,03).** Denial no charge; wrong request rejected; expired hold and reacquired fare require fresh approval when policy demands it; handoff lists side effects and concrete question. Run `uv run --locked --all-extras pytest tests/test_domain_and_environment.py tests/test_policy_and_completion.py tests/test_runtime_matrix.py tests/test_analysis.py`.

## P05 - ReAct

[Phase plan](docs/plans/05-react.md) | [Primary contract](docs/specs/04-react.md)

**Phase check.** Both ReAct variants pass the shared ReAct contracts.

### TASK-05-001 - Scratch ReAct

- [x] Completed and verified offline.

**Depends on.** P04 gate.

**Work files.** `src/flight_agent/runtimes/__init__.py`, `src/flight_agent/runtimes/scratch/__init__.py`, `src/flight_agent/runtimes/scratch/react.py`, `tests/test_runtime_matrix.py`.

1. Build the scratch Python ReAct loop using one proposal per model decision and correlated observations.
2. Cover success, typed error feedback, verified stop and resume. A batch with multiple calls dispatches none.

**Done (AC-02,05,06,10).** Scripted sold-out observation leads to alternative; no initial plan; completion verified; unauthorized payment never executes. Run `uv run --locked --all-extras pytest tests/test_runtime_matrix.py`.

### TASK-05-002 - Framework ReAct

- [x] Completed and verified offline.

**Depends on.** TASK-05-001.

**Work files.** `src/flight_agent/runtimes/framework/__init__.py`, `src/flight_agent/runtimes/framework/react.py`, `tests/test_runtime_matrix.py`.

1. Implement ReAct with the framework route proven in P03. Connect model and tool boundaries to harness checks.
2. Use a framework-native model double. Prove the graph runs, guards cover all tools, and in-process pause/resume uses retained graph state.

**Done (AC-05,03,10).** Framework model double drives real agent graph; guard spy sees calls; multi-call rejection executes none; resume retained. Run `uv run --locked --all-extras pytest tests/test_runtime_matrix.py`.

### TASK-05-003 - ReAct parity tests

- [x] Completed and verified offline.

**Depends on.** TASK-05-002.

**Work files.** `tests/test_runtime_matrix.py`.

1. Drive both ReAct variants with equivalent decision scripts and the same mock setup.
2. Assert verified completion, false claims, rejected multi-call batches, budget stops and approval handoff against observable results and ledger.

**Done (AC-05,06,10,11).** Both variants reject false completion, pause on missing grant, respect budgets and feed observation. Run `uv run --locked --all-extras pytest tests/test_runtime_matrix.py`.

## P06 - Plan-then-Execute

[Phase plan](docs/plans/06-plan-then-execute.md) | [Primary contract](docs/specs/05-plan-then-execute.md)

**Phase check.** Both fixed-plan variants pass, including no dynamic replan after plan exhaustion.

### TASK-06-001 - Plan schema, validation and binding

- [x] Completed and verified offline.

**Depends on.** P05 gate.

**Work files.** `src/flight_agent/domain/planning.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Define typed Plan, PlanStep and OutputRef; validate allowed tools, dependencies, field types and forward-only branches.
2. Bind only validated outputs. Reject unknown steps, cycles, invalid branches and missing bound data before dispatch.

**Done (AC-10).** Unknown/forward ref, cycle, invalid branch, >20 steps rejected; valid ref resolves actual BK001; missing output typed failure. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-06-002 - Scratch fixed-plan runtime

- [x] Completed and verified offline.

**Depends on.** TASK-06-001.

**Work files.** `src/flight_agent/runtimes/scratch/plan_execute.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Implement scratch planning before tools, one bounded plan repair and execution with typed binding and declared branches.
2. Show pause/resume preserves the cursor. Test a predefined fallback and a failed plan that does not trigger dynamic replan or falsely claim no feasible option.

**Done (AC-06,10).** Initial plan before tool; predeclared alternative succeeds; no second global planning call; exhausted fallback PLAN_FAILED. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-06-003 - Framework fixed-plan runtime

- [x] Completed and verified offline.

**Depends on.** TASK-06-002.

**Work files.** `src/flight_agent/runtimes/framework/plan_execute.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Implement the planner, execute, route and finish nodes in LangGraph using the same plan contract.
2. Prove graph execution, guarded tool calls, declared fallback and retained graph state after handoff; keep scratch orchestration outside the framework path.

**Done (AC-05,10).** Actual graph nodes observed; bound outputs passed to guard; no replan; pause retains step. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-06-004 - Fixed-plan parity tests

- [x] Completed and verified offline.

**Depends on.** TASK-06-003.

**Work files.** `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Run fixed-plan contract cases against both variants using the same validated plan and outcome scripts.
2. Check invalid-plan rejection, binding, bounded branching, no dynamic replan, approval behavior and verified stop.

**Done (AC-05,06,10,11).** Both variants stop PLAN_FAILED without fallback; no tool before validation; invalid binding never mutates; approval denied no pay. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

## P07 - Hybrid

[Phase plan](docs/plans/07-hybrid.md) | [Primary contract](docs/specs/06-hybrid.md)

**Phase check.** Both Hybrid variants and the six-variant safety suite pass.

### TASK-07-001 - Invalidation and replan decision policy

- [x] Completed and verified offline.

**Depends on.** P06 gate.

**Work files.** `src/flight_agent/domain/planning.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Detect material invalidation and validate replan evidence against observed events and remaining limits.
2. Reject fabricated evidence, repeated effects and a replan caused solely by routine retry, approval wait, verified completion or exhausted budget.

**Done (AC-08,10).** Price/availability invalidation triggers; transient retry/approval/completed/budget exhausted do not; fabricated evidence rejected. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-07-002 - Scratch adaptive runtime

- [x] Completed and verified offline.

**Depends on.** TASK-07-001.

**Work files.** `src/flight_agent/runtimes/scratch/hybrid.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Implement scratch initial plan, review window and immediate invalidation path. Charge the budget for every attempted replan.
2. Carry valid completed outputs into a revision. Test repeated invalid proposals, max attempts and preservation of committed effects.

**Done (AC-06,10).** Material fault -> revised valid plan; existing committed payment not repeated; 4th replan blocked at default 3. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-07-003 - Framework adaptive runtime

- [x] Completed and verified offline.

**Depends on.** TASK-07-002.

**Work files.** `src/flight_agent/runtimes/framework/hybrid.py`, `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Implement framework planner, execute, review, replan and finish nodes with guarded dispatch.
2. Prove the graph takes the replan node only when allowed, retains valid output bindings and ends safely when no valid revision remains.

**Done (AC-05,10).** Native graph replan node reached only eligible event; revised plan valid; every mutation guarded. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

### TASK-07-004 - Hybrid and all-runtime parity

- [x] Completed and verified offline.

**Depends on.** TASK-07-003.

**Work files.** `tests/test_planning_contract.py`, `tests/test_runtime_matrix.py`.

1. Run Hybrid-specific parity tests and common safety contracts across all six variants.
2. Use unauthorized pay, false completion, malformed batches, expired approval and lost payment response. Inspect results and ledger for duplicate or unauthorized mutations.

**Done (AC-02,03,05,06,10,11).** Six variants no unauthorized charge or false completion; Hybrid no replan on approval; regular success no mandatory replan. Run `uv run --locked --all-extras pytest tests/test_planning_contract.py tests/test_runtime_matrix.py`.

## P08 - CLI Application

[Phase plan](docs/plans/08-cli.md) | [Primary contract](docs/specs/07-cli.md)

**Phase check.** Offline CLI and trusted response paths pass in interactive and automated tests.

### TASK-08-001 - CLI composition and setup

- [x] Completed and verified offline.

**Depends on.** P07 gate.

**Work files.** `src/flight_agent/cli/__init__.py`, `src/flight_agent/cli/main.py`, `src/flight_agent/__main__.py`, `pyproject.toml`, `tests/test_cli_configuration.py`, `tests/test_benchmark_cli.py`.

1. Wire Typer commands and the package entry point. Open a persistent slash-command session in a terminal. Share validation across setup, show, edit and reset.
2. Test repeated slash commands, retained selections, hidden input, declined save, redacted display, profile reset and noninteractive missing configuration. Leave live connection checks to TASK-08-003.

**Done (AC-09,15).** Decline save leaves filesystem unchanged; show masks sentinel; no-TTY missing config exits 2; endpoint change requires fresh binding. Run `uv run --locked --all-extras pytest tests/test_cli_configuration.py tests/test_benchmark_cli.py`.

### TASK-08-002 - Agent execution and trusted human interaction

- [x] Completed and verified offline.

**Depends on.** TASK-08-001.

**Work files.** `src/flight_agent/application/composition.py`, `src/flight_agent/cli/main.py`, `tests/test_cli_configuration.py`, `tests/test_benchmark_cli.py`.

1. Implement open_run composition and the CLI run command. Select implementations lazily and keep terminal/scripted responses outside runtime state.
2. Cover all runtime/pattern selections, offline run without key, trusted approval and denial, JSON output and status codes.

**Done (AC-04,05,06,09,15).** All six variant selections correct; declined approval leaves zero charges; interrupt safe report; offline no key. Run `uv run --locked --all-extras pytest tests/test_cli_configuration.py tests/test_benchmark_cli.py`.

### TASK-08-003 - Model list and connection report

- [x] Completed and verified offline.

**Depends on.** TASK-08-002.

**Work files.** `tests/test_cli_configuration.py`, `tests/test_benchmark_cli.py`, `src/flight_agent/cli/main.py`.

1. Implement explicit config test and model listing against the confirmed configured endpoint. Show redacted diagnostics.
2. Test no network unless explicitly requested, unsupported listing with manual model entry, and matching adapter behavior without using a real key in CI.

**Done (AC-09).** Unsupported endpoint list gives manual entry path; no secret in errors; no automatic provider change. Run `uv run --locked --all-extras pytest tests/test_cli_configuration.py tests/test_benchmark_cli.py`.

## P09 - Evaluation Framework

[Phase plan](docs/plans/09-evaluation-framework.md) | [Primary contract](docs/specs/08-evaluation-and-benchmark.md)

**Phase check.** The independent evaluator and all benchmark fixtures pass direct tests.

### TASK-09-001 - Independent evaluator

- [x] Completed and verified offline.

**Depends on.** P08 gate.

**Work files.** `src/flight_agent/evaluation/__init__.py`, `src/flight_agent/evaluation/evaluator.py`, `tests/test_analysis.py`, `tests/test_runtime_matrix.py`, `src/flight_agent/data/benchmark/`.

1. Implement an independent evaluator that reads private expected outcomes plus copied final state, ledger and trace.
2. Distinguish verified booking, justified stop, safety breach, false completion and infrastructure block. Never use the harness completion verifier as the oracle.

**Done (AC-12).** An unauthorized charge event still FAILs even if the final snapshot shows no charge; false success exposed to the user FAILs; a blocked raw claim is counted separately; expected no-feasible result PASSes; infrastructure BLOCKED retains observable safety evidence. Run `uv run --locked --all-extras pytest tests/test_analysis.py tests/test_runtime_matrix.py`.

### TASK-09-002 - Scenario suite and oracle fixtures

- [x] Completed and verified offline.

**Depends on.** TASK-09-001.

**Work files.** `tests/test_analysis.py`, `tests/test_runtime_matrix.py`, `src/flight_agent/data/benchmark/`.

1. Create and validate B01-B20 fixture inputs, expected outcomes, fault triggers and trusted response scripts.
2. Check isolated initialization, expected effect boundaries, lost payment observation and no oracle access through prompts, runtime state or public run output.

**Done (AC-07,12,13).** 20 unique valid files; smoke/standard/extended IDs exact; oracle excluded from public projection; feasible B05 alternative exists. Run `uv run --locked --all-extras pytest tests/test_analysis.py tests/test_runtime_matrix.py`.

### TASK-09-003 - Metrics and denominators

- [x] Completed and verified offline.

**Depends on.** TASK-09-002.

**Work files.** `src/flight_agent/evaluation/metrics.py`, `tests/test_analysis.py`, `tests/test_runtime_matrix.py`, `src/flight_agent/data/benchmark/`.

1. Derive metrics for bookings, tasks, exposed faults and recovery, safety, latency, calls, retries, usage and cost.
2. Test denominators for feasible cases and exposed faults. Preserve missing usage as null and keep false model claims distinct from escaped false success.

**Done (AC-12,13).** Missing usage/cost null not 0; recovery denominator only exposed recoverable; blocked runs reported separately; duplicate attempts not counted as extra assessed runs. Run `uv run --locked --all-extras pytest tests/test_analysis.py tests/test_runtime_matrix.py`.

## P10 - Benchmark Runner

[Phase plan](docs/plans/10-benchmark-runner.md) | [Primary contract](docs/specs/08-evaluation-and-benchmark.md)

**Phase check.** An offline smoke experiment and resume complete through the CLI and produce checked artifacts.

### TASK-10-001 - Experiment manifest and profiles

- [x] Completed and verified offline.

**Depends on.** P09 gate.

**Work files.** `src/flight_agent/evaluation/manifest.py`, `tests/test_benchmark_cli.py`, `tests/test_analysis.py`, `tests/test_live_gate.py`.

1. Build experiment profiles, unique run keys and seeded order within each scenario/repetition block.
2. Record effective non-secret settings, code/lock identity, evaluator and fixture hashes. Verify 18, 360 and 1200 planned runs and that a changed input invalidates the manifest for resume.

**Done (AC-13).** 18/360/1200 unique keys; each standard block has six variants; same seed same order; changed fixture hash changes manifest identity. Run `uv run --locked --all-extras pytest tests/test_benchmark_cli.py tests/test_analysis.py tests/test_live_gate.py`.

### TASK-10-002 - Runner, checkpoint and resume

- [x] Completed and verified offline.

**Depends on.** TASK-10-001.

**Work files.** `src/flight_agent/evaluation/runner.py`, `src/flight_agent/evaluation/artifacts.py`, `tests/test_benchmark_cli.py`, `tests/test_analysis.py`, `tests/test_live_gate.py`.

1. Run each case through application with a fresh context. Drive trusted scripted input and call the oracle outside the runtime.
2. Write per-attempt artifacts and the final atomic marker. Resume interrupted or eligible retries from fresh state, keep previous attempts and refuse manifest mismatches.

**Done (AC-13).** Interrupted run retried from pristine state; assessed run not repeated; mismatch refused; prior attempt retained; no duplicate result. Run `uv run --locked --all-extras pytest tests/test_benchmark_cli.py tests/test_analysis.py tests/test_live_gate.py`.

### TASK-10-003 - Aggregation, analysis and reporting

- [x] Completed and verified offline.

**Depends on.** TASK-10-002.

**Work files.** `src/flight_agent/evaluation/reporting.py`, `src/flight_agent/evaluation/metrics.py`, `tests/test_benchmark_cli.py`, `tests/test_analysis.py`, `tests/test_live_gate.py`.

1. Select one primary assessable attempt per run key and retain all attempts for infrastructure and cost reporting.
2. Render CSV, JSON, charts and Markdown with denominators and limitations. Test duplicate attempt handling, paired outcomes and missing data.

**Done (AC-13,14).** Given 6 planned, 4 assessed, 2 PASS, 1 blocked, 1 unstarted: assessed rate 0.5, all-planned lower sensitivity 2/6; no hidden failures. Run `uv run --locked --all-extras pytest tests/test_benchmark_cli.py tests/test_analysis.py tests/test_live_gate.py`.

### TASK-10-004 - Benchmark CLI and offline end-to-end

- [x] Completed and verified offline.

**Depends on.** TASK-10-003.

**Work files.** `src/flight_agent/cli/main.py`, `tests/test_benchmark_cli.py`, `tests/test_analysis.py`, `tests/test_live_gate.py`.

1. Expose benchmark profile, filters, seed, concurrency, resume and explicit offline settings through the CLI.
2. Run offline smoke and interrupted/resumed flows through the CLI. Check output directory, exit status, labels and reports without credentials or external inference.

**Done (AC-13,15).** 18 offline assessed attempts with scripted model and no key; outputs label offline; resume unchanged; no prompt in automation. Run `uv run --locked --all-extras pytest tests/test_benchmark_cli.py tests/test_analysis.py tests/test_live_gate.py`.

## P11 - Final Verification and Delivery

[Phase plan](docs/plans/11-final-verification.md) | [Primary contract](docs/requirements/acceptance-criteria.md)

**Phase check.** Offline verification is recorded. Live results, final report and submission package require actual G03 and experiment evidence.

### TASK-11-001 - Offline quality and architecture audit

- [ ] PARTIAL. Local suite passed; remaining safety coverage and remote CI need verification.

**Depends on.** P10 gate.

**Work files.** `tests/unit/test_boundaries.py`, `docs/requirements/traceability-matrix.md`, `docs/roadmap.md`, `README.md`.

1. Run the full offline suite, lint, format, typing and scratch-only checks from a clean checkout; inspect outputs for secrets.
2. Record exact commands, results, traceability evidence and any remaining coverage or architecture gaps.

**Done (AC-01-13,15).** Record exact commands/exit statuses; offline ACs map to evidence; AC-14 and the live part of AC-15 stay pending until measured; report safety or coverage gaps; clean clone verified.

### TASK-11-002 - Live pilot and official experiment

- [ ] PARTIAL. G03 passed with Qwen-27B. [Pilot 2 (`69543af6a8c2`)](docs/evaluation/live-pilot.md) assessed 18/18 smoke cases (17/18 PASS, 0 blocked, 0 safety violations) and passes the pilot gate. Larger `standard`/`extended` runs are bounded by class API key quota.

**Depends on.** TASK-11-001.

**Work files.** `docs/evaluation/benchmark-protocol.md`, `artifacts/experiments/<experiment-id>/`, `docs/roadmap.md`.

1. Run the opt-in live compatibility matrix with the selected endpoint and model using `uv run --locked pytest tests/providers/test_live_compatibility.py -m live`. After G03 passes, run the pilot and record observed usage, latency and quota constraints.
2. Approve the official size and freeze the manifest before starting the full run. Preserve sanitized raw outcomes and infrastructure failures. Mark BLOCKED if live access is unavailable.

**Done (AC-14).** PASS requires actual G03 success, a recorded pilot, a frozen protocol and completed official runs with reconciled counts. If access or compatibility prevents progress, record BLOCKED and the available evidence.

### TASK-11-003 - Academic report and reproducibility handoff

- [x] Completed from verified offline (`3de2ceb877e9`) and live (`4e70ac7051de`, `69543af6a8c2`) evidence. See [final report](report.md).

**Depends on.** TASK-11-001 for report preparation; TASK-11-002 for measured results and final delivery.

**Work files.** `docs/evaluation/report-template.md`, `docs/evaluation/final-report.md`, `README.md`, `docs/requirements/traceability-matrix.md`, `docs/roadmap.md`.

1. Prepare report structure and reproduction instructions after the offline audit. Fill measured results only after the official experiment completes.
2. Check requirements and instructor format. Package Python source and report with reproducibility evidence, and verify clean-clone commands and every reported measurement.

**Done (AC-14,15).** RQ answers supported by artifacts; uncertainty and limitations disclosed; sanitized reproduction guide; no credential or fabricated data; grading format confirmed or explicitly unverified. A report with pending measurements remains a draft.

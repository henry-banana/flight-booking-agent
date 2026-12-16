# Roadmap and execution state

Offline implementation is complete through P10. See [tasks.md](../tasks.md) and the [Offline verification](evaluation/offline-verification.md). G01 design and G02 locked validation passed locally. P11 has remaining coverage and remote CI checks, live evidence, and report delivery. G04 requires the instructor's format and G05 requires pilot results.

| Phase | Plan | Status |
|---|---|---|
| P00 | [Project Foundation](plans/00-project-foundation.md) | PASS |
| P01 | [Domain Models](plans/01-domain-models.md) | PASS |
| P02 | [Mock Environment](plans/02-mock-environment.md) | PASS |
| P03 | [Configuration and LLM](plans/03-configuration-and-llm.md) | PASS |
| P04 | [Shared Harness](plans/04-shared-harness.md) | PASS |
| P05 | [ReAct](plans/05-react.md) | PASS |
| P06 | [Plan-then-Execute](plans/06-plan-then-execute.md) | PASS |
| P07 | [Hybrid](plans/07-hybrid.md) | PASS |
| P08 | [CLI Application](plans/08-cli.md) | PASS |
| P09 | [Evaluation Framework](plans/09-evaluation-framework.md) | PASS |
| P10 | [Benchmark Runner](plans/10-benchmark-runner.md) | PASS |
| P11 | [Final Verification and Delivery](plans/11-final-verification.md) | PARTIAL |

## Task tracker

| Task | Deliverable | Status | Evidence / blocker |
|---|---|---|---|
| TASK-00-001 | Package and locked dependency groups | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-00-002 | Quality gates and architecture checks | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-01-001 | Strict request and fare schemas | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-01-002 | Eligibility and ranking | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-01-003 | Neutral run contracts | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-02-001 | Scenario and fixture loading | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-02-002 | State store and logical clock | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-02-003 | Tool registry and transaction operations | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-02-004 | Deterministic faults and canonical audit | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-03-001 | Review Pi reference and resolve G01 | PASS | [ADR 003](architecture/adr/003-configuration.md); design evidence only |
| TASK-03-002 | Neutral model contract and scripted doubles | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-03-003 | Validated configuration and redaction | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-03-004 | Native adapter and bounded provider retries | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-03-005 | Framework model adapter and offline API check | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-04-001 | Constraint and permission policies | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-04-002 | Trace and guarded dispatcher | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-04-003 | Completion and ambiguous-write reconciliation | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-04-004 | Budgets, progress and termination | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-04-005 | Trusted handoff and resume contracts | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-05-001 | Scratch ReAct | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-05-002 | Framework ReAct | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-05-003 | ReAct parity tests | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-06-001 | Plan schema, validation and binding | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-06-002 | Scratch fixed-plan runtime | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-06-003 | Framework fixed-plan runtime | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-06-004 | Fixed-plan parity tests | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-07-001 | Invalidation and replan decision policy | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-07-002 | Scratch adaptive runtime | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-07-003 | Framework adaptive runtime | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-07-004 | Hybrid and all-runtime parity | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-08-001 | CLI composition and setup | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-08-002 | Agent execution and trusted human interaction | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-08-003 | Model list and connection report | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-09-001 | Independent evaluator | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-09-002 | Scenario suite and oracle fixtures | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-09-003 | Metrics and denominators | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-10-001 | Experiment manifest and profiles | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-10-002 | Runner, checkpoint and resume | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-10-003 | Aggregation, analysis and reporting | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-10-004 | Benchmark CLI and offline end-to-end | PASS | [Offline verification](evaluation/offline-verification.md) |
| TASK-11-001 | Offline quality and architecture audit | PARTIAL | Local suite passed (110/110, 86% cov, 100% on core safety modules); remote GitHub CI pending push |
| TASK-11-002 | Live pilot and official experiment | PARTIAL | G03 passed; [Pilot 2 (`69543af6a8c2`)](evaluation/live-pilot.md) assessed 18/18 (17/18 PASS, 0 blocked); 360-run sweep pending class API quota |
| TASK-11-003 | Academic report and reproducibility handoff | PASS | [Final report](../report.md), embedded charts, and reproduction guide complete from verified offline (`3de2ceb877e9`) and live (`69543af6a8c2`) runs |

## Handoff template
Task ID; status; spec/AC references; changed files; commands and actual results; unresolved issues; next task and prerequisites. Preserve unrelated workspace changes. Phase status reflects external gates separately; no unverified PASS.

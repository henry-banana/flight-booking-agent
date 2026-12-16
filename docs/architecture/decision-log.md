# Approved decisions and open gates

| ID | Decision | Status |
|---|---|---|
| D00 | Specs and plans directly under docs/specs and docs/plans | Approved |
| D01 | Three patterns x two runtimes, six variants | Approved |
| D02 | Native SDK with independently written agent orchestration; no LangChain/Graph in scratch | Approved |
| D03 | Python 3.12, uv lock, Pydantic v2, LangChain/Graph, pytest, pytest-cov, Ruff, mypy, GitHub Actions | Approved |
| D03.1 | Typer, Questionary, Rich; dotenv and hidden input support | Approved |
| D04 | Generic provider-ready BYOK; one fixed provider/model per experiment; custom endpoint and model | Approved |
| D04.1 | File and interactive CLI configuration; shared validation | Approved |
| D04.2 | No FIT-specific provider, no key type; Pi reviewed as a configuration reference | Approved |
| D05 | Constrained adaptive, one-way single-passenger mock booking | Approved |
| D06 | Stateful simulation and deterministic scenario faults | Approved |
| D07 | Modular composable safety harness; conditional payment approval | Approved |
| D08 | Bounded fixed-plan execution; adaptive Hybrid replanning | Approved |
| D09 | Engineering-grade tests, independent evaluator, selective Hypothesis | Approved |
| D10 | Controlled 3x2 benchmark, randomized blocks, resumable | Approved |
| D11 | Modular monolith, pattern-first, traceability | Approved |
| D12 | Engineering/research-ready, English technical documentation, ZIP delivery | Approved |

## Baseline v1.0 decisions

| ID | Decision |
|---|---|
| D13 | Non-secret profile configuration and credential storage are separate. An explicit session key wins; otherwise each profile selects one source. Credentials are bound to provider, protocol and canonical endpoint. |
| D14 | The application composes a per-run session and exposes start/resume plus copied evidence. Runtime-specific continuation state stays private. Human input and the evaluator remain outside the runtime. |
| D15 | Holds lock the fare and terms until expiry. The environment rechecks authorization and invariants at commit, records the write atomically, and supports reconciliation before another conflicting action. |
| D16 | Handoff responses match one pending handoff. Logical environment time and active run time are separate. Model calls, provider attempts, tool attempts and dispatches have separate counters. |
| D17 | Keep the three pattern contracts. Hybrid starts with k=2 and three attempted replans. Prefer LangChain create_agent for ReAct; use a LangGraph implementation with the LangChain model if the locked API cannot satisfy the same contracts. |
| D18 | Keep independent evaluation and paired six-variant experiments. Meet the P03 offline gate before P04; require G03 before a live pilot. Freeze the official manifest after the pilot. |

Defaults for execution limits and coverage targets are engineering targets. The pilot can inform declared settings before the official manifest is frozen.

## Gates
- G01: CLOSED at design review. Pi source, MIT license and the adopted decisions are recorded in [ADR 003](adr/003-configuration.md). Configuration implementation still requires tests.
- G02: CLOSED locally. Python 3.12.10 and uv lock validation passed. The scratch-only copy ran without LangChain/LangGraph, and the locked framework graph and adapters passed offline. See [offline verification](../evaluation/offline-verification.md).
- G03: PASS for Qwen-27B at the HCMUS FIT endpoint in prompt schema mode. Both adapters passed native tool roundtrip and prompt-based JSON validation. The live pilot attempted 18 runs and assessed 14. See [live pilot evidence](../evaluation/live-pilot.md) for the plan failures, provider blocks and the gate for official runs.
- G04: Confirm report format and grading rules with course instructions if available; report outline is proposed.
- G05: Review benchmark sample size and budgets after pilot, freeze manifest before official runs. Any deviation disclosed, no selective removal of unfavorable results.

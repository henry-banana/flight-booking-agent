# Requirements and scope

## Source and distinction
Course material: *Agentic Engineering*, Chapter 03, homework slide, PDF page 68 (1-based). The slide asks for a flight-booking agent with LangChain/LangGraph, mock tools, a harness and Python files plus report. It explicitly requires constraints as data, code-checked completion, permission checks, handoff, three patterns and effectiveness evaluation. The user's separate requirement adds from-scratch implementation; the six-variant scope is an agreed extension, not a claim about the instructor's exact wording.

| ID | Requirement | Origin |
|---|---|---|
| REQ-01 | Represent booking constraints as validated data | Assignment |
| REQ-02 | Verify completion from actual booking/payment state in code | Assignment |
| REQ-03 | Check authorization before actions | Assignment |
| REQ-04 | Support explicit human handoff with context | Assignment |
| REQ-05 | Implement ReAct, Plan-then-Execute and Hybrid using LangChain/LangGraph | Assignment |
| REQ-06 | Evaluate the three patterns and submit Python source and report | Assignment |
| REQ-07 | Independently implement all three patterns using native SDK and Python orchestration | User D01-D02 |
| REQ-08 | Stateful one-way single-passenger mock environment and deterministic faults | D05-D06 |
| REQ-09 | Shared modular safety mechanisms, bounded execution and conditional approval | D07 |
| REQ-10 | Generic BYOK, custom endpoint/model, file and CLI configuration | D04 |
| REQ-11 | Comparable pattern contracts with bounded plan execution and adaptive replanning | D08 |
| REQ-12 | Offline test suite, selective property tests, CI and independent evaluator | D03, D09 |
| REQ-13 | Controlled six-variant benchmark, resumable and reproducible | D10 |
| REQ-14 | Specification-driven modular repository, sequential tasks and traceability | D00, D11 |
| REQ-15 | Engineering/research-ready deliverables and English technical docs | D12 |

## Scope
Domestic-style one-way direct flight, one synthetic passenger, fixed integer VND fare, optional airline preference, departure time and refundability. Search, check, hold, cancel hold, pay, read booking and payment status. All simulated. Support missing information, no viable option, approval, denial, stale prices and recoverable or permanent errors. No multi-city, multi-passenger, return flight, real airline/payment, web UI, REST service, distributed workers, RAG, production deployment, OAuth, or provider-specific integration for FIT-HCMUS. No assumption that users own any paid API subscription.

## Quality attributes
Correctness and safety are hard gates; reproducibility, maintainability, testability and usability are design goals. Efficiency is empirical, not a mandated winning pattern. Offline tests must not require network. No unsupported universal guarantees about model output or framework performance.

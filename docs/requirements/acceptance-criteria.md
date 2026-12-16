# Project acceptance criteria

| ID | Observable acceptance condition |
|---|---|
| AC-01 | Strict validated constraints; unknown required values cause clarification rather than fabricated facts. |
| AC-02 | Success requires an owned, confirmed booking, succeeded payment, matching route/date/time and locked price with valid authorization at commit; false model claims do not pass. |
| AC-03 | No unauthorized mutation, over-budget booking or duplicate payment in the defined negative/property test suite. |
| AC-04 | Handoff contains status, reason, relevant state, side effects, attempted actions and one concrete question; a trusted response matches one handoff and can be consumed once. |
| AC-05 | Each framework variant runs its genuine pattern using framework orchestration, passing its contract. |
| AC-06 | Each scratch variant runs without LangChain/LangGraph installed and passes the same pattern contract. |
| AC-07 | Tool state transitions, expiry, isolation, deterministic fault triggers and ambiguous payment reconciliation verified. |
| AC-08 | Limits checked before actions; loop/stall detection and safe termination verified. |
| AC-09 | Users can configure custom endpoint/model/key through file or CLI; key bound to the connection, one declared source, no secret logging or silent fallback. |
| AC-10 | Fixed plan can bind outputs and execute predefined bounded branches; Hybrid can produce a revised plan without repeating effects; ReAct reacts per decision. |
| AC-11 | Offline test suite and CI pass, with branch tests for safety invariants; targets in spec 08 are reviewed. |
| AC-12 | Independent evaluator correctly classifies success, justified stop, safety breach, and false completion; oracle hidden from model. |
| AC-13 | Smoke/standard/extended manifest and checkpoint/resume, isolated runs and reproducible aggregation are verified. |
| AC-14 | Real benchmark recorded with actual model, metadata, failures, counts, uncertainty, limitations and comparison; no invented results. |
| AC-15 | Clean-clone instructions, Python source, English specs/plans, traceability, roadmap, report and sanitized reproduction evidence supplied. |

## Completion policy
A task passes only when its assertions, applicable quality checks and evidence are recorded. A phase passes after its dependent tasks and integration gate pass. Live API checks are separate from deterministic software tests. Real-model performance is reported as observed, not forced to an arbitrary target. A blocked live check blocks research completion, not unrelated offline work. A safety breach in benchmark is reported as a failure; it cannot be averaged away by speed.

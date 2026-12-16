# Requirement traceability matrix

Offline implementation has been checked locally. See the [execution record](../evaluation/offline-verification.md) for tests, scripted experiments, module checks and open evidence.

| Requirement | Acceptance | Planned implementation and verification | Evidence |
|---|---|---|---|
| REQ-01 | AC-01 | P01 tasks 001-002; P04 task 001 | Offline evidence recorded |
| REQ-02 | AC-02 | P04 task 003; P07 task 004; P09 task 001 | Offline evidence recorded |
| REQ-03 | AC-03 | P04 tasks 001-003; P07 task 004 | Offline evidence recorded |
| REQ-04 | AC-04 | P04 task 005; P08 task 002 | Offline evidence recorded |
| REQ-05 | AC-05,10 | P05-P07 framework tasks and contract suites | Offline evidence recorded |
| REQ-06 | AC-12,14,15 | P09-P11 evaluator, benchmark and report | Offline sweep (`3de2ceb877e9`), live pilot (`69543af6a8c2`), and [final report](../../report.md) complete |
| REQ-07 | AC-06 | P05-P07 scratch tasks; P00 task 002; P11 task 001 | Offline evidence recorded |
| REQ-08 | AC-07 | P02 tasks 001-004; P09 task 002 | Offline evidence recorded |
| REQ-09 | AC-03,08 | P04 tasks 001-005; P07 task 004 | Offline evidence recorded |
| REQ-10 | AC-09 | P03 tasks 001-005; P08 tasks 001-003 | Verified in CLI/config tests (`110` offline tests) and G03 live check |
| REQ-11 | AC-10 | P05-P07 all pattern contracts | Offline evidence recorded |
| REQ-12 | AC-11,12 | P00 task 002; P04 safety tests; P07 task 004; P09 task 001; P11 task 001 | Offline evidence recorded; remote CI and safety coverage targets remain open |
| REQ-13 | AC-13,14 | P09 tasks 002-003; P10 tasks 001-004; P11 task 002 | Offline 120-run sweep and live 18/18 pilot (`69543af6a8c2`, resumed cleanly); larger 360-run sweep bounded by class key quota |
| REQ-14 | AC-15 | P00 task 002; P11 tasks 001,003; AGENTS.md | Offline evidence recorded |
| REQ-15 | AC-14,15 | P11 tasks 001-003 | [Final report](../../report.md), charts, and reproduction commands complete |

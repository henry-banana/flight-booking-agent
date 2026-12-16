# ADR 001 - Independent runtime boundaries

Status: Accepted in baseline v1.0.

The application builds a per-run session for both CLI and benchmark. Share booking rules, guarded dispatch, evidence contracts and start/resume outcomes. The runtime owns its transcript, plan or graph state. It never imports CLI, evaluator or the other runtime family.

Verify a scratch-only install, real framework graph execution through a framework model double, and shared behavior contracts. Keep runtime-specific model wrappers where the frameworks need them. Measure the same safety rules, budgets and outputs across variants.

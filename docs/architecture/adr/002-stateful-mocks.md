# ADR 002 - Stateful deterministic environment

Status: Accepted in baseline v1.0.

Use a fresh per-run mock store, a logical clock and fault triggers keyed by tool, entity and matching occurrence. The clock advances on dispatched actions or explicit fault directives. The environment records each exposed fault and committed mutation.

A hold locks its amount, terms and fare version until expiry. The environment checks ownership, the current hold and authorization at commit. Payment, booking confirmation and the success ledger entry are one atomic change. Lost observations do not undo the change. Reconcile ambiguous writes before allowing a conflicting action.

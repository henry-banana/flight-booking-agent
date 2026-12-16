# ADR 005 - Controlled benchmark

Status: Accepted in baseline v1.0.

Use paired scenario/repetition blocks across six variants. Keep the model, schema mode, inputs, permissions, limits and oracle fixed within the experiment. Record seed, effective settings, evaluator and fixture identity, code and dependency identity. Freeze the official manifest after the live pilot.

The evaluator reads copies of actual state, ledger and trace with private expected outcomes, independently of the completion verifier. Report task success, feasible booking success, exposed-fault recovery, safety breaches and infrastructure failures separately. Resume incomplete or explicitly retryable attempts from fresh state without overwriting previous evidence.

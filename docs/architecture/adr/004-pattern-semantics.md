# ADR 004 - Pattern semantics

Status: Accepted in baseline v1.0.

- ReAct selects the next action after each observation. Prefer LangChain create_agent if the locked API satisfies batch rejection, verified completion and trusted pause/resume. Otherwise use a LangGraph ReAct graph with a LangChain model and the same contract.
- Plan-then-Execute validates one initial structured plan and may bind outputs or follow bounded branches declared in that plan.
- Hybrid starts with a plan, checks deterministic invalidation and may make an evidence-based replan. Count every attempted replan. Use a review window of two dispatched actions and a maximum of three attempts as initial defaults.

All patterns use the same safety and model-budget rules. Their trace sequences can differ. Contract tests check each pattern's required behavior.

# System architecture

The lab is a modular monolith in `src/flight_agent`. Three patterns run in independent Python and LangChain/LangGraph implementations. Both use the same business rules and guarded tool interface. The application assembles a run and handles trusted input. Each runtime controls its own sequence of model calls, tools and decisions.

```mermaid
flowchart TD
    CLI[CLI] --> APP[Application and run session]
    BENCH[Benchmark runner] --> APP
    APP --> CFG[Configuration]
    APP --> SCR[Scratch runtime]
    APP --> FW[Framework runtime]
    SCR --> SDK[Native model adapter]
    FW --> LC[Framework model adapter]
    SCR --> H[Shared harness]
    FW --> H
    H --> ENV[Mock environment]
    H --> DOM[Domain]
    ENV --> DOM
    BENCH --> EVAL[Independent evaluator]
    APP --> EVIDENCE[Copied run evidence]
    EVIDENCE --> EVAL
```

## Module responsibilities

| Package | Responsibility |
|---|---|
| domain | Booking rules and typed requests, outcomes, approvals and handoff data |
| environment | Per-run transaction state, logical clock, fault engine and canonical ledger |
| harness | Guarded tool dispatch, authorization, limits, completion, progress and handoff |
| llm | Neutral data, scripted model, native and framework adapters; counted provider attempts |
| runtimes/scratch | Python loops and their private continuation state |
| runtimes/framework | LangChain/LangGraph orchestration, guarded tool wrappers and private graph state |
| configuration | Profile validation, credential binding, resolution and redacted display |
| application | Assemble one run, validate request intake, route trusted responses and expose copied evidence to trusted callers |
| cli | Typer commands, Questionary setup, Rich rendering and interactive input |
| evaluation | Oracle, metrics, experiment manifests, checkpoints and reports |

## Dependency rules

- Domain uses stdlib/Pydantic. Environment depends on domain. Harness depends on domain, neutral model data where needed, and the environment interface.
- The runtime families may use the harness and their respective model adapter. Framework imports stay inside framework adapters and runtimes. Scratch and framework runtimes cannot import each other.
- Application assembles dependencies and selects a runtime lazily. CLI and benchmark runner use application. Application never imports CLI or evaluation. Optional runtime dependencies are not imported by shared package initializers.
- The independent evaluator reads copied snapshots, ledger and trace. It does not call the harness verifier or expose expected outcomes to the runtime.
- Verify the import rules and a scratch-only install without LangChain/LangGraph.

## Run lifecycle

`open_run(variant, scenario_inputs, model_settings, limits) -> RunSession` creates a fresh environment, harness, adapter and runtime before executing any model or tool call. `RunSession.start(draft)` and `resume(response)` return `RunResult`. Intake validates required fields before starting the runtime and can pause for clarification. The session keeps the original request and pending handoff. Each runtime privately stores its transcript, plan or graph continuation. Resume reuses the same session and revalidates the pending action. The session does not choose model actions or graph edges.

`RunSession.evidence()` supplies copied evidence to trusted application callers. The benchmark keeps the oracle and scripted human responses outside runtime inputs. Benchmark resume creates a fresh session for each unfinished or explicitly retryable attempt. Interactive resume is in-process.

## State and audit

The environment is authoritative for booking/payment facts and commits changes with its ledger. The harness records verification, permission, budget and tool events. The runtime sees sanitized observations. Trace events have stable IDs and preserve call IDs. Raw model success claims, verified results and the final user-facing summary are distinguishable. Secrets and hidden reasoning are excluded from evidence.

## Scope

The lab simulates booking and payment locally. It uses a single OpenAI-compatible protocol for live tests. Benchmark checkpoints are durable local files. Agent sessions, provider plugins and real booking are outside the scope.

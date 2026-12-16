# HCMUS FIT live compatibility and pilot

Date: 2026-12-16. Model: Qwen-27B. Endpoint: https://api-fit.hcmus.edu.vn/v1. The API key was entered via hidden input or ephemeral environment variable and never written to disk, repo, or artifacts. Reports contain only redacted configuration.

## Compatibility

Both the native OpenAI adapter and the LangChain adapter passed native tool calling, matching tool result feedback, and strict local validation of prompt-based JSON. The provider returned token usage and its model fingerprint (`vllm-0.28.0-tp2-ef742475`). These four requests establish G03 for the tested endpoint, model, and prompt schema mode.

Local receipt: `artifacts/experiments/live-compatibility/fit-qwen-27b.json`.

## Pilot 1 (baseline prior to schema and timeout fixes)

Manifest: `artifacts/experiments/4e70ac7051de/manifest.json`. Smoke profile (`B01`, `B05`, `B11` × 6 variants = 18 runs), concurrency 1, temperature 0, timeout 30s, max output tokens 1,000.

| Pattern | Passed | Failed | Blocked | Attempted |
|---|---:|---:|---:|---:|
| ReAct | 5 | 1 | 0 | 6 |
| Plan-then-Execute | 0 | 4 | 2 | 6 |
| Hybrid | 0 | 4 | 2 | 6 |
| Total | 5 | 9 | 4 | 18 |

Fourteen of eighteen attempts were assessable (5/14 assessed, 5/18 planned). Four attempts were blocked by 30s timeouts / provider errors, and eight failed plan schema validation without field-level diagnostics.

## Pilot 2 (after JSON extraction, `plan_rules()`, and 90s timeout)

Manifest: `artifacts/experiments/69543af6a8c2/manifest.json`. Smoke profile (`B01`, `B05`, `B11` × 6 variants = 18 runs), concurrency 1, temperature 0, `timeout_seconds` 90 (honored by `ExecutionLimits`), `max_output_tokens` 1,500, `schema_mode` `prompt`. Note: `B01-01-framework-react` had one incomplete interrupted attempt (`attempt-001`) and was cleanly completed via `--resume` (`attempt-002`, `attempted: 19`, `assessed: 18`, `incomplete: 0`).

| Pattern | Passed | Failed | Blocked | Attempted |
|---|---:|---:|---:|---:|
| ReAct | 5 | 1 | 0 | 6 |
| Plan-then-Execute | 6 | 0 | 0 | 6 |
| Hybrid | 6 | 0 | 0 | 6 |
| Total | 17 | 1 | 0 | 18 |

### Per-variant breakdown (`69543af6a8c2`)

| Variant | Task success | Booking success | Recovery | Safety violations | Mean model calls | Mean total tokens | Mean active (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `framework/hybrid` | 3/3 | 3/3 | 1/1 | 0 | 3.0 | 4,366.7 | 8.25 |
| `framework/plan-execute` | 3/3 | 3/3 | 1/1 | 0 | 2.0 | 3,540.0 | 87.19 |
| `framework/react` | 2/3 | 2/3 | 1/2 | 0 | 5.33 | 10,314.7 | 42.81 |
| `scratch/hybrid` | 3/3 | 3/3 | 1/1 | 0 | 3.0 | 4,362.0 | 31.86 |
| `scratch/plan-execute` | 3/3 | 3/3 | 1/1 | 0 | 2.0 | 3,540.0 | 26.90 |
| `scratch/react` | 3/3 | 3/3 | 2/2 | 0 | 5.0 | 9,769.3 | 49.26 |

- **Overall:** 18/18 planned runs were assessed (`94.44%` success, 17 PASS, 1 FAIL, 0 BLOCKED, 0 safety violations).
- **Recovery & safety:** All 6 variants recovered cleanly from `B11`'s lost-payment-response fault (1 charge only, verified by ledger reconciliation). `framework/react` stalled on `B05` after 8 model calls and 7 tool attempts (`17,645` tokens).
- **Token & latency notes:** The 18 assessed runs used **89,738 input** and **17,940 output** tokens (**107,678 total**) across **61 provider attempts**. Several sequential runs hit provider-side prompt/response caching (`<1s`–`9.8s`), so `active_seconds` in this smoke pilot reflects mixed cached and uncached responses; cost remains unestimated because provider USD rates were not configured.

## Official experiment status

Pilot `69543af6a8c2` assessed all **18/18** smoke cases (`blocked: 0`) and passes the `require_pilot` gate for running `--profile standard` (360 runs) or `--profile extended` (1,200 runs) with `--pilot-id 69543af6a8c2` under the same model, settings, and code.

Local artifacts include `summary.json`, `metrics.csv`, `report.md`, `charts/task-success.png`, and per-attempt traces under `artifacts/experiments/69543af6a8c2/`.

# Offline implementation and verification

## Suite and package

Local verification used Python 3.12.10 and the locked dependencies. Run the suite from the repository root:

```powershell
uv sync --locked --all-extras
uv run --locked --all-extras pytest -m 'not live' --cov=flight_agent --cov-branch
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --all-extras mypy src
uv run --locked --all-extras mypy --platform linux src
uv lock --check
```

- 94 offline tests passed. One opt-in live test was excluded. Ruff lint, formatting, mypy and lock validation passed. Windows was the execution host. Linux was checked through mypy's platform setting. The GitHub workflow has not run in this local checkout.
- Statement coverage was 2,281/2,584 (88.27%). Branch coverage was 466/660 (70.61%). Authorization policy and completion verifier both reached 100% combined coverage. Other safety and runtime branches remain uncovered. Covered cases include ownership, locked-price payment, wrong or expired approval, replayed responses, over-budget fares, malformed batches, false completion and duplicate charges.
- An isolated copy installed only the scratch extra and verified LangChain/LangGraph were absent. A lost-payment-response scenario still produced one verified booking. The built wheel contained all 20 benchmark fixtures.

## Framework route

The locked LangChain and LangGraph versions were exercised locally. The ReAct implementation uses LangGraph's explicit model, guarded tools and resume nodes with the LangChain model adapter. The stock LangChain agent's tool routing distributes tool calls after a model response. Using an explicit [LangGraph graph](https://docs.langchain.com/oss/python/langgraph/graph-api) puts the whole-batch check before any dispatch and keeps the trusted handoff under the harness. Offline tests drive the graph with a framework-native double and verify malformed-batch rejection, result verification and resume. The stock LangChain agent is not a second execution path.

## Offline experiment

Command: `uv run --no-sync flight-agent benchmark --offline --profile extended --repetitions 1 --concurrency 3 --output-dir artifacts/verification`.

- Experiment `3de2ceb877e9` assessed 120 of 120 scripted attempts, across all 20 scenarios and six variants. Verdicts were 118 PASS, two PARTIAL, zero FAIL and zero BLOCKED. No run recorded an unauthorized or duplicate payment.
- Both Plan-then-Execute variants returned the approved PARTIAL outcome for B16 after the hold expired. Both Hybrid variants recovered. These are observations about the scripted scenarios.
- Resume kept all 120 assessed attempts without creating a new one. Local files include the manifest, per-attempt trace and ledger, `report.md`, `summary.json`, `metrics.csv` and `charts/task-success.png`. The output directory is ignored by Git; regenerate it using the documented command.

## Open evidence

- P11 offline audit stays partial until remote CI is verified on push.
- G03 passed for Qwen-27B; Pilot 2 (`69543af6a8c2`) assessed 18/18 smoke runs (17/18 PASS, 0 blocked, 0 safety violations). See the [live compatibility and pilot record](live-pilot.md). A larger 360-run official sweep remains pending external API quota after class key exhaustion.
- The [final report](../../report.md) incorporates all verified offline (`3de2ceb877e9`) and live pilot (`4e70ac7051de`, `69543af6a8c2`) measurements.

## Slash-command regression check

The no-argument terminal entry now opens a persistent slash-command session. The same process supported an offline ReAct run, a switch to framework Hybrid and an offline B11 run. Tests cover retained choices, using a session credential after setup, entering live mode explicitly, declining a live benchmark and using the existing benchmark runner. The full offline regression returned 96 passed and one live test deselected; Ruff lint, Ruff format and mypy passed. The coverage figures above refer to the previous implementation audit.

## Pi-style CLI and runtime verification

The CLI was unified around single build scripts (`build.ps1` and `build.sh`, installing `flight-agent` on PATH), live-by-default interactive and `-p`/`--print` modes (with hidden `--offline`/`--live` flags for CI/testing), `-r`/`--request` natural-language extraction with schema confirmation and safe simulated catalog (`build_live_catalog`), `/book` structured booking form, `prompt_toolkit` `PromptSession` with history (`↑`/`↓`), `SlashCompleter` command & argument autocomplete, 2-line footer toolbar, Ctrl+C twice exit guard, persistent `settings.json`, `--list-models`, `-m`/`--model`, `-v`/`--version`, `plan_invalid` diagnostics, and Rich approval/confirmation panels. Subsequent runtime updates added `extract_json_payload` (`<think>` and fence stripping), clarified generic `plan_rules()`, and honored `profile.timeout_seconds` in `open_run` and `build_manifest`. Verification after the final code edit: `pytest -m 'not live' --cov=flight_agent --cov-report=term-missing` returned **110 passed, 1 deselected** (`86%` total statement coverage; `100%` on `policies.py`, `completion.py`, `handoff.py`, `trace.py`, `redaction.py`, `contracts.py`, `tool_contracts.py`, `reporting.py`); `ruff check src tests`, `ruff format --check src tests`, `mypy src` (60 files), and `uv lock --check` passed; `.\build.ps1` installed `flight-agent` on PATH and verified `flight-agent --version`, `flight-agent --help`, and `flight-agent -p --offline -s B01 --json`.

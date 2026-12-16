# Flight Booking Agent Lab

A simulated flight-booking agent lab for CSC13106. It compares ReAct, Plan-then-Execute and Hybrid across custom Python and a LangChain model with LangGraph orchestration. Each variant uses the same mock flight environment and safety checks. Booking and payment are simulated.

## Build and run

Install the `flight-agent` command once, then launch it from any directory:

```powershell
.\build.ps1
flight-agent
```

On Linux/macOS:

```bash
./build.sh
flight-agent
```

In a terminal, `flight-agent` opens an interactive Pi-style session wired for real models with command history (`↑`/`↓`), argument autocomplete, a 2-line status footer, and persistent user settings (`settings.json`).

- **Book a flight naturally:** type a request directly at `>` (for example `Đặt vé SGN đi DAD ngày 2026-12-20 dưới 2 triệu`), or run `/book` for a guided form. The agent extracts constraints, asks you to confirm them before running, and still requires explicit approval before any simulated payment.
- **Run a benchmark scenario:** enter `B01`–`B20` directly or `/run B11`.
- **Model & connection:** `/login` (alias `/config`), `/profile`, `/model`, `/test`, `/logout`
- **Agent & settings:** `/book`, `/settings` (Runtime, Pattern, Scenario, Model, Schema mode), `/runtime`, `/pattern`, `/scenario`, `/run`
- **Benchmarks:** `/benchmark`, `/resume`
- **Session:** `/session` (alias `/status`), `/help`, `/quit` (alias `/exit`, or press `Ctrl+C` twice / `Ctrl+D`)

Re-run `.\build.ps1` (or `./build.sh`) after editing source files or dependencies.

## One-shot print mode

Run a booking request or scenario and exit with `-p` / `--print`:

```powershell
flight-agent --list-models
flight-agent -p -s B01
flight-agent -p -r "Book SGN to DAD on 2026-12-20 under 2tr" --yes --json
flight-agent -p -s B11 --runtime framework --pattern hybrid --model Qwen-27B --json
```

Without `--yes`, `-p -r "..."` prints the extracted request constraints for review and exits with code 3 without running (`--yes` confirms extracted constraints only; simulated payment never auto-approves).

## Live provider and benchmarks

```powershell
flight-agent config setup
flight-agent config test
flight-agent benchmark --profile smoke
flight-agent benchmark --profile standard --pilot-id PILOT_EXPERIMENT_ID
```

Set a custom endpoint, model and local credential in `/login` or `config setup`. `config test` (or `/test`) checks both live adapters and records a redacted receipt. Benchmark outputs are written under `artifacts/experiments` by default (manifest, attempts, trace, ledger, CSV, report, and chart).

## Development checks and offline CI verification

Offline scripted mode (`--offline`) is reserved for CI and software verification:

```powershell
flight-agent -p --offline -s B01 --json
flight-agent benchmark --offline --profile smoke
uv sync --locked --all-extras
uv run --locked --all-extras pytest -m 'not live'
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --all-extras mypy src
```

Scratch-only install uses `uv sync --locked --extra scratch` in a separate environment.

- [Task checklist](tasks.md), [roadmap](docs/roadmap.md) and [phase plans](docs/plans/).
- [Architecture](docs/architecture/system-architecture.md), [assignment requirements](docs/requirements/assignment-requirements.md) and [acceptance criteria](docs/requirements/acceptance-criteria.md).
- [Benchmark protocol](docs/evaluation/benchmark-protocol.md) and [final report](report.md).

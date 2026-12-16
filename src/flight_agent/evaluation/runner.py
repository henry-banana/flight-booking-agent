import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path
from typing import Any

from flight_agent.application.composition import VARIANTS, open_run
from flight_agent.configuration.models import FakeConfig, LLMConfig
from flight_agent.configuration.redaction import redact
from flight_agent.configuration.storage import write_json
from flight_agent.domain.contracts import HumanResponse
from flight_agent.environment.scenarios import load_scenario

from .artifacts import mark_complete, next_attempt, runner_lock
from .evaluator import Verdict, evaluate
from .manifest import Manifest, RunKey, build_manifest
from .metrics import extract_metrics
from .reporting import write_report


def response_for(handoff, payload: dict) -> HumanResponse:
    values = dict(payload)
    if handoff.kind == "approval":
        locked = handoff.relevant_state
        fare = locked["fare_snapshot"]
        values.update(
            booking_id=locked["booking_id"],
            amount_vnd=fare["price_vnd"],
            fare_version=fare["version"],
        )
    return HumanResponse(
        handoff_id=handoff.handoff_id,
        request_id=handoff.request_id,
        kind=handoff.kind,
        payload=values,
    )


def _case(
    run_key: RunKey,
    directory: Path,
    config: LLMConfig | FakeConfig,
    rates: tuple[float, float] | None = None,
) -> str | None:
    planned = load_scenario(run_key.scenario_id)
    variant = next(item for item in VARIANTS if str(item) == run_key.variant)
    run = open_run(variant, planned.inputs, config)
    try:
        result = run.start(planned.inputs.request_draft)
        script = iter(planned.human_script)
        while result.handoff is not None and result.status.paused:
            response = next(script, None)
            if response is None:
                break
            result = run.resume(response_for(result.handoff, response))
        evidence = run.evidence()
    finally:
        run.close()
    judgement = evaluate(planned.oracle, result, evidence)
    files = {
        "result": result.model_dump(mode="json"),
        "final_state": evidence.snapshot.model_dump(mode="json"),
        "ledger": [entry.model_dump(mode="json") for entry in evidence.ledger],
        "evaluation": judgement.model_dump(mode="json"),
        "metrics": extract_metrics(evidence, rates),
    }
    secrets = (config.key.get_secret_value(),) if isinstance(config, LLMConfig) else ()
    for name, value in files.items():
        write_json(directory / f"{name}.json", redact(value, secrets))
    with (directory / "trace.jsonl").open("w", encoding="utf-8") as trace:
        for event in evidence.trace:
            trace.write(event.model_dump_json() + "\n")
    reason = next(
        (
            event.data.get("category")
            for event in reversed(evidence.trace)
            if event.event == "model_failure"
        ),
        None,
    )
    blocked = str(reason) if judgement.verdict == Verdict.BLOCKED and reason else None
    mark_complete(directory, judgement.verdict.value, blocked)
    return blocked


class BenchmarkRunner:
    def __init__(self, output: Path):
        self.output = output

    def run(
        self,
        manifest: Manifest,
        config: LLMConfig | FakeConfig,
        *,
        on_progress: Callable[[int, int, RunKey, str], None] | None = None,
    ) -> dict[str, Any]:
        directory = self.output / manifest.experiment_id
        with runner_lock(directory):
            path = directory / "manifest.json"
            if path.exists():
                saved = Manifest.model_validate_json(path.read_text(encoding="utf-8"))
                if saved != manifest:
                    raise ValueError("Run directory belongs to a different manifest")
            else:
                write_json(path, manifest.model_dump(mode="json"))
                write_json(directory / "config.redacted.json", manifest.settings)
                write_json(directory / "environment.json", manifest.inputs)
            rates_value = manifest.settings.get("benchmark_usd_per_million")
            rates = (
                (float(rates_value[0]), float(rates_value[1])) if rates_value else None
            )

            def perform(planned: RunKey) -> tuple[str | None, str]:
                run_directory = directory / "runs" / planned.slug()
                prior = [
                    json.loads(marker.read_text(encoding="utf-8"))
                    for marker in run_directory.glob("attempt-*/complete.json")
                ]
                if any(row["verdict"] != "BLOCKED" for row in prior):
                    return None, "SKIPPED"
                if any(row.get("infrastructure") == "provider_error" for row in prior):
                    return None, "SKIPPED"
                attempt_dir = next_attempt(run_directory)
                blocked = _case(planned, attempt_dir, config, rates)
                marker = json.loads(
                    (attempt_dir / "complete.json").read_text(encoding="utf-8")
                )
                return blocked, str(marker.get("verdict", "DONE"))

            total = len(manifest.run_order)
            concurrency = int(manifest.inputs["concurrency"])
            if concurrency == 1:
                for idx, planned in enumerate(manifest.run_order, start=1):
                    blocked, label = perform(planned)
                    if on_progress is not None:
                        on_progress(idx, total, planned, label)
                    if blocked in {"quota", "auth"}:
                        break
            else:
                if not manifest.offline:
                    raise ValueError("Live runs must be sequential")
                completed = 0
                with ThreadPoolExecutor(max_workers=concurrency) as worker:
                    for batch in batched(manifest.run_order, concurrency):
                        outcomes = list(worker.map(perform, batch))
                        for planned, (_, label) in zip(batch, outcomes, strict=True):
                            completed += 1
                            if on_progress is not None:
                                on_progress(completed, total, planned, label)
            return write_report(directory, manifest)

    def resume(
        self,
        experiment_id: str,
        config: LLMConfig | FakeConfig,
        *,
        on_progress: Callable[[int, int, RunKey, str], None] | None = None,
    ) -> dict[str, Any]:
        if len(experiment_id) != 12 or any(
            c not in "0123456789abcdef" for c in experiment_id
        ):
            raise ValueError("Invalid experiment ID")
        manifest = Manifest.model_validate_json(
            (self.output / experiment_id / "manifest.json").read_text(encoding="utf-8")
        )
        settings = (
            config.public() if isinstance(config, LLMConfig) else config.model_dump()
        )
        variants = tuple(manifest.settings.get("benchmark_variants", ()))
        scenarios = tuple(manifest.settings.get("benchmark_scenarios", ()))
        repetitions = manifest.settings.get("benchmark_repetitions")
        effective = {
            **settings,
            "benchmark_scenarios": list(scenarios),
            "benchmark_variants": list(variants),
            "benchmark_repetitions": repetitions,
            **(
                {
                    "benchmark_usd_per_million": manifest.settings[
                        "benchmark_usd_per_million"
                    ]
                }
                if "benchmark_usd_per_million" in manifest.settings
                else {}
            ),
        }
        current = build_manifest(
            manifest.profile,
            effective,
            offline=isinstance(config, FakeConfig),
            seed=manifest.seed,
            variants=variants,
            scenarios=scenarios,
            repetitions=repetitions,
            concurrency=int(manifest.inputs["concurrency"]),
        )
        if current.identity != manifest.identity:
            raise ValueError(
                "Resume refused: execution inputs, code or dependency identity changed"
            )
        return self.run(manifest, config, on_progress=on_progress)

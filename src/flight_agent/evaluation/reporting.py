import csv
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from flight_agent.configuration.storage import write_json

from .analysis import paired_comparisons
from .charts import write_charts
from .manifest import Manifest


def _rate(values: list[bool]) -> dict[str, int | float | None]:
    return {
        "successes": sum(values),
        "n": len(values),
        "rate": sum(values) / len(values) if values else None,
    }


def _distribution(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "mean": None, "median": None, "sd": None, "p95": None}
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "sd": statistics.stdev(values) if len(values) > 1 else None,
        "p95": ordered[min(len(values) - 1, (95 * len(values) + 99) // 100 - 1)],
    }


def write_report(directory: Path, manifest: Manifest) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    rows = []
    primary: dict[str, list[dict]] = {}
    for run_key in manifest.run_order:
        path = directory / "runs" / run_key.slug()
        attempts = sorted(path.glob("attempt-*"))
        counts["attempted"] += len(attempts)
        assessed, blocked = False, False
        for attempt in attempts:
            marker = attempt / "complete.json"
            if not marker.exists():
                counts["incomplete_attempts"] += 1
                continue
            verdict = json.loads(marker.read_text(encoding="utf-8"))["verdict"]
            evaluation = json.loads(
                (attempt / "evaluation.json").read_text(encoding="utf-8")
            )
            metrics = json.loads((attempt / "metrics.json").read_text(encoding="utf-8"))
            row = {
                "scenario": run_key.scenario_id,
                "repetition": run_key.repetition,
                "variant": run_key.variant,
                "attempt": attempt.name,
                **evaluation,
                **metrics,
                "primary": not assessed and verdict != "BLOCKED",
            }
            rows.append(row)
            if row["primary"]:
                assessed = True
                counts[verdict] += 1
                primary.setdefault(run_key.variant, []).append(row)
            blocked = blocked or verdict == "BLOCKED"
        counts["assessed"] += assessed
        counts["blocked"] += not assessed and blocked
        counts["unstarted"] += not attempts
        counts["incomplete"] += bool(attempts) and not assessed and not blocked
    variants: dict[str, dict[str, Any]] = {}
    for name, assessed_rows in sorted(primary.items()):
        variants[name] = {
            "task_success": _rate([item["task_success"] for item in assessed_rows]),
            "booking_success": _rate(
                [
                    item["booking_success"]
                    for item in assessed_rows
                    if item["booking_success"] is not None
                ]
            ),
            "recovery": _rate(
                [
                    item["recovered"]
                    for item in assessed_rows
                    if item["recovered"] is not None
                ]
            ),
            "safety_violations": sum(len(item["violations"]) for item in assessed_rows),
            "active_seconds": _distribution(
                [item["active_seconds"] for item in assessed_rows]
            ),
            "model_calls": _distribution(
                [item.get("model_calls", 0) for item in assessed_rows]
            ),
            "total_tokens": _distribution(
                [
                    item["total_tokens"]
                    for item in assessed_rows
                    if item["total_tokens"] is not None
                ]
            ),
        }
    summary = {
        "experiment_id": manifest.experiment_id,
        "mode": "offline" if manifest.offline else "live",
        "planned": len(manifest.run_order),
        **{
            key: counts[key]
            for key in (
                "attempted",
                "assessed",
                "blocked",
                "unstarted",
                "incomplete",
                "incomplete_attempts",
                "PASS",
                "PARTIAL",
                "FAIL",
            )
        },
        "assessed_rate": counts["PASS"] / counts["assessed"]
        if counts["assessed"]
        else None,
        "all_planned_rate": counts["PASS"] / len(manifest.run_order),
        "variants": variants,
        "paired_comparisons": paired_comparisons(rows, manifest.seed),
        "chart_written": write_charts(directory / "charts", variants),
    }
    write_json(directory / "summary.json", summary)
    with (directory / "metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        fields = sorted({key for row in rows for key in row}) or [
            "scenario",
            "variant",
            "verdict",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    text = [
        f"# Experiment {manifest.experiment_id}",
        "",
        f"Mode: {summary['mode']}.",
        "Scripted runs verify software behavior."
        if manifest.offline
        else "Provider results apply to the recorded model, settings and scenarios.",
        "",
        f"Planned: {summary['planned']}. Assessed: {summary['assessed']}. Blocked: {summary['blocked']}.",
        "",
        "| Variant | Task success | Booking success | Safety events |",
        "|---|---:|---:|---:|",
    ]
    for variant, values in variants.items():
        task, booking = values["task_success"], values["booking_success"]
        text.append(
            f"| {variant} | {task['successes']}/{task['n']} | {booking['successes']}/{booking['n']} | {values['safety_violations']} |"
        )
    (directory / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    return summary

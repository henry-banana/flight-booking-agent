from typing import Any

from flight_agent.application.session import RunEvidence


def extract_metrics(
    evidence: RunEvidence, rates: tuple[float, float] | None = None
) -> dict[str, Any]:
    calls = [event for event in evidence.trace if event.event == "model_result"]
    usage: dict[str, int | None] = {}
    for name in ("input_tokens", "output_tokens", "total_tokens"):
        entries = [(event.data.get("usage") or {}).get(name) for event in calls]
        usage[name] = (
            sum(entry for entry in entries if entry is not None)
            if len(calls) == evidence.counters.get("provider_attempts", 0)
            and all(entry is not None for entry in entries)
            else None
        )
    cost = None
    inputs, outputs = usage["input_tokens"], usage["output_tokens"]
    if rates and inputs is not None and outputs is not None:
        cost = (inputs * rates[0] + outputs * rates[1]) / 1_000_000
    return {
        **evidence.counters,
        **usage,
        "active_seconds": evidence.active_seconds,
        "estimated_cost": cost,
    }

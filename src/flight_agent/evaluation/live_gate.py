import json
from pathlib import Path

from flight_agent.configuration.models import LLMConfig

from .manifest import Manifest


def require_live_profile(config: LLMConfig, app_directory: Path) -> None:
    receipt = app_directory / "compatibility.json"
    if not receipt.is_file():
        raise ValueError(
            "Run /test (or flight-agent config test) for the selected connection before a live benchmark."
        )
    verified = json.loads(receipt.read_text(encoding="utf-8"))
    if verified.get("config") != config.public() or not all(
        verified.get(name, {}).get("tool_roundtrip")
        and verified.get(name, {}).get("structured_output")
        for name in ("native", "framework")
    ):
        raise ValueError(
            "The live compatibility receipt does not match this connection and model."
        )


def require_pilot(directory: Path, pilot_id: str | None, manifest: Manifest) -> None:
    if manifest.profile == "smoke":
        return
    if (
        not pilot_id
        or len(pilot_id) != 12
        or any(c not in "0123456789abcdef" for c in pilot_id)
    ):
        raise ValueError(
            "A live standard or extended run requires the completed smoke experiment ID (via /benchmark or --pilot-id)."
        )
    path = directory / pilot_id
    pilot = Manifest.model_validate_json(
        (path / "manifest.json").read_text(encoding="utf-8")
    )
    summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
    if (
        pilot.offline
        or pilot.profile != "smoke"
        or summary["assessed"] != 18
        or summary["planned"] != 18
    ):
        raise ValueError("Use a complete 18-run live smoke experiment as the pilot.")
    matching = ("code", "lock", "evaluator", "versions", "execution_limits")
    same_settings = all(
        pilot.settings.get(key) == value
        for key, value in manifest.settings.items()
        if not key.startswith("benchmark_")
    )
    if not same_settings or any(
        pilot.inputs.get(key) != manifest.inputs.get(key) for key in matching
    ):
        raise ValueError(
            "Pilot and official experiment must use the same model/settings, code, dependencies and limits."
        )

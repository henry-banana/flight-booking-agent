from pathlib import Path

import pytest
from pydantic import SecretStr

from flight_agent.configuration.models import LLMConfig, Profile
from flight_agent.configuration.storage import write_json
from flight_agent.evaluation.live_gate import require_live_profile, require_pilot
from flight_agent.evaluation.manifest import build_manifest


def test_live_requires_compatibility_and_complete_matching_pilot(tmp_path):
    config = LLMConfig(
        profile_name="fake",
        profile=Profile(
            provider_id="fake", base_url="https://gateway.invalid/v1", model="fake"
        ),
        key=SecretStr("sentinel"),
        source="test",
    )
    with pytest.raises(ValueError, match="config test"):
        require_live_profile(config, tmp_path)
    receipt = {"tool_roundtrip": True, "structured_output": True}
    write_json(
        tmp_path / "compatibility.json",
        {"config": config.public(), "native": receipt, "framework": receipt},
    )
    require_live_profile(config, tmp_path)
    manifest = build_manifest("standard", config.public(), offline=False)
    with pytest.raises(ValueError, match="pilot"):
        require_pilot(tmp_path, None, manifest)
    pilot = build_manifest("smoke", config.public(), offline=False)
    folder: Path = tmp_path / pilot.experiment_id
    write_json(folder / "manifest.json", pilot.model_dump(mode="json"))
    write_json(folder / "summary.json", {"assessed": 18, "planned": 18})
    require_pilot(tmp_path, pilot.experiment_id, manifest)
    changed = manifest.model_copy(
        update={"settings": {**manifest.settings, "model": "different"}}
    )
    with pytest.raises(ValueError, match="same model"):
        require_pilot(tmp_path, pilot.experiment_id, changed)

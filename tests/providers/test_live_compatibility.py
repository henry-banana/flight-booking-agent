import pytest

from flight_agent.configuration.loader import (
    ConfigSources,
    ConfigurationError,
    resolve_config,
)
from flight_agent.configuration.models import LLMConfig
from flight_agent.llm.compatibility import check_compatibility


@pytest.mark.live
def test_selected_profile_live_compatibility():
    try:
        config = resolve_config(ConfigSources())
    except ConfigurationError:
        pytest.skip("Configure a local live profile before invoking the live suite")
    assert isinstance(config, LLMConfig)
    capability = check_compatibility(config)
    assert capability["native"]["tool_roundtrip"]
    assert capability["framework"]["tool_roundtrip"]

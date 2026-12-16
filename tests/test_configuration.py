import json

import pytest
from pydantic import SecretStr

from flight_agent.configuration.loader import (
    ConfigSources,
    ConfigurationError,
    resolve_config,
)
from flight_agent.configuration.models import (
    BoundKey,
    Connection,
    CredentialReference,
    FakeConfig,
    LLMConfig,
    Profile,
)
from flight_agent.configuration.redaction import redact
from flight_agent.configuration.storage import reset_profile, save_profile


@pytest.fixture
def profile():
    conn = Connection(provider_id="custom", base_url="https://test.example/v1")
    return Profile(
        **conn.model_dump(),
        model="model-a",
        credential=CredentialReference(source="env", name="TEST_LAB_KEY", binding=conn),
    )


def test_only_selected_source_and_no_endpoint_override(profile, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_LAB_KEY", "sentinel")
    (tmp_path / ".env").write_text("TEST_LAB_KEY=other", encoding="utf-8")
    source = resolve_config(ConfigSources(directory=tmp_path, profile=profile))
    assert isinstance(source, LLMConfig)
    assert source.key.get_secret_value() == "sentinel"
    assert "sentinel" not in json.dumps(source.public())
    assert redact({"nested": ["echo sentinel"]}, ("sentinel",)) == {
        "nested": ["echo [redacted]"]
    }
    changed = profile.model_copy(update={"base_url": "https://other.example/v1"})
    with pytest.raises(ConfigurationError, match="bind"):
        resolve_config(ConfigSources(directory=tmp_path, profile=changed))
    assert isinstance(
        resolve_config(ConfigSources(offline=True, directory=tmp_path / "unknown")),
        FakeConfig,
    )


def test_stored_key_and_reset(profile, tmp_path):
    reference = CredentialReference(
        source="stored", credential_id="first", binding=profile.credential.binding
    )
    stored = profile.model_copy(update={"credential": reference})
    save_profile(
        tmp_path,
        "a",
        stored,
        BoundKey(binding=reference.binding, key=SecretStr("sentinel")),
    )
    selected = resolve_config(ConfigSources(directory=tmp_path))
    assert isinstance(selected, LLMConfig) and selected.source == "auth.json"
    save_profile(tmp_path, "b", stored)
    reset_profile(tmp_path, "a")
    selected = resolve_config(ConfigSources(directory=tmp_path))
    assert isinstance(selected, LLMConfig) and selected.profile_name == "b"
    reset_profile(tmp_path, "b")
    assert json.loads((tmp_path / "auth.json").read_text()) == {}

from typing import Annotated, Literal, Self
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, SecretStr, model_validator

from flight_agent.domain.models import Identifier, Positive, Record


class Connection(Record):
    provider_id: Identifier
    api_protocol: Literal["openai-compatible"] = "openai-compatible"
    base_url: str
    allow_loopback_http: bool = False

    @model_validator(mode="after")
    def validate_url(self) -> Self:
        self.canonical_url()
        return self

    def canonical_url(self) -> str:
        if any(char.isspace() or char == "\\" for char in self.base_url):
            raise ValueError("Invalid endpoint characters")
        url = urlsplit(self.base_url)
        loopback = url.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            not url.hostname
            or url.username is not None
            or url.password is not None
            or "?" in self.base_url
            or "#" in self.base_url
            or (
                url.scheme != "https"
                and not (url.scheme == "http" and loopback and self.allow_loopback_http)
            )
        ):
            raise ValueError("Endpoint needs HTTPS or explicitly allowed HTTP loopback")
        port = url.port
        host = url.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        default_port = 443 if url.scheme == "https" else 80
        address = host if port is None or port == default_port else f"{host}:{port}"
        return urlunsplit((url.scheme, address, url.path.rstrip("/"), "", ""))

    def identity(self) -> tuple[str, str, str]:
        return self.provider_id, self.api_protocol, self.canonical_url()


class CredentialReference(Record):
    source: Literal["env", "stored"]
    name: str | None = None
    credential_id: str | None = None
    binding: Connection

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.source == "env" and self.name and self.credential_id is None:
            return self
        if self.source == "stored" and self.credential_id and self.name is None:
            return self
        raise ValueError("Select exactly one credential source")


class Profile(Connection):
    model: Identifier
    allowed_models: tuple[Identifier, ...] = ()
    credential: CredentialReference | None = None
    temperature: float | None = 0
    timeout_seconds: float = Field(default=30, gt=0)
    max_retries: int = Field(default=2, ge=0, le=10)
    max_output_tokens: Positive = 1000
    schema_mode: Literal["native", "prompt"] = "prompt"


class ConfigFile(Record):
    default_profile: str | None = None
    profiles: dict[str, Profile] = Field(default_factory=dict)


class BoundKey(Record):
    binding: Connection
    key: SecretStr


class LLMConfig(Record):
    profile_name: str
    profile: Profile
    key: SecretStr = Field(exclude=True, repr=False)
    source: str

    def public(self) -> dict:
        return {
            "profile": self.profile_name,
            "provider": self.profile.provider_id,
            "protocol": self.profile.api_protocol,
            "endpoint": self.profile.canonical_url(),
            "model": self.profile.model,
            "temperature": self.profile.temperature,
            "timeout_seconds": self.profile.timeout_seconds,
            "max_retries": self.profile.max_retries,
            "max_output_tokens": self.profile.max_output_tokens,
            "schema_mode": self.profile.schema_mode,
            "credential_source": self.source,
        }


class FakeConfig(Record):
    mode: Literal["offline"] = "offline"


class UserSettings(Record):
    runtime: Literal["scratch", "framework"] = "scratch"
    pattern: Literal["react", "plan-execute", "hybrid"] = "react"
    scenario: Annotated[str, Field(pattern=r"^B(0[1-9]|1[0-9]|20)$")] = "B01"
    expand_tools: bool = False
    show_thinking: bool = True

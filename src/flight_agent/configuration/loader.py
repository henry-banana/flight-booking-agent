import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values
from pydantic import SecretStr, TypeAdapter, ValidationError

from .models import BoundKey, ConfigFile, FakeConfig, LLMConfig, Profile


class ConfigurationError(ValueError):
    pass


def config_path() -> Path:
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "flight-agent"
    return (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "flight-agent"
    )


def load_profiles(directory: Path) -> ConfigFile:
    try:
        return ConfigFile.model_validate_json(
            (directory / "config.json").read_text(encoding="utf-8")
        )
    except FileNotFoundError:
        return ConfigFile()
    except (OSError, ValidationError) as exc:
        raise ConfigurationError(
            "Cannot read config.json; check access and schema"
        ) from exc


def load_keys(directory: Path) -> dict[str, BoundKey]:
    try:
        return TypeAdapter(dict[str, BoundKey]).validate_json(
            (directory / "auth.json").read_bytes()
        )
    except FileNotFoundError:
        return {}
    except (OSError, ValidationError) as exc:
        raise ConfigurationError(
            "Cannot read auth.json; check access and schema"
        ) from exc


@dataclass(frozen=True)
class ConfigSources:
    offline: bool = False
    directory: Path | None = None
    profile_name: str | None = None
    profile: Profile | None = None
    session: BoundKey | None = None


def resolve_config(sources: ConfigSources) -> LLMConfig | FakeConfig:
    if sources.offline:
        return FakeConfig()
    directory = sources.directory or config_path()
    config = load_profiles(directory) if sources.profile is None else ConfigFile()
    name = sources.profile_name or config.default_profile or "session"
    profile = sources.profile or config.profiles.get(name)
    if profile is None:
        raise ConfigurationError(
            "No profile selected; use /login (or flight-agent config setup)"
        )
    reference = profile.credential
    if sources.session is not None:
        if sources.session.binding.identity() != profile.identity():
            raise ConfigurationError("Session key is bound to a different connection")
        key, origin = sources.session.key, "session"
    elif reference is None or reference.binding.identity() != profile.identity():
        raise ConfigurationError("Select and bind a credential to this connection")
    elif reference.source == "env":
        name_env = reference.name or ""
        value = os.environ.get(name_env)
        if value is None and (directory / ".env").is_file():
            value = dotenv_values(directory / ".env", interpolate=False).get(name_env)
        key, origin = SecretStr(value or ""), f"environment:{name_env}"
    else:
        stored = load_keys(directory).get(reference.credential_id or "")
        if stored is None or stored.binding.identity() != profile.identity():
            raise ConfigurationError(
                "Selected saved credential is absent or bound elsewhere"
            )
        key, origin = stored.key, "auth.json"
    if not key.get_secret_value().strip():
        raise ConfigurationError(f"Selected credential is empty ({origin})")
    return LLMConfig(profile_name=name, profile=profile, key=key, source=origin)

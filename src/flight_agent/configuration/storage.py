import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import ValidationError

from .loader import load_keys, load_profiles
from .models import BoundKey, ConfigFile, Profile, UserSettings


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            if os.name != "nt":
                os.chmod(stream.name, 0o600)
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_profile(
    directory: Path, name: str, profile: Profile, key: BoundKey | None = None
) -> None:
    config = load_profiles(directory)
    reference = profile.credential
    if key is not None:
        if (
            reference is None
            or reference.source != "stored"
            or not reference.credential_id
        ):
            raise ValueError("Saving a key requires a stored credential reference")
        if key.binding.identity() != profile.identity():
            raise ValueError("Cannot save a key for another connection")
        keys = load_keys(directory)
        if reference.credential_id in keys:
            raise ValueError("Use a new credential ID when replacing a key")
        keys[reference.credential_id] = key
        _save_keys(directory, keys)
    config = ConfigFile(
        default_profile=name, profiles={**config.profiles, name: profile}
    )
    write_json(directory / "config.json", config.model_dump(mode="json"))


def reset_profile(directory: Path, name: str) -> None:
    config = load_profiles(directory)
    profiles = dict(config.profiles)
    existing = profiles.pop(name, None)
    if existing is None:
        return
    default = (
        config.default_profile
        if config.default_profile in profiles
        else next(iter(profiles), None)
    )
    write_json(
        directory / "config.json",
        ConfigFile(default_profile=default, profiles=profiles).model_dump(mode="json"),
    )
    reference = existing.credential
    if (
        reference
        and reference.source == "stored"
        and reference.credential_id
        and not any(
            value.credential
            and value.credential.credential_id == reference.credential_id
            for value in profiles.values()
        )
    ):
        keys = load_keys(directory)
        keys.pop(reference.credential_id, None)
        _save_keys(directory, keys)


def _save_keys(directory: Path, keys: dict[str, BoundKey]) -> None:
    write_json(
        directory / "auth.json",
        {
            name: {**item.model_dump(mode="json"), "key": item.key.get_secret_value()}
            for name, item in keys.items()
        },
    )


def load_settings(directory: Path) -> UserSettings:
    try:
        return UserSettings.model_validate_json(
            (directory / "settings.json").read_text(encoding="utf-8")
        )
    except (FileNotFoundError, OSError, ValidationError):
        return UserSettings()


def set_default_profile(directory: Path, name: str) -> None:
    config = load_profiles(directory)
    if name not in config.profiles:
        raise ValueError(f"Profile {name} is not saved")
    updated = ConfigFile(default_profile=name, profiles=config.profiles)
    write_json(directory / "config.json", updated.model_dump(mode="json"))


def save_settings(directory: Path, settings: UserSettings) -> None:
    write_json(directory / "settings.json", settings.model_dump(mode="json"))

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG_DIR = Path.home() / ".n8n-migrate"
CONFIG_DIR_ENV_VAR = "N8N_MIGRATE_CONFIG_DIR"
CONFIG_FILE_NAME = "profiles.toml"

PROFILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

class ConfigError(Exception):
    """Base exception for configuration-related errors."""


class ProfileNotFoundError(ConfigError):
    """Raised when a requested profile does not exist."""


class ProfileAlreadyExistsError(ConfigError):
    """Raised when attempting to create a profile that already exists."""


class InvalidProfileError(ConfigError):
    """Raised when profile data is invalid."""

@dataclass(frozen=True)
class Profile:
    """Connection metadata for a named n8n instance.

    API keys are intentionally not stored here. The api_key_secret value is a
    reference to a secret stored by secret_store.py.
    """

    name: str
    url: str
    api_key_secret: str

def get_config_dir() -> Path:
    """Return the directory where n8n-migrate config files are stored.

    The default location is ~/.n8n-migrate, but tests or advanced users can
    override it with the N8N_MIGRATE_CONFIG_DIR environment variable.
    """

    configured_path = os.environ.get(CONFIG_DIR_ENV_VAR)

    if configured_path:
        return Path(configured_path).expanduser()

    return DEFAULT_CONFIG_DIR


def get_profiles_file_path() -> Path:
    """Return the path to the profiles TOML file."""

    return get_config_dir() / CONFIG_FILE_NAME

def load_profiles() -> dict[str, Profile]:
    """Load all configured profiles.

    Returns an empty dictionary if the profiles file does not exist yet.
    """

    profiles_file = get_profiles_file_path()

    if not profiles_file.exists():
        return {}

    try:
        with profiles_file.open("rb") as file:
            data = tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Invalid TOML in config file: {profiles_file}") from error

    raw_profiles = data.get("profiles", {})

    if not isinstance(raw_profiles, dict):
        raise ConfigError("Invalid config format: 'profiles' must be a table.")

    profiles: dict[str, Profile] = {}

    for name, values in raw_profiles.items():
        if not isinstance(values, dict):
            raise ConfigError(f"Invalid profile format for '{name}'.")

        profiles[name] = _profile_from_dict(name, values)

    return profiles


def save_profiles(profiles: dict[str, Profile]) -> None:
    """Persist profiles to TOML.

    The profile name is represented only by the TOML table key.
    """

    config_dir = get_config_dir()

    try:
        config_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ConfigError(f"Unable to create config directory: {config_dir}") from error

    profiles_file = get_profiles_file_path()

    lines: list[str] = []
    for name in sorted(profiles):
        profile = profiles[name]
        _validate_profile(profile)

        lines.append(f"[profiles.{profile.name}]")
        lines.append(f'url = "{_toml_escape(profile.url)}"')
        lines.append(f'api_key_secret = "{_toml_escape(profile.api_key_secret)}"')
        lines.append("")

    content = "\n".join(lines)

    try:
        with profiles_file.open("w", encoding="utf-8", newline="\n") as file:
            file.write(content)
    except OSError as error:
        raise ConfigError(f"Unable to write profiles config: {profiles_file}") from error


def get_profile(name: str) -> Profile:
    """Return one profile by name or raise if it does not exist."""

    _validate_profile_name(name)
    profiles = load_profiles()

    try:
        return profiles[name]
    except KeyError as error:
        raise ProfileNotFoundError(f"Profile '{name}' was not found.") from error


def create_profile(name: str, url: str, api_key_secret: str) -> Profile:
    """Create and persist a new profile."""

    _validate_profile_name(name)

    profile = Profile(name=name, url=url, api_key_secret=api_key_secret)
    _validate_profile(profile)

    profiles = load_profiles()
    if name in profiles:
        raise ProfileAlreadyExistsError(f"Profile '{name}' already exists.")

    profiles[name] = profile
    save_profiles(profiles)

    return profile


def delete_profile(name: str) -> None:
    """Delete a profile from persisted config."""

    _validate_profile_name(name)
    profiles = load_profiles()

    if name not in profiles:
        raise ProfileNotFoundError(f"Profile '{name}' was not found.")

    del profiles[name]
    save_profiles(profiles)


def profile_exists(name: str) -> bool:
    """Return True when a profile with this name exists."""

    _validate_profile_name(name)
    profiles = load_profiles()
    return name in profiles

def _profile_from_dict(name: str, values: dict[str, object]) -> Profile:
    """Convert raw TOML profile data into a Profile instance."""

    url = values.get("url")
    api_key_secret = values.get("api_key_secret")

    if not isinstance(url, str):
        raise ConfigError(f"Profile '{name}' is missing required string value 'url'.")

    if not isinstance(api_key_secret, str):
        raise ConfigError(
            f"Profile '{name}' is missing required string value 'api_key_secret'."
        )

    profile = Profile(
        name=name,
        url=url,
        api_key_secret=api_key_secret,
    )

    _validate_profile(profile)

    return profile


def _validate_profile(profile: Profile) -> None:
    """Validate a complete profile."""

    _validate_profile_name(profile.name)

    if not profile.url:
        raise InvalidProfileError("Profile URL is required.")

    if not profile.url.startswith(("http://", "https://")):
        raise InvalidProfileError("Profile URL must start with http:// or https://.")

    if not profile.api_key_secret:
        raise InvalidProfileError("Profile api_key_secret is required.")


def _validate_profile_name(name: str) -> None:
    """Validate a profile name.

    Keep names simple so they work cleanly in CLI commands and TOML tables.
    """

    if not name or not name.strip():
        raise InvalidProfileError("Profile name is required.")

    if not PROFILE_NAME_PATTERN.match(name):
        raise InvalidProfileError(
            "Profile name may only contain letters, numbers, underscores, and hyphens."
        )


def _toml_escape(value: str) -> str:
    """Escape TOML basic string content."""

    return value.replace("\\", "\\\\").replace('"', '\\"')
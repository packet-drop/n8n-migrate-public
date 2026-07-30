from __future__ import annotations

from dataclasses import dataclass

from n8n_migrate import config, secret_store


class ProfileServiceError(Exception):
    """Raised when a shared profile operation cannot be completed."""


@dataclass(frozen=True)
class ProfileDeleteResult:
    profile: config.Profile
    secret_deleted: bool
    warning: str = ""


def create_profile(*, name: str, url: str, api_key: str) -> config.Profile:
    """Create config and keyring entries atomically from the caller's perspective."""

    secret_name = f"n8n-migrate/{name}/api-key"
    try:
        profile = config.create_profile(
            name=name, url=url, api_key_secret=secret_name
        )
    except (config.ConfigError, config.InvalidProfileError) as error:
        raise ProfileServiceError(str(error)) from error

    try:
        secret_store.set_api_key(secret_name=secret_name, api_key=api_key)
    except secret_store.SecretStoreError as error:
        try:
            config.delete_profile(name)
        except config.ConfigError:
            pass
        raise ProfileServiceError(f"Unable to store API key: {error}") from error

    return profile


def delete_profile(name: str) -> ProfileDeleteResult:
    """Delete profile config and best-effort keyring state."""

    try:
        profile = config.get_profile(name)
        config.delete_profile(name)
    except config.ConfigError as error:
        raise ProfileServiceError(str(error)) from error

    try:
        secret_store.delete_api_key(profile.api_key_secret)
    except secret_store.SecretNotFoundError:
        return ProfileDeleteResult(
            profile=profile,
            secret_deleted=False,
            warning="API key secret was already missing from keyring.",
        )
    except secret_store.SecretStoreError as error:
        return ProfileDeleteResult(
            profile=profile,
            secret_deleted=False,
            warning=f"Unable to delete keyring secret: {error}",
        )

    return ProfileDeleteResult(profile=profile, secret_deleted=True)

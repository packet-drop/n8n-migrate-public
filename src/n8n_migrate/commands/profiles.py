from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from n8n_migrate import config, secret_store
from n8n_migrate.commands.common import (
    spaced_confirm,
    spaced_prompt,
    spaced_secret_confirmation,
)
from n8n_migrate.n8n.client import (
    N8NAuthenticationError,
    N8NClient,
    N8NClientError,
    N8NCompatibilityError,
)
from n8n_migrate.services import profiles as profile_service
from n8n_migrate.commands import help_text

app = typer.Typer(
    help=help_text.PROFILES_HELP,
    epilog=help_text.examples(
        "n8n-migrate profiles create",
        "n8n-migrate profiles list",
        "n8n-migrate profiles test cloud",
        "n8n-migrate profiles delete railway",
    ),
    rich_markup_mode="rich",
)

console = Console()


@app.command("list", epilog=help_text.PROFILE_LIST_EPILOG)
def list_profiles() -> None:
    """List configured profiles without displaying API-key values."""

    try:
        profiles = config.load_profiles()
    except config.ConfigError as error:
        console.print(f"Unable to load profiles: {error}")
        raise typer.Exit(code=1) from error

    if not profiles:
        console.print("No profiles configured yet. Run 'n8n-migrate profiles create'.")
        return

    table = Table(title="Configured Profiles")
    table.add_column("Name")
    table.add_column("URL")
    table.add_column("API Key Secret")

    for name in sorted(profiles):
        profile = profiles[name]
        table.add_row(profile.name, profile.url, profile.api_key_secret)

    console.print(table)


@app.command("create", epilog=help_text.PROFILE_CREATE_EPILOG)
def create_profile() -> None:
    """Interactively create a profile and securely store its API key."""

    name = str(spaced_prompt("Profile name")).strip()
    url = str(spaced_prompt("n8n base URL")).strip()
    api_key = spaced_secret_confirmation("API key")

    try:
        profile_service.create_profile(name=name, url=url, api_key=api_key)
    except profile_service.ProfileServiceError as error:
        console.print(f"Unable to create profile: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"Created profile '{name}'.")


@app.command("delete", epilog=help_text.PROFILE_DELETE_EPILOG)
def delete_profile(
    name: Annotated[str, typer.Argument(help="Configured profile name to delete.")],
) -> None:
    """Delete a local profile and its stored API key after confirmation."""

    try:
        profile = config.get_profile(name)
    except config.ConfigError as error:
        console.print(f"Unable to resolve profile: {error}")
        raise typer.Exit(code=1) from error

    confirmed = spaced_confirm(f"Delete profile '{profile.name}'?")
    if not confirmed:
        console.print("Cancelled.")
        raise typer.Exit()

    try:
        result = profile_service.delete_profile(profile.name)
    except profile_service.ProfileServiceError as error:
        console.print(f"Unable to delete profile: {error}")
        raise typer.Exit(code=1) from error

    if result.warning:
        console.print(f"Profile deleted. {result.warning}")
        return

    console.print(f"Deleted profile '{profile.name}'.")


@app.command("test", epilog=help_text.PROFILE_TEST_EPILOG)
def test_profile(
    profile_name: Annotated[
        str, typer.Argument(help="Configured profile name to test.")
    ],
) -> None:
    """Test profile authentication and required API compatibility."""

    try:
        profile = config.get_profile(profile_name)
        api_key = secret_store.get_api_key(profile.api_key_secret)
    except config.ConfigError as error:
        console.print(f"Unable to load profile '{profile_name}': {error}")
        raise typer.Exit(code=1) from error
    except secret_store.SecretStoreError as error:
        console.print(f"Unable to load API key for '{profile_name}': {error}")
        raise typer.Exit(code=1) from error

    try:
        client = N8NClient(base_url=profile.url, api_key=api_key)
        client.test_connection()
    except N8NAuthenticationError as error:
        console.print(f"Connection test failed for '{profile_name}': {error}")
        raise typer.Exit(code=1) from error
    except N8NCompatibilityError as error:
        console.print(f"Connection test failed for '{profile_name}': {error}")
        raise typer.Exit(code=1) from error
    except N8NClientError as error:
        console.print(f"Connection test failed for '{profile_name}': {error}")
        raise typer.Exit(code=1) from error

    console.print(f"Connection successful for profile '{profile_name}'.")

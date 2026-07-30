from __future__ import annotations

from typing import Any

import typer
from rich.console import Console

from n8n_migrate import config, secret_store
from n8n_migrate.n8n.client import N8NClient, N8NClientError


def spaced_prompt(text: str, **kwargs: Any) -> Any:
    """Leave a blank line after an interactive prompt before the next step."""

    value = typer.prompt(text, **kwargs)
    typer.echo()
    return value


def spaced_masked_prompt(text: str) -> str:
    """Collect a secret with visible asterisk feedback on interactive terminals."""

    import sys

    if sys.stdin.isatty() and sys.stdout.isatty():
        from prompt_toolkit import prompt

        value = prompt(f"{text}: ", is_password=True)
        typer.echo()
        return value
    return str(spaced_prompt(text, hide_input=True))


def spaced_danger_prompt(
    text: str, *, highlight: str | None = None, **kwargs: Any
) -> Any:
    """Display a destructive-operation prompt in high-contrast red."""

    if highlight and highlight in text:
        before, matched, after = text.partition(highlight)
        styled = "".join(
            (
                typer.style(before, fg=typer.colors.BRIGHT_RED, bold=True),
                typer.style(matched, fg=typer.colors.BRIGHT_WHITE, bold=True),
                typer.style(after, fg=typer.colors.BRIGHT_RED, bold=True),
            )
        )
    else:
        styled = typer.style(text, fg=typer.colors.BRIGHT_RED, bold=True)
    return spaced_prompt(styled, **kwargs)


def spaced_confirm(text: str, **kwargs: Any) -> bool:
    """Leave a blank line after an interactive confirmation."""

    value = typer.confirm(text, **kwargs)
    typer.echo()
    return value


def spaced_secret_confirmation(label: str) -> str:
    """Collect a hidden value twice while spacing both prompts."""

    while True:
        value = str(spaced_prompt(label, hide_input=True)).strip()
        confirmation = str(
            spaced_prompt("Repeat for confirmation", hide_input=True)
        ).strip()
        if value == confirmation:
            return value
        typer.echo("Values do not match. Please try again.")


def client_from_profile(profile_name: str, console: Console) -> N8NClient:
    """Build an authenticated n8n client from a saved profile."""

    try:
        profile = config.get_profile(profile_name)
        api_key = secret_store.get_api_key(profile.api_key_secret)
        return N8NClient(base_url=profile.url, api_key=api_key)
    except config.ConfigError as error:
        console.print(f"Unable to load profile '{profile_name}': {error}")
        raise SystemExit(1) from error
    except secret_store.SecretStoreError as error:
        console.print(f"Unable to load API key for '{profile_name}': {error}")
        raise SystemExit(1) from error
    except N8NClientError as error:
        console.print(f"Unable to initialize n8n client for '{profile_name}': {error}")
        raise SystemExit(1) from error

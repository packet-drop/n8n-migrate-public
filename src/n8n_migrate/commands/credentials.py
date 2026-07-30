from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from n8n_migrate.commands.common import (
    client_from_profile,
    spaced_confirm,
    spaced_masked_prompt,
    spaced_prompt,
)
from n8n_migrate.commands import help_text
from n8n_migrate.commands.progress import MigrationProgress
from n8n_migrate.n8n.client import N8NClient, N8NClientError
from n8n_migrate.services import credentials

app = typer.Typer(
    help=help_text.CREDENTIALS_HELP,
    epilog=help_text.examples(
        "n8n-migrate credentials list cloud",
        "n8n-migrate credentials recreate --source cloud --destination railway --all",
    ),
    rich_markup_mode="rich",
)
console = Console()


@app.command("list", epilog=help_text.CREDENTIAL_LIST_EPILOG)
def list_credentials(
    profile: Annotated[str, typer.Argument(help="Configured profile name to query.")],
) -> None:
    """List non-secret credential metadata."""

    client = _client_from_profile(profile)
    try:
        items = credentials.list_credentials(client)
    except (N8NClientError, credentials.CredentialServiceError) as error:
        console.print(f"Unable to list credentials for '{profile}': {error}")
        raise typer.Exit(code=1) from error
    if not items:
        console.print(f"No credentials found in profile '{profile}'.")
        return
    table = Table(title=f"Credentials ({profile})")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Type")
    for item in items:
        table.add_row(item.id, item.name, item.type)
    console.print(table)


@app.command("recreate", epilog=help_text.CREDENTIAL_RECREATE_EPILOG)
def recreate_credentials(
    source: Annotated[
        str, typer.Option("--source", help="Source profile name containing metadata.")
    ],
    destination: Annotated[
        str, typer.Option("--destination", help="Destination profile name for creation.")
    ],
    credential_id: Annotated[
        list[str],
        typer.Option(
            "--credential-id",
            help="Source credential ID to recreate; repeat to select multiple.",
        ),
    ] = [],
    all_credentials: Annotated[
        bool, typer.Option("--all", help="Recreate all accessible source credentials.")
    ] = False,
    destination_project_id: Annotated[
        str | None,
        typer.Option(
            "--destination-project-id",
            help="Destination project for created credentials when supported.",
        ),
    ] = None,
) -> None:
    """Recreate selected credentials using values entered securely by the operator."""

    if source == destination:
        console.print("Source and destination profiles must be different.")
        raise typer.Exit(code=1)
    if not credential_id and not all_credentials:
        console.print("Provide one or more --credential-id options, or use --all.")
        raise typer.Exit(code=1)

    source_client = _client_from_profile(source)
    destination_client = _client_from_profile(destination)
    try:
        available = credentials.list_credentials(source_client)
    except Exception as error:
        console.print(f"Unable to list source credentials: {error}")
        raise typer.Exit(code=1) from error

    requested = set(credential_id)
    selected = [item for item in available if all_credentials or item.id in requested]
    missing = requested - {item.id for item in selected}
    if missing:
        console.print(f"Credential IDs not found: {', '.join(sorted(missing))}")
        raise typer.Exit(code=1)
    if not selected:
        console.print("No credentials selected for recreation.")
        raise typer.Exit(code=1)

    console.print(
        f"Preparing {len(selected)} credential(s). Secret values are never stored or displayed."
    )
    if not spaced_confirm("Continue and enter credential values?", default=False):
        console.print("Cancelled.")
        raise typer.Exit(code=1)

    results: list[credentials.CredentialRecreationResult] = []
    with MigrationProgress(console, "Preparing credentials") as progress:
        total = len(selected)
        for index, item in enumerate(selected):
            progress.update(f"Loading credential schema for {item.name}", index, total)
            try:
                schema = destination_client.get_credential_schema(item.type)
                with progress.paused():
                    console.print(
                        f"[bold cyan]Credential: {item.name} ({item.type})[/bold cyan]"
                    )
                    data = _collect_credential_values(schema, item)
                progress.update(f"Recreating credential {item.name}", index, total)
                results.append(
                    credentials.recreate_credential(
                        destination_client,
                        item,
                        data,
                        destination_project_id=destination_project_id,
                    )
                )
            except Exception as error:
                results.append(
                    credentials.CredentialRecreationResult(
                        source_id=item.id,
                        source_name=item.name,
                        credential_type=item.type,
                        destination_id="",
                        status="failed",
                        error_message=str(error),
                    )
                )
            progress.update(f"Processed credential {item.name}", index + 1, total)

    table = Table(title="Credential Recreation Results")
    table.add_column("Source ID")
    table.add_column("Name")
    table.add_column("Type")
    table.add_column("Destination ID")
    table.add_column("Status")
    table.add_column("Error")
    for result in results:
        table.add_row(
            result.source_id,
            result.source_name,
            result.credential_type,
            result.destination_id,
            result.status,
            result.error_message,
        )
    console.print(table)


def _client_from_profile(profile_name: str) -> N8NClient:
    try:
        return client_from_profile(profile_name, console)
    except SystemExit as error:
        raise typer.Exit(code=error.code) from error


def _collect_credential_values(
    schema: dict[str, object], item: credentials.CredentialSummary
) -> dict[str, object]:
    if credentials.schema_is_complex(schema):
        console.print(
            "This credential uses conditional schema rules. Enter its complete data "
            "as one hidden JSON object using the field names from the n8n credential schema."
        )
        raw = spaced_masked_prompt("  Credential data JSON")
        return credentials.parse_credential_data_json(raw)
    return credentials.collect_schema_values(
        schema,
        lambda label, hidden: (
            spaced_masked_prompt(f"  {label}")
            if hidden
            else spaced_prompt(f"  {label}", default="", show_default=False)
        ),
        credential_type=item.type,
    )

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from n8n_migrate.commands.common import client_from_profile
from n8n_migrate.commands import help_text
from n8n_migrate.commands.progress import MigrationProgress
from n8n_migrate.n8n.client import N8NClient, N8NClientError
from n8n_migrate.services import data_tables

app = typer.Typer(
    help=help_text.DATA_TABLES_HELP,
    epilog=help_text.examples(
        "n8n-migrate data-tables list cloud",
        "n8n-migrate data-tables migrate --source cloud --destination railway --all",
    ),
    rich_markup_mode="rich",
)
console = Console()


@app.command("list", epilog=help_text.DATA_TABLE_LIST_EPILOG)
def list_data_tables(
    profile: Annotated[str, typer.Argument(help="Configured profile name to query.")],
    project_id: Annotated[
        str | None,
        typer.Option("--project-id", help="Limit results to a source project."),
    ] = None,
) -> None:
    """List Data Tables from a configured profile."""

    client = _client_from_profile(profile)

    try:
        items = client.list_data_tables(project_id=project_id)
    except N8NClientError as error:
        console.print(f"Unable to list data tables for '{profile}': {error}")
        raise typer.Exit(code=1) from error

    if not items:
        console.print(f"No data tables found in profile '{profile}'.")
        return

    table = Table(title=f"Data Tables ({profile})")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Columns")
    table.add_column("Updated")

    for item in items:
        data_table_id = str(item.get("id", ""))
        name = str(item.get("name", ""))
        columns = item.get("columns")
        column_count = len(columns) if isinstance(columns, list) else 0
        updated = str(item.get("updatedAt", ""))
        table.add_row(data_table_id, name, str(column_count), updated)

    console.print(table)


@app.command("export", epilog=help_text.DATA_TABLE_EXPORT_EPILOG)
def export_data_table(
    profile: Annotated[str, typer.Argument(help="Configured source profile name.")],
    table_id: Annotated[str, typer.Argument(help="Source Data Table ID.")],
    output: Annotated[
        Path, typer.Option("--output", help="New JSON output file path.")
    ],
) -> None:
    """Export one Data Table to a JSON file."""

    if output.exists():
        console.print(f"Output file already exists: {output}")
        raise typer.Exit(code=1)

    client = _client_from_profile(profile)

    try:
        payload = data_tables.export_data_table(client, table_id)
    except (N8NClientError, data_tables.DataTableServiceError) as error:
        console.print(f"Unable to export data table '{table_id}': {error}")
        raise typer.Exit(code=1) from error

    encoded = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding="utf-8", newline="\n")
    except OSError as error:
        console.print(f"Unable to write export file: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"Exported data table '{table_id}' to {output}.")


@app.command("import", epilog=help_text.DATA_TABLE_IMPORT_EPILOG)
def import_data_table(
    destination_profile: Annotated[
        str, typer.Argument(help="Configured destination profile name.")
    ],
    data_table_file: Annotated[
        Path, typer.Argument(help="Data Table JSON file to import.")
    ],
    project_id: Annotated[
        str | None,
        typer.Option("--project-id", help="Destination project for the new table."),
    ] = None,
) -> None:
    """Import one Data Table JSON payload into destination profile."""

    if not data_table_file.exists() or not data_table_file.is_file():
        console.print(f"Data Table file was not found: {data_table_file}")
        raise typer.Exit(code=1)

    client = _client_from_profile(destination_profile)

    try:
        payload = json.loads(data_table_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        console.print(f"Unable to read Data Table file '{data_table_file}': {error}")
        raise typer.Exit(code=1) from error

    try:
        created = data_tables.import_data_table(
            client,
            payload,
            destination_project_id=project_id,
        )
    except (N8NClientError, data_tables.DataTableServiceError) as error:
        console.print(f"Unable to import data table from '{data_table_file}': {error}")
        raise typer.Exit(code=1) from error

    created_id = str(created.get("id", ""))
    created_name = str(created.get("name", ""))
    console.print(
        f"Imported data table '{created_name}' to '{destination_profile}' (id: {created_id})."
    )


@app.command("migrate", epilog=help_text.DATA_TABLE_MIGRATE_EPILOG)
def migrate_data_tables(
    source: Annotated[
        str, typer.Option("--source", help="Configured source profile name.")
    ],
    destination: Annotated[
        str, typer.Option("--destination", help="Configured destination profile name.")
    ],
    table_id: Annotated[
        list[str],
        typer.Option(
            "--table-id",
            help="Source Data Table ID; repeat to select multiple tables.",
        ),
    ] = [],
    all_tables: Annotated[
        bool, typer.Option("--all", help="Migrate all accessible source Data Tables.")
    ] = False,
    source_project_id: Annotated[
        str | None,
        typer.Option(
            "--source-project-id", help="Limit --all selection to a source project."
        ),
    ] = None,
    destination_project_id: Annotated[
        str | None,
        typer.Option(
            "--destination-project-id",
            help="Destination project for migrated Data Tables.",
        ),
    ] = None,
) -> None:
    """Migrate selected Data Tables in-memory from source to destination."""

    if not table_id and not all_tables:
        console.print("Provide one or more --table-id options, or use --all.")
        raise typer.Exit(code=1)

    source_client = _client_from_profile(source)
    destination_client = _client_from_profile(destination)

    selected_ids = list(dict.fromkeys(table_id))

    if all_tables:
        try:
            source_items = source_client.list_data_tables(project_id=source_project_id)
        except N8NClientError as error:
            console.print(f"Unable to list source data tables from '{source}': {error}")
            raise typer.Exit(code=1) from error

        selected_ids = list(dict.fromkeys(selected_ids + _extract_ids(source_items)))

    if not selected_ids:
        console.print("No data tables selected for migration.")
        raise typer.Exit(code=1)

    with MigrationProgress(console) as progress:
        results = data_tables.migrate_data_tables(
            source_client,
            destination_client,
            selected_ids,
            destination_project_id=destination_project_id,
            progress_callback=progress.update,
        )

    success_count = sum(1 for result in results if result.get("status") == "success")
    failed_count = len(results) - success_count

    console.print("Migration Results")
    console.print("Data-Tables")
    table = Table(title=f"Data-Tables ({source} -> {destination})")
    table.add_column("Source ID")
    table.add_column("Source Name")
    table.add_column("Destination ID")
    table.add_column("Source Rows")
    table.add_column("Copied Rows")
    table.add_column("Status")
    table.add_column("Error")

    for result in results:
        table.add_row(
            str(result.get("source_data_table_id", "")),
            str(result.get("source_data_table_name", "")),
            str(result.get("destination_data_table_id", "")),
            str(result.get("source_row_count", "")),
            str(result.get("destination_row_count", "")),
            str(result.get("status", "")),
            str(result.get("error_message", "")),
        )

    console.print(table)
    console.print(
        f"Migration complete: {success_count} succeeded, {failed_count} failed, {len(results)} total."
    )


def _client_from_profile(profile_name: str) -> N8NClient:
    try:
        return client_from_profile(profile_name, console)
    except SystemExit as error:
        raise typer.Exit(code=error.code) from error


def _extract_ids(items: list[dict[str, object]]) -> list[str]:
    ids: list[str] = []
    for item in items:
        value = item.get("id")
        if value is None:
            continue
        ids.append(str(value))
    return ids

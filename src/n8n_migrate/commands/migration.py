from __future__ import annotations

from typing import Any

import typer
from rich.console import Console

from n8n_migrate import config
from n8n_migrate.commands.common import (
    client_from_profile,
    spaced_confirm,
    spaced_danger_prompt,
    spaced_masked_prompt,
    spaced_prompt,
    spaced_secret_confirmation,
)
from n8n_migrate.commands import migration_rendering as rendering
from n8n_migrate.commands import help_text
from n8n_migrate.commands.progress import MigrationProgress
from n8n_migrate.n8n.client import N8NClientError
from n8n_migrate.services import credentials, destination_nuke, migration, workflows
from n8n_migrate.services import profiles as profile_service

app = typer.Typer(
    help=help_text.MIGRATION_HELP,
    epilog=help_text.examples(
        "n8n-migrate migration start",
        "n8n-migrate migration nuke-destination --destination railway",
    ),
    rich_markup_mode="rich",
)
console = Console()


@app.command(
    "nuke-destination",
    help=help_text.NUKE_HELP,
    epilog=help_text.NUKE_EPILOG,
)
def nuke_destination(
    destination: str = typer.Option(
        ...,
        "--destination",
        help="Configured profile name referencing the destination n8n tenant to clear.",
    ),
) -> None:

    try:
        profile = config.get_profile(destination)
    except config.ConfigError as error:
        console.print(f"Unable to resolve destination profile: {error}")
        raise typer.Exit(code=1) from error
    client = _client_from_profile(destination)
    console.print(f"Destination profile: {profile.name}")
    console.print(f"Destination URL: {profile.url}")
    console.print("Inventorying all accessible supported destination assets...")
    try:
        inventory = destination_nuke.inventory_destination(client)
    except destination_nuke.DestinationNukeError as error:
        console.print(f"Destination nuke stopped: {error}")
        raise typer.Exit(code=1) from error

    rendering.render_nuke_inventory(console, inventory)
    console.print(
        "[bold bright_red]WARNING: This changes the contents of the n8n tenant "
        "referenced by the destination profile. It archives every accessible "
        "unarchived workflow and permanently deletes every accessible Data Table "
        "and owned credential shown above.[/bold bright_red]"
    )
    expected = f"NUKE {destination}"
    confirmation = spaced_danger_prompt(
        f"Type '{expected}' to continue", highlight=expected, default=""
    )
    if confirmation != expected:
        console.print("Confirmation did not match. Destination nuke cancelled.")
        raise typer.Exit(code=1)

    with MigrationProgress(console, "Starting destination nuke") as progress:
        result = destination_nuke.nuke_destination_with_progress(
            client, inventory, progress_callback=progress.update
        )
    rendering.render_nuke_results(console, result)
    if not result.succeeded:
        console.print("Destination nuke failed. No migration should be started.")
        for error in result.errors:
            console.print(f"- {error}")
        raise typer.Exit(code=1)
    console.print("Destination nuke complete for all inventoried accessible supported assets.")


@app.command(
    "start",
    help=help_text.MIGRATION_START_HELP,
    epilog=help_text.MIGRATION_START_EPILOG,
)
def start_migration() -> None:
    """Start the guided migration flow."""

    profile_names = _load_profile_names()
    source = _select_profile("source", profile_names)
    destination = _select_profile(
        "destination", _load_profile_names(), protected_names={source}
    )

    if source == destination:
        console.print("Source and destination profiles must be different.")
        raise typer.Exit(code=1)

    source_client = _client_from_profile(source)
    destination_client = _client_from_profile(destination)

    _test_connection(source, source_client)
    _test_connection(destination, destination_client)

    asset_type = _select_asset_type()

    if asset_type == "full":
        _start_full_migration(
            source=source,
            destination=destination,
            source_client=source_client,
            destination_client=destination_client,
        )
        return

    source_items = _load_source_items(asset_type, source, source_client)
    if not source_items:
        console.print(f"No {asset_type} found in profile '{source}'.")
        raise typer.Exit(code=1)

    selected = _select_items(asset_type, source_items)

    map_credentials = True
    if asset_type == "workflows":
        map_credentials = spaced_confirm(
            "Map workflow credential references?", default=True
        )

    plan = migration.build_migration_plan(
        source_profile=source,
        destination_profile=destination,
        asset_type=asset_type,
        items=selected,
        map_credentials=map_credentials,
    )

    rendering.render_plan(console, plan)

    if not spaced_confirm("Execute this migration plan?", default=False):
        console.print("Cancelled.")
        raise typer.Exit(code=1)

    destination_project_id: str | None = None
    if asset_type == "data-tables":
        raw = spaced_prompt(
            "Destination project ID for imported data tables (optional)", default=""
        ).strip()
        destination_project_id = raw or None

    with MigrationProgress(console) as progress:
        results = migration.execute_migration_plan(
            plan,
            source_client=source_client,
            destination_client=destination_client,
            destination_project_id=destination_project_id,
            progress_callback=progress.update,
        )

    rendering.render_results(console, plan, results)
    summary = migration.summarize_migration_results(results)
    console.print(
        "Migration summary: "
        f"{summary['succeeded']} succeeded, {summary['failed']} failed, {summary['total']} total."
    )

    if asset_type == "workflows":
        console.print(
            "Warning: credential secrets are not copied from the source. "
            "Review credential mapping results before activation."
        )


def _load_profile_names() -> list[str]:
    try:
        profiles = config.load_profiles()
    except config.ConfigError as error:
        console.print(f"Unable to load profiles: {error}")
        raise typer.Exit(code=1) from error

    return sorted(profiles.keys())


def _select_profile(
    label: str,
    names: list[str],
    *,
    protected_names: set[str] | None = None,
) -> str:
    protected = protected_names or set()
    while True:
        console.print(f"Select {label} profile:")
        for index, name in enumerate(names, start=1):
            console.print(f"{index}. {name}")
        console.print("C. Create new profile")
        if names:
            console.print("D. Delete profile")
        selection = str(spaced_prompt(f"Enter {label} profile number or action")).strip()
        if selection.isdigit() and 1 <= int(selection) <= len(names):
            return names[int(selection) - 1]
        if selection.lower() == "c":
            name = str(spaced_prompt("Profile name")).strip()
            url = str(spaced_prompt("n8n base URL")).strip()
            api_key = spaced_secret_confirmation("API key")
            try:
                created = profile_service.create_profile(
                    name=name, url=url, api_key=api_key
                )
            except profile_service.ProfileServiceError as error:
                console.print(f"Unable to create profile: {error}")
                names = _load_profile_names()
                continue
            console.print(f"Created profile '{created.name}'.")
            return created.name
        if selection.lower() == "d" and names:
            raw = str(spaced_prompt("Enter profile number to delete")).strip()
            if not raw.isdigit() or not 1 <= int(raw) <= len(names):
                console.print("Invalid profile selection.")
                continue
            delete_name = names[int(raw) - 1]
            if delete_name in protected:
                console.print(f"Profile '{delete_name}' is currently selected and cannot be deleted.")
                continue
            if not spaced_confirm(f"Delete profile '{delete_name}'?", default=False):
                console.print("Deletion cancelled.")
                continue
            try:
                deleted = profile_service.delete_profile(delete_name)
            except profile_service.ProfileServiceError as error:
                console.print(f"Unable to delete profile: {error}")
                continue
            console.print(f"Deleted profile '{delete_name}'.")
            if deleted.warning:
                console.print(f"Warning: {deleted.warning}")
            names = _load_profile_names()
            continue
        console.print("Invalid selection.")


def _client_from_profile(profile_name: str):
    try:
        return client_from_profile(profile_name, console)
    except SystemExit as error:
        raise typer.Exit(code=error.code) from error


def _test_connection(profile_name: str, client: Any) -> None:
    try:
        client.test_connection()
    except N8NClientError as error:
        console.print(f"Connection test failed for '{profile_name}': {error}")
        raise typer.Exit(code=1) from error


def _select_asset_type() -> str:
    while True:
        raw = spaced_prompt(
            "Migration type (full/workflows/data-tables)", default="full"
        )
        value = raw.strip().lower()
        if value in ("full", "workflows", "data-tables"):
            return value
        console.print("Please enter 'full', 'workflows', or 'data-tables'.")


def _load_source_items(
    asset_type: migration.AssetType,
    source_profile: str,
    source_client: Any,
) -> list[migration.MigrationPlanItem]:
    if asset_type == "workflows":
        try:
            payload = source_client.list_workflows()
        except N8NClientError as error:
            console.print(f"Unable to list workflows for '{source_profile}': {error}")
            raise typer.Exit(code=1) from error

        return [
            migration.MigrationPlanItem(
                id=str(item.get("id", "")),
                name=str(item.get("name", item.get("id", ""))),
            )
            for item in workflows.exclude_archived_workflows(payload)
            if item.get("id")
        ]

    try:
        payload = source_client.list_data_tables()
    except N8NClientError as error:
        console.print(f"Unable to list data tables for '{source_profile}': {error}")
        raise typer.Exit(code=1) from error

    return [
        migration.MigrationPlanItem(
            id=str(item.get("id", "")),
            name=str(item.get("name", item.get("id", ""))),
        )
        for item in payload
        if item.get("id")
    ]


def _select_items(
    asset_type: migration.AssetType,
    items: list[migration.MigrationPlanItem],
) -> list[migration.MigrationPlanItem]:
    label = "workflows" if asset_type == "workflows" else "data tables"
    console.print(f"Available {label}:")
    for index, item in enumerate(items, start=1):
        console.print(f"{index}. {item.name} [{item.id}]")

    if spaced_confirm(f"Migrate all {label}?", default=True):
        return items

    while True:
        raw = spaced_prompt("Enter comma-separated numbers to migrate")
        selected_indexes = _parse_selection_indexes(raw, len(items))
        if selected_indexes is not None:
            return [items[index - 1] for index in selected_indexes]

        console.print("Invalid selection. Example: 1,3,4")


def _parse_selection_indexes(raw: str, limit: int) -> list[int] | None:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if not parts:
        return None

    seen: set[int] = set()
    ordered: list[int] = []

    for part in parts:
        try:
            value = int(part)
        except ValueError:
            return None

        if value < 1 or value > limit:
            return None

        if value in seen:
            continue

        seen.add(value)
        ordered.append(value)

    return ordered if ordered else None


def _start_full_migration(
    *,
    source: str,
    destination: str,
    source_client: Any,
    destination_client: Any,
) -> None:
    try:
        source_credentials = credentials.list_credentials(source_client)
        destination_credentials = destination_client.list_credentials()
        source_tables = _load_source_items("data-tables", source, source_client)
        source_workflows = _load_source_items("workflows", source, source_client)
    except Exception as error:
        console.print(f"Unable to inventory full migration assets: {error}")
        raise typer.Exit(code=1) from error

    nuke_inventory: destination_nuke.DestinationInventory | None = None
    if spaced_confirm("Prepare destination as a clean slate first?", default=False):
        try:
            nuke_inventory = destination_nuke.inventory_destination(destination_client)
        except destination_nuke.DestinationNukeError as error:
            console.print(f"Destination nuke cannot be planned: {error}")
            raise typer.Exit(code=1) from error
        profile = config.get_profile(destination)
        console.print(f"Destination URL: {profile.url}")
        rendering.render_nuke_inventory(console, nuke_inventory)
        console.print(
            "[bold bright_red]WARNING: This operation changes the contents of the "
            "destination n8n tenant. Workflows will be archived; Data Tables and "
            "owned credentials will be permanently deleted.[/bold bright_red]"
        )
        expected = f"NUKE {destination}"
        confirmation = spaced_danger_prompt(
            f"Type '{expected}' to include this operation",
            highlight=expected,
            default="",
        )
        if confirmation != expected:
            console.print("Confirmation did not match. Destination nuke was not added.")
            nuke_inventory = None

    selected_credentials = _select_credentials(source_credentials)
    selected_tables = (
        _select_items("data-tables", source_tables) if source_tables else []
    )
    selected_workflows = (
        _select_items("workflows", source_workflows) if source_workflows else []
    )
    map_credentials = True
    if selected_workflows:
        map_credentials = spaced_confirm(
            "Map workflow credential references?", default=True
        )

    destination_project_id_raw = spaced_prompt(
        "Destination project ID for credentials and Data Tables (optional)",
        default="",
    ).strip()
    destination_project_id = destination_project_id_raw or None

    credential_plan = _plan_credentials(
        selected_credentials,
        []
        if nuke_inventory is not None
        else destination_credentials
        if isinstance(destination_credentials, list)
        else [],
    )

    try:
        plan = migration.build_full_migration_plan(
            source_profile=source,
            destination_profile=destination,
            credential_items=credential_plan,
            data_table_items=selected_tables,
            workflow_items=selected_workflows,
            map_credentials=map_credentials,
            destination_project_id=destination_project_id,
            nuke_inventory=nuke_inventory,
        )
    except migration.MigrationServiceError as error:
        console.print(f"Unable to build full migration plan: {error}")
        raise typer.Exit(code=1) from error

    rendering.render_full_plan(console, plan)
    if not spaced_confirm("Execute this full migration plan?", default=False):
        console.print("Cancelled.")
        raise typer.Exit(code=1)

    try:
        with MigrationProgress(console) as progress:
            def credential_data_provider(
                item: credentials.CredentialSummary,
            ) -> dict[str, Any]:
                schema = destination_client.get_credential_schema(item.type)
                with progress.paused():
                    console.print(
                        f"[bold cyan]Credential: {item.name} ({item.type})[/bold cyan]"
                    )
                    if credentials.schema_is_complex(schema):
                        console.print(
                            "This credential uses conditional schema rules. Enter its complete "
                            "data as one hidden JSON object."
                        )
                        return credentials.parse_credential_data_json(
                            spaced_masked_prompt("  Credential data JSON")
                        )
                    return credentials.collect_schema_values(
                        schema,
                        lambda label, hidden: (
                            spaced_masked_prompt(f"  {label}")
                            if hidden
                            else spaced_prompt(
                                f"  {label}", default="", show_default=False
                            )
                        ),
                        credential_type=item.type,
                    )

            results = migration.execute_full_migration_plan(
                plan,
                source_client=source_client,
                destination_client=destination_client,
                credential_data_provider=credential_data_provider,
                progress_callback=progress.update,
            )
    except migration.DestinationNukeFailedError as error:
        rendering.render_nuke_results(console, error.result)
        console.print(str(error))
        raise typer.Exit(code=1) from error

    if results.nuke is not None:
        rendering.render_nuke_results(console, results.nuke)
    rendering.render_full_results(console, plan, results)


def _select_credentials(
    items: list[credentials.CredentialSummary],
) -> list[credentials.CredentialSummary]:
    if not items:
        console.print("No source credentials found.")
        return []
    console.print("Available credentials:")
    for index, item in enumerate(items, start=1):
        console.print(f"{index}. {item.name} [{item.type}] [{item.id}]")
    if spaced_confirm("Prepare all credentials?", default=True):
        return items
    while True:
        raw = spaced_prompt("Enter comma-separated credential numbers to prepare")
        indexes = _parse_selection_indexes(raw, len(items))
        if indexes is not None:
            return [items[index - 1] for index in indexes]
        console.print("Invalid selection. Example: 1,3,4")


def _plan_credentials(
    source_items: list[credentials.CredentialSummary],
    destination_items: list[dict[str, Any]],
) -> list[migration.CredentialPlanItem]:
    if not source_items:
        return []
    use_exact = spaced_confirm(
        "Use unique exact destination credential matches by name and type?",
        default=True,
    )
    planned: list[migration.CredentialPlanItem] = []
    for item in source_items:
        compatible = [
            row
            for row in destination_items
            if str(row.get("type") or row.get("credentialType") or "") == item.type
            and row.get("id") is not None
        ]
        exact = [row for row in compatible if str(row.get("name", "")) == item.name]
        if use_exact and len(exact) == 1:
            planned.append(
                migration.CredentialPlanItem(
                    credential=item,
                    action="name-and-type",
                    destination_id=str(exact[0]["id"]),
                    destination_name=str(exact[0].get("name", item.name)),
                )
            )
            continue

        while True:
            action = spaced_prompt(
                f"Action for '{item.name}' (recreate/existing/unresolved)",
                default="recreate",
            ).strip().lower()
            if action == "recreate":
                planned.append(
                    migration.CredentialPlanItem(credential=item, action="recreate")
                )
                break
            if action == "unresolved":
                planned.append(
                    migration.CredentialPlanItem(credential=item, action="unresolved")
                )
                break
            if action == "existing":
                if not compatible:
                    console.print("No compatible destination credentials are available.")
                    continue
                console.print("Compatible destination credentials:")
                for index, row in enumerate(compatible, start=1):
                    console.print(f"{index}. {row.get('name', row.get('id'))} [{row.get('id')}]")
                selection = spaced_prompt("Destination credential number", type=int)
                if not 1 <= selection <= len(compatible):
                    console.print("Invalid destination credential selection.")
                    continue
                chosen = compatible[selection - 1]
                planned.append(
                    migration.CredentialPlanItem(
                        credential=item,
                        action="existing",
                        destination_id=str(chosen["id"]),
                        destination_name=str(chosen.get("name", chosen["id"])),
                    )
                )
                break
            console.print("Please enter 'recreate', 'existing', or 'unresolved'.")
    return planned

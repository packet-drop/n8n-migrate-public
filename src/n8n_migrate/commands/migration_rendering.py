from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.table import Table
from rich.text import Text

from n8n_migrate.services import destination_nuke, migration


def render_full_plan(console: Console, plan: migration.FullMigrationPlan) -> None:
    render_folder_warning(console)
    table = Table(
        title=f"Full Migration Plan ({plan.source_profile} -> {plan.destination_profile})"
    )
    for column in ("Type", "Source ID", "Name", "Operation"):
        table.add_column(column)
    for item in plan.credentials:
        table.add_row("Credentials", item.credential.id, item.credential.name, item.action)
    for item in plan.data_tables:
        table.add_row("Data-Tables", item.id, item.name, "Import as new")
    for item in plan.workflows:
        operation = (
            "Import as new; map credentials"
            if plan.map_credentials
            else "Import as new; credential mapping disabled"
        )
        table.add_row("Workflows", item.id, item.name, operation)
    if plan.nuke_inventory is not None:
        table.add_row(
            "Destination",
            "—",
            plan.destination_profile,
            Text("NUKE before migration", style="bold bright_red"),
        )
    console.print(table)


def render_full_results(
    console: Console,
    plan: migration.FullMigrationPlan,
    results: migration.FullMigrationResults,
) -> None:
    del plan
    render_folder_warning(console)
    console.print("Migration Results")
    credential_references = [
        reference
        for row in results.workflows
        for reference in row.get("credential_reference_results", [])
    ]
    if results.credentials or credential_references:
        console.print("Credentials")
        if results.credentials:
            table = Table(title="Credential Preparation")
            for column in ("Source ID", "Name", "Type", "Destination ID", "Status", "Error"):
                table.add_column(column)
            for row in results.credentials:
                table.add_row(
                    row.source_id, row.source_name, row.credential_type,
                    row.destination_id, row.status, row.error_message,
                )
            console.print(table)
        if credential_references:
            _render_credential_references(console, credential_references)

    table_references = [
        reference
        for row in results.workflows
        for reference in row.get("data_table_reference_results", [])
    ]
    if results.data_tables or table_references:
        console.print("Data-Tables")
        if results.data_tables:
            table = Table(title="Data Table Migration")
            for column in (
                "Source ID", "Name", "Destination ID", "Source Rows",
                "Copied Rows", "Status", "Error",
            ):
                table.add_column(column)
            for row in results.data_tables:
                table.add_row(
                    str(row.get("source_data_table_id", "")),
                    str(row.get("source_data_table_name", "")),
                    str(row.get("destination_data_table_id", "")),
                    _display_count(row.get("source_row_count")),
                    _display_count(row.get("destination_row_count")),
                    str(row.get("status", "")),
                    str(row.get("error_message", "")),
                )
            console.print(table)
        if table_references:
            render_data_table_references(console, table_references)

    if results.workflows:
        console.print("Workflows")
        table = Table(title="Workflow Migration")
        for column in ("Source ID", "Name", "Destination ID", "Status", "Error"):
            table.add_column(column)
        for row in results.workflows:
            table.add_row(
                str(row.get("source_workflow_id", "")),
                str(row.get("source_workflow_name", "")),
                str(row.get("destination_workflow_id", "")),
                str(row.get("status", "")),
                str(row.get("error_message", "")),
            )
        console.print(table)
    workflow_references = [
        reference
        for row in results.workflows
        for reference in row.get("workflow_reference_results", [])
    ]
    if workflow_references:
        render_workflow_references(console, workflow_references)
    console.print("Review all unresolved references before activating imported workflows.")


def render_plan(console: Console, plan: migration.MigrationPlan) -> None:
    if plan.asset_type == "workflows":
        render_folder_warning(console)
    table = Table(title=f"Migration Plan ({plan.source_profile} -> {plan.destination_profile})")
    for column in ("Type", "Source ID", "Source Name", "Operation"):
        table.add_column(column)
    operation = "Import as new"
    if plan.asset_type == "workflows":
        operation += (
            "; map credentials" if plan.map_credentials
            else "; credential mapping disabled"
        )
    for item in plan.items:
        table.add_row(plan.asset_type, item.id, item.name, operation)
    console.print(table)


def render_results(
    console: Console,
    plan: migration.MigrationPlan,
    results: list[dict[str, Any]],
) -> None:
    section = "Workflows" if plan.asset_type == "workflows" else "Data-Tables"
    console.print("Migration Results")
    console.print(section)
    table = Table(title=f"{section} ({plan.source_profile} -> {plan.destination_profile})")
    for column in ("Source ID", "Source Name", "Destination ID"):
        table.add_column(column)
    if plan.asset_type == "data-tables":
        table.add_column("Source Rows")
        table.add_column("Copied Rows")
    table.add_column("Status")
    table.add_column("Error")
    for row in results:
        values = [
            str(row.get("source_id", "")),
            str(row.get("source_name", "")),
            str(row.get("destination_id", "")),
        ]
        if plan.asset_type == "data-tables":
            values.extend(
                [
                    _display_count(row.get("source_row_count")),
                    _display_count(row.get("destination_row_count")),
                ]
            )
        values.extend(
            [str(row.get("status", "")), str(row.get("error_message", ""))]
        )
        table.add_row(*values)
    console.print(table)

    credential_references = [
        reference
        for row in results
        for reference in row.get("credential_reference_results", [])
    ]
    if credential_references:
        console.print("Credentials")
        _render_credential_references(console, credential_references)

    table_references = [
        reference
        for row in results
        for reference in row.get("data_table_reference_results", [])
    ]
    if table_references:
        console.print("Data-Tables")
        render_data_table_references(console, table_references)

    workflow_references = [
        reference
        for row in results
        for reference in row.get("workflow_reference_results", [])
    ]
    if workflow_references:
        render_workflow_references(console, workflow_references)


def render_nuke_inventory(
    console: Console, inventory: destination_nuke.DestinationInventory
) -> None:
    console.print(
        "Inventory counts: "
        f"{len(inventory.workflows)} workflows, "
        f"{len(inventory.data_tables)} Data Tables, "
        f"{len(inventory.credentials)} credentials."
    )
    table = Table(title="Destination Nuke Inventory")
    for column in ("Asset Type", "ID", "Name"):
        table.add_column(column)
    for asset_type, items in (
        ("Workflows", inventory.workflows),
        ("Data-Tables", inventory.data_tables),
        ("Credentials", inventory.credentials),
    ):
        if not items:
            table.add_row(asset_type, "—", "0 accessible assets")
            continue
        for item in items:
            table.add_row(asset_type, str(item.get("id", "")), str(item.get("name", "")))
    console.print(table)


def render_nuke_results(
    console: Console, result: destination_nuke.DestinationNukeResult
) -> None:
    table = Table(title="Destination Nuke Results")
    for column in ("Asset Type", "Action", "Attempted", "Succeeded", "Failed"):
        table.add_column(column)
    for row in result.assets:
        table.add_row(
            row.asset_type, row.action, str(row.attempted),
            str(row.succeeded), str(row.failed),
        )
    console.print(table)


def _render_credential_references(console: Console, rows: list[Any]) -> None:
    table = Table(title="Workflow Credential References")
    for column in (
        "Workflow ID", "Workflow", "Node", "Type", "Source", "Destination", "Status"
    ):
        table.add_column(column)
    for row in rows:
        table.add_row(
            row.workflow_id, row.workflow, row.node, row.credential_type,
            row.source, row.destination, row.status,
        )
    console.print(table)


def render_data_table_references(console: Console, rows: list[Any]) -> None:
    table = Table(title="Workflow Data Table References")
    for column in ("Workflow", "Node", "Source Table", "Destination Table", "Status"):
        table.add_column(column)
    for row in rows:
        table.add_row(
            row.workflow, row.node, row.source_table, row.destination_table, row.status
        )
    console.print(table)


def render_workflow_references(console: Console, rows: list[Any]) -> None:
    console.print("Workflow References")
    table = Table(title="Execute Sub-workflow References")
    for column in (
        "Workflow ID", "Workflow", "Node", "Source Workflow", "Destination Workflow", "Status"
    ):
        table.add_column(column)
    for row in rows:
        table.add_row(
            row.workflow_id, row.workflow, row.node, row.source_workflow_id,
            row.destination_workflow_id, row.status,
        )
    console.print(table)


def render_folder_warning(console: Console) -> None:
    console.print(
        "[yellow]Warning: workflow folder structure is not preserved; migrated "
        "workflows are created at the destination root.[/yellow]"
    )


def _display_count(value: Any) -> str:
    return "—" if value is None else str(value)

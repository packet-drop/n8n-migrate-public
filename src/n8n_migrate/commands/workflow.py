from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from n8n_migrate.commands.common import client_from_profile
from n8n_migrate.commands import help_text, migration_rendering
from n8n_migrate.commands.progress import MigrationProgress
from n8n_migrate.n8n.client import N8NClient, N8NClientError
from n8n_migrate.services import workflows

app = typer.Typer(
	help=help_text.WORKFLOWS_HELP,
	epilog=help_text.examples(
		"n8n-migrate workflows list cloud",
		"n8n-migrate workflows migrate --source cloud --destination railway --all",
	),
	rich_markup_mode="rich",
)
console = Console()


@app.command("list", epilog=help_text.WORKFLOW_LIST_EPILOG)
def list_workflows(
	profile: Annotated[str, typer.Argument(help="Configured profile name to query.")],
) -> None:
	"""List unarchived workflows from a configured profile."""

	client = _client_from_profile(profile)

	try:
		items = workflows.exclude_archived_workflows(client.list_workflows())
	except N8NClientError as error:
		console.print(f"Unable to list workflows for '{profile}': {error}")
		raise typer.Exit(code=1) from error

	if not items:
		console.print(f"No workflows found in profile '{profile}'.")
		return

	table = Table(title=f"Workflows ({profile})")
	table.add_column("ID")
	table.add_column("Name")
	table.add_column("Active")
	table.add_column("Updated")

	for item in items:
		workflow_id = str(item.get("id", ""))
		name = str(item.get("name", ""))
		active = _state_text(item)
		updated = str(item.get("updatedAt", ""))
		table.add_row(workflow_id, name, active, updated)

	console.print(table)


@app.command("export", epilog=help_text.WORKFLOW_EXPORT_EPILOG)
def export_workflow(
	profile: Annotated[str, typer.Argument(help="Configured source profile name.")],
	workflow_id: Annotated[str, typer.Argument(help="Source workflow ID.")],
	output: Annotated[
		Path, typer.Option("--output", help="New JSON output file path.")
	],
) -> None:
	"""Export one workflow to a JSON file."""

	if output.exists():
		console.print(f"Output file already exists: {output}")
		raise typer.Exit(code=1)

	client = _client_from_profile(profile)

	try:
		payload = workflows.export_workflow(client, workflow_id)
	except (N8NClientError, workflows.WorkflowServiceError) as error:
		console.print(f"Unable to export workflow '{workflow_id}': {error}")
		raise typer.Exit(code=1) from error

	encoded = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

	try:
		output.parent.mkdir(parents=True, exist_ok=True)
		output.write_text(encoded, encoding="utf-8", newline="\n")
	except OSError as error:
		console.print(f"Unable to write export file: {error}")
		raise typer.Exit(code=1) from error

	console.print(f"Exported workflow '{workflow_id}' to {output}.")


@app.command("import", epilog=help_text.WORKFLOW_IMPORT_EPILOG)
def import_workflow(
	destination_profile: Annotated[
		str, typer.Argument(help="Configured destination profile name.")
	],
	workflow_file: Annotated[
		Path, typer.Argument(help="Workflow JSON file to import.")
	],
) -> None:
	"""Import one workflow JSON payload into destination profile."""

	if not workflow_file.exists() or not workflow_file.is_file():
		console.print(f"Workflow file was not found: {workflow_file}")
		raise typer.Exit(code=1)

	client = _client_from_profile(destination_profile)

	try:
		payload = json.loads(workflow_file.read_text(encoding="utf-8"))
	except (OSError, json.JSONDecodeError) as error:
		console.print(f"Unable to read workflow file '{workflow_file}': {error}")
		raise typer.Exit(code=1) from error

	try:
		created = workflows.import_workflow(client, payload)
	except (N8NClientError, workflows.WorkflowServiceError) as error:
		console.print(f"Unable to import workflow from '{workflow_file}': {error}")
		raise typer.Exit(code=1) from error

	created_id = str(created.get("id", ""))
	created_name = str(created.get("name", ""))
	console.print(
		f"Imported workflow '{created_name}' to '{destination_profile}' (id: {created_id})."
	)


@app.command("migrate", epilog=help_text.WORKFLOW_MIGRATE_EPILOG)
def migrate_workflow(
	source: Annotated[
		str, typer.Option("--source", help="Configured source profile name.")
	],
	destination: Annotated[
		str, typer.Option("--destination", help="Configured destination profile name.")
	],
	workflow_id: Annotated[
		list[str],
		typer.Option(
			"--workflow-id",
			help=(
				"Source workflow ID to migrate; repeat this option to select multiple "
				"source workflows."
			),
		),
	] = [],
	all_workflows: Annotated[
		bool,
		typer.Option(
			"--all", help="Migrate all accessible unarchived source workflows."
		),
	] = False,
	map_credentials: Annotated[
		bool,
		typer.Option(
			"--map-credentials/--no-map-credentials",
			help="Map credential references to deterministic destination matches.",
		),
	] = True,
) -> None:
	"""Migrate selected workflows in-memory from source to destination."""

	if not workflow_id and not all_workflows:
		console.print("Provide one or more --workflow-id options, or use --all.")
		raise typer.Exit(code=1)

	source_client = _client_from_profile(source)
	destination_client = _client_from_profile(destination)

	selected_ids = list(dict.fromkeys(workflow_id))

	if all_workflows:
		try:
			source_items = source_client.list_workflows()
		except N8NClientError as error:
			console.print(f"Unable to list source workflows from '{source}': {error}")
			raise typer.Exit(code=1) from error

		selected_ids = list(
			dict.fromkeys(
				selected_ids
				+ _extract_ids(workflows.exclude_archived_workflows(source_items))
			)
		)

	if not selected_ids:
		console.print("No workflows selected for migration.")
		raise typer.Exit(code=1)

	migration_rendering.render_folder_warning(console)

	with MigrationProgress(console) as progress:
		results = workflows.migrate_workflows(
			source_client,
			destination_client,
			selected_ids,
			map_credentials=map_credentials,
			progress_callback=progress.update,
		)

	success_count = sum(1 for result in results if result.get("status") == "success")
	failed_count = len(results) - success_count

	console.print("Migration Results")
	console.print("Workflows")
	table = Table(title=f"Workflows ({source} -> {destination})")
	table.add_column("Source ID")
	table.add_column("Source Name")
	table.add_column("Destination ID")
	table.add_column("Status")
	table.add_column("Error")

	for result in results:
		table.add_row(
			str(result.get("source_workflow_id", "")),
			str(result.get("source_workflow_name", "")),
			str(result.get("destination_workflow_id", "")),
			str(result.get("status", "")),
			str(result.get("error_message", "")),
		)

	console.print(table)
	console.print(
		f"Migration complete: {success_count} succeeded, {failed_count} failed, {len(results)} total."
	)

	reference_results = [
		reference
		for result in results
		for reference in result.get("credential_reference_results", [])
	]
	if reference_results:
		console.print("Credentials")
		references = Table(title="Credential Mapping Results")
		references.add_column("Workflow ID")
		references.add_column("Workflow")
		references.add_column("Node")
		references.add_column("Type")
		references.add_column("Source")
		references.add_column("Destination")
		references.add_column("Status")
		for row in reference_results:
			references.add_row(
				row.workflow_id,
				row.workflow,
				row.node,
				row.credential_type,
				row.source,
				row.destination,
				row.status,
			)
		console.print(references)

	table_reference_results = [
		reference
		for result in results
		for reference in result.get("data_table_reference_results", [])
	]
	if table_reference_results:
		console.print("Data-Tables")
		migration_rendering.render_data_table_references(console, table_reference_results)

	workflow_reference_results = [
		reference
		for result in results
		for reference in result.get("workflow_reference_results", [])
	]
	if workflow_reference_results:
		migration_rendering.render_workflow_references(console, workflow_reference_results)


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


def _state_text(item: dict[str, object]) -> str:
	if "active" in item:
		return "true" if bool(item.get("active")) else "false"
	if "isPublished" in item:
		return "published" if bool(item.get("isPublished")) else "draft"
	return "unknown"

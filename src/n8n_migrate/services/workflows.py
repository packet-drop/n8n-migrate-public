from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable

from n8n_migrate.services import dependencies


class WorkflowServiceError(Exception):
	"""Base exception for workflow service failures."""


class WorkflowNormalizationError(WorkflowServiceError):
	"""Raised when workflow data cannot be normalized for import."""


class WorkflowImportSafetyError(WorkflowServiceError):
	"""Raised when imported workflow safety constraints are not met."""


def exclude_archived_workflows(
	items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
	"""Return workflows that have not been marked for archival."""

	return [item for item in items if not bool(item.get("isArchived"))]


def export_workflow(source_client: Any, workflow_id: str) -> dict[str, Any]:
	"""Export one workflow from a source instance."""

	if not workflow_id:
		raise WorkflowServiceError("Workflow ID is required for export.")

	workflow = source_client.get_workflow(workflow_id)
	if not isinstance(workflow, dict):
		raise WorkflowServiceError("Exported workflow payload must be an object.")

	return workflow


def normalize_workflow_for_import(workflow: dict[str, Any]) -> dict[str, Any]:
	"""Normalize source workflow payload for destination create endpoint."""

	if not isinstance(workflow, dict):
		raise WorkflowNormalizationError("Workflow payload must be an object.")

	allowed_keys = ("name", "nodes", "connections", "settings", "staticData", "pinData")
	normalized = {key: deepcopy(workflow[key]) for key in allowed_keys if key in workflow}

	if "name" not in normalized or not isinstance(normalized["name"], str):
		raise WorkflowNormalizationError("Workflow payload is missing required string field 'name'.")

	if "nodes" not in normalized or not isinstance(normalized["nodes"], list):
		raise WorkflowNormalizationError("Workflow payload is missing required list field 'nodes'.")

	if "connections" not in normalized or not isinstance(normalized["connections"], dict):
		raise WorkflowNormalizationError(
			"Workflow payload is missing required object field 'connections'."
		)

	settings = normalized.get("settings")
	if settings is None:
		normalized["settings"] = {}
	elif not isinstance(settings, dict):
		raise WorkflowNormalizationError("Workflow field 'settings' must be an object.")

	# Intentionally do not send active/published fields on create.
	# Phase 1 safety is enforced by validating the destination response state.
	return normalized


def import_workflow(destination_client: Any, workflow: dict[str, Any]) -> dict[str, Any]:
	"""Import one normalized workflow into destination instance."""

	normalized = normalize_workflow_for_import(workflow)

	try:
		created = destination_client.create_workflow(normalized)
	except Exception as error:
		message = str(error).lower()
		if "additional properties" not in message:
			raise

		# Some n8n variants are stricter about optional top-level fields.
		# Retry with the minimal create payload for compatibility.
		minimal_payload = _minimal_create_payload(normalized)
		try:
			created = destination_client.create_workflow(minimal_payload)
		except Exception as second_error:
			second_message = str(second_error).lower()
			if "settings" not in second_message or "additional properties" not in second_message:
				raise

			# Some cloud variants enforce a stricter settings schema.
			minimal_payload["settings"] = {}
			created = destination_client.create_workflow(minimal_payload)

	if not isinstance(created, dict):
		raise WorkflowServiceError("Created workflow response must be an object.")

	_assert_non_production_state(created)
	return created


def migrate_workflow(
	source_client: Any,
	destination_client: Any,
	workflow_id: str,
	*,
	credential_mappings: dict[str, dependencies.CredentialMapping] | None = None,
	destination_credentials: list[dict[str, Any]] | None = None,
	map_credentials: bool = True,
	data_table_mappings: dict[str, str] | None = None,
	selected_data_table_ids: set[str] | None = None,
	failed_data_table_ids: set[str] | None = None,
	workflow_mappings: dict[str, str] | None = None,
	selected_workflow_ids: set[str] | None = None,
	known_workflow_ids: set[str] | None = None,
	failed_workflow_ids: set[str] | None = None,
	cyclic_workflow_ids: set[str] | None = None,
	exported_workflow: dict[str, Any] | None = None,
) -> dict[str, Any]:
	"""Migrate one workflow in-memory from source to destination."""

	exported = exported_workflow or export_workflow(source_client, workflow_id)
	source_name = str(exported.get("name", workflow_id))

	rewritten, credential_results, data_table_results, workflow_results = (
		dependencies.rewrite_workflow_dependencies(
			exported,
			credential_mappings=credential_mappings,
			destination_credentials=destination_credentials,
			map_credentials=map_credentials,
			data_table_mappings=data_table_mappings,
			selected_data_table_ids=selected_data_table_ids,
			failed_data_table_ids=failed_data_table_ids,
			workflow_mappings=workflow_mappings,
			selected_workflow_ids=selected_workflow_ids,
			known_workflow_ids=known_workflow_ids,
			failed_workflow_ids=failed_workflow_ids,
			cyclic_workflow_ids=cyclic_workflow_ids,
		)
	)

	try:
		created = import_workflow(destination_client, rewritten)
	except Exception as error:
		return {
			"source_workflow_id": str(exported.get("id", workflow_id)),
			"source_workflow_name": source_name,
			"destination_workflow_id": "",
			"status": "failed",
			"error_message": (
				f"Migration failed for workflow '{workflow_id}': {error}"
			),
			"credential_reference_results": credential_results,
			"data_table_reference_results": data_table_results,
			"workflow_reference_results": workflow_results,
		}

	destination_workflow_id = _coerce_workflow_id(created)

	return {
		"source_workflow_id": str(exported.get("id", workflow_id)),
		"source_workflow_name": source_name,
		"destination_workflow_id": destination_workflow_id,
		"status": "success",
		"error_message": "",
		"credential_reference_results": credential_results,
		"data_table_reference_results": data_table_results,
		"workflow_reference_results": workflow_results,
	}


def migrate_workflows(
	source_client: Any,
	destination_client: Any,
	workflow_ids: list[str],
	*,
	credential_mappings: dict[str, dependencies.CredentialMapping] | None = None,
	destination_credentials: list[dict[str, Any]] | None = None,
	map_credentials: bool = True,
	data_table_mappings: dict[str, str] | None = None,
	selected_data_table_ids: set[str] | None = None,
	failed_data_table_ids: set[str] | None = None,
	progress_callback: Callable[[str, int, int], None] | None = None,
) -> list[dict[str, Any]]:
	"""Migrate many workflows, continuing after individual failures."""

	results: list[dict[str, Any]] = []
	if map_credentials and destination_credentials is None:
		try:
			listed = destination_client.list_credentials()
			destination_credentials = listed if isinstance(listed, list) else []
		except Exception:
			# Workflow creation remains useful; each reference will be reported unresolved.
			destination_credentials = []

	selected_ids = set(workflow_ids)
	exported: dict[str, dict[str, Any]] = {}
	failed_ids: set[str] = set()
	for workflow_id in workflow_ids:
		try:
			exported[workflow_id] = export_workflow(source_client, workflow_id)
		except Exception:
			failed_ids.add(workflow_id)
	known_ids = _known_workflow_ids(source_client, selected_ids)
	ordered_ids, cyclic_ids = _dependency_order(workflow_ids, exported)
	workflow_mappings: dict[str, str] = {}
	total = len(workflow_ids)
	for index, workflow_id in enumerate(ordered_ids, start=1):
		if progress_callback is not None:
			progress_callback(f"Migrating workflow {workflow_id}", index - 1, total)
		try:
			if workflow_id in failed_ids:
				raise WorkflowServiceError(f"Unable to export workflow '{workflow_id}'.")
			results.append(
				migrate_workflow(
					source_client,
					destination_client,
					workflow_id,
					credential_mappings=credential_mappings,
					destination_credentials=destination_credentials,
					map_credentials=map_credentials,
					data_table_mappings=data_table_mappings,
					selected_data_table_ids=selected_data_table_ids,
					failed_data_table_ids=failed_data_table_ids,
					workflow_mappings=workflow_mappings,
					selected_workflow_ids=selected_ids,
					known_workflow_ids=known_ids,
					failed_workflow_ids=failed_ids,
					cyclic_workflow_ids=cyclic_ids,
					exported_workflow=exported.get(workflow_id),
				)
			)
			if results[-1].get("status") == "success":
				workflow_mappings[workflow_id] = str(results[-1]["destination_workflow_id"])
			else:
				failed_ids.add(workflow_id)
		except Exception as error:
			results.append(
				{
					"source_workflow_id": workflow_id,
					"source_workflow_name": workflow_id,
					"destination_workflow_id": "",
					"status": "failed",
					"error_message": str(error),
					"credential_reference_results": [],
					"data_table_reference_results": [],
					"workflow_reference_results": [],
				}
			)
			failed_ids.add(workflow_id)

		if progress_callback is not None:
			progress_callback(f"Processed workflow {workflow_id}", index, total)

	return results


def _dependency_order(
	workflow_ids: list[str], exported: dict[str, dict[str, Any]]
) -> tuple[list[str], set[str]]:
	selected = set(workflow_ids)
	dependencies_by_id: dict[str, set[str]] = {}
	for workflow_id in workflow_ids:
		refs: set[str] = set()
		for node in exported.get(workflow_id, {}).get("nodes", []):
			if isinstance(node, dict):
				reference = dependencies.subworkflow_reference_id(node)
				if reference in selected:
					refs.add(reference)
		dependencies_by_id[workflow_id] = refs
	ordered: list[str] = []
	remaining = list(workflow_ids)
	while remaining:
		ready = [item for item in remaining if not (dependencies_by_id[item] - set(ordered))]
		if not ready:
			break
		for item in ready:
			ordered.append(item)
			remaining.remove(item)
	return ordered + remaining, set(remaining)


def _known_workflow_ids(source_client: Any, selected: set[str]) -> set[str]:
	try:
		items = source_client.list_workflows()
		return {str(item.get("id")) for item in items if isinstance(item, dict) and item.get("id")}
	except Exception:
		return selected


def _coerce_workflow_id(payload: dict[str, Any]) -> str:
	value = payload.get("id")
	if value is None:
		return ""
	return str(value)


def _assert_non_production_state(created: dict[str, Any]) -> None:
	"""Ensure imported workflow remains inactive/unpublished."""

	state_fields = {
		"active": created.get("active"),
		"isActive": created.get("isActive"),
		"published": created.get("published"),
		"isPublished": created.get("isPublished"),
	}

	present = {key: value for key, value in state_fields.items() if value is not None}
	if not present:
		raise WorkflowImportSafetyError(
			"Unable to verify imported workflow state from destination response."
		)

	for key, value in present.items():
		if bool(value):
			raise WorkflowImportSafetyError(
				f"Imported workflow must remain non-production, but '{key}' is true."
			)


def _minimal_create_payload(payload: dict[str, Any]) -> dict[str, Any]:
	"""Return the minimal payload shape accepted by workflow create endpoints."""

	return {
		"name": payload["name"],
		"nodes": payload["nodes"],
		"connections": payload["connections"],
		"settings": payload.get("settings", {}),
	}

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Literal

CredentialMappingMethod = Literal["recreated", "existing", "name-and-type"]


@dataclass(frozen=True)
class CredentialMapping:
    source_id: str
    destination_id: str
    source_name: str
    destination_name: str
    credential_type: str
    method: CredentialMappingMethod
    authorization_required: bool = False


@dataclass(frozen=True)
class CredentialReferenceResult:
    workflow_id: str
    workflow: str
    node: str
    credential_type: str
    source: str
    destination: str
    status: str
    outcome: str = ""
    method: str = ""
    reason: str = ""


@dataclass(frozen=True)
class DataTableReferenceResult:
    workflow: str
    node: str
    source_table: str
    destination_table: str
    status: str


@dataclass(frozen=True)
class WorkflowReferenceResult:
    workflow_id: str
    workflow: str
    node: str
    source_workflow_id: str
    destination_workflow_id: str
    status: str


def rewrite_workflow_dependencies(
    workflow: dict[str, Any],
    *,
    credential_mappings: dict[str, CredentialMapping] | None = None,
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
) -> tuple[
    dict[str, Any],
    list[CredentialReferenceResult],
    list[DataTableReferenceResult],
    list[WorkflowReferenceResult],
]:
    """Rewrite deterministic node dependencies and report every discovered reference."""

    rewritten = deepcopy(workflow)
    workflow_name = str(rewritten.get("name", rewritten.get("id", "")))
    workflow_id = str(rewritten.get("id", ""))
    credential_results: list[CredentialReferenceResult] = []
    table_results: list[DataTableReferenceResult] = []
    workflow_results: list[WorkflowReferenceResult] = []
    mappings = credential_mappings or {}
    destinations = destination_credentials or []
    table_map = data_table_mappings or {}
    workflow_map = workflow_mappings or {}

    nodes = rewritten.get("nodes")
    if not isinstance(nodes, list):
        return rewritten, credential_results, table_results, workflow_results

    for node in nodes:
        if not isinstance(node, dict):
            continue
        node_name = str(node.get("name", node.get("id", "")))
        credentials = node.get("credentials")
        if isinstance(credentials, dict):
            unresolved_types: list[str] = []
            for credential_type, reference in list(credentials.items()):
                if not isinstance(reference, dict):
                    continue
                source_id = str(reference.get("id", ""))
                source_name = str(reference.get("name", source_id))
                destination_name = ""
                resolution_method = ""
                if not map_credentials:
                    status = "mapping-disabled"
                    resolution_method = "disabled"
                else:
                    mapping = mappings.get(source_id)
                    if mapping is not None:
                        resolution_method = mapping.method
                        reference["id"] = mapping.destination_id
                        reference["name"] = mapping.destination_name
                        destination_name = mapping.destination_name
                        status = (
                            "authorization-required"
                            if mapping.authorization_required
                            else f"mapped-{mapping.method}"
                        )
                    else:
                        matches = _credential_matches(
                            destinations, source_name, str(credential_type)
                        )
                        if len(matches) == 1:
                            resolution_method = "name-and-type"
                            match = matches[0]
                            reference["id"] = str(match.get("id", ""))
                            reference["name"] = str(match.get("name", source_name))
                            destination_name = str(match.get("name", source_name))
                            status = "mapped-by-name-and-type"
                        elif len(matches) > 1:
                            status = "unresolved-ambiguous"
                            unresolved_types.append(str(credential_type))
                        else:
                            status = "unresolved-not-found"
                            unresolved_types.append(str(credential_type))
                outcome, reason = _credential_result_details(status)
                credential_results.append(
                    CredentialReferenceResult(
                        workflow_id=workflow_id,
                        workflow=workflow_name,
                        node=node_name,
                        credential_type=str(credential_type),
                        source=source_name,
                        destination=destination_name,
                        status=status,
                        outcome=outcome,
                        method=resolution_method,
                        reason=reason,
                    )
                )
            for credential_type in unresolved_types:
                credentials.pop(credential_type, None)
            if not credentials:
                node.pop("credentials", None)

        table_id, setter = _data_table_reference(node)
        if table_id is not None and setter is not None:
            destination_id = table_map.get(table_id, "")
            if destination_id:
                setter(destination_id)
                status = "mapped-migrated"
            elif failed_data_table_ids and table_id in failed_data_table_ids:
                status = "unresolved-migration-failed"
            elif selected_data_table_ids is not None and table_id not in selected_data_table_ids:
                status = "unresolved-not-selected"
            else:
                status = "unresolved-not-found"
            table_results.append(
                DataTableReferenceResult(
                    workflow=workflow_name,
                    node=node_name,
                    source_table=table_id,
                    destination_table=destination_id,
                    status=status,
                )
            )

        referenced_workflow_id, workflow_setter = _subworkflow_reference(node)
        if referenced_workflow_id is None or workflow_setter is None:
            continue
        destination_workflow_id = workflow_map.get(referenced_workflow_id, "")
        if destination_workflow_id:
            workflow_setter(destination_workflow_id)
            workflow_status = "mapped-migrated"
        elif cyclic_workflow_ids and referenced_workflow_id in cyclic_workflow_ids:
            workflow_status = "unresolved-cycle"
        elif failed_workflow_ids and referenced_workflow_id in failed_workflow_ids:
            workflow_status = "unresolved-migration-failed"
        elif selected_workflow_ids is not None and referenced_workflow_id not in selected_workflow_ids:
            workflow_status = (
                "unresolved-not-selected"
                if known_workflow_ids is None or referenced_workflow_id in known_workflow_ids
                else "unresolved-not-found"
            )
        else:
            workflow_status = "unresolved-not-found"
        workflow_results.append(
            WorkflowReferenceResult(
                workflow_id=workflow_id,
                workflow=workflow_name,
                node=node_name,
                source_workflow_id=referenced_workflow_id,
                destination_workflow_id=destination_workflow_id,
                status=workflow_status,
            )
        )

    return rewritten, credential_results, table_results, workflow_results


def _credential_matches(
    destinations: list[dict[str, Any]], source_name: str, credential_type: str
) -> list[dict[str, Any]]:
    return [
        item
        for item in destinations
        if str(item.get("name", "")) == source_name
        and str(item.get("type") or item.get("credentialType") or "") == credential_type
        and item.get("id") is not None
    ]


def _credential_result_details(status: str) -> tuple[str, str]:
    if status.startswith("mapped-"):
        return "mapped", ""
    if status.startswith("unresolved-"):
        return "unresolved", status.removeprefix("unresolved-")
    if status == "authorization-required":
        return "authorization-required", "manual-authorization-required"
    if status == "mapping-disabled":
        return "disabled", "operator-disabled"
    return status, ""


def _data_table_reference(node: dict[str, Any]):
    parameters = node.get("parameters")
    if not isinstance(parameters, dict) or "dataTableId" not in parameters:
        return None, None
    locator = parameters["dataTableId"]
    if isinstance(locator, str):
        return locator, lambda value: parameters.__setitem__("dataTableId", value)
    if isinstance(locator, dict):
        value = locator.get("value")
        if isinstance(value, str):
            return value, lambda new_value: locator.__setitem__("value", new_value)
    return None, None


def subworkflow_reference_id(node: dict[str, Any]) -> str | None:
    """Return the referenced workflow ID for an Execute Sub-workflow node."""

    value, _setter = _subworkflow_reference(node)
    return value


def _subworkflow_reference(node: dict[str, Any]):
    node_type = str(node.get("type", ""))
    if node_type not in ("n8n-nodes-base.executeWorkflow", "n8n-nodes-base.executeWorkflowTrigger"):
        return None, None
    if node_type.endswith("Trigger"):
        return None, None
    parameters = node.get("parameters")
    if not isinstance(parameters, dict) or "workflowId" not in parameters:
        return None, None
    locator = parameters["workflowId"]
    if isinstance(locator, str) and locator:
        return locator, lambda value: parameters.__setitem__("workflowId", value)
    if isinstance(locator, dict):
        value = locator.get("value")
        if isinstance(value, str) and value:
            return value, lambda new_value: locator.__setitem__("value", new_value)
    return None, None

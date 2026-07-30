from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal

from n8n_migrate.services import credentials, data_tables, dependencies, destination_nuke, workflows

AssetType = Literal["workflows", "data-tables"]


class MigrationServiceError(Exception):
    """Base exception for migration orchestration failures."""


class DestinationNukeFailedError(MigrationServiceError):
    """Raised when a confirmed nuke fails and migration must not start."""

    def __init__(self, result: destination_nuke.DestinationNukeResult):
        super().__init__("Destination nuke failed; migration was not started.")
        self.result = result


@dataclass(frozen=True)
class MigrationPlanItem:
    """One selected source asset to migrate."""

    id: str
    name: str


@dataclass(frozen=True)
class MigrationPlan:
    """A migration plan built before execution."""

    source_profile: str
    destination_profile: str
    asset_type: AssetType
    items: list[MigrationPlanItem]
    map_credentials: bool = True


@dataclass(frozen=True)
class CredentialPlanItem:
    credential: credentials.CredentialSummary
    action: Literal["recreate", "existing", "name-and-type", "unresolved"]
    destination_id: str = ""
    destination_name: str = ""


@dataclass(frozen=True)
class FullMigrationPlan:
    source_profile: str
    destination_profile: str
    credentials: list[CredentialPlanItem]
    data_tables: list[MigrationPlanItem]
    workflows: list[MigrationPlanItem]
    map_credentials: bool = True
    destination_project_id: str | None = None
    nuke_inventory: destination_nuke.DestinationInventory | None = None


@dataclass(frozen=True)
class FullMigrationResults:
    nuke: destination_nuke.DestinationNukeResult | None
    credentials: list[credentials.CredentialRecreationResult]
    data_tables: list[dict[str, Any]]
    workflows: list[dict[str, Any]]


def build_migration_plan(
    *,
    source_profile: str,
    destination_profile: str,
    asset_type: AssetType,
    items: list[MigrationPlanItem],
    map_credentials: bool = True,
) -> MigrationPlan:
    """Create a migration plan from selected assets."""

    if source_profile == destination_profile:
        raise MigrationServiceError("Source and destination profiles must be different.")

    if not items:
        raise MigrationServiceError("At least one asset must be selected for migration.")

    if asset_type not in ("workflows", "data-tables"):
        raise MigrationServiceError(f"Unsupported asset type: {asset_type}")

    return MigrationPlan(
        source_profile=source_profile,
        destination_profile=destination_profile,
        asset_type=asset_type,
        items=items,
        map_credentials=map_credentials,
    )


def build_workflow_migration_plan(
    source_profile: str,
    destination_profile: str,
    selected_workflows: list[MigrationPlanItem],
) -> MigrationPlan:
    """Create a workflow-specific migration plan."""

    return build_migration_plan(
        source_profile=source_profile,
        destination_profile=destination_profile,
        asset_type="workflows",
        items=selected_workflows,
    )


def build_full_migration_plan(
    *,
    source_profile: str,
    destination_profile: str,
    credential_items: list[CredentialPlanItem],
    data_table_items: list[MigrationPlanItem],
    workflow_items: list[MigrationPlanItem],
    map_credentials: bool = True,
    destination_project_id: str | None = None,
    nuke_inventory: destination_nuke.DestinationInventory | None = None,
) -> FullMigrationPlan:
    if source_profile == destination_profile:
        raise MigrationServiceError("Source and destination profiles must be different.")
    if not credential_items and not data_table_items and not workflow_items:
        raise MigrationServiceError("At least one asset must be selected for migration.")
    return FullMigrationPlan(
        source_profile=source_profile,
        destination_profile=destination_profile,
        credentials=credential_items,
        data_tables=data_table_items,
        workflows=workflow_items,
        map_credentials=map_credentials,
        destination_project_id=destination_project_id,
        nuke_inventory=nuke_inventory,
    )


def execute_full_migration_plan(
    plan: FullMigrationPlan,
    *,
    source_client: Any,
    destination_client: Any,
    credential_data_provider: Callable[[credentials.CredentialSummary], dict[str, Any]],
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> FullMigrationResults:
    """Execute a confirmed full plan in credential, Data Table, workflow order."""

    nuke_total = (
        len(plan.nuke_inventory.workflows)
        + len(plan.nuke_inventory.data_tables)
        + len(plan.nuke_inventory.credentials)
        if plan.nuke_inventory is not None
        else 0
    )
    total = nuke_total + len(plan.credentials) + len(plan.data_tables) + len(plan.workflows)
    completed = 0

    def report(message: str, local_completed: int = 0, local_total: int = 0) -> None:
        if progress_callback is not None:
            progress_callback(message, completed + local_completed, total)

    nuke_result: destination_nuke.DestinationNukeResult | None = None
    if plan.nuke_inventory is not None:
        nuke_result = destination_nuke.nuke_destination_with_progress(
            destination_client,
            plan.nuke_inventory,
            progress_callback=report,
        )
        if not nuke_result.succeeded:
            raise DestinationNukeFailedError(nuke_result)
        completed += nuke_total

    credential_results: list[credentials.CredentialRecreationResult] = []
    credential_mappings: dict[str, dependencies.CredentialMapping] = {}
    for item in plan.credentials:
        source_credential = item.credential
        report(f"Preparing credential {source_credential.name}")
        if item.action == "recreate":
            try:
                data = credential_data_provider(source_credential)
                result = credentials.recreate_credential(
                    destination_client,
                    source_credential,
                    data,
                    destination_project_id=plan.destination_project_id,
                )
            except Exception as error:
                result = credentials.CredentialRecreationResult(
                    source_id=source_credential.id,
                    source_name=source_credential.name,
                    credential_type=source_credential.type,
                    destination_id="",
                    status="failed",
                    error_message=str(error),
                )
            credential_results.append(result)
            if result.destination_id:
                credential_mappings[source_credential.id] = dependencies.CredentialMapping(
                    source_id=source_credential.id,
                    destination_id=result.destination_id,
                    source_name=source_credential.name,
                    destination_name=source_credential.name,
                    credential_type=source_credential.type,
                    method="recreated",
                    authorization_required=result.status == "authorization-required",
                )
            completed += 1
            report(f"Processed credential {source_credential.name}")
            continue

        if item.action in ("existing", "name-and-type"):
            status = (
                "mapped-existing"
                if item.action == "existing"
                else "mapped-by-name-and-type"
            )
            credential_results.append(
                credentials.CredentialRecreationResult(
                    source_id=source_credential.id,
                    source_name=source_credential.name,
                    credential_type=source_credential.type,
                    destination_id=item.destination_id,
                    status=status,
                )
            )
            credential_mappings[source_credential.id] = dependencies.CredentialMapping(
                source_id=source_credential.id,
                destination_id=item.destination_id,
                source_name=source_credential.name,
                destination_name=item.destination_name,
                credential_type=source_credential.type,
                method="existing" if item.action == "existing" else "name-and-type",
            )
            completed += 1
            report(f"Mapped credential {source_credential.name}")
            continue

        credential_results.append(
            credentials.CredentialRecreationResult(
                source_id=source_credential.id,
                source_name=source_credential.name,
                credential_type=source_credential.type,
                destination_id="",
                status="unresolved-not-found",
            )
        )
        completed += 1
        report(f"Processed credential {source_credential.name}")

    table_ids = [item.id for item in plan.data_tables]
    table_results = data_tables.migrate_data_tables(
        source_client,
        destination_client,
        table_ids,
        destination_project_id=plan.destination_project_id,
        progress_callback=report,
    ) if table_ids else []
    completed += len(table_ids)
    table_mappings = {
        str(row.get("source_data_table_id", "")): str(
            row.get("destination_data_table_id", "")
        )
        for row in table_results
        if row.get("status") == "success" and row.get("destination_data_table_id")
    }
    failed_table_ids = {
        str(row.get("source_data_table_id", ""))
        for row in table_results
        if row.get("status") != "success"
    }

    workflow_ids = [item.id for item in plan.workflows]
    destination_credentials: list[dict[str, Any]] = []
    if workflow_ids and plan.map_credentials:
        report("Loading destination credentials for workflow mapping")
        try:
            raw_destination_credentials = destination_client.list_credentials()
            if isinstance(raw_destination_credentials, list):
                destination_credentials = raw_destination_credentials
        except Exception:
            destination_credentials = []

    workflow_results = workflows.migrate_workflows(
        source_client,
        destination_client,
        workflow_ids,
        credential_mappings=credential_mappings,
        destination_credentials=destination_credentials,
        map_credentials=plan.map_credentials,
        data_table_mappings=table_mappings,
        selected_data_table_ids=set(table_ids),
        failed_data_table_ids=failed_table_ids,
        progress_callback=report,
    ) if workflow_ids else []
    completed += len(workflow_ids)

    if progress_callback is not None:
        progress_callback("Migration complete", completed, total)

    return FullMigrationResults(
        nuke=nuke_result,
        credentials=credential_results,
        data_tables=table_results,
        workflows=workflow_results,
    )


def execute_migration_plan(
    plan: MigrationPlan,
    *,
    source_client: Any,
    destination_client: Any,
    destination_project_id: str | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> list[dict[str, str]]:
    """Execute a migration plan and return normalized per-item results."""

    ids = [item.id for item in plan.items]

    if plan.asset_type == "workflows":
        raw_results = workflows.migrate_workflows(
            source_client,
            destination_client,
            ids,
            map_credentials=plan.map_credentials,
            progress_callback=progress_callback,
        )
        return [
            {
                "source_id": str(row.get("source_workflow_id", "")),
                "source_name": str(row.get("source_workflow_name", "")),
                "destination_id": str(row.get("destination_workflow_id", "")),
                "status": str(row.get("status", "failed")),
                "error_message": str(row.get("error_message", "")),
                "credential_reference_results": row.get(
                    "credential_reference_results", []
                ),
                "data_table_reference_results": row.get(
                    "data_table_reference_results", []
                ),
                "workflow_reference_results": row.get(
                    "workflow_reference_results", []
                ),
            }
            for row in raw_results
        ]

    raw_results = data_tables.migrate_data_tables(
        source_client,
        destination_client,
        ids,
        destination_project_id=destination_project_id,
        progress_callback=progress_callback,
    )
    return [
        {
            "source_id": str(row.get("source_data_table_id", "")),
            "source_name": str(row.get("source_data_table_name", "")),
            "destination_id": str(row.get("destination_data_table_id", "")),
            "status": str(row.get("status", "failed")),
            "error_message": str(row.get("error_message", "")),
            "source_row_count": row.get("source_row_count"),
            "destination_row_count": row.get("destination_row_count", 0),
        }
        for row in raw_results
    ]


def execute_workflow_migration_plan(
    plan: MigrationPlan,
    *,
    source_client: Any,
    destination_client: Any,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> list[dict[str, str]]:
    """Execute a workflow migration plan."""

    if plan.asset_type != "workflows":
        raise MigrationServiceError("Plan asset_type must be 'workflows'.")

    return execute_migration_plan(
        plan,
        source_client=source_client,
        destination_client=destination_client,
        progress_callback=progress_callback,
    )


def summarize_migration_results(results: list[dict[str, str]]) -> dict[str, int]:
    """Summarize migration outcomes."""

    total = len(results)
    succeeded = sum(1 for row in results if row.get("status") == "success")
    failed = total - succeeded
    return {
        "total": total,
        "succeeded": succeeded,
        "failed": failed,
    }

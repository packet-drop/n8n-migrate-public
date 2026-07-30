from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from n8n_migrate.n8n.client import N8NNotFoundError
from n8n_migrate.services import workflows


class DestinationNukeError(Exception):
    """Raised when destination inventory or nuke cannot complete safely."""


@dataclass(frozen=True)
class DestinationInventory:
    workflows: list[dict[str, Any]]
    data_tables: list[dict[str, Any]]
    credentials: list[dict[str, Any]]


@dataclass(frozen=True)
class NukeAssetResult:
    asset_type: str
    action: str
    attempted: int
    succeeded: int
    failed: int


@dataclass(frozen=True)
class DestinationNukeResult:
    assets: list[NukeAssetResult]
    errors: list[str]

    @property
    def succeeded(self) -> bool:
        return not self.errors and all(row.failed == 0 for row in self.assets)


def inventory_destination(client: Any) -> DestinationInventory:
    """Inventory all supported assets; any inaccessible category fails closed."""

    try:
        return DestinationInventory(
            workflows=workflows.exclude_archived_workflows(client.list_workflows()),
            data_tables=client.list_data_tables(),
            credentials=client.list_credentials(),
        )
    except Exception as error:
        raise DestinationNukeError(
            f"Unable to inventory all accessible supported destination assets: {error}"
        ) from error


def nuke_destination(client: Any, inventory: DestinationInventory) -> DestinationNukeResult:
    """Archive/delete the confirmed inventory in dependency-safe order."""

    return nuke_destination_with_progress(client, inventory)


def nuke_destination_with_progress(
    client: Any,
    inventory: DestinationInventory,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> DestinationNukeResult:
    """Execute destination nuke with optional per-asset progress updates."""

    rows: list[NukeAssetResult] = []
    errors: list[str] = []
    operations: list[tuple[str, str, list[dict[str, Any]], Callable[[str], Any]]] = [
        ("Workflows", "archive", inventory.workflows, client.archive_workflow),
        ("Data-Tables", "delete", inventory.data_tables, client.delete_data_table),
        ("Credentials", "delete", inventory.credentials, client.delete_credential),
    ]
    total = sum(len(items) for _, _, items, _ in operations)
    completed = 0
    for asset_type, action, items, operation in operations:
        succeeded = 0
        failed = 0
        for item in items:
            asset_id = str(item.get("id", ""))
            if progress_callback is not None:
                progress_callback(
                    f"{action.title()} {asset_type} {asset_id}", completed, total
                )
            if not asset_id:
                failed += 1
                errors.append(f"{asset_type}: inventory item is missing an ID.")
                completed += 1
                if progress_callback is not None:
                    progress_callback(
                        f"Processed {asset_type} inventory item", completed, total
                    )
                continue
            try:
                operation(asset_id)
                succeeded += 1
            except Exception as error:
                if isinstance(error, N8NNotFoundError) or (
                    asset_type == "Workflows"
                    and "already archived" in str(error).lower()
                ):
                    succeeded += 1
                else:
                    failed += 1
                    errors.append(f"{asset_type} '{asset_id}': {error}")
            completed += 1
            if progress_callback is not None:
                progress_callback(
                    f"Processed {asset_type} {asset_id}", completed, total
                )
        rows.append(
            NukeAssetResult(
                asset_type=asset_type,
                action=action,
                attempted=len(items),
                succeeded=succeeded,
                failed=failed,
            )
        )
    return DestinationNukeResult(assets=rows, errors=errors)

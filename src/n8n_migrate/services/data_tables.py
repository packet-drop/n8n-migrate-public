from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable


class DataTableServiceError(Exception):
    """Base exception for data table service failures."""


class DataTableNormalizationError(DataTableServiceError):
    """Raised when Data Table data cannot be normalized for import."""


class DataTablePartialImportError(DataTableServiceError):
    """Raised after a destination table exists but a later row batch fails."""

    def __init__(self, message: str, *, created: dict[str, Any], copied_rows: int):
        super().__init__(message)
        self.created = created
        self.copied_rows = copied_rows


def export_data_table(source_client: Any, table_id: str) -> dict[str, Any]:
    """Export one Data Table from a source instance."""

    if not table_id:
        raise DataTableServiceError("Data Table ID is required for export.")

    table = source_client.get_data_table(table_id)
    if not isinstance(table, dict):
        raise DataTableServiceError("Exported Data Table payload must be an object.")

    rows = source_client.list_data_table_rows(table_id)
    if not isinstance(rows, list):
        raise DataTableServiceError("Exported Data Table rows payload must be a list.")

    exported = deepcopy(table)
    exported["rows"] = rows

    return exported


def normalize_data_table_for_import(
    data_table: dict[str, Any], *, destination_project_id: str | None = None
) -> dict[str, Any]:
    """Normalize source Data Table payload for destination create endpoint."""

    if not isinstance(data_table, dict):
        raise DataTableNormalizationError("Data Table payload must be an object.")

    normalized: dict[str, Any] = {}

    name = data_table.get("name")
    if not isinstance(name, str) or not name.strip():
        raise DataTableNormalizationError(
            "Data Table payload is missing required string field 'name'."
        )
    normalized["name"] = name

    columns = data_table.get("columns")
    if not isinstance(columns, list):
        raise DataTableNormalizationError(
            "Data Table payload is missing required list field 'columns'."
        )
    normalized["columns"] = _normalize_columns(columns)

    if destination_project_id:
        normalized["projectId"] = destination_project_id

    return normalized


def import_data_table(
    destination_client: Any,
    data_table: dict[str, Any],
    *,
    destination_project_id: str | None = None,
) -> dict[str, Any]:
    """Import one normalized Data Table into destination instance."""

    normalized = normalize_data_table_for_import(
        data_table, destination_project_id=destination_project_id
    )
    created = destination_client.create_data_table(normalized)

    if not isinstance(created, dict):
        raise DataTableServiceError("Created Data Table response must be an object.")

    destination_table_id = _coerce_data_table_id(created)
    if not destination_table_id:
        raise DataTableServiceError("Created Data Table response is missing an ID.")

    row_values = _normalize_rows_for_insert(data_table, normalized["columns"])
    if row_values:
        total_inserted = 0
        for batch in _chunk_rows(row_values, size=200):
            try:
                inserted = destination_client.insert_data_table_rows(destination_table_id, batch)
                total_inserted += inserted
            except Exception as error:
                partial = deepcopy(created)
                partial["migratedRowCount"] = total_inserted
                raise DataTablePartialImportError(
                    f"Row copy failed after {total_inserted} rows: {error}",
                    created=partial,
                    copied_rows=total_inserted,
                ) from error

        created = deepcopy(created)
        created["migratedRowCount"] = total_inserted

    return created


def migrate_data_table(
    source_client: Any,
    destination_client: Any,
    table_id: str,
    *,
    destination_project_id: str | None = None,
) -> dict[str, Any]:
    """Migrate one Data Table in-memory from source to destination."""

    exported = export_data_table(source_client, table_id)
    source_name = str(exported.get("name", table_id))

    try:
        created = import_data_table(
            destination_client,
            exported,
            destination_project_id=destination_project_id,
        )
    except DataTablePartialImportError as error:
        source_rows = exported.get("rows")
        return {
            "source_data_table_id": str(exported.get("id", table_id)),
            "source_data_table_name": source_name,
            "destination_data_table_id": _coerce_data_table_id(error.created),
            "source_row_count": len(source_rows) if isinstance(source_rows, list) else 0,
            "destination_row_count": error.copied_rows,
            "status": "failed",
            "error_message": str(error),
        }
    except DataTableServiceError:
        raise
    except Exception as error:  # pragma: no cover - defensive boundary
        raise DataTableServiceError(
            f"Migration failed for data table '{table_id}': {error}"
        ) from error

    destination_table_id = _coerce_data_table_id(created)
    source_rows = exported.get("rows")
    source_row_count = len(source_rows) if isinstance(source_rows, list) else 0
    migrated_row_count = created.get("migratedRowCount")
    destination_row_count = (
        migrated_row_count if isinstance(migrated_row_count, int) else source_row_count
    )

    return {
        "source_data_table_id": str(exported.get("id", table_id)),
        "source_data_table_name": source_name,
        "destination_data_table_id": destination_table_id,
        "source_row_count": source_row_count,
        "destination_row_count": destination_row_count,
        "status": "success",
        "error_message": "",
    }


def migrate_data_tables(
    source_client: Any,
    destination_client: Any,
    table_ids: list[str],
    *,
    destination_project_id: str | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> list[dict[str, Any]]:
    """Migrate many Data Tables, continuing after individual failures."""

    results: list[dict[str, Any]] = []

    total = len(table_ids)
    for index, table_id in enumerate(table_ids, start=1):
        if progress_callback is not None:
            progress_callback(f"Migrating Data Table {table_id}", index - 1, total)
        try:
            results.append(
                migrate_data_table(
                    source_client,
                    destination_client,
                    table_id,
                    destination_project_id=destination_project_id,
                )
            )
        except Exception as error:
            results.append(
                {
                    "source_data_table_id": table_id,
                    "source_data_table_name": table_id,
                    "destination_data_table_id": "",
                    "source_row_count": None,
                    "destination_row_count": 0,
                    "status": "failed",
                    "error_message": str(error),
                }
            )

        if progress_callback is not None:
            progress_callback(f"Processed Data Table {table_id}", index, total)

    return results


def _coerce_data_table_id(payload: dict[str, Any]) -> str:
    value = payload.get("id")
    if value is None:
        return ""
    return str(value)


def _normalize_columns(columns: list[Any]) -> list[dict[str, str]]:
    sortable: list[tuple[int, dict[str, Any]]] = []

    for position, column in enumerate(columns):
        if not isinstance(column, dict):
            raise DataTableNormalizationError("Each Data Table column must be an object.")

        raw_index = column.get("index")
        index = raw_index if isinstance(raw_index, int) else position
        sortable.append((index, column))

    sortable.sort(key=lambda item: item[0])

    normalized_columns: list[dict[str, str]] = []
    seen_names: set[str] = set()

    for _, column in sortable:
        name = column.get("name")
        column_type = column.get("type")

        if not isinstance(name, str) or not name.strip():
            raise DataTableNormalizationError("Each Data Table column requires a name.")
        if not isinstance(column_type, str) or not column_type.strip():
            raise DataTableNormalizationError(
                f"Data Table column '{name}' is missing required field 'type'."
            )

        if name in seen_names:
            raise DataTableNormalizationError(f"Duplicate Data Table column name: '{name}'.")

        seen_names.add(name)
        normalized_columns.append({"name": name, "type": column_type})

    return normalized_columns


def _normalize_rows_for_insert(
    data_table: dict[str, Any],
    columns: list[dict[str, str]],
) -> list[dict[str, Any]]:
    rows = data_table.get("rows")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise DataTableNormalizationError("Data Table field 'rows' must be a list.")

    column_names = [column["name"] for column in columns]
    normalized_rows: list[dict[str, Any]] = []

    for row in rows:
        if not isinstance(row, dict):
            raise DataTableNormalizationError("Each Data Table row must be an object.")

        normalized_row = {name: row.get(name) for name in column_names}
        normalized_rows.append(normalized_row)

    return normalized_rows


def _chunk_rows(rows: list[dict[str, Any]], *, size: int) -> list[list[dict[str, Any]]]:
    return [rows[index : index + size] for index in range(0, len(rows), size)]

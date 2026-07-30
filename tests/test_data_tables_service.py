from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from n8n_migrate.services import data_tables


class DataTableServiceTests(unittest.TestCase):
    def test_normalize_builds_create_payload_allowlist(self) -> None:
        source = {
            "id": "123",
            "name": "Leads",
            "columns": [{"name": "email", "type": "string"}],
            "createdAt": "2026-01-01",
            "updatedAt": "2026-01-02",
            "projectId": "source-project",
            "meta": {"foo": "bar"},
        }

        normalized = data_tables.normalize_data_table_for_import(
            source,
            destination_project_id="dest-project",
        )

        self.assertEqual({"name", "columns", "projectId"}, set(normalized.keys()))
        self.assertEqual("Leads", normalized["name"])
        self.assertEqual("dest-project", normalized["projectId"])
        self.assertNotIn("id", normalized)
        self.assertNotIn("createdAt", normalized)

    def test_normalize_sorts_columns_by_index(self) -> None:
        source = {
            "name": "Leads",
            "columns": [
                {"name": "third", "type": "string", "index": 2},
                {"name": "first", "type": "string", "index": 0},
                {"name": "second", "type": "string", "index": 1},
            ],
        }

        normalized = data_tables.normalize_data_table_for_import(source)

        self.assertEqual(
            ["first", "second", "third"],
            [column["name"] for column in normalized["columns"]],
        )

    def test_normalize_requires_required_fields(self) -> None:
        with self.assertRaises(data_tables.DataTableNormalizationError):
            data_tables.normalize_data_table_for_import({"name": "Leads"})

    def test_import_data_table_raises_for_non_object_response(self) -> None:
        destination = MagicMock()
        destination.create_data_table.return_value = []

        with self.assertRaises(data_tables.DataTableServiceError):
            data_tables.import_data_table(
                destination,
                {"name": "Leads", "columns": []},
            )

    def test_migrate_data_table_returns_structured_success_result(self) -> None:
        source = MagicMock()
        source.get_data_table.return_value = {
            "id": "src-1",
            "name": "Leads",
            "columns": [],
            "rows": [],
        }
        source.list_data_table_rows.return_value = []

        destination = MagicMock()
        destination.create_data_table.return_value = {
            "id": "dest-1",
            "name": "Leads",
        }
        destination.insert_data_table_rows.return_value = 0

        result = data_tables.migrate_data_table(source, destination, "src-1")

        self.assertEqual("success", result["status"])
        self.assertEqual("src-1", result["source_data_table_id"])
        self.assertEqual("Leads", result["source_data_table_name"])
        self.assertEqual("dest-1", result["destination_data_table_id"])
        self.assertEqual(0, result["source_row_count"])
        self.assertEqual(0, result["destination_row_count"])

    def test_import_data_table_migrates_rows_without_metadata(self) -> None:
        destination = MagicMock()
        destination.create_data_table.return_value = {"id": "dest-1", "name": "Leads"}
        destination.insert_data_table_rows.return_value = 2

        payload = {
            "name": "Leads",
            "columns": [
                {"name": "run_id", "type": "string", "index": 0},
                {"name": "response", "type": "string", "index": 1},
            ],
            "rows": [
                {
                    "run_id": "r1",
                    "response": "ok",
                    "id": 1,
                    "createdAt": "2026-01-01",
                    "updatedAt": "2026-01-01",
                },
                {
                    "run_id": "r2",
                    "response": "ok2",
                    "id": 2,
                    "createdAt": "2026-01-02",
                    "updatedAt": "2026-01-02",
                },
            ],
        }

        created = data_tables.import_data_table(destination, payload)

        self.assertEqual("dest-1", created["id"])
        self.assertEqual(2, created["migratedRowCount"])
        rows_payload = destination.insert_data_table_rows.call_args.args[1]
        self.assertEqual(
            [
                {"run_id": "r1", "response": "ok"},
                {"run_id": "r2", "response": "ok2"},
            ],
            rows_payload,
        )

    def test_migrate_data_table_includes_row_counts(self) -> None:
        source = MagicMock()
        source.get_data_table.return_value = {
            "id": "src-1",
            "name": "Leads",
            "columns": [{"name": "run_id", "type": "string", "index": 0}],
        }
        source.list_data_table_rows.return_value = [{"run_id": "r1"}, {"run_id": "r2"}]

        destination = MagicMock()
        destination.create_data_table.return_value = {"id": "dest-1", "name": "Leads"}
        destination.insert_data_table_rows.return_value = 2

        result = data_tables.migrate_data_table(source, destination, "src-1")

        self.assertEqual(2, result["source_row_count"])
        self.assertEqual(2, result["destination_row_count"])

    def test_migrate_data_tables_continues_after_failure(self) -> None:
        source = MagicMock()

        def get_data_table_side_effect(table_id: str):
            if table_id == "bad":
                raise RuntimeError("boom")
            return {
                "id": table_id,
                "name": table_id,
                "columns": [],
                "rows": [],
            }

        source.get_data_table.side_effect = get_data_table_side_effect
        source.list_data_table_rows.return_value = []

        destination = MagicMock()
        destination.create_data_table.return_value = {"id": "dest"}
        destination.insert_data_table_rows.return_value = 0

        progress: list[tuple[str, int, int]] = []
        results = data_tables.migrate_data_tables(
            source,
            destination,
            ["a", "bad", "c"],
            progress_callback=lambda message, completed, total: progress.append(
                (message, completed, total)
            ),
        )

        self.assertEqual(3, len(results))
        self.assertEqual("success", results[0]["status"])
        self.assertEqual("failed", results[1]["status"])
        self.assertEqual("success", results[2]["status"])
        self.assertEqual(("Migrating Data Table a", 0, 3), progress[0])
        self.assertEqual(("Processed Data Table c", 3, 3), progress[-1])

    def test_partial_row_failure_preserves_copied_count(self) -> None:
        source = MagicMock()
        source.get_data_table.return_value = {
            "id": "src-1",
            "name": "Many Rows",
            "columns": [{"name": "value", "type": "string"}],
        }
        source.list_data_table_rows.return_value = [
            {"value": str(index)} for index in range(201)
        ]
        destination = MagicMock()
        destination.create_data_table.return_value = {"id": "dest-1"}
        destination.insert_data_table_rows.side_effect = [200, RuntimeError("batch failed")]

        result = data_tables.migrate_data_table(source, destination, "src-1")

        self.assertEqual("failed", result["status"])
        self.assertEqual(201, result["source_row_count"])
        self.assertEqual(200, result["destination_row_count"])
        self.assertEqual("dest-1", result["destination_data_table_id"])


if __name__ == "__main__":
    unittest.main()

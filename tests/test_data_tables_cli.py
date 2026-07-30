from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from n8n_migrate.cli import app


class DataTablesCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("n8n_migrate.commands.data_tables._client_from_profile")
    def test_data_tables_export_refuses_overwrite(self, _mock_client_from_profile) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "table.json"
            output.write_text("{}", encoding="utf-8")

            result = self.runner.invoke(
                app,
                ["data-tables", "export", "cloud", "dt-1", "--output", str(output)],
            )

        self.assertEqual(1, result.exit_code)
        self.assertIn("Output file already exists", result.stdout)

    @patch("n8n_migrate.commands.data_tables.data_tables.export_data_table")
    @patch("n8n_migrate.commands.data_tables._client_from_profile")
    def test_data_tables_export_writes_pretty_json_with_newline(
        self, mock_client_from_profile, mock_export
    ) -> None:
        mock_client_from_profile.return_value = MagicMock()
        mock_export.return_value = {"id": "dt-1", "name": "Leads", "columns": []}

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "table.json"
            result = self.runner.invoke(
                app,
                ["data-tables", "export", "cloud", "dt-1", "--output", str(output)],
            )

            content = output.read_text(encoding="utf-8")

        self.assertEqual(0, result.exit_code)
        self.assertTrue(content.endswith("\n"))
        self.assertEqual({"id": "dt-1", "name": "Leads", "columns": []}, json.loads(content))
        self.assertIn("Exported data table", result.stdout)

    @patch("n8n_migrate.commands.data_tables.data_tables.import_data_table")
    @patch("n8n_migrate.commands.data_tables._client_from_profile")
    def test_data_tables_import_reads_file_and_calls_service(
        self, mock_client_from_profile, mock_import
    ) -> None:
        mock_client_from_profile.return_value = MagicMock()
        mock_import.return_value = {"id": "dest-1", "name": "Leads"}

        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / "table.json"
            file_path.write_text('{"name": "Leads", "columns": []}\n', encoding="utf-8")

            result = self.runner.invoke(
                app,
                ["data-tables", "import", "railway", str(file_path), "--project-id", "proj-1"],
            )

        self.assertEqual(0, result.exit_code)
        self.assertIn("Imported data table", result.stdout)
        mock_import.assert_called_once()

    @patch("n8n_migrate.commands.data_tables.data_tables.migrate_data_tables")
    @patch("n8n_migrate.commands.data_tables._client_from_profile")
    def test_data_tables_migrate_multiple_ids(
        self, mock_client_from_profile, mock_migrate_data_tables
    ) -> None:
        mock_client_from_profile.side_effect = [MagicMock(), MagicMock()]
        mock_migrate_data_tables.return_value = [
            {
                "source_data_table_id": "a",
                "source_data_table_name": "A",
                "destination_data_table_id": "da",
                "source_row_count": 2,
                "destination_row_count": 2,
                "status": "success",
                "error_message": "",
            },
            {
                "source_data_table_id": "b",
                "source_data_table_name": "B",
                "destination_data_table_id": "",
                "source_row_count": 4,
                "destination_row_count": 0,
                "status": "failed",
                "error_message": "boom",
            },
        ]

        result = self.runner.invoke(
            app,
            [
                "data-tables",
                "migrate",
                "--source",
                "cloud",
                "--destination",
                "railway",
                "--table-id",
                "a",
                "--table-id",
                "b",
            ],
        )

        self.assertEqual(0, result.exit_code)
        self.assertIn("Migration complete:", result.stdout)
        self.assertIn("succeeded", result.stdout)
        self.assertIn("failed", result.stdout)
        self.assertIn("total", result.stdout)

    def test_data_tables_migrate_requires_selection(self) -> None:
        result = self.runner.invoke(
            app,
            ["data-tables", "migrate", "--source", "cloud", "--destination", "railway"],
        )

        self.assertEqual(1, result.exit_code)
        self.assertIn("Provide one or more --table-id options, or use --all", result.stdout)


if __name__ == "__main__":
    unittest.main()

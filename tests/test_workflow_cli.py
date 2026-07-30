from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from n8n_migrate.cli import app


class WorkflowCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("n8n_migrate.commands.workflow._client_from_profile")
    def test_workflow_export_refuses_overwrite(self, _mock_client_from_profile) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "flow.json"
            output.write_text("{}", encoding="utf-8")

            result = self.runner.invoke(
                app,
                ["workflows", "export", "cloud", "abc123", "--output", str(output)],
            )

        self.assertEqual(1, result.exit_code)
        self.assertIn("Output file already exists", result.stdout)

    @patch("n8n_migrate.commands.workflow.workflows.export_workflow")
    @patch("n8n_migrate.commands.workflow._client_from_profile")
    def test_workflow_export_writes_pretty_json_with_newline(
        self, mock_client_from_profile, mock_export
    ) -> None:
        mock_client_from_profile.return_value = MagicMock()
        mock_export.return_value = {"id": "a", "name": "Flow"}

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "flow.json"
            result = self.runner.invoke(
                app,
                ["workflows", "export", "cloud", "abc123", "--output", str(output)],
            )

            content = output.read_text(encoding="utf-8")

        self.assertEqual(0, result.exit_code)
        self.assertTrue(content.endswith("\n"))
        self.assertEqual({"id": "a", "name": "Flow"}, json.loads(content))
        self.assertIn("Exported workflow", result.stdout)

    @patch("n8n_migrate.commands.workflow.workflows.import_workflow")
    @patch("n8n_migrate.commands.workflow._client_from_profile")
    def test_workflow_import_reads_file_and_calls_service(
        self, mock_client_from_profile, mock_import
    ) -> None:
        mock_client_from_profile.return_value = MagicMock()
        mock_import.return_value = {"id": "dest-1", "name": "Flow", "active": False}

        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / "flow.json"
            file_path.write_text('{"name": "Flow", "nodes": []}\n', encoding="utf-8")

            result = self.runner.invoke(
                app,
                ["workflows", "import", "railway", str(file_path)],
            )

        self.assertEqual(0, result.exit_code)
        self.assertIn("Imported workflow", result.stdout)
        mock_import.assert_called_once()

    @patch("n8n_migrate.commands.workflow.workflows.migrate_workflows")
    @patch("n8n_migrate.commands.workflow._client_from_profile")
    def test_workflow_migrate_multiple_ids(
        self, mock_client_from_profile, mock_migrate_workflows
    ) -> None:
        mock_client_from_profile.side_effect = [MagicMock(), MagicMock()]
        mock_migrate_workflows.return_value = [
            {
                "source_workflow_id": "a",
                "source_workflow_name": "A",
                "destination_workflow_id": "da",
                "status": "success",
                "error_message": "",
            },
            {
                "source_workflow_id": "b",
                "source_workflow_name": "B",
                "destination_workflow_id": "",
                "status": "failed",
                "error_message": "boom",
            },
        ]

        result = self.runner.invoke(
            app,
            [
                "workflows",
                "migrate",
                "--source",
                "cloud",
                "--destination",
                "railway",
                "--workflow-id",
                "a",
                "--workflow-id",
                "b",
            ],
        )

        self.assertEqual(0, result.exit_code)
        self.assertIn("Migration complete:", result.stdout)
        self.assertIn("succeeded", result.stdout)
        self.assertIn("failed", result.stdout)
        self.assertIn("total", result.stdout)

    def test_workflow_migrate_requires_selection(self) -> None:
        result = self.runner.invoke(
            app,
            ["workflows", "migrate", "--source", "cloud", "--destination", "railway"],
        )

        self.assertEqual(1, result.exit_code)
        self.assertIn("Provide one or more --workflow-id options, or use --all", result.stdout)


if __name__ == "__main__":
    unittest.main()

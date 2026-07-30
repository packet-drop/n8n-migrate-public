from __future__ import annotations

import re
import unittest
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from n8n_migrate import config
from n8n_migrate.cli import app
from n8n_migrate.services import migration


ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")


def _strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


class MigrationCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("n8n_migrate.commands.migration.migration.summarize_migration_results")
    @patch("n8n_migrate.commands.migration.migration.execute_migration_plan")
    @patch("n8n_migrate.commands.migration.migration.build_migration_plan")
    @patch("n8n_migrate.commands.migration._client_from_profile")
    @patch("n8n_migrate.commands.migration.config.load_profiles")
    def test_migration_start_workflows_happy_path(
        self,
        mock_load_profiles,
        mock_client_from_profile,
        mock_build_plan,
        mock_execute,
        mock_summarize,
    ) -> None:
        mock_load_profiles.return_value = {
            "cloud": config.Profile(
                name="cloud",
                url="https://cloud.example",
                api_key_secret="n8n-migrate/cloud/api-key",
            ),
            "railway": config.Profile(
                name="railway",
                url="https://railway.example",
                api_key_secret="n8n-migrate/railway/api-key",
            ),
        }

        source_client = MagicMock()
        source_client.list_workflows.return_value = [
            {"id": "w1", "name": "Flow A"},
            {"id": "w2", "name": "Flow B"},
        ]
        destination_client = MagicMock()
        mock_client_from_profile.side_effect = [source_client, destination_client]

        plan = migration.MigrationPlan(
            source_profile="cloud",
            destination_profile="railway",
            asset_type="workflows",
            items=[migration.MigrationPlanItem(id="w1", name="Flow A")],
        )
        mock_build_plan.return_value = plan
        mock_execute.return_value = [
            {
                "source_id": "w1",
                "source_name": "Flow A",
                "destination_id": "dw1",
                "status": "success",
                "error_message": "",
            }
        ]
        mock_summarize.return_value = {"total": 1, "succeeded": 1, "failed": 0}

        result = self.runner.invoke(
            app,
            ["migration", "start"],
            input="1\n2\nworkflows\ny\ny\ny\n",
        )
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(0, result.exit_code)
        self.assertIn("Migration summary: 1 succeeded, 0 failed, 1 total.", stdout)
        self.assertIn("Warning: credential secrets are not copied", stdout)
        self.assertRegex(
            stdout,
            r"Enter source profile number or action[^\n]*\n\nSelect destination profile:",
        )
        source_client.test_connection.assert_called_once()
        destination_client.test_connection.assert_called_once()

    @patch("n8n_migrate.commands.migration._client_from_profile")
    @patch("n8n_migrate.commands.migration.config.load_profiles")
    def test_migration_start_cancelled_before_execution(
        self,
        mock_load_profiles,
        mock_client_from_profile,
    ) -> None:
        mock_load_profiles.return_value = {
            "cloud": config.Profile(
                name="cloud",
                url="https://cloud.example",
                api_key_secret="n8n-migrate/cloud/api-key",
            ),
            "railway": config.Profile(
                name="railway",
                url="https://railway.example",
                api_key_secret="n8n-migrate/railway/api-key",
            ),
        }

        source_client = MagicMock()
        source_client.list_workflows.return_value = [{"id": "w1", "name": "Flow A"}]
        destination_client = MagicMock()
        mock_client_from_profile.side_effect = [source_client, destination_client]

        result = self.runner.invoke(
            app,
            ["migration", "start"],
            input="1\n2\nworkflows\ny\ny\nn\n",
        )
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(1, result.exit_code)
        self.assertIn("Cancelled.", stdout)

    @patch("n8n_migrate.commands.migration._client_from_profile")
    @patch("n8n_migrate.commands.migration.config.load_profiles")
    def test_migration_start_excludes_archived_workflows(
        self, mock_load_profiles, mock_client_from_profile
    ) -> None:
        mock_load_profiles.return_value = {
            "cloud": config.Profile("cloud", "https://cloud.example", "source-key"),
            "railway": config.Profile("railway", "https://railway.example", "dest-key"),
        }
        source = MagicMock()
        source.list_workflows.return_value = [
            {"id": "current", "name": "Current Flow", "isArchived": False},
            {"id": "archived", "name": "Archived Flow", "isArchived": True},
        ]
        destination = MagicMock()
        mock_client_from_profile.side_effect = [source, destination]

        result = self.runner.invoke(
            app,
            ["migration", "start"],
            input="1\n2\nworkflows\ny\ny\nn\n",
        )
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(1, result.exit_code)
        self.assertIn("Current Flow", stdout)
        self.assertNotIn("Archived Flow", stdout)

    @patch("n8n_migrate.commands.migration._client_from_profile")
    @patch("n8n_migrate.commands.migration.config.load_profiles")
    def test_full_migration_runs_tables_before_workflows_and_renders_sections(
        self, mock_load_profiles, mock_client_from_profile
    ) -> None:
        mock_load_profiles.return_value = {
            "cloud": config.Profile("cloud", "https://cloud.example", "source-key"),
            "railway": config.Profile("railway", "https://railway.example", "dest-key"),
        }
        calls: list[str] = []
        source = MagicMock()
        source.list_credentials.return_value = []
        source.list_data_tables.return_value = [{"id": "t1", "name": "Table"}]
        source.list_workflows.return_value = [{"id": "w1", "name": "Flow"}]
        source.get_data_table.return_value = {
            "id": "t1", "name": "Table", "columns": []
        }
        source.list_data_table_rows.return_value = []
        source.get_workflow.return_value = {
            "id": "w1", "name": "Flow", "nodes": [], "connections": {}
        }
        destination = MagicMock()
        destination.list_credentials.return_value = []
        destination.create_data_table.side_effect = lambda _payload: (
            calls.append("data-table") or {"id": "dt1", "name": "Table"}
        )
        destination.create_workflow.side_effect = lambda _payload: (
            calls.append("workflow") or {"id": "dw1", "name": "Flow", "active": False}
        )
        mock_client_from_profile.side_effect = [source, destination]

        result = self.runner.invoke(
            app,
            ["migration", "start"],
            input="1\n2\nfull\nn\ny\ny\ny\n\ny\n",
        )
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(0, result.exit_code, result.exception)
        self.assertEqual(["data-table", "workflow"], calls)
        self.assertIn("Migration Results", stdout)
        self.assertIn("Data-Tables", stdout)
        self.assertIn("Workflows", stdout)


if __name__ == "__main__":
    unittest.main()

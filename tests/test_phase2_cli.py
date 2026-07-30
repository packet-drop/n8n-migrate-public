from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from n8n_migrate import config
from n8n_migrate.cli import app
from n8n_migrate.commands import credentials as credentials_command
from n8n_migrate.commands import migration_rendering
from n8n_migrate.services import credentials, dependencies, destination_nuke, migration


class Phase2CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("n8n_migrate.commands.credentials.spaced_prompt", return_value="us-east-1")
    @patch("n8n_migrate.commands.credentials.spaced_masked_prompt", return_value="masked")
    def test_credential_questions_are_indented_and_access_key_is_masked(
        self, masked_prompt, visible_prompt
    ) -> None:
        values = credentials_command._collect_credential_values(
            {
                "properties": {
                    "region": {"type": "string"},
                    "accessKeyId": {"type": "string"},
                    "secretAccessKey": {"type": "string"},
                }
            },
            credentials.CredentialSummary("c1", "AWS", "aws"),
        )
        self.assertEqual("us-east-1", values["region"])
        self.assertEqual("masked", values["accessKeyId"])
        self.assertEqual("masked", values["secretAccessKey"])
        self.assertTrue(visible_prompt.call_args.args[0].startswith("  "))
        self.assertTrue(
            all(call.args[0].startswith("  ") for call in masked_prompt.call_args_list)
        )

    @patch("n8n_migrate.commands.migration_rendering.Table")
    def test_full_plan_styles_nuke_operation_red(self, table_class) -> None:
        table = table_class.return_value
        plan = migration.FullMigrationPlan(
            source_profile="cloud",
            destination_profile="railway",
            credentials=[],
            data_tables=[],
            workflows=[],
            nuke_inventory=destination_nuke.DestinationInventory([], [], []),
        )

        migration_rendering.render_full_plan(MagicMock(), plan)

        destination_row = next(
            call.args for call in table.add_row.call_args_list
            if call.args[0] == "Destination"
        )
        self.assertEqual("NUKE before migration", destination_row[3].plain)
        self.assertEqual("bold bright_red", destination_row[3].style)

    @patch("n8n_migrate.commands.credentials.credentials.list_credentials")
    @patch("n8n_migrate.commands.credentials._client_from_profile")
    def test_credentials_list_command(self, _client, list_credentials) -> None:
        from n8n_migrate.services.credentials import CredentialSummary

        list_credentials.return_value = [CredentialSummary("c1", "API", "httpHeaderAuth")]
        result = self.runner.invoke(app, ["credentials", "list", "cloud"])
        self.assertEqual(0, result.exit_code)
        self.assertIn("httpHeaderAuth", result.stdout)

    @patch("n8n_migrate.commands.migration.destination_nuke.nuke_destination")
    @patch("n8n_migrate.commands.migration.destination_nuke.inventory_destination")
    @patch("n8n_migrate.commands.migration._client_from_profile")
    @patch("n8n_migrate.commands.migration.config.get_profile")
    def test_nuke_requires_exact_typed_confirmation(
        self, get_profile, _client, inventory, nuke
    ) -> None:
        get_profile.return_value = config.Profile(
            "railway", "https://railway.example", "secret"
        )
        inventory.return_value = destination_nuke.DestinationInventory([], [], [])
        result = self.runner.invoke(
            app,
            ["migration", "nuke-destination", "--destination", "railway"],
            input="RESET railway\n",
        )
        self.assertEqual(1, result.exit_code)
        self.assertIn("cancelled", result.stdout.lower())
        nuke.assert_not_called()

    @patch("n8n_migrate.commands.workflow.workflows.migrate_workflows")
    @patch("n8n_migrate.commands.workflow._client_from_profile")
    def test_workflow_mapping_defaults_on_and_can_be_disabled(
        self, client, migrate_workflows
    ) -> None:
        client.side_effect = [MagicMock(), MagicMock(), MagicMock(), MagicMock()]
        migrate_workflows.return_value = []
        base = [
            "workflows", "migrate", "--source", "cloud", "--destination", "railway",
            "--workflow-id", "w1",
        ]
        enabled = self.runner.invoke(app, base)
        self.assertEqual(0, enabled.exit_code)
        self.assertTrue(migrate_workflows.call_args.kwargs["map_credentials"])

        disabled = self.runner.invoke(app, base + ["--no-map-credentials"])
        self.assertEqual(0, disabled.exit_code)
        self.assertFalse(migrate_workflows.call_args.kwargs["map_credentials"])

    @patch("n8n_migrate.commands.workflow.workflows.migrate_workflows")
    @patch("n8n_migrate.commands.workflow._client_from_profile")
    def test_direct_workflow_results_render_all_dependency_statuses(
        self, client, migrate_workflows
    ) -> None:
        client.side_effect = [MagicMock(), MagicMock()]
        credential_statuses = [
            "mapped-existing", "mapped-recreated", "mapped-by-name-and-type",
            "unresolved-not-found", "unresolved-ambiguous", "authorization-required",
            "mapping-disabled",
        ]
        table_statuses = [
            "mapped-migrated", "unresolved-not-selected",
            "unresolved-migration-failed", "unresolved-not-found",
        ]
        workflow_statuses = table_statuses + ["unresolved-cycle"]
        migrate_workflows.return_value = [{
            "source_workflow_id": "w1", "source_workflow_name": "Flow",
            "destination_workflow_id": "dw1", "status": "success", "error_message": "",
            "credential_reference_results": [
                dependencies.CredentialReferenceResult(
                    "w1", "Flow", f"Credential {status}", "type", "source", "dest", status
                ) for status in credential_statuses
            ],
            "data_table_reference_results": [
                dependencies.DataTableReferenceResult(
                    "Flow", f"Table {status}", "source", "dest", status
                ) for status in table_statuses
            ],
            "workflow_reference_results": [
                dependencies.WorkflowReferenceResult(
                    "w1", "Flow", f"Workflow {status}", "source", "dest", status
                ) for status in workflow_statuses
            ],
        }]

        result = self.runner.invoke(
            app,
            [
                "workflows", "migrate", "--source", "cloud", "--destination", "railway",
                "--workflow-id", "w1",
            ],
            env={"COLUMNS": "300"},
        )

        self.assertEqual(0, result.exit_code, result.exception)
        self.assertIn("folder structure is not preserved", result.stdout)
        self.assertIn("Workflow Data Table References", result.stdout)
        self.assertIn("Execute Sub-workflow References", result.stdout)
        for status in set(credential_statuses + table_statuses + workflow_statuses):
            self.assertIn(status, result.stdout)


if __name__ == "__main__":
    unittest.main()

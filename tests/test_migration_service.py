from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from n8n_migrate.services import migration


class MigrationServiceTests(unittest.TestCase):
    def test_build_migration_plan_requires_assets(self) -> None:
        with self.assertRaises(migration.MigrationServiceError):
            migration.build_migration_plan(
                source_profile="cloud",
                destination_profile="railway",
                asset_type="workflows",
                items=[],
            )

    def test_build_migration_plan_requires_different_profiles(self) -> None:
        with self.assertRaises(migration.MigrationServiceError):
            migration.build_migration_plan(
                source_profile="cloud",
                destination_profile="cloud",
                asset_type="workflows",
                items=[migration.MigrationPlanItem(id="1", name="A")],
            )

    @patch("n8n_migrate.services.migration.workflows.migrate_workflows")
    def test_execute_migration_plan_for_workflows_normalizes_result_fields(
        self, mock_migrate_workflows
    ) -> None:
        mock_migrate_workflows.return_value = [
            {
                "source_workflow_id": "w1",
                "source_workflow_name": "Flow A",
                "destination_workflow_id": "dw1",
                "status": "success",
                "error_message": "",
            }
        ]

        plan = migration.build_workflow_migration_plan(
            "cloud",
            "railway",
            [migration.MigrationPlanItem(id="w1", name="Flow A")],
        )

        results = migration.execute_migration_plan(
            plan,
            source_client=MagicMock(),
            destination_client=MagicMock(),
        )

        self.assertEqual("w1", results[0]["source_id"])
        self.assertEqual("dw1", results[0]["destination_id"])
        self.assertEqual("success", results[0]["status"])

    @patch("n8n_migrate.services.migration.data_tables.migrate_data_tables")
    def test_execute_migration_plan_for_data_tables_passes_destination_project_id(
        self, mock_migrate_data_tables
    ) -> None:
        mock_migrate_data_tables.return_value = [
            {
                "source_data_table_id": "dt1",
                "source_data_table_name": "Table A",
                "destination_data_table_id": "ddt1",
                "status": "success",
                "error_message": "",
            }
        ]

        plan = migration.build_migration_plan(
            source_profile="cloud",
            destination_profile="railway",
            asset_type="data-tables",
            items=[migration.MigrationPlanItem(id="dt1", name="Table A")],
        )

        results = migration.execute_migration_plan(
            plan,
            source_client=MagicMock(),
            destination_client=MagicMock(),
            destination_project_id="proj-9",
        )

        self.assertEqual("dt1", results[0]["source_id"])
        self.assertEqual("ddt1", results[0]["destination_id"])
        self.assertEqual("success", results[0]["status"])
        self.assertEqual(
            "proj-9",
            mock_migrate_data_tables.call_args.kwargs["destination_project_id"],
        )

    def test_summarize_migration_results_counts_success_and_failed(self) -> None:
        summary = migration.summarize_migration_results(
            [
                {"status": "success"},
                {"status": "failed"},
                {"status": "success"},
            ]
        )

        self.assertEqual({"total": 3, "succeeded": 2, "failed": 1}, summary)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from n8n_migrate.services import workflows


class WorkflowServiceTests(unittest.TestCase):
    def test_exclude_archived_workflows_keeps_only_migration_candidates(self) -> None:
        items = [
            {"id": "current", "isArchived": False},
            {"id": "legacy-without-field"},
            {"id": "archived", "isArchived": True},
        ]

        result = workflows.exclude_archived_workflows(items)

        self.assertEqual(["current", "legacy-without-field"], [row["id"] for row in result])

    def test_normalize_builds_create_payload_allowlist(self) -> None:
        source = {
            "id": "123",
            "name": "Flow",
            "nodes": [],
            "connections": {},
            "createdAt": "2026-01-01",
            "updatedAt": "2026-01-02",
            "active": True,
            "isPublished": True,
            "meta": {"foo": "bar"},
            "unexpected": "drop-me",
        }

        normalized = workflows.normalize_workflow_for_import(source)

        self.assertEqual({"name", "nodes", "connections", "settings"}, set(normalized.keys()))
        self.assertNotIn("id", normalized)
        self.assertNotIn("createdAt", normalized)
        self.assertNotIn("updatedAt", normalized)
        self.assertNotIn("meta", normalized)
        self.assertNotIn("active", normalized)
        self.assertNotIn("isPublished", normalized)
        self.assertEqual({}, normalized["settings"])

    def test_normalize_rejects_non_object_settings(self) -> None:
        with self.assertRaises(workflows.WorkflowNormalizationError):
            workflows.normalize_workflow_for_import(
                {
                    "name": "Flow",
                    "nodes": [],
                    "connections": {},
                    "settings": "invalid",
                }
            )

    def test_normalize_requires_required_fields(self) -> None:
        with self.assertRaises(workflows.WorkflowNormalizationError):
            workflows.normalize_workflow_for_import({"name": "Flow", "nodes": []})

    def test_import_workflow_raises_when_state_unverifiable(self) -> None:
        destination = MagicMock()
        destination.create_workflow.return_value = {"id": "dest-1", "name": "Flow"}

        with self.assertRaises(workflows.WorkflowImportSafetyError):
            workflows.import_workflow(
                destination,
                {"name": "Flow", "nodes": [], "connections": {}},
            )

    def test_migrate_workflow_returns_structured_success_result(self) -> None:
        source = MagicMock()
        source.get_workflow.return_value = {
            "id": "src-1",
            "name": "Flow A",
            "nodes": [],
            "connections": {},
        }

        destination = MagicMock()
        destination.create_workflow.return_value = {
            "id": "dest-1",
            "name": "Flow A",
            "active": False,
        }

        result = workflows.migrate_workflow(source, destination, "src-1")

        self.assertEqual("success", result["status"])
        self.assertEqual("src-1", result["source_workflow_id"])
        self.assertEqual("Flow A", result["source_workflow_name"])
        self.assertEqual("dest-1", result["destination_workflow_id"])

    def test_unresolved_credential_is_reported_and_omitted_from_create(self) -> None:
        source = MagicMock()
        source.get_workflow.return_value = {
            "id": "src-1",
            "name": "Needs Credential",
            "nodes": [
                {
                    "name": "Discord",
                    "credentials": {
                        "discordBotApi": {"id": "source-only", "name": "Bot"}
                    },
                }
            ],
            "connections": {},
        }
        destination = MagicMock()
        destination.create_workflow.return_value = {
            "id": "dest-1",
            "active": False,
        }

        result = workflows.migrate_workflow(
            source,
            destination,
            "src-1",
            destination_credentials=[],
        )

        self.assertEqual("success", result["status"])
        self.assertEqual(
            "unresolved-not-found",
            result["credential_reference_results"][0].status,
        )
        self.assertEqual(
            "src-1", result["credential_reference_results"][0].workflow_id
        )
        payload = destination.create_workflow.call_args.args[0]
        self.assertNotIn("credentials", payload["nodes"][0])

    def test_create_failure_preserves_name_and_dependency_results(self) -> None:
        source = MagicMock()
        source.get_workflow.return_value = {
            "id": "src-1",
            "name": "Named Workflow",
            "nodes": [
                {
                    "name": "HTTP",
                    "credentials": {
                        "httpHeaderAuth": {"id": "source-only", "name": "API"}
                    },
                }
            ],
            "connections": {},
        }
        destination = MagicMock()
        destination.create_workflow.side_effect = RuntimeError("create rejected")

        result = workflows.migrate_workflow(
            source,
            destination,
            "src-1",
            destination_credentials=[],
        )

        self.assertEqual("failed", result["status"])
        self.assertEqual("Named Workflow", result["source_workflow_name"])
        self.assertEqual(1, len(result["credential_reference_results"]))
        self.assertIn("create rejected", result["error_message"])

    def test_migrate_workflows_continues_after_failure(self) -> None:
        source = MagicMock()

        def get_workflow_side_effect(workflow_id: str):
            if workflow_id == "bad":
                raise RuntimeError("boom")
            return {
                "id": workflow_id,
                "name": workflow_id,
                "nodes": [],
                "connections": {},
            }

        source.get_workflow.side_effect = get_workflow_side_effect

        destination = MagicMock()
        destination.create_workflow.return_value = {"id": "dest", "active": False}

        progress: list[tuple[str, int, int]] = []
        results = workflows.migrate_workflows(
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
        self.assertEqual(("Migrating workflow a", 0, 3), progress[0])
        self.assertEqual(("Processed workflow c", 3, 3), progress[-1])

    def test_import_workflow_retries_with_minimal_payload_on_additional_properties(self) -> None:
        destination = MagicMock()
        destination.create_workflow.side_effect = [
            RuntimeError("n8n API request failed (400): request/body must NOT have additional properties"),
            {"id": "dest-1", "name": "Flow", "active": False},
        ]

        payload = {
            "name": "Flow",
            "nodes": [],
            "connections": {},
            "settings": {"executionOrder": "v1"},
            "pinData": {"A": []},
        }

        created = workflows.import_workflow(destination, payload)

        self.assertEqual("dest-1", created["id"])
        self.assertEqual(2, destination.create_workflow.call_count)

        first_payload = destination.create_workflow.call_args_list[0].args[0]
        second_payload = destination.create_workflow.call_args_list[1].args[0]

        self.assertIn("settings", first_payload)
        self.assertIn("pinData", first_payload)
        self.assertEqual(
            {"name", "nodes", "connections", "settings"},
            set(second_payload.keys()),
        )

    def test_import_workflow_retries_with_empty_settings_for_strict_cloud_schema(self) -> None:
        destination = MagicMock()
        destination.create_workflow.side_effect = [
            RuntimeError("request/body must NOT have additional properties"),
            RuntimeError("request/body/settings must NOT have additional properties"),
            {"id": "dest-2", "name": "Flow", "active": False},
        ]

        payload = {
            "name": "Flow",
            "nodes": [],
            "connections": {},
            "settings": {"executionOrder": "v1"},
        }

        created = workflows.import_workflow(destination, payload)

        self.assertEqual("dest-2", created["id"])
        self.assertEqual(3, destination.create_workflow.call_count)

        second_payload = destination.create_workflow.call_args_list[1].args[0]
        third_payload = destination.create_workflow.call_args_list[2].args[0]

        self.assertIn("settings", second_payload)
        self.assertIsInstance(second_payload["settings"], dict)
        self.assertEqual({}, third_payload["settings"])


if __name__ == "__main__":
    unittest.main()

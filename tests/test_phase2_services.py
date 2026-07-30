from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from n8n_migrate import config, secret_store
from n8n_migrate.n8n.client import N8NNotFoundError
from n8n_migrate.services import credentials, dependencies, destination_nuke, migration, workflows
from n8n_migrate.services import profiles as profile_service


class CredentialServiceTests(unittest.TestCase):
    def test_list_credentials_normalizes_non_secret_metadata(self) -> None:
        client = MagicMock()
        client.list_credentials.return_value = [
            {"id": "1", "name": "API", "type": "httpHeaderAuth", "data": {"secret": "x"}},
            {"id": "2", "name": "OAuth", "credentialType": "oAuth2Api"},
        ]

        items = credentials.list_credentials(client)

        self.assertEqual(["httpHeaderAuth", "oAuth2Api"], [item.type for item in items])
        self.assertFalse(hasattr(items[0], "data"))

    def test_nested_credential_values_are_redacted_recursively(self) -> None:
        client = MagicMock()
        client.create_credential.side_effect = RuntimeError(
            "bad nested-secret and list-secret"
        )
        result = credentials.recreate_credential(
            client,
            credentials.CredentialSummary("c1", "Composite", "custom"),
            {"nested": {"token": "nested-secret"}, "items": ["list-secret"]},
        )
        self.assertEqual("failed", result.status)
        self.assertNotIn("nested-secret", result.error_message)
        self.assertNotIn("list-secret", result.error_message)

    def test_collect_schema_values_coerces_types_and_skips_optional_blank(self) -> None:
        answers = iter(["secret", "443", "true", ""])
        schema = {
            "properties": {
                "token": {"type": "string"},
                "port": {"type": "integer"},
                "ssl": {"type": "boolean"},
                "host": {"type": "string"},
            },
            "required": ["token", "port", "ssl"],
        }

        values = credentials.collect_schema_values(
            schema, lambda _label, _hidden: next(answers)
        )

        self.assertEqual({"token": "secret", "port": 443, "ssl": True}, values)

    def test_aws_prompts_only_for_common_static_key_fields(self) -> None:
        schema = {
            "properties": {
                "region": {"type": "string", "enum": ["us-east-1", "us-west-2"]},
                "accessKeyId": {"type": "string"},
                "secretAccessKey": {"type": "string"},
                "temporaryCredentials": {"type": "boolean"},
                "sessionToken": {"type": "string"},
                "customEndpoints": {"type": "boolean"},
                "s3Endpoint": {"type": "string"},
            }
        }
        answers = iter(["us-east-1", "access", "secret"])
        labels: list[str] = []

        values = credentials.collect_schema_values(
            schema,
            lambda label, _hidden: labels.append(label) or next(answers),
            credential_type="aws",
        )

        self.assertEqual(
            {"region": "us-east-1", "accessKeyId": "access", "secretAccessKey": "secret"},
            values,
        )
        self.assertEqual(3, len(labels))
        self.assertNotIn("us-west-2", labels[0])

    def test_http_query_auth_explains_name_field_semantics(self) -> None:
        labels: list[str] = []
        hidden: list[bool] = []
        credentials.collect_schema_values(
            {"properties": {"name": {"type": "string"}, "value": {"type": "string"}}},
            lambda label, is_hidden: (
                labels.append(label) or hidden.append(is_hidden) or "entered"
            ),
            credential_type="httpQueryAuth",
        )
        self.assertIn("Query parameter name", labels[0])
        self.assertIn("source value is unavailable", labels[0])
        self.assertEqual([False, True], hidden)

    def test_sensitive_fields_are_masked_but_identifiers_are_visible(self) -> None:
        visibility: dict[str, bool] = {}
        credentials.collect_schema_values(
            {
                "properties": {
                    "region": {"type": "string"},
                    "accessKeyId": {"type": "string"},
                    "clientId": {"type": "string"},
                    "clientSecret": {"type": "string"},
                    "password": {"type": "string"},
                    "apiKey": {"type": "string"},
                }
            },
            lambda label, hidden: visibility.__setitem__(label, hidden) or "entered",
        )
        self.assertFalse(visibility["region (optional)"])
        self.assertTrue(visibility["accessKeyId (optional)"])
        self.assertFalse(visibility["clientId (optional)"])
        self.assertTrue(visibility["clientSecret (optional)"])
        self.assertTrue(visibility["password (optional)"])
        self.assertTrue(visibility["apiKey (optional)"])

    def test_recreate_credential_reports_authorization_required(self) -> None:
        client = MagicMock()
        client.create_credential.return_value = {
            "id": "dest-1",
            "authorizationRequired": True,
        }
        source = credentials.CredentialSummary("src-1", "OAuth", "oAuth2Api")

        result = credentials.recreate_credential(client, source, {"clientId": "id"})

        self.assertEqual("authorization-required", result.status)
        self.assertEqual("dest-1", result.destination_id)
        payload = client.create_credential.call_args.args[0]
        self.assertEqual({"name", "type", "data"}, set(payload))

    def test_recreate_credential_redacts_values_from_api_errors(self) -> None:
        client = MagicMock()
        client.create_credential.side_effect = RuntimeError(
            "invalid token super-secret-value"
        )
        source = credentials.CredentialSummary("src-1", "API", "httpHeaderAuth")

        result = credentials.recreate_credential(
            client, source, {"token": "super-secret-value"}
        )

        self.assertNotIn("super-secret-value", result.error_message)
        self.assertIn("[REDACTED]", result.error_message)

    def test_complex_schema_requires_json_fallback(self) -> None:
        schema = {
            "type": "object",
            "properties": {"keyType": {"type": "string"}},
            "allOf": [{"if": {"properties": {"keyType": {"const": "pem"}}}}],
        }
        self.assertTrue(credentials.schema_is_complex(schema))
        with self.assertRaises(credentials.CredentialServiceError):
            credentials.collect_schema_values(schema, lambda _label, _hidden: "value")
        self.assertEqual(
            {"keyType": "pem", "privateKey": "value"},
            credentials.parse_credential_data_json(
                '{"keyType":"pem","privateKey":"value"}'
            ),
        )

    def test_allowed_domain_list_is_only_prompted_for_domains_mode(self) -> None:
        schema = {
            "properties": {
                "token": {"type": "string"},
                "allowedHttpRequestDomains": {
                    "type": "string",
                    "enum": ["all", "domains", "none"],
                },
                "allowedDomains": {"type": "string"},
            },
            "required": ["token"],
        }
        labels: list[str] = []
        answers = iter(["secret", "all"])

        values = credentials.collect_schema_values(
            schema,
            lambda label, _hidden: labels.append(label) or next(answers),
        )

        self.assertEqual(
            {"token": "secret", "allowedHttpRequestDomains": "all"}, values
        )
        self.assertFalse(any(label.startswith("Allowed Domains (") for label in labels))


class DependencyMappingTests(unittest.TestCase):
    def _workflow(self) -> dict:
        return {
            "name": "Flow",
            "nodes": [
                {
                    "name": "HTTP",
                    "credentials": {
                        "httpHeaderAuth": {"id": "src-c", "name": "API"}
                    },
                },
                {
                    "name": "Table",
                    "parameters": {
                        "dataTableId": {
                            "__rl": True,
                            "value": "src-t",
                            "mode": "list",
                        }
                    },
                },
            ],
            "connections": {},
        }

    def test_explicit_recreated_mapping_precedes_name_match_and_rewrites(self) -> None:
        mapping = dependencies.CredentialMapping(
            source_id="src-c",
            destination_id="dest-explicit",
            source_name="API",
            destination_name="API Recreated",
            credential_type="httpHeaderAuth",
            method="recreated",
        )

        rewritten, credential_rows, table_rows, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(),
            credential_mappings={"src-c": mapping},
            destination_credentials=[
                {"id": "dest-name", "name": "API", "type": "httpHeaderAuth"}
            ],
            data_table_mappings={"src-t": "dest-t"},
            selected_data_table_ids={"src-t"},
        )

        reference = rewritten["nodes"][0]["credentials"]["httpHeaderAuth"]
        self.assertEqual("dest-explicit", reference["id"])
        self.assertEqual("mapped-recreated", credential_rows[0].status)
        self.assertEqual("dest-t", rewritten["nodes"][1]["parameters"]["dataTableId"]["value"])
        self.assertEqual("mapped-migrated", table_rows[0].status)

    def test_explicit_existing_mapping_status_is_reported(self) -> None:
        mapping = dependencies.CredentialMapping(
            source_id="src-c", destination_id="dest-existing",
            source_name="API", destination_name="Existing API",
            credential_type="httpHeaderAuth", method="existing",
        )
        rewritten, rows, _, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(), credential_mappings={"src-c": mapping}
        )
        self.assertEqual("mapped-existing", rows[0].status)
        self.assertEqual("mapped", rows[0].outcome)
        self.assertEqual("existing", rows[0].method)
        self.assertEqual("", rows[0].reason)
        self.assertEqual(
            "dest-existing", rewritten["nodes"][0]["credentials"]["httpHeaderAuth"]["id"]
        )

    def test_unique_name_and_type_maps_but_ambiguous_does_not(self) -> None:
        destination = {"id": "dest", "name": "API", "type": "httpHeaderAuth"}
        rewritten, rows, _, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(), destination_credentials=[destination]
        )
        self.assertEqual("mapped-by-name-and-type", rows[0].status)
        self.assertEqual(
            "dest", rewritten["nodes"][0]["credentials"]["httpHeaderAuth"]["id"]
        )

        rewritten, rows, _, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(), destination_credentials=[destination, dict(destination, id="dest-2")]
        )
        self.assertEqual("unresolved-ambiguous", rows[0].status)
        self.assertNotIn("credentials", rewritten["nodes"][0])

    def test_missing_mapping_removes_inaccessible_source_reference(self) -> None:
        rewritten, rows, _, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(), destination_credentials=[]
        )

        self.assertEqual("unresolved-not-found", rows[0].status)
        self.assertEqual("unresolved", rows[0].outcome)
        self.assertEqual("not-found", rows[0].reason)
        self.assertNotIn("credentials", rewritten["nodes"][0])

    def test_dependency_rewrite_returns_all_result_sections_without_nodes(self) -> None:
        rewritten, credential_rows, table_rows, workflow_rows = (
            dependencies.rewrite_workflow_dependencies({"id": "w1", "nodes": None})
        )
        self.assertEqual("w1", rewritten["id"])
        self.assertEqual(([], [], []), (credential_rows, table_rows, workflow_rows))

    def test_disabled_mapping_reports_every_reference_without_rewrite(self) -> None:
        rewritten, rows, _, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(), map_credentials=False
        )
        self.assertEqual("mapping-disabled", rows[0].status)
        self.assertEqual(
            "src-c", rewritten["nodes"][0]["credentials"]["httpHeaderAuth"]["id"]
        )

    def test_data_table_failure_status_is_reported(self) -> None:
        _, _, rows, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(),
            selected_data_table_ids={"src-t"},
            failed_data_table_ids={"src-t"},
        )
        self.assertEqual("unresolved-migration-failed", rows[0].status)

    def test_unselected_data_table_status_is_reported(self) -> None:
        _, _, rows, _ = dependencies.rewrite_workflow_dependencies(
            self._workflow(), selected_data_table_ids={"another-table"}
        )
        self.assertEqual("unresolved-not-selected", rows[0].status)

    def test_execute_subworkflow_reference_statuses(self) -> None:
        def workflow(reference: str) -> dict:
            return {
                "id": "parent", "name": "Parent", "connections": {},
                "nodes": [{
                    "name": "Call child", "type": "n8n-nodes-base.executeWorkflow",
                    "parameters": {"workflowId": {"value": reference, "mode": "list"}},
                }],
            }

        rewritten, _, _, rows = dependencies.rewrite_workflow_dependencies(
            workflow("child"), workflow_mappings={"child": "dest-child"},
            selected_workflow_ids={"parent", "child"},
        )
        self.assertEqual("mapped-migrated", rows[0].status)
        self.assertEqual(
            "dest-child", rewritten["nodes"][0]["parameters"]["workflowId"]["value"]
        )

        cases = (
            ("unselected", {"selected_workflow_ids": {"parent"}, "known_workflow_ids": {"parent", "unselected"}}, "unresolved-not-selected"),
            ("missing", {"selected_workflow_ids": {"parent"}, "known_workflow_ids": {"parent"}}, "unresolved-not-found"),
            ("failed", {"selected_workflow_ids": {"parent", "failed"}, "failed_workflow_ids": {"failed"}}, "unresolved-migration-failed"),
            ("cycle", {"selected_workflow_ids": {"parent", "cycle"}, "cyclic_workflow_ids": {"parent", "cycle"}}, "unresolved-cycle"),
        )
        for reference, kwargs, expected in cases:
            with self.subTest(expected=expected):
                _, _, _, outcome = dependencies.rewrite_workflow_dependencies(
                    workflow(reference), **kwargs
                )
                self.assertEqual(expected, outcome[0].status)

    def test_workflow_chain_is_created_child_before_parent(self) -> None:
        source = MagicMock()
        payloads = {
            "parent": {
                "id": "parent", "name": "Parent", "connections": {},
                "nodes": [{"name": "Call", "type": "n8n-nodes-base.executeWorkflow", "parameters": {"workflowId": "child"}}],
            },
            "child": {"id": "child", "name": "Child", "nodes": [], "connections": {}},
        }
        source.get_workflow.side_effect = lambda workflow_id: payloads[workflow_id]
        source.list_workflows.return_value = list(payloads.values())
        destination = MagicMock()
        created_names: list[str] = []
        destination.create_workflow.side_effect = lambda payload: (
            created_names.append(payload["name"]) or
            {"id": f"dest-{payload['name'].lower()}", "active": False}
        )
        destination.list_credentials.return_value = []

        results = workflows.migrate_workflows(
            source, destination, ["parent", "child"]
        )

        self.assertEqual(["Child", "Parent"], created_names)
        parent_payload = destination.create_workflow.call_args_list[1].args[0]
        self.assertEqual("dest-child", parent_payload["nodes"][0]["parameters"]["workflowId"])
        parent_result = next(row for row in results if row["source_workflow_id"] == "parent")
        self.assertEqual("mapped-migrated", parent_result["workflow_reference_results"][0].status)


class DestinationNukeServiceTests(unittest.TestCase):
    def test_inventory_excludes_already_archived_workflows(self) -> None:
        client = MagicMock()
        client.list_workflows.return_value = [
            {"id": "current", "isArchived": False},
            {"id": "archived", "isArchived": True},
        ]
        client.list_data_tables.return_value = []
        client.list_credentials.return_value = []

        inventory = destination_nuke.inventory_destination(client)

        self.assertEqual(["current"], [row["id"] for row in inventory.workflows])

    def test_inventory_fails_closed_when_one_category_is_inaccessible(self) -> None:
        client = MagicMock()
        client.list_workflows.return_value = []
        client.list_data_tables.side_effect = RuntimeError("forbidden")
        with self.assertRaises(destination_nuke.DestinationNukeError):
            destination_nuke.inventory_destination(client)

    def test_nuke_uses_workflow_table_credential_order(self) -> None:
        calls: list[str] = []
        progress: list[tuple[str, int, int]] = []
        client = MagicMock()
        client.archive_workflow.side_effect = lambda value: calls.append(f"w:{value}")
        client.delete_data_table.side_effect = lambda value: calls.append(f"t:{value}")
        client.delete_credential.side_effect = lambda value: calls.append(f"c:{value}")
        inventory = destination_nuke.DestinationInventory(
            workflows=[{"id": "w1"}],
            data_tables=[{"id": "t1"}],
            credentials=[{"id": "c1"}],
        )

        result = destination_nuke.nuke_destination_with_progress(
            client,
            inventory,
            progress_callback=lambda message, completed, total: progress.append(
                (message, completed, total)
            ),
        )

        self.assertTrue(result.succeeded)
        self.assertEqual(["w:w1", "t:t1", "c:c1"], calls)
        self.assertEqual(("Archive Workflows w1", 0, 3), progress[0])
        self.assertEqual(("Processed Credentials c1", 3, 3), progress[-1])

    def test_missing_after_inventory_is_idempotent_success(self) -> None:
        client = MagicMock()
        client.archive_workflow.side_effect = N8NNotFoundError("gone")
        inventory = destination_nuke.DestinationInventory(
            workflows=[{"id": "w1"}], data_tables=[], credentials=[]
        )

        result = destination_nuke.nuke_destination(client, inventory)

        self.assertTrue(result.succeeded)
        self.assertEqual(1, result.assets[0].succeeded)


class FullMigrationServiceTests(unittest.TestCase):
    def test_nuke_failure_stops_before_credentials_and_assets(self) -> None:
        failed_nuke = destination_nuke.DestinationNukeResult(
            assets=[destination_nuke.NukeAssetResult("Workflows", "archive", 1, 0, 1)],
            errors=["boom"],
        )
        plan = migration.build_full_migration_plan(
            source_profile="cloud",
            destination_profile="railway",
            credential_items=[],
            data_table_items=[migration.MigrationPlanItem("t1", "Table")],
            workflow_items=[],
            nuke_inventory=destination_nuke.DestinationInventory([], [], []),
        )
        provider = MagicMock()
        with patch(
            "n8n_migrate.services.migration.destination_nuke.nuke_destination_with_progress",
            return_value=failed_nuke,
        ), patch(
            "n8n_migrate.services.migration.data_tables.migrate_data_tables"
        ) as migrate_tables:
            with self.assertRaises(migration.DestinationNukeFailedError):
                migration.execute_full_migration_plan(
                    plan,
                    source_client=MagicMock(),
                    destination_client=MagicMock(),
                    credential_data_provider=provider,
                )
        provider.assert_not_called()
        migrate_tables.assert_not_called()

    def test_full_plan_passes_created_and_table_mappings_to_workflows(self) -> None:
        plan = migration.build_full_migration_plan(
            source_profile="cloud",
            destination_profile="railway",
            credential_items=[
                migration.CredentialPlanItem(
                    credentials.CredentialSummary("c1", "API", "httpHeaderAuth"),
                    "recreate",
                )
            ],
            data_table_items=[migration.MigrationPlanItem("t1", "Table")],
            workflow_items=[migration.MigrationPlanItem("w1", "Flow")],
        )
        destination = MagicMock()
        destination.create_credential.return_value = {"id": "dc1"}
        destination.list_credentials.return_value = [
            {"id": "dc1", "name": "API", "type": "httpHeaderAuth"}
        ]
        with patch(
            "n8n_migrate.services.migration.data_tables.migrate_data_tables",
            return_value=[
                {
                    "source_data_table_id": "t1",
                    "destination_data_table_id": "dt1",
                    "status": "success",
                }
            ],
        ), patch(
            "n8n_migrate.services.migration.workflows.migrate_workflows",
            return_value=[],
        ) as migrate_workflows:
            migration.execute_full_migration_plan(
                plan,
                source_client=MagicMock(),
                destination_client=destination,
                credential_data_provider=lambda _item: {"token": "secret"},
            )

        kwargs = migrate_workflows.call_args.kwargs
        self.assertEqual("dc1", kwargs["credential_mappings"]["c1"].destination_id)
        self.assertEqual({"t1": "dt1"}, kwargs["data_table_mappings"])

    def test_full_plan_reports_ordered_per_asset_progress(self) -> None:
        plan = migration.build_full_migration_plan(
            source_profile="cloud",
            destination_profile="railway",
            credential_items=[
                migration.CredentialPlanItem(
                    credentials.CredentialSummary("c1", "API", "httpHeaderAuth"),
                    "unresolved",
                )
            ],
            data_table_items=[migration.MigrationPlanItem("t1", "Table")],
            workflow_items=[migration.MigrationPlanItem("w1", "Flow")],
        )
        events: list[tuple[str, int, int]] = []

        def table_migration(*_args, **kwargs):
            callback = kwargs["progress_callback"]
            callback("Migrating Data Table t1", 0, 1)
            callback("Processed Data Table t1", 1, 1)
            return []

        def workflow_migration(*_args, **kwargs):
            callback = kwargs["progress_callback"]
            callback("Migrating workflow w1", 0, 1)
            callback("Processed workflow w1", 1, 1)
            return []

        destination = MagicMock()
        destination.list_credentials.return_value = []
        with patch(
            "n8n_migrate.services.migration.data_tables.migrate_data_tables",
            side_effect=table_migration,
        ), patch(
            "n8n_migrate.services.migration.workflows.migrate_workflows",
            side_effect=workflow_migration,
        ):
            migration.execute_full_migration_plan(
                plan,
                source_client=MagicMock(),
                destination_client=destination,
                credential_data_provider=MagicMock(),
                progress_callback=lambda message, completed, total: events.append(
                    (message, completed, total)
                ),
            )

        messages = [message for message, _, _ in events]
        self.assertLess(
            messages.index("Preparing credential API"),
            messages.index("Migrating Data Table t1"),
        )
        self.assertLess(
            messages.index("Migrating Data Table t1"),
            messages.index("Migrating workflow w1"),
        )
        self.assertEqual(("Migration complete", 3, 3), events[-1])


class ProfileServiceTests(unittest.TestCase):
    @patch("n8n_migrate.services.profiles.config.delete_profile")
    @patch("n8n_migrate.services.profiles.secret_store.set_api_key")
    @patch("n8n_migrate.services.profiles.config.create_profile")
    def test_create_rolls_back_config_on_keyring_failure(
        self, create, set_api_key, delete
    ) -> None:
        create.return_value = config.Profile("cloud", "https://example", "secret")
        set_api_key.side_effect = secret_store.SecretStoreError("no keyring")
        with self.assertRaises(profile_service.ProfileServiceError):
            profile_service.create_profile(
                name="cloud", url="https://example", api_key="value"
            )
        delete.assert_called_once_with("cloud")


if __name__ == "__main__":
    unittest.main()

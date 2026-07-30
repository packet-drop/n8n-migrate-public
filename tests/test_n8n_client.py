from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from n8n_migrate.n8n.client import (
    N8NAuthenticationError,
    N8NAuthorizationError,
    N8NClient,
    N8NCompatibilityError,
    N8NNotFoundError,
    N8NRequestError,
)


class N8NClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = N8NClient("https://example.n8n.cloud", "api-key")

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_test_connection_success(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"{}"
        response.json.return_value = {"data": []}
        request_mock.return_value = response

        self.client.test_connection()

        request_mock.assert_called_once()

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_request_raises_authentication_error(self, request_mock) -> None:
        response = Mock()
        response.status_code = 401
        response.content = b"{\"message\": \"unauthorized\"}"
        response.json.return_value = {"message": "unauthorized"}
        request_mock.return_value = response

        with self.assertRaises(N8NAuthenticationError):
            self.client.test_connection()

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_request_raises_authorization_error(self, request_mock) -> None:
        response = Mock()
        response.status_code = 403
        response.content = b'{"message": "forbidden"}'
        response.json.return_value = {"message": "forbidden"}
        request_mock.return_value = response

        with self.assertRaises(N8NAuthorizationError):
            self.client.list_projects()

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_request_raises_compatibility_error_for_missing_v1_endpoint(self, request_mock) -> None:
        response = Mock()
        response.status_code = 404
        response.content = b"{}"
        response.json.return_value = {}
        request_mock.return_value = response

        with self.assertRaises(N8NCompatibilityError):
            self.client.test_connection()

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_list_workflows_raises_for_unexpected_payload(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"123"
        response.json.return_value = 123
        request_mock.return_value = response

        with self.assertRaises(N8NRequestError):
            self.client.list_workflows()

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_update_workflow_uses_public_api_endpoint(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"{}"
        response.json.return_value = {"id": "wf-1", "name": "Flow"}
        request_mock.return_value = response
        payload = {"name": "Flow", "nodes": [], "connections": {}, "settings": {}}

        updated = self.client.update_workflow("wf-1", payload)

        self.assertEqual("wf-1", updated["id"])
        self.assertEqual("PUT", request_mock.call_args.kwargs["method"])
        self.assertTrue(
            request_mock.call_args.kwargs["url"].endswith("/api/v1/workflows/wf-1")
        )
        self.assertEqual(payload, request_mock.call_args.kwargs["json"])

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_unarchive_workflow_uses_public_api_endpoint(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"{}"
        response.json.return_value = {"id": "wf-1", "isArchived": False}
        request_mock.return_value = response

        result = self.client.unarchive_workflow("wf-1")

        self.assertFalse(result["isArchived"])
        self.assertEqual("POST", request_mock.call_args.kwargs["method"])
        self.assertTrue(
            request_mock.call_args.kwargs["url"].endswith(
                "/api/v1/workflows/wf-1/unarchive"
            )
        )

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_list_data_tables_supports_project_id_filter(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"{}"
        response.json.return_value = {"data": [{"id": "dt-1", "name": "Table A"}]}
        request_mock.return_value = response

        tables = self.client.list_data_tables(project_id="proj-1")

        self.assertEqual([{"id": "dt-1", "name": "Table A"}], tables)
        self.assertEqual(
            {"projectId": "proj-1", "limit": 250},
            request_mock.call_args.kwargs["params"],
        )

    def test_get_data_table_requires_id(self) -> None:
        with self.assertRaises(N8NRequestError):
            self.client.get_data_table("")

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_get_data_table_returns_payload(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"{}"
        response.json.return_value = {"id": "dt-1", "name": "Table A"}
        request_mock.return_value = response

        table = self.client.get_data_table("dt-1")

        self.assertEqual("dt-1", table["id"])
        self.assertTrue(request_mock.call_args.kwargs["url"].endswith("/api/v1/data-tables/dt-1"))

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_create_data_table_returns_payload(self, request_mock) -> None:
        response = Mock()
        response.status_code = 201
        response.content = b"{}"
        response.json.return_value = {"id": "dt-2", "name": "Table B"}
        request_mock.return_value = response

        created = self.client.create_data_table({"name": "Table B", "columns": []})

        self.assertEqual("dt-2", created["id"])
        self.assertTrue(request_mock.call_args.kwargs["url"].endswith("/api/v1/data-tables"))

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_delete_data_table_calls_endpoint(self, request_mock) -> None:
        response = Mock()
        response.status_code = 204
        response.content = b""
        request_mock.return_value = response

        self.client.delete_data_table("dt-9")

        self.assertTrue(request_mock.call_args.kwargs["url"].endswith("/api/v1/data-tables/dt-9"))

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_list_data_table_rows_paginates_with_next_cursor(self, request_mock) -> None:
        first = Mock()
        first.status_code = 200
        first.content = b"{}"
        first.json.return_value = {
            "data": [{"id": 1, "value": "a"}],
            "nextCursor": "cursor-1",
        }

        second = Mock()
        second.status_code = 200
        second.content = b"{}"
        second.json.return_value = {
            "data": [{"id": 2, "value": "b"}],
            "nextCursor": None,
        }

        request_mock.side_effect = [first, second]

        rows = self.client.list_data_table_rows("dt-1", page_size=50)

        self.assertEqual(2, len(rows))
        first_params = request_mock.call_args_list[0].kwargs["params"]
        second_params = request_mock.call_args_list[1].kwargs["params"]
        self.assertEqual({"limit": 50}, first_params)
        self.assertEqual({"cursor": "cursor-1"}, second_params)

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_insert_data_table_rows_posts_data_payload(self, request_mock) -> None:
        response = Mock()
        response.status_code = 200
        response.content = b"{}"
        response.json.return_value = {"success": True, "insertedRows": 2}
        request_mock.return_value = response

        inserted = self.client.insert_data_table_rows(
            "dt-1",
            [{"run_id": "r1"}, {"run_id": "r2"}],
        )

        self.assertEqual(2, inserted)
        self.assertEqual(
            {"data": [{"run_id": "r1"}, {"run_id": "r2"}]},
            request_mock.call_args.kwargs["json"],
        )

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_credential_and_archive_endpoints(self, request_mock) -> None:
        listed = Mock(status_code=200, content=b"{}")
        listed.json.return_value = {"data": [{"id": "c1", "name": "API", "type": "x"}]}
        schema = Mock(status_code=200, content=b"{}")
        schema.json.return_value = {"properties": {"token": {"type": "string"}}}
        created = Mock(status_code=201, content=b"{}")
        created.json.return_value = {"id": "c2"}
        empty = Mock(status_code=204, content=b"")
        archived = Mock(status_code=200, content=b"{}")
        archived.json.return_value = {"id": "w1", "isArchived": True}
        request_mock.side_effect = [listed, schema, created, empty, archived]

        self.assertEqual("c1", self.client.list_credentials()[0]["id"])
        self.assertIn("properties", self.client.get_credential_schema("x"))
        self.assertEqual("c2", self.client.create_credential({"name": "API"})["id"])
        self.client.delete_credential("c2")
        self.assertTrue(self.client.archive_workflow("w1")["isArchived"])

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_item_404_is_not_found_not_missing_api(self, request_mock) -> None:
        response = Mock(status_code=404, content=b"{}")
        response.json.return_value = {}
        request_mock.return_value = response
        with self.assertRaises(N8NNotFoundError):
            self.client.delete_credential("gone")

    @patch("n8n_migrate.n8n.client.requests.request")
    def test_list_credentials_collects_all_cursor_pages(self, request_mock) -> None:
        first = Mock(status_code=200, content=b"{}")
        first.json.return_value = {
            "data": [{"id": "c1"}],
            "nextCursor": "cursor-2",
        }
        second = Mock(status_code=200, content=b"{}")
        second.json.return_value = {"data": [{"id": "c2"}], "nextCursor": None}
        request_mock.side_effect = [first, second]

        credentials = self.client.list_credentials()

        self.assertEqual(["c1", "c2"], [item["id"] for item in credentials])
        self.assertEqual(
            {"limit": 250, "cursor": "cursor-2"},
            request_mock.call_args_list[1].kwargs["params"],
        )


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

from typing import Any

import requests


class N8NClientError(Exception):
    """Base exception for n8n client failures."""


class N8NAuthenticationError(N8NClientError):
    """Raised when API key authentication fails."""


class N8NAuthorizationError(N8NClientError):
    """Raised when API key lacks authorization for an endpoint."""


class N8NCompatibilityError(N8NClientError):
    """Raised when required API capabilities are unavailable."""


class N8NNotFoundError(N8NClientError):
    """Raised when an item endpoint exists but the requested asset is gone."""


class N8NRequestError(N8NClientError):
    """Raised for generic request/response failures."""


class N8NClient:
    """Client wrapper for n8n Public REST API v1."""

    def __init__(self, base_url: str, api_key: str):
        if not base_url:
            raise N8NClientError("Base URL is required.")
        if not api_key:
            raise N8NClientError("API key is required.")

        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.headers = {
            "X-N8N-API-KEY": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def test_connection(self) -> None:
        """Verify authentication and required workflow capability."""

        self._request("GET", "/api/v1/workflows", params={"limit": 1})

    def list_workflows(self) -> list[dict[str, Any]]:
        """List workflows from the connected n8n instance."""

        return self._list_paginated("/api/v1/workflows", "listing workflows")

    def list_projects(self) -> list[dict[str, Any]]:
        """List projects accessible to the connected n8n instance."""

        return self._list_paginated("/api/v1/projects", "listing projects")

    def get_workflow(self, workflow_id: str) -> dict[str, Any]:
        """Fetch one workflow by ID."""

        if not workflow_id:
            raise N8NRequestError("Workflow ID is required.")

        payload = self._request("GET", f"/api/v1/workflows/{workflow_id}")
        if not isinstance(payload, dict):
            raise N8NRequestError("Unexpected response while retrieving workflow.")
        return payload

    def create_workflow(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create one workflow."""

        created = self._request("POST", "/api/v1/workflows", json=payload)
        if not isinstance(created, dict):
            raise N8NRequestError("Unexpected response while creating workflow.")
        return created

    def update_workflow(
        self, workflow_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Update one workflow through the supported Public API."""

        if not workflow_id:
            raise N8NRequestError("Workflow ID is required.")
        updated = self._request(
            "PUT", f"/api/v1/workflows/{workflow_id}", json=payload
        )
        if not isinstance(updated, dict):
            raise N8NRequestError("Unexpected response while updating workflow.")
        return updated

    def archive_workflow(self, workflow_id: str) -> dict[str, Any]:
        """Archive one workflow. Archiving is intentionally used instead of hard deletion."""

        if not workflow_id:
            raise N8NRequestError("Workflow ID is required.")
        payload = self._request("POST", f"/api/v1/workflows/{workflow_id}/archive")
        if not isinstance(payload, dict):
            raise N8NRequestError("Unexpected response while archiving workflow.")
        return payload

    def unarchive_workflow(self, workflow_id: str) -> dict[str, Any]:
        """Unarchive one workflow through the supported Public API."""

        if not workflow_id:
            raise N8NRequestError("Workflow ID is required.")
        payload = self._request(
            "POST", f"/api/v1/workflows/{workflow_id}/unarchive"
        )
        if not isinstance(payload, dict):
            raise N8NRequestError("Unexpected response while unarchiving workflow.")
        return payload

    def list_credentials(self) -> list[dict[str, Any]]:
        """List credentials visible to the authenticated API key."""

        return self._list_paginated("/api/v1/credentials", "listing credentials")

    def get_credential_schema(self, credential_type: str) -> dict[str, Any]:
        """Return the create schema for one credential type."""

        if not credential_type:
            raise N8NRequestError("Credential type is required.")
        payload = self._request(
            "GET", f"/api/v1/credentials/schema/{credential_type}"
        )
        if not isinstance(payload, dict):
            raise N8NRequestError("Unexpected response while retrieving credential schema.")
        return payload

    def create_credential(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create one credential from operator-supplied values."""

        created = self._request("POST", "/api/v1/credentials", json=payload)
        if not isinstance(created, dict):
            raise N8NRequestError("Unexpected response while creating credential.")
        return created

    def delete_credential(self, credential_id: str) -> None:
        """Delete one credential visible to and owned by the authenticated API key."""

        if not credential_id:
            raise N8NRequestError("Credential ID is required.")
        self._request("DELETE", f"/api/v1/credentials/{credential_id}")

    def list_data_tables(self, *, project_id: str | None = None) -> list[dict[str, Any]]:
        """List Data Tables from the connected n8n instance."""

        params: dict[str, Any] | None = None
        if project_id:
            params = {"projectId": project_id}

        return self._list_paginated(
            "/api/v1/data-tables", "listing data tables", params=params
        )

    def get_data_table(self, table_id: str) -> dict[str, Any]:
        """Fetch one Data Table by ID."""

        if not table_id:
            raise N8NRequestError("Data Table ID is required.")

        payload = self._request("GET", f"/api/v1/data-tables/{table_id}")
        if not isinstance(payload, dict):
            raise N8NRequestError("Unexpected response while retrieving data table.")
        return payload

    def create_data_table(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create one Data Table."""

        created = self._request("POST", "/api/v1/data-tables", json=payload)
        if not isinstance(created, dict):
            raise N8NRequestError("Unexpected response while creating data table.")
        return created

    def list_data_table_rows(
        self,
        table_id: str,
        *,
        page_size: int = 100,
    ) -> list[dict[str, Any]]:
        """List all rows for one Data Table with cursor pagination."""

        if not table_id:
            raise N8NRequestError("Data Table ID is required.")
        if page_size < 1:
            raise N8NRequestError("Page size must be at least 1.")

        rows: list[dict[str, Any]] = []
        cursor: str | None = None

        while True:
            params: dict[str, Any] = {"limit": page_size}
            if cursor:
                params = {"cursor": cursor}

            payload = self._request(
                "GET",
                f"/api/v1/data-tables/{table_id}/rows",
                params=params,
            )

            if not isinstance(payload, dict):
                raise N8NRequestError("Unexpected response while listing data table rows.")

            batch = payload.get("data")
            if not isinstance(batch, list):
                raise N8NRequestError("Unexpected response while listing data table rows.")

            for item in batch:
                if isinstance(item, dict):
                    rows.append(item)

            next_cursor = payload.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break

            cursor = next_cursor

        return rows

    def insert_data_table_rows(
        self,
        table_id: str,
        rows: list[dict[str, Any]],
    ) -> int:
        """Insert rows into one Data Table."""

        if not table_id:
            raise N8NRequestError("Data Table ID is required.")
        if not isinstance(rows, list):
            raise N8NRequestError("Rows payload must be a list.")
        if not rows:
            return 0

        payload = self._request(
            "POST",
            f"/api/v1/data-tables/{table_id}/rows",
            json={"data": rows},
        )

        if isinstance(payload, dict):
            inserted = payload.get("insertedRows")
            if isinstance(inserted, int):
                return inserted

        return len(rows)

    def delete_data_table(self, table_id: str) -> None:
        """Delete one Data Table by ID."""

        if not table_id:
            raise N8NRequestError("Data Table ID is required.")

        self._request("DELETE", f"/api/v1/data-tables/{table_id}")

    def _list_paginated(
        self,
        path: str,
        action: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Collect every page from a Public API collection endpoint."""

        items: list[dict[str, Any]] = []
        base_params = dict(params or {})
        cursor: str | None = None
        while True:
            request_params = dict(base_params)
            request_params["limit"] = 250
            if cursor:
                request_params["cursor"] = cursor
            payload = self._request("GET", path, params=request_params)
            if isinstance(payload, list):
                items.extend(item for item in payload if isinstance(item, dict))
                break
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise N8NRequestError(f"Unexpected response while {action}.")
            items.extend(
                item for item in payload["data"] if isinstance(item, dict)
            )
            next_cursor = payload.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break
            cursor = next_cursor
        return items

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"

        try:
            response = requests.request(
                method=method,
                url=url,
                headers=self.headers,
                params=params,
                json=json,
                timeout=30,
            )
        except requests.RequestException as error:
            raise N8NRequestError(f"Request to n8n failed: {error}") from error

        if response.status_code == 401:
            raise N8NAuthenticationError(
                "Authentication failed for n8n API. Verify API key and permissions."
            )

        if response.status_code == 403:
            message = _extract_error_message(response)
            raise N8NAuthorizationError(
                f"Access denied for n8n API endpoint ({path}): {message}"
            )

        if response.status_code == 404 and path.startswith("/api/v1/"):
            collection_paths = {
                "/api/v1/workflows",
                "/api/v1/projects",
                "/api/v1/data-tables",
                "/api/v1/credentials",
            }
            if path in collection_paths or "/schema/" in path:
                raise N8NCompatibilityError(
                    "Required n8n Public REST API v1 endpoint is unavailable."
                )
            raise N8NNotFoundError(f"n8n asset was not found ({path}).")

        if response.status_code >= 400:
            message = _extract_error_message(response)
            raise N8NRequestError(
                f"n8n API request failed ({response.status_code}): {message}"
            )

        if response.status_code == 204 or not response.content:
            return {}

        try:
            return response.json()
        except ValueError as error:
            raise N8NRequestError("n8n API returned a non-JSON response.") from error


def _extract_error_message(response: requests.Response) -> str:
    """Best-effort extraction of API error message text."""

    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or "Unknown error"

    if isinstance(payload, dict):
        for key in ("message", "error", "detail"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value

    return "Unknown error"


def _extract_list_payload(payload: Any, action: str) -> list[dict[str, Any]]:
    """Extract list results from common Public API response envelopes."""

    if isinstance(payload, list):
        return payload

    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list):
            return data

    raise N8NRequestError(f"Unexpected response while {action}.")

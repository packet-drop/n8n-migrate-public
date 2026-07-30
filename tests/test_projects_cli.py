from __future__ import annotations

import re
import unittest
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from n8n_migrate.cli import app
from n8n_migrate.n8n.client import N8NAuthorizationError


ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")


def _strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


class ProjectsCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("n8n_migrate.commands.projects._client_from_profile")
    def test_projects_list_displays_projects(self, mock_client_from_profile) -> None:
        client = MagicMock()
        client.list_projects.return_value = [
            {"id": "personal-1", "name": "Personal", "type": "personal", "updatedAt": "2026-07-18"},
            {"id": "team-1", "name": "Packet Drop", "type": "team", "updatedAt": "2026-07-17"},
        ]
        mock_client_from_profile.return_value = client

        result = self.runner.invoke(app, ["projects", "list", "cloud"])

        self.assertEqual(0, result.exit_code)
        self.assertIn("Projects (cloud)", result.stdout)
        self.assertIn("Personal", result.stdout)
        self.assertIn("Packet Drop", result.stdout)

    @patch("n8n_migrate.commands.projects._client_from_profile")
    def test_projects_select_outputs_selected_project(self, mock_client_from_profile) -> None:
        client = MagicMock()
        client.list_projects.return_value = [
            {"id": "personal-1", "name": "Personal", "type": "personal", "updatedAt": ""},
            {"id": "team-1", "name": "Packet Drop", "type": "team", "updatedAt": ""},
        ]
        mock_client_from_profile.return_value = client

        result = self.runner.invoke(app, ["projects", "select", "cloud"], input="2\n")
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(0, result.exit_code)
        self.assertIn("Selected project 'Packet Drop' (team-1).", stdout)

    @patch("n8n_migrate.commands.projects._client_from_profile")
    def test_projects_select_id_only_uses_single_project_without_prompt(
        self, mock_client_from_profile
    ) -> None:
        client = MagicMock()
        client.list_projects.return_value = [
            {"id": "personal-1", "name": "Personal", "type": "personal", "updatedAt": ""}
        ]
        mock_client_from_profile.return_value = client

        result = self.runner.invoke(app, ["projects", "select", "cloud", "--id-only"])
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(0, result.exit_code)
        self.assertEqual("personal-1\n", stdout)

    @patch("n8n_migrate.commands.projects._client_from_profile")
    def test_projects_list_reports_license_restriction(self, mock_client_from_profile) -> None:
        client = MagicMock()
        client.list_projects.side_effect = N8NAuthorizationError(
            "Access denied for n8n API endpoint (/api/v1/projects): "
            "Your license does not allow for feat:projectRole:admin."
        )
        mock_client_from_profile.return_value = client

        result = self.runner.invoke(app, ["projects", "list", "railway"])
        stdout = _strip_ansi(result.stdout)

        self.assertEqual(1, result.exit_code)
        self.assertIn("Projects API is unavailable for this n8n instance/license.", stdout)


if __name__ == "__main__":
    unittest.main()

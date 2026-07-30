from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from n8n_migrate import config, secret_store
from n8n_migrate.cli import app


class ProfilesCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("n8n_migrate.commands.profiles.config.load_profiles", return_value={})
    def test_profiles_list_empty_state(self, _mock_load_profiles) -> None:
        result = self.runner.invoke(app, ["profiles", "list"])

        self.assertEqual(0, result.exit_code)
        self.assertIn("No profiles configured yet", result.stdout)

    @patch("n8n_migrate.commands.profiles.secret_store.set_api_key")
    @patch("n8n_migrate.commands.profiles.config.create_profile")
    def test_profiles_create_rollback_on_secret_failure(
        self, mock_create_profile, mock_set_api_key
    ) -> None:
        mock_create_profile.return_value = config.Profile(
            name="cloud",
            url="https://example.app.n8n.cloud",
            api_key_secret="n8n-migrate/cloud/api-key",
        )
        mock_set_api_key.side_effect = secret_store.SecretStoreError("keyring unavailable")

        with patch("n8n_migrate.commands.profiles.config.delete_profile") as mock_delete:
            result = self.runner.invoke(
                app,
                ["profiles", "create"],
                input="cloud\nhttps://example.app.n8n.cloud\nabc123\nabc123\n",
            )

        self.assertEqual(1, result.exit_code)
        self.assertIn("Unable to store API key", result.stdout)
        mock_delete.assert_called_once_with("cloud")

    @patch("n8n_migrate.commands.profiles.secret_store.delete_api_key")
    @patch("n8n_migrate.commands.profiles.config.delete_profile")
    @patch("n8n_migrate.commands.profiles.config.get_profile")
    def test_profiles_delete_warns_when_secret_missing(
        self, mock_get_profile, _mock_delete_profile, mock_delete_api_key
    ) -> None:
        mock_get_profile.return_value = config.Profile(
            name="cloud",
            url="https://example.app.n8n.cloud",
            api_key_secret="n8n-migrate/cloud/api-key",
        )
        mock_delete_api_key.side_effect = secret_store.SecretNotFoundError("missing")

        result = self.runner.invoke(app, ["profiles", "delete", "cloud"], input="y\n")

        self.assertEqual(0, result.exit_code)
        self.assertIn("Profile deleted. API key secret was already missing", result.stdout)

    @patch("n8n_migrate.commands.profiles.N8NClient")
    @patch("n8n_migrate.commands.profiles.secret_store.get_api_key", return_value="abc123")
    @patch("n8n_migrate.commands.profiles.config.get_profile")
    def test_profiles_test_success(
        self, mock_get_profile, _mock_get_api_key, mock_client_class
    ) -> None:
        mock_get_profile.return_value = config.Profile(
            name="cloud",
            url="https://example.app.n8n.cloud",
            api_key_secret="n8n-migrate/cloud/api-key",
        )
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        result = self.runner.invoke(app, ["profiles", "test", "cloud"])

        self.assertEqual(0, result.exit_code)
        self.assertIn("Connection successful for profile", result.stdout)
        self.assertIn("cloud", result.stdout)
        mock_client.test_connection.assert_called_once()


if __name__ == "__main__":
    unittest.main()

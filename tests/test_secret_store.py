from __future__ import annotations

import unittest
from unittest.mock import patch

from keyring import errors as keyring_errors

from n8n_migrate import secret_store


class SecretStoreTests(unittest.TestCase):
    @patch("n8n_migrate.secret_store.keyring.set_password")
    def test_set_api_key_calls_keyring(self, set_password_mock) -> None:
        secret_store.set_api_key("n8n-migrate/cloud/api-key", "abc123")
        set_password_mock.assert_called_once_with(
            secret_store.SERVICE_NAME, "n8n-migrate/cloud/api-key", "abc123"
        )

    @patch("n8n_migrate.secret_store.keyring.get_password", return_value="abc123")
    def test_get_api_key_returns_value(self, get_password_mock) -> None:
        value = secret_store.get_api_key("n8n-migrate/cloud/api-key")
        self.assertEqual("abc123", value)
        get_password_mock.assert_called_once_with(
            secret_store.SERVICE_NAME, "n8n-migrate/cloud/api-key"
        )

    @patch("n8n_migrate.secret_store.keyring.get_password", return_value=None)
    def test_get_api_key_raises_when_missing(self, _mock) -> None:
        with self.assertRaises(secret_store.SecretNotFoundError):
            secret_store.get_api_key("n8n-migrate/cloud/api-key")

    @patch(
        "n8n_migrate.secret_store.keyring.delete_password",
        side_effect=keyring_errors.PasswordDeleteError("missing"),
    )
    def test_delete_api_key_raises_not_found(self, _mock) -> None:
        with self.assertRaises(secret_store.SecretNotFoundError):
            secret_store.delete_api_key("n8n-migrate/cloud/api-key")

    @patch(
        "n8n_migrate.secret_store.keyring.set_password",
        side_effect=keyring_errors.KeyringError("backend failure"),
    )
    def test_set_api_key_maps_keyring_error(self, _mock) -> None:
        with self.assertRaises(secret_store.SecretStoreError):
            secret_store.set_api_key("n8n-migrate/cloud/api-key", "abc123")


if __name__ == "__main__":
    unittest.main()

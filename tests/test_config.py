from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from n8n_migrate import config


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._original_config_dir = os.environ.get(config.CONFIG_DIR_ENV_VAR)
        self._temp_dir = tempfile.TemporaryDirectory()
        os.environ[config.CONFIG_DIR_ENV_VAR] = self._temp_dir.name

    def tearDown(self) -> None:
        if self._original_config_dir is None:
            os.environ.pop(config.CONFIG_DIR_ENV_VAR, None)
        else:
            os.environ[config.CONFIG_DIR_ENV_VAR] = self._original_config_dir
        self._temp_dir.cleanup()

    def test_load_profiles_returns_empty_when_file_missing(self) -> None:
        profiles = config.load_profiles()
        self.assertEqual({}, profiles)

    def test_create_get_exists_delete_profile_round_trip(self) -> None:
        created = config.create_profile(
            name="cloud",
            url="https://example.app.n8n.cloud",
            api_key_secret="n8n-migrate/cloud/api-key",
        )

        self.assertEqual("cloud", created.name)
        self.assertTrue(config.profile_exists("cloud"))

        loaded = config.get_profile("cloud")
        self.assertEqual("https://example.app.n8n.cloud", loaded.url)

        config.delete_profile("cloud")
        self.assertFalse(config.profile_exists("cloud"))

    def test_create_profile_rejects_duplicate_name(self) -> None:
        config.create_profile(
            name="cloud",
            url="https://example.app.n8n.cloud",
            api_key_secret="n8n-migrate/cloud/api-key",
        )

        with self.assertRaises(config.ProfileAlreadyExistsError):
            config.create_profile(
                name="cloud",
                url="https://another.example",
                api_key_secret="n8n-migrate/cloud2/api-key",
            )

    def test_get_profile_raises_when_missing(self) -> None:
        with self.assertRaises(config.ProfileNotFoundError):
            config.get_profile("missing")

    def test_load_profiles_raises_for_invalid_toml(self) -> None:
        file_path = config.get_profiles_file_path()
        Path(file_path).parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text("[profiles.cloud\nurl = \"bad\"", encoding="utf-8")

        with self.assertRaises(config.ConfigError):
            config.load_profiles()


if __name__ == "__main__":
    unittest.main()

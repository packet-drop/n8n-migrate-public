from __future__ import annotations

from pathlib import Path
import tomllib
import unittest

from typer import rich_utils
from typer.testing import CliRunner

from n8n_migrate import __version__
from n8n_migrate.cli import app
from n8n_migrate.commands import help_text


class CliHelpStyleTests(unittest.TestCase):
    def test_cli_and_package_metadata_versions_match(self) -> None:
        pyproject = tomllib.loads(
            (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        )
        self.assertEqual("1.0.0", __version__)
        self.assertEqual(__version__, pyproject["project"]["version"])
        result = CliRunner().invoke(app, ["version"])
        self.assertEqual(0, result.exit_code)
        self.assertEqual(f"n8n-migrate v{__version__}", result.stdout.strip())

    def test_every_command_help_renders(self) -> None:
        command_paths = [
            [],
            ["version"],
            ["profiles"],
            ["profiles", "list"],
            ["profiles", "create"],
            ["profiles", "test"],
            ["profiles", "delete"],
            ["projects"],
            ["projects", "list"],
            ["projects", "select"],
            ["credentials"],
            ["credentials", "list"],
            ["credentials", "recreate"],
            ["data-tables"],
            ["data-tables", "list"],
            ["data-tables", "export"],
            ["data-tables", "import"],
            ["data-tables", "migrate"],
            ["workflows"],
            ["workflows", "list"],
            ["workflows", "export"],
            ["workflows", "import"],
            ["workflows", "migrate"],
            ["migration"],
            ["migration", "start"],
            ["migration", "nuke-destination"],
        ]

        runner = CliRunner()
        for path in command_paths:
            with self.subTest(command=" ".join(path) or "root"):
                result = runner.invoke(app, [*path, "--help"])
                self.assertEqual(0, result.exit_code, result.output)
                self.assertIn("Usage:", result.output)

    def test_root_help_explains_dependency_order(self) -> None:
        result = CliRunner().invoke(app, ["--help"])

        self.assertEqual(0, result.exit_code)
        self.assertIn("Recommended migration order", result.output)
        self.assertIn("Recreate or confirm credentials", result.output)
        self.assertIn("Migrate dependencies such as data tables", result.output)
        self.assertEqual("", rich_utils.STYLE_HELPTEXT)
        self.assertIn("Common direct commands", result.output)
        self.assertIn("More help", result.output)
        self.assertIn("configured profiles named", result.output)
        self.assertIn("n8n-migrate profiles list", result.output)

    def test_examples_identify_profile_names_and_sample_ids(self) -> None:
        runner = CliRunner()
        profile_example = runner.invoke(app, ["data-tables", "list", "--help"])
        id_example = runner.invoke(app, ["workflows", "migrate", "--help"])
        profile_text = " ".join(profile_example.output.split())
        id_text = " ".join(id_example.output.split())

        self.assertEqual(0, profile_example.exit_code)
        self.assertIn("configured profiles named", profile_text)
        self.assertIn("Replace them with names shown", profile_text)
        self.assertEqual(0, id_example.exit_code)
        self.assertIn("IDs shown below are illustrative", id_text)
        self.assertIn("corresponding list command", id_text)

    def test_workflow_migrate_help_documents_repeatable_source_id_and_default(self) -> None:
        result = CliRunner().invoke(app, ["workflows", "migrate", "--help"])
        compact = " ".join(result.output.split())

        self.assertEqual(0, result.exit_code)
        self.assertIn("Source workflow ID to", compact)
        self.assertIn("repeat this", compact)
        self.assertIn("option to select", compact)
        self.assertIn("[default:", compact)
        self.assertIn("map-credentials]", compact)
        self.assertIn("source-workflow-123", compact)

    def test_nuke_help_uses_red_warning_and_tenant_wording(self) -> None:
        result = CliRunner().invoke(
            app, ["migration", "nuke-destination", "--help"], color=True
        )

        self.assertEqual(0, result.exit_code)
        self.assertIn("does not delete or modify the local profile", result.output)
        self.assertIn("[bold bright_red]WARNING", help_text.NUKE_HELP)

    def test_error_help_uses_high_contrast_command_color(self) -> None:
        result = CliRunner().invoke(app, ["not-a-command"], color=True)

        self.assertNotEqual(0, result.exit_code)
        self.assertIn("Try", result.output)
        self.assertIn("bright_cyan", rich_utils.RICH_HELP)
        self.assertEqual("", rich_utils.STYLE_ERRORS_SUGGESTION)
        self.assertNotIn("\x1b[34m'n8n-migrate", result.output)


if __name__ == "__main__":
    unittest.main()

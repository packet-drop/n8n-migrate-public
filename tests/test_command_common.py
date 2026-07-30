from __future__ import annotations

import unittest
from unittest.mock import patch

from n8n_migrate.commands import common


class InteractiveSpacingTests(unittest.TestCase):
    @patch("n8n_migrate.commands.common.typer.echo")
    @patch("prompt_toolkit.prompt", return_value="secret")
    @patch("sys.stdout.isatty", return_value=True)
    @patch("sys.stdin.isatty", return_value=True)
    def test_masked_prompt_uses_password_processor_when_interactive(
        self, _stdin_tty, _stdout_tty, prompt, echo
    ) -> None:
        self.assertEqual("secret", common.spaced_masked_prompt("Password"))
        prompt.assert_called_once_with("Password: ", is_password=True)
        echo.assert_called_once_with()

    @patch("n8n_migrate.commands.common.spaced_prompt", return_value="secret")
    @patch("sys.stdout.isatty", return_value=False)
    @patch("sys.stdin.isatty", return_value=False)
    def test_masked_prompt_uses_hidden_fallback_when_not_interactive(
        self, _stdin_tty, _stdout_tty, spaced_prompt
    ) -> None:
        self.assertEqual("secret", common.spaced_masked_prompt("Password"))
        spaced_prompt.assert_called_once_with("Password", hide_input=True)

    @patch("n8n_migrate.commands.common.typer.echo")
    @patch("n8n_migrate.commands.common.typer.prompt", return_value="NUKE railway")
    def test_danger_prompt_uses_terminal_color(self, prompt, echo) -> None:
        self.assertEqual(
            "NUKE railway",
            common.spaced_danger_prompt(
                "Type 'NUKE railway'", highlight="NUKE railway"
            ),
        )
        styled_text = prompt.call_args.args[0]
        self.assertIn("\x1b[", styled_text)
        self.assertIn("Type '", styled_text)
        self.assertIn("NUKE railway", styled_text)
        self.assertIn("\x1b[97m", styled_text)
        echo.assert_called_once_with()

    @patch("n8n_migrate.commands.common.typer.echo")
    @patch("n8n_migrate.commands.common.typer.prompt", return_value="answer")
    def test_spaced_prompt_adds_blank_line_after_response(self, prompt, echo) -> None:
        self.assertEqual("answer", common.spaced_prompt("Question"))
        prompt.assert_called_once_with("Question")
        echo.assert_called_once_with()

    @patch("n8n_migrate.commands.common.typer.echo")
    @patch("n8n_migrate.commands.common.typer.confirm", return_value=True)
    def test_spaced_confirm_adds_blank_line_after_response(self, confirm, echo) -> None:
        self.assertTrue(common.spaced_confirm("Continue?", default=True))
        confirm.assert_called_once_with("Continue?", default=True)
        echo.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()

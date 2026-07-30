import typer
from typer import rich_utils

from n8n_migrate import __version__
from n8n_migrate.commands import credentials, data_tables, migration, profiles, projects, workflow
from n8n_migrate.commands import help_text

# Typer defaults error-help commands to ANSI blue, which is difficult to read on
# common dark terminal backgrounds. Keep the suggestion at normal intensity and
# render the command itself in the same bright cyan family as our CLI options.
rich_utils.STYLE_ERRORS_SUGGESTION = ""
rich_utils.STYLE_HELPTEXT = ""
rich_utils.RICH_HELP = rich_utils.RICH_HELP.replace(
    "[blue]", "[bold bright_cyan]"
)

app = typer.Typer(
    name="n8n-migrate",
    help=help_text.ROOT_HELP,
    epilog=help_text.ROOT_EPILOG,
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@app.callback()
def main() -> None:
    """n8n-migrate command line interface."""
    pass

@app.command()
def version() -> None:
    """Show the installed n8n-migrate version."""
    typer.echo(f"n8n-migrate v{__version__}")

app.add_typer(profiles.app, name="profiles")    
app.add_typer(projects.app, name="projects")
app.add_typer(workflow.app, name="workflows")
app.add_typer(data_tables.app, name="data-tables")
app.add_typer(credentials.app, name="credentials")
app.add_typer(migration.app, name="migration")

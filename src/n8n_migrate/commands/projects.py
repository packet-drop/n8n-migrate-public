from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from n8n_migrate.commands.common import spaced_prompt

from n8n_migrate.commands.common import client_from_profile
from n8n_migrate.commands import help_text
from n8n_migrate.n8n.client import N8NAuthorizationError, N8NClientError
from n8n_migrate.n8n.models import ProjectSummary
from n8n_migrate.services.projects import ProjectServiceError, summarize_projects

app = typer.Typer(
    help=help_text.PROJECTS_HELP,
    epilog=help_text.examples(
        "n8n-migrate projects list cloud",
        "n8n-migrate projects select cloud --id-only",
    ),
    rich_markup_mode="rich",
)
console = Console()


@app.command("list", epilog=help_text.PROJECT_LIST_EPILOG)
def list_projects(
    profile: Annotated[str, typer.Argument(help="Configured profile name to query.")],
) -> None:
    """List accessible projects from a configured profile."""

    projects = _load_projects(profile, action="list")
    if not projects:
        console.print(f"No projects found in profile '{profile}'.")
        return

    console.print(_projects_table(profile, projects, include_index=False))


@app.command("select", epilog=help_text.PROJECT_SELECT_EPILOG)
def select_project(
    profile: Annotated[str, typer.Argument(help="Configured profile name to query.")],
    id_only: bool = typer.Option(
        False,
        "--id-only",
        help="Print only the selected project ID.",
    ),
) -> None:
    """Interactively select a project from a configured profile."""

    projects = _load_projects(profile, action="select")
    if not projects:
        console.print(f"No projects found in profile '{profile}'.")
        raise typer.Exit(code=1)

    if len(projects) == 1:
        selected = projects[0]
    else:
        console.print(_projects_table(profile, projects, include_index=True))
        selected = _prompt_for_project(projects)

    if id_only:
        console.print(selected.id)
        return

    console.print(f"Selected project '{selected.name}' ({selected.id}).")


def _load_projects(profile: str, *, action: str) -> list[ProjectSummary]:
    client = _client_from_profile(profile)

    try:
        return summarize_projects(client.list_projects())
    except N8NAuthorizationError as error:
        if _is_projects_feature_unavailable(error):
            console.print(
                "Projects API is unavailable for this n8n instance/license. "
                "Use --project-id where supported or continue with non-project commands."
            )
            raise typer.Exit(code=1) from error

        console.print(f"Unable to {action} projects for '{profile}': {error}")
        raise typer.Exit(code=1) from error
    except N8NClientError as error:
        console.print(f"Unable to {action} projects for '{profile}': {error}")
        raise typer.Exit(code=1) from error
    except ProjectServiceError as error:
        console.print(f"Unable to {action} projects for '{profile}': {error}")
        raise typer.Exit(code=1) from error


def _client_from_profile(profile_name: str):
    try:
        return client_from_profile(profile_name, console)
    except SystemExit as error:
        raise typer.Exit(code=error.code) from error


def _projects_table(
    profile: str, projects: list[ProjectSummary], *, include_index: bool
) -> Table:
    table = Table(title=f"Projects ({profile})")
    if include_index:
        table.add_column("#")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Type")
    table.add_column("Updated")

    for index, project in enumerate(projects, start=1):
        row = [project.id, project.name, project.type, project.updated_at]
        if include_index:
            row.insert(0, str(index))
        table.add_row(*row)

    return table


def _prompt_for_project(projects: list[ProjectSummary]) -> ProjectSummary:
    while True:
        selection = spaced_prompt("Select project number", type=int)
        if 1 <= selection <= len(projects):
            return projects[selection - 1]
        console.print(f"Please enter a number between 1 and {len(projects)}.")


def _is_projects_feature_unavailable(error: N8NAuthorizationError) -> bool:
    message = str(error).lower()
    return (
        "feat:projectrole:admin" in message
        or "license does not allow" in message
        or "access denied for n8n api endpoint (/api/v1/projects)" in message
    )

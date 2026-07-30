from __future__ import annotations


def examples(*commands: str, note: str = "") -> str:
    blocks = ["[bold]Examples[/bold]"]
    if any(_uses_example_profile_names(command) for command in commands):
        blocks.append(
            'These examples use configured profiles named [bold]"cloud"[/bold] and '
            '[bold]"railway"[/bold]. Replace them with names shown by '
            '[bold]n8n-migrate profiles list[/bold].'
        )
    if any(_uses_example_asset_id(command) for command in commands):
        blocks.append(
            "Asset and project IDs shown below are illustrative. Replace them with "
            "source or destination IDs returned by the corresponding list command."
        )
    blocks.extend(_command_line(command) for command in commands)
    if note:
        blocks.append(f"\n\n{note}")
    return "\n\n".join(blocks)


def _uses_example_profile_names(command: str) -> bool:
    return " cloud" in command or " railway" in command


def _uses_example_asset_id(command: str) -> bool:
    return any(
        marker in command
        for marker in (
            "credential-123",
            "credential-456",
            "project-123",
            "project-456",
            "source-project",
            "destination-project",
            "table-123",
            "table-456",
            "workflow-123",
            "workflow-456",
        )
    )


def _command_line(command: str) -> str:
    executable, separator, remainder = command.partition(" ")
    suffix = f" {remainder}" if separator else ""
    return (
        f"[bright_cyan]>[/bright_cyan] [bold]{executable}[/bold]{suffix}"
    )


def _section(title: str, *lines: str) -> str:
    return "\n\n".join([f"[bold]{title}[/bold]", *lines])


ROOT_HELP = """Migrate assets between compatible n8n instances.

Use the guided migration for an end-to-end migration, or use direct commands to inspect and migrate individual asset types.

[bold]Recommended migration order[/bold]

1. Recreate or confirm credentials in the destination.
2. Migrate dependencies such as data tables.
3. Migrate workflows and map their destination dependencies.

The guided migration follows this dependency-safe order automatically. When using direct commands, operators should follow the same order."""

ROOT_EPILOG = "\n\n\n\n".join(
    (
        _section(
            "Example values",
            'The commands below use configured profiles named [bold]"cloud"[/bold] and [bold]"railway"[/bold]. Replace them with profile names shown by [bold]n8n-migrate profiles list[/bold].',
        ),
        _section(
            "Quick start",
            _command_line("n8n-migrate profiles create"),
            _command_line("n8n-migrate profiles test cloud"),
            _command_line("n8n-migrate migration start"),
        ),
        _section(
            "Common direct commands",
            _command_line(
                "n8n-migrate credentials recreate --source cloud --destination railway --all"
            ),
            _command_line(
                "n8n-migrate data-tables migrate --source cloud --destination railway --all"
            ),
            _command_line(
                "n8n-migrate workflows migrate --source cloud --destination railway --all"
            ),
            _command_line(
                "n8n-migrate migration nuke-destination --destination railway"
            ),
        ),
        _section(
            "More help",
            "Use the same layered pattern at any level:",
            _command_line("n8n-migrate COMMAND --help"),
            _command_line("n8n-migrate COMMAND SUBCOMMAND --help"),
        ),
    )
)

PROFILES_HELP = """Manage saved n8n environment profiles.

Profiles contain a name and n8n base URL. API keys are stored separately in the operating system credential store and are never displayed.

Complete migrations and destination nuke operations require API keys with all permissions needed for the selected assets. The profile test verifies authentication and basic API compatibility, but cannot prove mutation permissions without changing the tenant."""

PROJECTS_HELP = """List and select n8n projects accessible through a profile.

Project support and accessible project counts depend on the n8n subscription, license, and API-key permissions. Cloud Personal and Community environments may be limited to a personal project or may not expose the Projects API.

If Projects API access is unavailable, n8n-migrate reports the limitation without preventing commands that do not require project selection."""

CREDENTIALS_HELP = """List credential metadata and recreate credentials.

n8n does not expose stored credential secrets through its Public API. n8n-migrate recreates credential definitions while securely prompting the operator for values. Secret values are never displayed or stored by the tool."""

DATA_TABLES_HELP = "List, export, import, and migrate n8n data tables and rows."

WORKFLOWS_HELP = """List, export, import, and migrate n8n workflows.

Archived workflows are excluded from normal listings, --all selection, and guided migration. Imported workflows remain inactive and unpublished for operator review."""

MIGRATION_HELP = "Run guided migration orchestration or clear supported assets from a destination n8n tenant."

PROFILE_LIST_EPILOG = examples("n8n-migrate profiles list")
PROFILE_CREATE_EPILOG = examples(
    "n8n-migrate profiles create",
    note=(
        "The API key is hidden during entry and stored in the operating system "
        "credential store, not in the profile configuration file."
    ),
)
PROFILE_DELETE_EPILOG = examples(
    "n8n-migrate profiles delete railway",
    note="Deleting a local profile does not modify the referenced n8n tenant.",
)
PROFILE_TEST_EPILOG = examples(
    "n8n-migrate profiles test cloud",
    "n8n-migrate profiles test railway",
)

PROJECT_LIST_EPILOG = examples("n8n-migrate projects list cloud")
PROJECT_SELECT_EPILOG = examples(
    "n8n-migrate projects select cloud",
    "n8n-migrate projects select cloud --id-only",
    note="If only one project is accessible, it is selected automatically.",
)

CREDENTIAL_LIST_EPILOG = examples(
    "n8n-migrate credentials list cloud",
    note="Credential secret values are never retrieved or displayed.",
)
CREDENTIAL_RECREATE_EPILOG = examples(
    "n8n-migrate credentials recreate --source cloud --destination railway --all",
    "n8n-migrate credentials recreate --source cloud --destination railway --credential-id source-credential-123 --credential-id source-credential-456",
    "n8n-migrate credentials recreate --source cloud --destination railway --credential-id source-credential-123 --destination-project-id project-456",
    note=(
        "At least one --credential-id or --all is required. Source and destination "
        "must differ. OAuth credentials may require manual destination authorization."
    ),
)

DATA_TABLE_LIST_EPILOG = examples(
    "n8n-migrate data-tables list cloud",
    "n8n-migrate data-tables list cloud --project-id project-123",
)
DATA_TABLE_EXPORT_EPILOG = examples(
    "n8n-migrate data-tables export cloud table-123 --output exports/watchlist.json",
    note="The command refuses to overwrite an existing output file.",
)
DATA_TABLE_IMPORT_EPILOG = examples(
    "n8n-migrate data-tables import railway exports/watchlist.json",
    "n8n-migrate data-tables import railway exports/watchlist.json --project-id project-123",
    note="The imported data table receives a new destination ID.",
)
DATA_TABLE_MIGRATE_EPILOG = examples(
    "n8n-migrate data-tables migrate --source cloud --destination railway --all",
    "n8n-migrate data-tables migrate --source cloud --destination railway --table-id source-table-123 --table-id source-table-456",
    "n8n-migrate data-tables migrate --source cloud --destination railway --all --source-project-id source-project --destination-project-id destination-project",
    note=(
        "At least one --table-id or --all is required. Migration Results show each "
        "source row count and the number of rows copied."
    ),
)

WORKFLOW_LIST_EPILOG = examples(
    "n8n-migrate workflows list cloud",
    note="Archived workflows are not displayed.",
)
WORKFLOW_EXPORT_EPILOG = examples(
    "n8n-migrate workflows export cloud workflow-123 --output exports/workflow.json",
    note="The command refuses to overwrite an existing output file.",
)
WORKFLOW_IMPORT_EPILOG = examples(
    "n8n-migrate workflows import railway exports/workflow.json",
    note=(
        "The workflow receives a new destination ID and remains inactive and "
        "unpublished. Review all dependencies before publication."
    ),
)
WORKFLOW_MIGRATE_EPILOG = examples(
    "n8n-migrate workflows migrate --source cloud --destination railway --all",
    "n8n-migrate workflows migrate --source cloud --destination railway --workflow-id source-workflow-123 --workflow-id source-workflow-456",
    "n8n-migrate workflows migrate --source cloud --destination railway --all --no-map-credentials",
    note=(
        "Archived workflows are excluded from --all. Credential mapping is enabled "
        "when neither mapping option is supplied. Migrated workflows remain inactive "
        "and unpublished."
    ),
)

MIGRATION_START_HELP = """Start the interactive guided migration.

The guided flow can select or create profiles, migrate all supported asset types, optionally clear the destination tenant, and display structured results. A full migration runs Credentials -> data tables -> Workflows. Migrated workflows remain inactive and unpublished."""
MIGRATION_START_EPILOG = examples("n8n-migrate migration start")

NUKE_HELP = """Clear supported assets from the n8n tenant referenced by a destination profile to prepare that tenant for a new migration.

This command does not delete or modify the local profile. The profile identifies and authenticates to the destination n8n tenant.

[bold bright_red]WARNING[/bold bright_red]

This operation archives every accessible unarchived workflow and permanently deletes every accessible data table, its rows, and every accessible credential owned by the API user. It does not modify local profiles, projects, users, folders, tags, executions, or instance settings.

The destination API key must have all workflow archive, data table delete, and credential delete permissions required for the inventoried assets. Mutation authorization is validated during execution because it cannot be proven safely in advance.

The command displays the destination profile, tenant URL, and affected inventory before requiring the exact typed confirmation: NUKE PROFILE."""
NUKE_EPILOG = examples(
    "n8n-migrate migration nuke-destination --destination railway"
)

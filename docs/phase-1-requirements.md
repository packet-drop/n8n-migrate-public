# n8n-migrate Phase 1 Requirements

> Phase 1 is implemented. These requirements remain the historical baseline;
> see [Phase 2 Requirements](./phase-2-requirements.md) for the next planned
> behavior.

## Overview

`n8n-migrate` is a human-run Python CLI tool for migrating assets between compatible n8n instances.

The primary tested path for Phase 1 is:

```text
n8n Cloud → self-hosted n8n on Railway
```

The implementation should remain generic enough to support other compatible source and destination n8n instances.

Phase 1 focuses on workflow and Data Table migration.

## Product Goal

Phase 1 should deliver a guided, human-run migration experience for workflows
and Data Tables.

The user should be able to configure named n8n profiles, securely store API
keys, test connectivity, discover workflows and Data Tables, and migrate
selected assets from a source n8n instance to a destination n8n instance.

The primary guided command is:

```powershell
n8n-migrate migration start
```

Direct commands should also be supported for users who want precise, scriptable operations.

## Technical Stack

Use the existing project stack:

- Python 3.11+
- Typer for CLI commands
- Rich for human-friendly terminal output
- requests for HTTP calls
- keyring for local secret storage
- tomllib for reading TOML profile config
- setuptools with `src/` project layout

## Package Naming

Repository/distribution/CLI name:

```text
n8n-migrate
```

Python import package name:

```text
n8n_migrate
```

Example CLI usage:

```powershell
n8n-migrate version
```

Example Python import:

```python
from n8n_migrate.cli import app
```

## Current Intended Project Structure

```text
n8n-migrate/
├── .gitignore
├── LICENSE
├── README.md
├── main.py
├── pyproject.toml
│
├── src/
│   └── n8n_migrate/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── secret_store.py
│       │
│       ├── commands/
│       │   ├── __init__.py
│       │   ├── common.py
│       │   ├── projects.py
│       │   ├── profiles.py
│       │   ├── data_tables.py
│       │   ├── workflow.py
│       │   └── migration.py
│       │
│       ├── n8n/
│       │   ├── __init__.py
│       │   ├── client.py
│       │   └── models.py
│       │
│       └── services/
│           ├── __init__.py
│           ├── projects.py
│           ├── data_tables.py
│           ├── workflows.py
│           └── migration.py
│
├── docs/
│   ├── architecture.md
│   └── adr/
│       ├── README.md
│       ├── ADR-0001-use-toml-profiles.md
│       ├── ADR-0002-use-keyring-for-secrets.md
│       ├── ADR-0003-support-interactive-and-one-shot-cli.md
│       ├── ADR-0004-phase-1-workflows-data-tables.md
│       └── ADR-0005-guided-migration-orchestration.md
│
└── tests/
    └── __init__.py
```

Module ownership is:

- `commands/migration.py`: Typer command and interactive prompts
- `services/migration.py`: migration-plan construction, execution coordination,
  and result aggregation
- `services/workflows.py`: reusable single-workflow export, normalization,
  import, and migration operations
- `services/data_tables.py`: reusable single-table export, normalization,
  import, and migration operations
- `n8n/client.py`: raw Public REST API calls

## Phase 1 Scope

Phase 1 includes:

- CLI foundation
- Profile management
- Secure API key storage and retrieval
- n8n connectivity testing
- Workflow discovery
- Workflow export
- Workflow normalization for import
- Workflow import
- One-shot workflow migration
- Guided workflow migration
- Data Table discovery
- Data Table export
- Data Table import
- One-shot Data Table migration
- Guided Data Table migration
- Migration summary output
- Clear warnings about credentials not being migrated

Phase 1 excludes:

- Credential migration
- Environment variable migration
- Execution history migration
- Workflow diffing
- Resumable migrations
- Rollback
- Backup and restore
- Full post-migration validation
- Complex overwrite/update strategies
- Automated workflow activation after import

## Architecture Requirements

The application must follow this layering model:

```text
CLI commands
    ↓
Migration orchestration
    ↓
Asset services
    ↓
n8n API client
    ↓
n8n Public API
```

CLI commands should be thin.

CLI commands may:

- Parse arguments
- Prompt for user input
- Render terminal output
- Call service or orchestration functions

CLI commands must not contain core migration business logic.

Migration logic must live in reusable service-layer functions.

The guided migration flow must orchestrate reusable functions. It must not become a giant wizard blob.

Direct commands and guided migration should use the same underlying service functions.

## Config Requirements

Profile configuration must be stored as TOML.

The default config directory should be:

```text
~/.n8n-migrate
```

The default profile config file should be:

```text
~/.n8n-migrate/profiles.toml
```

The config directory should be overridable by environment variable:

```text
N8N_MIGRATE_CONFIG_DIR
```

This allows tests to use a temporary config directory without touching the user’s real config.

## Profile TOML Schema

Profiles should be stored under the top-level `profiles` table.

Example:

```toml
[profiles.cloud]
url = "https://example.app.n8n.cloud"
api_key_secret = "n8n-migrate/cloud/api-key"

[profiles.railway]
url = "https://flows.packetdrop.io"
api_key_secret = "n8n-migrate/railway/api-key"
```

Each TOML profile table requires:

- `url`
- `api_key_secret`

The profile name exists only as the TOML table key. For example, `cloud` in
`[profiles.cloud]` becomes `Profile.name` when the file is loaded. A separate
`name` field must not be stored inside the TOML table.

The actual API key must not be stored in this TOML file.

## Profile Name Requirements

Profile names should be simple and CLI-safe.

Allowed characters:

```text
A-Z
a-z
0-9
_
-
```

Valid examples:

```text
cloud
railway
dev
test-env
home_lab
```

Invalid examples:

```text
my cloud
prod!
railway/n8n
```

## config.py Requirements

`src/n8n_migrate/config.py` should own non-secret profile config.

It should define a `Profile` dataclass with:

```python
@dataclass(frozen=True)
class Profile:
    name: str
    url: str
    api_key_secret: str
```

It should define config-related exceptions:

```python
ConfigError
ProfileNotFoundError
ProfileAlreadyExistsError
InvalidProfileError
```

It should expose these functions:

```python
get_config_dir() -> Path
get_profiles_file_path() -> Path
load_profiles() -> dict[str, Profile]
save_profiles(profiles: dict[str, Profile]) -> None
get_profile(name: str) -> Profile
create_profile(name: str, url: str, api_key_secret: str) -> Profile
delete_profile(name: str) -> None
profile_exists(name: str) -> bool
```

Implementation notes:

- `load_profiles()` should return an empty dictionary if the profile config file does not exist.
- `save_profiles()` should create the config directory if needed.
- Invalid TOML should raise `ConfigError`.
- Missing profile fields should raise `ConfigError` or `InvalidProfileError`.
- Duplicate profile creation should raise `ProfileAlreadyExistsError`.
- Looking up a missing profile should raise `ProfileNotFoundError`.

## Secret Storage Requirements

API keys must be stored using `keyring`.

The module should be named:

```text
secret_store.py
```

Do not name it `secrets.py`, because that conflicts conceptually with Python’s standard library `secrets` module.

`src/n8n_migrate/secret_store.py` should expose:

```python
set_api_key(secret_name: str, api_key: str) -> None
get_api_key(secret_name: str) -> str
delete_api_key(secret_name: str) -> None
```

Secrets must not be stored in:

- TOML files
- `.env` files
- Source code
- Documentation
- Test fixtures with real values

Secret names should use stable references such as:

```text
n8n-migrate/cloud/api-key
n8n-migrate/railway/api-key
```

## Compatibility Contract

Phase 1 supports n8n 2.x instances that expose the n8n Public REST API v1.

Both source and destination profiles must support API-key authentication using
the `X-N8N-API-KEY` header and the required workflow and Data Table
operations:

```text
GET  /api/v1/workflows
GET  /api/v1/workflows/{id}
POST /api/v1/workflows
GET  /api/v1/data-tables
GET  /api/v1/data-tables/{id}
POST /api/v1/data-tables
GET  /api/v1/data-tables/{id}/rows
POST /api/v1/data-tables/{id}/rows
```

The source and destination minor versions do not need to match exactly. Both
instances must:

- Be n8n 2.x
- Expose Public REST API v1
- Allow API-key access to the required workflow and Data Table endpoints
- Pass the runtime capability check used by `profiles test`

n8n 1.x is unsupported in Phase 1. A future n8n major version is unsupported
until its workflow and Data Table APIs and workflow publication behavior are
revalidated.

For each `n8n-migrate` release, the README should record:

- The exact self-hosted n8n version used for end-to-end testing
- The date the migration was tested against n8n Cloud
- The n8n Cloud version, when the instance exposes it

## n8n API Client Requirements

`src/n8n_migrate/n8n/client.py` should define an API client responsible for direct n8n Public API interaction.

The client should not know about Typer, Rich, prompts, migration plans, or guided flows.

The client should be initialized with:

```python
base_url: str
api_key: str
```

The client should expose:

```python
test_connection()
list_workflows()
get_workflow(workflow_id)
create_workflow(payload)
list_data_tables(project_id=None)
get_data_table(table_id)
create_data_table(payload)
list_data_table_rows(table_id)
insert_data_table_rows(table_id, rows)
```

Client responsibilities:

- Normalize the base URL
- Build API URLs
- Add authentication headers
- Send HTTP requests
- Handle HTTP errors
- Return parsed JSON data
- Raise meaningful client errors

`test_connection()` should perform a non-destructive capability check against
`GET /api/v1/workflows` with a minimal page size when supported. It should fail
with a clear compatibility error when authentication fails, Public REST API v1
is unavailable, or a required operation is unsupported.

## Workflow Service Requirements

`src/n8n_migrate/services/workflows.py` should contain reusable workflow operations.

It should expose:

```python
export_workflow(source_client, workflow_id)
normalize_workflow_for_import(workflow)
import_workflow(destination_client, workflow)
migrate_workflow(source_client, destination_client, workflow_id)
```

Responsibilities:

- Export one workflow from a source n8n instance
- Normalize the exported payload for creation in the destination instance
- Import the normalized workflow into the destination instance
- Migrate one workflow end to end
- Return structured results to the caller

The workflow service layer must be usable by both:

```powershell
n8n-migrate workflows migrate --source cloud --destination railway --workflow-id abc123
```

and:

```powershell
n8n-migrate migration start
```

## Workflow Normalization Requirements

Exported workflow payloads may include source-instance-specific or read-only fields.

Before import, the tool should normalize the workflow payload.

Fields to remove or adjust include:

- Source workflow ID
- Created timestamp
- Updated timestamp
- Source active or published state
- Instance-specific metadata
- Fields rejected by the destination create endpoint

For Phase 1, every imported workflow must remain in a non-production state.

The tool must:

- Never preserve the source workflow's active or published state
- Never call a publish or activate operation during import or migration
- Require `active` to be `false` when the destination API exposes that field
- Require the workflow to remain unpublished when the destination uses
  draft/published terminology
- Treat inability to verify the non-production state as an import failure

The exact field allowlist should be refined against the supported n8n 2.x
Public API during implementation, but this safety behavior is mandatory.

## Migration Orchestration Requirements

`src/n8n_migrate/services/migration.py` should coordinate multi-step migration flows.

It should expose functions such as:

```python
build_workflow_migration_plan(source, destination, selected_workflows)
execute_workflow_migration_plan(plan)
summarize_migration_results(results)
```

The migration orchestration layer is responsible for:

- Taking selected source and destination profiles
- Taking an asset type and selected assets
- Building a plan before changing the destination instance
- Executing the plan
- Collecting structured results
- Preparing summary information for CLI output

The orchestration layer should not directly perform raw HTTP calls. It should
use asset services and n8n client objects.

## Migration Plan Requirements

A workflow migration plan should represent what will happen before anything is changed.

A plan should include:

- Source profile name
- Destination profile name
- Selected workflows
- Workflow IDs
- Workflow names
- Planned operation for each workflow

For Phase 1, the only planned operation is:

```text
Import selected source workflows into the destination as new workflows.
```

Future update, overwrite, skip, diff, or merge behavior is out of scope.

## Migration Result Requirements

Migration execution should return structured results.

Each workflow result should include:

- Source workflow ID
- Source workflow name
- Destination workflow ID, if created
- Status
- Error message, if failed

Phase 1 supports only these per-workflow status values:

```text
success
failed
```

A failure for one workflow should not prevent the remaining workflows in an
already-confirmed migration plan from being attempted. User cancellation must
occur before execution and should be reported for the overall operation, not
as a per-workflow status.

The CLI should render these results in a human-readable migration summary.

## CLI Requirements

The root CLI should support:

```powershell
n8n-migrate --help
n8n-migrate version
```

The current expected version output is:

```text
n8n-migrate v0.1.0
```

The CLI should include command groups for:

```text
profiles
projects
workflows
data-tables
migration
```

## Profiles CLI Requirements

The `profiles` command group should support:

```powershell
n8n-migrate profiles list
n8n-migrate profiles create
n8n-migrate profiles delete <name>
n8n-migrate profiles test <name>
```

### profiles list

Should display configured profiles.

Must show:

- Profile name
- URL
- API key secret reference

Must not show:

- Actual API keys

If no profiles exist, show a friendly message.

### profiles create

Should create a new profile and store its API key securely.

It should gather:

- Profile name
- n8n base URL
- API key

The TOML config should store:

- URL
- API key secret reference

The API key should be stored in keyring.

The generated default secret name should be:

```text
n8n-migrate/<profile-name>/api-key
```

### profiles delete

Should delete a profile from TOML config.

It should also delete the matching API key from keyring when possible.

It should ask for confirmation before deletion unless a future force option is added.

### profiles test

Should load the profile, retrieve the API key from keyring, create an n8n API client, and test connectivity.

It should display a clear success or failure message.

## Workflows CLI Requirements

The `workflows` command group should support:

```powershell
n8n-migrate workflows list <profile>
n8n-migrate workflows export <profile> <workflow-id> --output <workflow-file>
n8n-migrate workflows import <destination-profile> <workflow-file>
n8n-migrate workflows migrate --source <source-profile> --destination <destination-profile> --workflow-id <workflow-id>
```

### workflows list

Should list workflows from a configured n8n profile.

Display useful fields when available:

- Workflow ID
- Workflow name
- Active state
- Updated date

### workflows export

Should export one workflow from a source profile to the path supplied by the
required `--output` option.

Phase 1 export behavior is:

- Write one UTF-8 JSON file
- Pretty-print the JSON with deterministic indentation
- End the file with a newline
- Fail if the output path already exists
- Print only a short success message and output path to standard output
- Never print the full workflow JSON to standard output

Overwrite support and alternate output formats are out of scope for Phase 1.

### workflows import

Should import one workflow JSON payload into a destination profile.

The payload should be normalized before creation.

Imported workflows must remain unpublished or inactive. This requirement is
not optional in Phase 1.

### workflows migrate

Should migrate one workflow directly from source to destination.

This command should use the same service function as guided migration.

## Data Tables CLI Requirements

The `data-tables` command group should support:

```powershell
n8n-migrate data-tables list <profile> [--project-id <project-id>]
n8n-migrate data-tables export <profile> <table-id> --output <table-file>
n8n-migrate data-tables import <destination-profile> <table-file> [--project-id <project-id>]
n8n-migrate data-tables migrate --source <source-profile> --destination <destination-profile> --table-id <table-id>
```

## Guided Migration CLI Requirements

The guided migration command should be:

```powershell
n8n-migrate migration start
```

It should walk the operator through:

1. Selecting a source profile
2. Selecting a destination profile
3. Testing connectivity to both profiles
4. Selecting an asset type (`workflows` or `data-tables`)
5. Listing source assets for the selected type
6. Selecting one, multiple, or all assets
7. Building a migration plan
8. Showing the plan
9. Asking for confirmation
10. Executing the migration
11. Showing a migration summary
12. Showing warnings where applicable (for example credentials for workflows)

The command should be interactive and human-friendly.

The command must not duplicate migration business logic. It should call
orchestration and service-layer functions.

## Credential Warning Requirements

Phase 1 does not migrate credentials.

The CLI should warn users that:

- Credentials are not migrated
- Imported workflows may not run immediately
- Credentials may need to be recreated or reassigned in the destination instance
- Imported workflows remain unpublished or inactive
- Workflows should be reviewed before publication or activation

This warning should appear in:

- Guided migration summary
- Direct workflows migration output where appropriate
- README usage notes

## Error Handling Requirements

Errors should be specific and human-readable.

Expected error categories:

- Missing config file
- Invalid TOML
- Missing profile
- Duplicate profile
- Missing API key
- Keyring failure
- Invalid URL
- Authentication failure
- HTTP request failure
- n8n API error
- Workflow not found
- Import failure
- User cancellation

CLI commands should catch expected project-specific exceptions and display clear error messages.

Unexpected exceptions may be allowed to show stack traces during early development, but polished Phase 1 behavior should avoid scary raw tracebacks for common failures.

## Security Requirements

API keys must not be printed to the terminal after entry.

API keys must not be written to config files.

API keys must not be committed.

Profile listing must display only the secret reference, not the secret value.

Documentation examples must use fake URLs and fake API keys.

## Testing Requirements

Tests are not the main learning focus initially, but the design should remain testable.

At minimum, the following should be easy to test later:

- Config path resolution
- Loading profiles from TOML
- Saving profiles to TOML
- Creating profiles
- Deleting profiles
- Profile validation
- Secret store wrapper behavior with mocked keyring
- n8n client behavior with mocked HTTP responses
- Workflow normalization
- Migration result generation

Use `N8N_MIGRATE_CONFIG_DIR` in tests to avoid touching real user config.

## Acceptance Criteria

Phase 1 is complete when the user can:

1. Install the project in editable mode.

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

2. Run the CLI.

```powershell
n8n-migrate --help
n8n-migrate version
```

3. Create two profiles.

```powershell
n8n-migrate profiles create
```

Example profiles:

```text
cloud
railway
```

4. Confirm profiles are listed without exposing API keys.

```powershell
n8n-migrate profiles list
```

5. Test connectivity to both profiles.

```powershell
n8n-migrate profiles test cloud
n8n-migrate profiles test railway
```

6. List workflows from the source profile.

```powershell
n8n-migrate workflows list cloud
```

7. Export one workflow to a new file.

```powershell
n8n-migrate workflows export cloud <id> --output exported-workflow.json
```

The command succeeds only when `exported-workflow.json` did not already exist,
the resulting file contains valid, pretty-printed JSON that ends with a
newline, and standard output contains only a short success message (not the
workflow JSON payload).

8. Import the exported workflow into the destination in an unpublished or
inactive state.

```powershell
n8n-migrate workflows import railway exported-workflow.json
```

9. Migrate one workflow directly.

```powershell
n8n-migrate workflows migrate --source cloud --destination railway --workflow-id <id>
```

10. Start the guided migration flow.

```powershell
n8n-migrate migration start
```

11. Select source, destination, and workflows interactively.

12. Complete a workflow migration and see a clear summary.

13. Receive a clear warning that credentials were not migrated and workflows require manual review.

## Phase 1 Definition of Done

Phase 1 is done when:

- Profile config works
- API keys are stored with keyring
- Profile connectivity testing works
- Workflow listing works
- Single workflow export writes the required JSON file without overwriting an existing file
- Single workflow import works and leaves the workflow unpublished or inactive
- Single workflow migrate works
- Guided migration flow works for one or more workflows
- The CLI gives understandable success and failure output
- Credentials are not migrated
- Imported workflows are verified as unpublished or inactive
- Architecture and ADR docs match the implemented design

## Explicit Non-Goals for Copilot

Do not implement these in Phase 1:

- Credential migration
- Environment variable migration
- Execution history migration
- Workflow diffing
- Rollback
- Backup/restore
- Resumable migrations
- Complex migration reports
- Web UI
- Background service
- Daemon mode
- Scheduling
- Cloud hosting
- Multi-user support
- OAuth flow automation
- Automatic credential mapping
- Automatic workflow publication or activation

## Design Reminder

Keep the guided migration flow thin.

Bad pattern:

```text
Typer command contains all prompts, API calls, workflow transforms, imports, and summaries inline.
```

Good pattern:

```text
Typer command gathers input and calls orchestration functions.
Orchestration functions call asset services.
Asset services call n8n clients.
n8n clients call the n8n Public API.
```

The core rule:

```text
Direct commands and guided migration must share the same underlying workflow migration logic.
```

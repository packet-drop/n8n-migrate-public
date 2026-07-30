# Architecture

## Overview

`n8n-migrate` is a human-run Python CLI for migrating assets between compatible
n8n instances through the n8n Public API.

The primary tested path is:

```text
n8n Cloud → self-hosted n8n on Railway
```

The design remains provider-agnostic and targets compatible n8n 2.x instances.

Phase 1 implements profiles, projects, workflows, Data Tables, direct commands,
and guided single-asset-type migration. The Phase 2 implementation adds operator-assisted
credential recreation, dependency mapping, full dependency-ordered migration,
guided profile management, structured terminal results, and a safeguarded
destination nuke.

See [Phase 1 Requirements](./phase-1-requirements.md) and
[Phase 2 Requirements](./phase-2-requirements.md) for normative behavior.

## Goals

- Support direct commands and a guided end-to-end migration.
- Keep CLI interaction separate from migration business logic.
- Secure API keys and credential values.
- Reuse services across direct and guided commands.
- Resolve credential and Data Table dependencies deterministically.
- Keep imported workflows inactive or unpublished for review.
- Give operators complete, actionable terminal results.
- Fail safely before destructive destination operations.

## Non-Goals

The current architecture does not support:

- Extracting source credential secrets
- Workflow folder recreation or placement
- Conflict-aware or resumable migration
- Selective cleanup or previous-run tracking
- Workflow overwrite, update, or diff strategies
- External migration report files
- Automated workflow activation or publication
- Rollback, backup and restore, or execution-history migration

## Architecture Layers

```text
Typer commands and Rich rendering
                ↓
Plans, orchestration, and result aggregation
                ↓
Profile, asset, dependency, and nuke services
                ↓
n8n API client
                ↓
n8n Public API
```

### CLI commands

Command modules own arguments, options, interactive prompts, and terminal
rendering. They catch expected project errors and call services or orchestration
functions. They do not own HTTP details or migration rules.

### Migration orchestration

Orchestration builds an immutable description of the operator's choices before
the destination is changed. It coordinates capability checks, optional nuke,
credential preparation, Data Table migration, workflow normalization, and
result aggregation.

### Services

Services own reusable behavior for profiles, credentials, workflows, Data
Tables, dependency resolution, and destination nuke. The same service functions
are called by direct commands and guided migration.

### API client

`n8n/client.py` owns authentication, request construction, pagination, response
validation, and HTTP errors. It does not prompt the user, build migration plans,
or render output.

## Package Layout

The implemented Phase 1 package uses a `src/` layout:

```text
src/n8n_migrate/
├── cli.py
├── config.py
├── secret_store.py
├── commands/
│   ├── common.py
│   ├── data_tables.py
│   ├── migration.py
│   ├── profiles.py
│   ├── projects.py
│   └── workflow.py
├── n8n/
│   ├── client.py
│   └── models.py
└── services/
    ├── data_tables.py
    ├── migration.py
    ├── projects.py
    └── workflows.py
```

Phase 2 adds focused modules rather than putting the new behavior into command
functions. Their responsibilities are:

```text
commands/credentials.py        credential direct commands and prompts
commands/migration_rendering.py terminal plans, results, and nuke tables
services/credentials.py        discovery, recreation, validation
services/profiles.py           profile create/delete shared by all flows
services/dependencies.py       credential and Data Table reference resolution
services/destination_nuke.py   inventory, capability checks, archive/delete
```

Structured result models live with their owning services and the migration
orchestration model; Rich rendering remains in the command layer.

## CLI Model

The current command groups are:

```text
profiles
projects
workflows
data-tables
migration
```

Phase 2 adds `credentials` while preserving all existing command surfaces.

Direct commands perform precise operations. The primary interactive entry point
remains:

```powershell
n8n-migrate migration start
```

Phase 2 adds:

```powershell
n8n-migrate credentials list <profile>
n8n-migrate credentials recreate --source <source> --destination <destination> [--credential-id <id>]
n8n-migrate migration nuke-destination --destination <profile>
```

Workflow migration gains a default-on paired flag:

```powershell
--map-credentials / --no-map-credentials
```

## Profiles and Secrets

Non-secret profile data is TOML under:

```text
~/.n8n-migrate/profiles.toml
```

`N8N_MIGRATE_CONFIG_DIR` overrides the configuration directory. API keys are
stored through `keyring`; TOML contains only the secret reference.

Phase 2 extracts shared profile creation and deletion behavior into a service
so guided selectors and direct profile commands have identical rollback and
keyring-cleanup behavior.

Credential values entered for destination recreation are separate from profile
API keys. They are held only for the destination create request and are never
written to profile config, logs, mappings, results, or test fixtures.

Simple credential schemas are collected through hidden field-by-field prompts.
Conditional or composite JSON Schemas use a single hidden JSON-object prompt so
the tool does not incorrectly flatten or guess schema branches.

## Full Migration Plan

A full plan contains:

- Source and destination profile identities
- Capability-check outcomes
- Whether destination nuke was selected
- Selected credentials and each planned resolution action
- Selected Data Tables and workflows
- Whether workflow credential mapping is enabled
- Known dependency references and anticipated unresolved cases

The complete plan is displayed and confirmed before any secret prompt or
destination mutation.

Execution order is fixed by dependency direction:

```text
Credential actions
        ↓
Data Table migration and ID mappings
        ↓
Workflow dependency rewrite and creation
```

Secret prompts occur only in the credential action stage. Workflow migration
never pauses to request credential values.

## Dependency Mapping

### Credentials

Credential mappings use source credential ID, destination credential ID, name,
type, method, outcome, and reason. They never include secret values.

Resolution precedence is:

1. Recreated credential mapping
2. Explicit existing-credential mapping
3. Unique exact name-and-type match
4. Unresolved

Ambiguous matches remain unresolved. When mapping is disabled, source
references are not rewritten and every credential-bearing node is reported as
`mapping-disabled`.

### Data Tables

Each successful table migration produces a source table ID to destination table
ID mapping. Before workflow creation, the dependency service locates Data Table
resource locators in node parameters and rewrites only references with a known,
successful mapping.

Unselected, failed, or missing tables remain unresolved and are reported per
workflow node.

### Execute Sub-workflows

Selected workflows are inspected before creation. Acyclic Execute Sub-workflow
dependencies are ordered so referenced children receive destination IDs before
their parent payloads are created. Missing, unselected, failed, and cyclic
references remain unresolved and are reported per node. Cycles cannot be fully
rewritten through the create-only Public API and require operator review.

### Workflow normalization

The existing strict create allowlist remains mandatory. Dependency rewriting
occurs within normalization without reintroducing source-only or unsupported
payload fields. Every workflow is created inactive or unpublished.

## Destination Nuke

Destination nuke is an explicit orchestration service, not a generic delete
helper. It first resolves the profile URL, validates authentication, endpoint
availability, and required inventory access, then inventories all accessible
supported assets. It requires the exact phrase `NUKE <profile>`.

Archive and delete authorization cannot be proven safely without performing a
mutation. Mutation permissions are validated during execution; any failure is
reported as an unsuccessful nuke and gates a guided migration.

After confirmation it performs:

```text
Archive workflows → Delete Data Tables → Delete credentials
```

There is no force or non-interactive bypass. It does not permanently delete
workflows or touch projects, users, tags, executions, settings, folders, or
local profiles. A guided migration stops if any nuke operation fails.

## Structured Results

Service and orchestration functions return data models, never preformatted
tables. A top-level result groups optional asset sections and separate nuke
results.

```text
DestinationNukeResults (optional)
MigrationResults
├── credentials (optional)
│   ├── recreation results
│   └── workflow-node reference results
├── data_tables (optional)
│   ├── table results with source/copied row counts
│   └── workflow-node reference results
└── workflows (optional)
    └── workflow creation results
```

The renderer displays a section only when its operation was attempted. This
distinguishes “not selected” from “selected but empty or failed.” Data Table
results update copied-row counts after each successful batch so partial
progress is not discarded by a later failure.

The terminal output is named **Migration Results**. A durable report file is a
future capability.

## Error Handling

- The API client translates HTTP, authentication, pagination, and response
  errors into project-specific errors.
- Services attach asset identity and safe remediation context.
- Orchestration continues remaining planned assets after ordinary per-asset
  failures.
- A destination nuke failure is a gate: no migration stage starts afterward.
- Commands render human-readable errors without tracebacks for expected cases.
- Exception text and logs are scrubbed of API keys and credential values.

## Compatibility Contract

Supported operations require n8n 2.x Public API v1 endpoints and API-key
authentication using `X-N8N-API-KEY`.

Phase 1 requires workflow and Data Table list/get/create/row operations. Phase 2
also requires, according to the selected plan:

- Credential list, schema/type discovery where needed, create, and delete
- Workflow archive
- Data Table delete

Runtime preflight checks validate authentication, endpoint availability, and
required read access before plans requiring those operations. Access may depend
on n8n edition, project role, credential ownership, and API-key permissions.
Mutation permissions that cannot be tested non-destructively are validated
during execution. The tool must describe results as covering accessible
supported assets and must not claim completeness when checks fail.

Private `/rest` endpoints are outside the compatibility contract.

## Folder Limitation

Live API probing found folder objects, parent relationships, and workflow counts
but no workflow folder identifier in workflow list or detail payloads and no
workflow IDs in folder responses. Because placement cannot be verified, Phase 2
does not recreate folders or place workflows within them. This decision should
be revisited only when the supported Public API exposes reliable membership.

## Testing Strategy

Tests use `unittest`, `CliRunner`, mocked HTTP responses, mocked keyring access,
and `N8N_MIGRATE_CONFIG_DIR` isolation.

Test seams must cover:

- Mapping precedence, ambiguity, and disabled mapping
- Secret redaction and credential recreation failures
- Data Table ID rewrite and partial row-copy counts
- Dependency execution order
- Conditional results rendering
- Guided profile management
- Nuke inventory, confirmation, permissions, ordering, idempotency, and gating
- Strict workflow create normalization and inactive/unpublished state

## Design Principle

The guided flow gathers intent and renders results. Orchestration coordinates
the plan. Services implement reusable behavior. The API client speaks HTTP.

No Phase 2 feature should weaken those boundaries.

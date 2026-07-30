# ADR-0004: Scope Phase 1 to Workflow and Data Table Migration

## Status

Accepted - 2026-07-04 (amended 2026-07-18)

## Context

The long-term vision for `n8n-migrate` includes migrating multiple asset types
and supporting a complete migration between compatible n8n instances. Building
all of that in the initial release would significantly increase complexity and
delay delivery of a useful tool.

The original decision limited Phase 1 to workflows. During implementation, Data
Tables became necessary for the initial real-world migration and were brought
forward from a later phase. Supporting those two asset types also requires more
than their transfer commands: an operator needs reusable connection profiles,
secure API-key storage, source discovery, project-aware selection, connectivity
checks, and a guided way to plan and execute a migration.

## Decision

Phase 1 will deliver a human-run CLI for migrating workflows and Data Tables
between compatible n8n instances. It includes the supporting capabilities needed
to make those migrations practical and safe.

### Profiles, secrets, and connectivity

- Create, list, test, and delete named n8n profiles.
- Store non-secret profile configuration in TOML and API keys through the
  operating system keyring.
- Test API-key authentication and Public REST API connectivity before migration.
- List and interactively select accessible n8n projects where project-aware APIs
  are involved, while reporting n8n license restrictions clearly.

These decisions are expanded in ADR-0001 and ADR-0002.

### Direct command surface

Phase 1 implements the following direct commands:

```powershell
n8n-migrate --help
n8n-migrate version

n8n-migrate profiles list
n8n-migrate profiles create
n8n-migrate profiles delete <name>
n8n-migrate profiles test <profile-name>

n8n-migrate projects list <profile>
n8n-migrate projects select <profile> [--id-only]

n8n-migrate workflows list <profile>
n8n-migrate workflows export <profile> <workflow-id> --output <workflow-file>
n8n-migrate workflows import <destination-profile> <workflow-file>
n8n-migrate workflows migrate --source <source-profile> --destination <destination-profile> (--workflow-id <workflow-id>... | --all)

n8n-migrate data-tables list <profile> [--project-id <project-id>]
n8n-migrate data-tables export <profile> <table-id> --output <table-file>
n8n-migrate data-tables import <destination-profile> <table-file> [--project-id <project-id>]
n8n-migrate data-tables migrate --source <source-profile> --destination <destination-profile> (--table-id <table-id>... | --all) [--source-project-id <project-id>] [--destination-project-id <project-id>]
```

Repeated `--workflow-id` and `--table-id` options select multiple assets. The
`--all` option may also be combined with explicit IDs; duplicate selections are
removed before migration. Project options scope Data Table discovery or creation
when the relevant n8n instance supports project-aware APIs.

### Workflow migration

Phase 1 supports:

- `workflows list`
- `workflows export`
- `workflows import`
- `workflows migrate`

Workflow exports are deterministic UTF-8 JSON files and do not overwrite an
existing file. Imports use a strict create-payload allowlist instead of sending
source-instance and read-only fields to the destination. Imported workflows are
created as new workflows and must be verifiably inactive or unpublished; Phase
1 never activates or publishes them.

Direct migration transfers workflows in memory and supports one, multiple, or
all source workflows. Failure of one selected workflow does not prevent the
remaining workflows from being attempted.

### Data Table migration

Phase 1 supports:

- `data-tables list`
- `data-tables export`
- `data-tables import`
- `data-tables migrate`

Data Table exports include the table definition and its rows. Imports create a
new table from a normalized name and ordered column schema, optionally assign it
to a destination project, remove row metadata and source-only fields, and insert
the row values in batches. Direct migration supports one, multiple, or all
selected tables and continues after an individual table failure.

### Direct and guided operation

Phase 1 supports both one-shot commands and the guided flow:

```powershell
n8n-migrate migration start
```

The guided flow selects distinct source and destination profiles, tests both
connections, selects workflows or Data Tables, builds and displays a migration
plan, asks for confirmation before changing the destination, executes the plan,
and displays per-asset results and a summary. Workflow migrations warn that
credentials are not migrated and require operator review before activation.

Direct commands and the guided flow share asset services. CLI commands own input
and presentation, migration orchestration owns plans and result aggregation,
asset services own normalization and transfer behavior, and the n8n client owns
raw HTTP interaction. ADR-0003 and ADR-0005 expand these interaction and
orchestration decisions.

## Non-Goals

The following capabilities are explicitly out of scope for Phase 1:

- Credential recreation, migration, or automatic mapping
- Environment variable migration
- Execution history migration
- Workflow diffing, merge, update, or overwrite strategies
- Automatic workflow activation or publication
- Full post-migration validation
- Resumable migrations
- Rollback
- Backup and restore
- Complex migration reports
- OAuth flow automation
- Web, dashboard, or TUI interfaces
- Background, daemon, scheduling, hosted, or multi-user operation
- AI-assisted migrations

These capabilities may be considered in later phases. In particular, credential
recreation and mapping are deferred to Phase 2.

## Consequences

### Positive

- Delivers the two asset types needed for the initial practical migration.
- Includes the profile, security, discovery, and guided-operation features needed
  to use those asset migrations end to end.
- Applies normalization and non-production-state checks at the shared service
  layer, keeping direct and guided migrations consistent.
- Establishes reusable client, service, orchestration, and CLI boundaries for
  later asset types.
- Keeps destination changes operator-confirmed and reports partial failures
  without abandoning the rest of a confirmed plan.

### Negative

- Data Table support increases the initial API surface and introduces project,
  schema, row-pagination, and batch-insertion concerns.
- Complete n8n migrations still require later phases.
- Migrated workflows may not run until credentials are recreated and assigned in
  the destination.
- Phase 1 creates assets as new and provides no automatic reconciliation with
  existing destination assets.

## Related Decisions

- ADR-0001: Use TOML profiles
- ADR-0002: Use keyring for secrets
- ADR-0003: Support interactive and one-shot CLI
- ADR-0005: Guided migration orchestration

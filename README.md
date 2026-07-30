# n8n-migrate

A human-run Python CLI for migrating workflows, data tables, credentials, and
their dependencies between compatible n8n instances.

The primary tested path is **n8n Cloud → self-hosted n8n**, using the official
Public REST API. The implementation remains provider-agnostic and can migrate
between other compatible n8n 2.x instances.

> **Project status:** Version 1.0.0. Phase 1 and Phase 2 are complete.

---

## Goals

- Provide a guided, dependency-aware path for complete migrations
- Support precise direct commands for individual asset operations
- Keep API keys in the operating system keyring
- Recreate credentials without extracting or persisting source secrets
- Rewrite deterministic credential, data-table, and sub-workflow references
- Keep imported workflows inactive or unpublished for review
- Make destructive destination cleanup explicit, inspectable, and difficult to
  trigger accidentally

---

## Features and Roadmap

### Phase 1 — implemented

- Create, list, test, and delete named n8n profiles
- Store profile API keys securely through the operating system keyring
- Override the profile directory with `N8N_MIGRATE_CONFIG_DIR`
- Test authentication and basic Public API compatibility
- List accessible projects and select project IDs for project-aware operations
- Discover and list unarchived workflows
- Export workflows to JSON and import workflow JSON files
- Normalize workflow create payloads through a strict allowlist
- Verify imported workflows remain inactive or unpublished
- Migrate one, several, or all accessible workflows directly in memory
- Discover and list data tables
- Export data-table definitions and rows to JSON
- Import data-table definitions and rows, including batched row copying
- Migrate one, several, or all accessible data tables directly in memory
- Run guided workflow-only or data-table-only migrations
- Continue multi-asset migrations after ordinary per-asset failures
- Render human-readable plans, progress, summaries, and errors

### Phase 2 — implemented

- Operator-assisted credential recreation
- Secure, schema-aware credential prompts with secret masking and redaction
- Explicit mapping to existing destination credentials
- Unique exact credential matching by name and type
- Credential and data-table workflow-reference mapping
- Dependency-ordered Execute Sub-workflow reference mapping
- Chain, missing-target, failed-target, unselected-target, and cycle reporting for
  sub-workflows
- Dependency-ordered full migration: credentials → data tables → workflows
- Profile creation and deletion inside the guided flow
- Live per-asset progress that pauses cleanly for credential input
- Conditional Migration Results with dependency outcomes and row counts
- Runtime warnings that workflow folder placement is not preserved
- Archived-workflow filtering across discovery, migration, and cleanup
- Safeguarded `migration nuke-destination` with inventory, exact typed
  confirmation, ordered cleanup, and failure gating

Phase 2 does not copy source credential secrets, preserve workflow folders,
resume interrupted runs, resolve destination conflicts, or generate an external
report file. See [Phase 2 Requirements](docs/phase-2-requirements.md).

---

## Installation

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\n8n-migrate.exe --help
```

## Quick Start

Create and test source and destination profiles, then start the guided flow:

```powershell
n8n-migrate profiles create
n8n-migrate profiles test source
n8n-migrate profiles test destination
n8n-migrate migration start
```

The guided full migration inventories both environments, optionally prepares a
clean destination, gathers all credential decisions, displays the complete
plan, and asks for confirmation before prompting for secrets or changing the
destination.

---

## Technology Stack

- Python
- requests
- Typer
- Rich
- prompt-toolkit
- keyring
- n8n REST API

---

## Repository Structure

```text
.
├── docs/
│   ├── adr/
│   ├── architecture.md
│   ├── phase-1-requirements.md
│   └── phase-2-requirements.md
├── src/n8n_migrate/
│   ├── commands/
│   ├── n8n/
│   └── services/
├── tests/
├── main.py
├── pyproject.toml
└── README.md
```

---

## Current CLI Commands

- `n8n-migrate profiles create|list|test|delete`
- `n8n-migrate projects list <profile>`
- `n8n-migrate projects select <profile> [--id-only]`
- `n8n-migrate workflows list|export|import|migrate ...`
- `n8n-migrate data-tables list|export|import|migrate ...`
- `n8n-migrate credentials list <profile>`
- `n8n-migrate credentials recreate --source <profile> --destination <profile> --credential-id <id>|--all`
- `n8n-migrate workflows migrate ... --map-credentials|--no-map-credentials`
- `n8n-migrate migration start`
- `n8n-migrate migration nuke-destination --destination <profile>`

## API Key Permissions

For a complete migration or destination nuke, configure each profile with an
n8n API key that has all permissions required for the selected workflows, data
tables, credentials, and projects. Limited API keys may still work for narrower
read-only commands.

`n8n-migrate profiles test <profile>` verifies authentication and basic Public
API compatibility. It cannot prove archive, create, or delete permission
without performing a real mutation. Mutation authorization is validated during
execution, and any destination nuke failure prevents a guided migration from
continuing.

The data table API probe script also supports explicit or interactive project
selection:

```powershell
.venv\Scripts\python.exe .\scripts\test_data_tables_api.py cloud --select-project
.venv\Scripts\python.exe .\scripts\test_data_tables_api.py cloud --project-id <project-id>
```

---

## Safety and Limitations

- Source credential values are never available through the supported n8n API;
  recreation is operator-assisted.
- Credential values are not stored in profiles, mappings, logs, or results.
- Imported workflows are left inactive or unpublished.
- Workflow folder membership is not exposed reliably by the supported API, so
  migrated workflows are created at the destination root.
- Migration is create-only: there is no overwrite, resume, rollback, or
  conflict-resolution strategy in version 1.0.0.
- Destination NUKE archives workflows and deletes accessible data tables and
  credentials. It does not delete local profiles, projects, users, tags,
  executions, folders, or instance settings.

## Project Philosophy

This project is intentionally built incrementally.

The goal is to solve a real migration problem first, then expand the tool through small, well-defined phases rather than attempting to build a complete management platform from the outset.

## Documentation

- [Architecture](docs/architecture.md)
- [Phase 1 Requirements](docs/phase-1-requirements.md)
- [Phase 2 Requirements](docs/phase-2-requirements.md)
- [Architecture Decision Records](docs/adr/README.md)

---

## Roadmap

- [x] Phase 1 – Workflow and Data Table migration
- [x] Phase 2 – Credential recreation, dependency mapping, and full guided migration
- [ ] Future – Conflict-aware resumable migration
- [ ] Future – Durable migration reports
- [ ] Future – Folder preservation when supported by the Public API

---

## Contributing

This project currently targets personal use but is being developed with reusability and open-source distribution in mind.

Contributions, ideas, and feedback are welcome as the project evolves.

---

## License

MIT License

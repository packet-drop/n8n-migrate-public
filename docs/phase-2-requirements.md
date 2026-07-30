# n8n-migrate Phase 2 Requirements

## Overview

Phase 2 expands `n8n-migrate` from independent workflow and Data Table
migrations into a dependency-aware, full-instance migration experience.

The primary tested path remains:

```text
n8n Cloud → self-hosted n8n on Railway
```

The implementation must remain compatible with other n8n 2.x instances that
provide the required Public API capabilities.

For a complete migration or destination nuke, each configured n8n API key must
have all permissions required by the selected operation and access to every
supported asset the operator expects the tool to process. Narrower API keys may
be used for read-only or limited operations, but `profiles test` and inventory
requests cannot prove archive, create, or delete authorization without making
a mutation.

Phase 2 is tracked by [GitHub issue #4](https://github.com/packet-drop/n8n-migrate/issues/4).

## Product Goal

An operator running `n8n-migrate` for the first time should be able to create
or select source and destination profiles, prepare credentials, migrate Data
Tables, migrate workflows, and understand every dependency outcome within a
few minutes.

The guided flow must remain predictable: credential values are collected in a
dedicated preparation stage, not while workflows are being created.

## Phase 2 Scope

Phase 2 includes:

- Operator-assisted credential recreation
- Mapping workflow credential references to recreated or existing destination
  credentials
- Mapping workflow Data Table references to migrated destination tables
- A dependency-ordered full guided migration
- Profile creation and deletion from guided profile selection
- Conditional, structured terminal Migration Results
- Live per-asset migration progress in guided and direct execution
- A destructive, explicitly confirmed destination nuke operation
- Direct commands for credential operations and destination nuke

Phase 1 commands and behavior remain supported.

## Explicit Non-Goals

Phase 2 does not include:

- Reading or copying credential secrets from the source instance
- Conflict-aware or resumable migrations
- Selective destination cleanup
- Awareness of assets created by a previous migration run
- Workflow update, overwrite, or diff strategies
- Folder recreation or workflow folder placement
- Migration report files outside the terminal
- Automated OAuth browser authorization
- Workflow activation or publication
- Rollback or backup and restore
- Environment variables, execution history, tags, users, or instance settings

Folder support is excluded because API testing could discover folder
hierarchies and counts but could not determine verifiable folder membership for
individual workflows. Workflows therefore continue to be created at the
destination root, with a warning that folder structure is not preserved.

## Architecture Requirements

The existing layering remains mandatory:

```text
CLI commands
    ↓
Migration orchestration
    ↓
Asset and dependency services
    ↓
n8n API client
    ↓
n8n Public API
```

- Typer commands parse input, prompt, and render output.
- Services own profile management, credential preparation, dependency
  resolution, asset migration, nuke behavior, and result aggregation.
- The API client owns raw HTTP operations.
- Guided and direct commands reuse the same services.
- Plans and results use structured models rather than parsing rendered text.

## Credential Recreation Requirements

Credential recreation is operator-assisted because the n8n Public API does not
return source credential secret values.

The API omits the entire credential `data` object, including non-secret-looking
settings stored inside it such as `allowedHttpRequestDomains` and
`allowedDomains`. Those values must therefore be entered again; the tool must
not imply that the displayed schema default came from the source credential.

The operator must be able to select all or some source credentials and choose
one action for each credential:

- Recreate it in the destination
- Use a compatible existing destination credential
- Leave it unresolved

The guided flow may first offer a unique exact name-and-type match for bulk
confirmation. An existing credential is compatible only when its credential
type matches the source credential type.

Only credentials marked for recreation prompt for secret values. Prompts occur
after the complete migration plan is displayed and confirmed, and before Data
Tables or workflows are migrated.

Simple credential schemas should use hidden field-by-field prompts. Credential
types with conditional or composite schema rules may use a hidden complete-JSON
prompt rather than guessing which schema branch applies.

Secret values must:

- Use hidden terminal input where supported
- Exist only long enough to construct the destination request
- Never be logged, rendered in results, written to TOML, or persisted in a
  migration mapping
- Never appear in exceptions or test fixtures

If a recreated OAuth credential still requires browser authorization, creation
may succeed but its result must be `authorization-required`. The tool does not
automate the OAuth authorization flow in Phase 2.

## Credential Mapping Requirements

Workflow credential mapping is enabled by default.

Direct workflow migration must expose the paired Typer option:

```powershell
--map-credentials / --no-map-credentials
```

The guided flow asks once whether credential mapping should be enabled and
defaults to yes.

Mapping resolution precedence is:

1. A destination credential recreated from the source credential
2. An explicit operator mapping to a pre-existing destination credential
3. A unique exact destination match by credential name and type
4. Unresolved

Credential identity mappings contain identifiers and metadata only. They must
never contain secret values. Mappings created during a full guided session are
passed directly into workflow migration. A later standalone workflow migration
may still resolve a unique exact name-and-type match; persisted migration
session history is not introduced in Phase 2.

Before workflow creation, every credential-bearing node must receive one of
these result statuses:

| Status | Meaning |
|---|---|
| `mapped-recreated` | The node now references the destination credential recreated from its source credential. |
| `mapped-existing` | The node now references the compatible destination credential explicitly chosen by the operator. |
| `mapped-by-name-and-type` | One and only one destination credential matched the source name and type exactly. |
| `unresolved-not-found` | No compatible destination credential or recorded mapping was found. |
| `unresolved-ambiguous` | More than one compatible destination credential matched, so the tool refused to guess. |
| `authorization-required` | The destination credential exists but requires manual authorization before use. |
| `mapping-disabled` | Credential mapping was explicitly disabled for this workflow migration. |

Internally, result models should keep outcome, resolution method, and reason as
separate fields even when the CLI renders the combined statuses above.

An unresolved credential must not cause the tool to silently substitute a
guess. When mapping is enabled, an unresolved source-instance credential
reference must be omitted from the destination create payload so n8n does not
reject the entire workflow as referencing an inaccessible credential. Workflow
creation may continue, but the workflow remains inactive or unpublished and
the unresolved node must be called out in Migration Results. Explicitly
disabling mapping preserves the original reference.

## Data Table Dependency Mapping Requirements

n8n Data Table node parameters contain a source-instance table identifier.
After a table is migrated, the service must record its source table ID and new
destination table ID.

Before workflow creation, Data Table node references must be rewritten only
when a deterministic mapping exists. Reference outcomes are:

| Status | Meaning |
|---|---|
| `mapped-migrated` | The node references a table successfully migrated in this plan. |
| `unresolved-not-selected` | The referenced source table was not selected for migration. |
| `unresolved-migration-failed` | The referenced table was selected but its migration failed. |
| `unresolved-not-found` | The referenced source table could not be found. |

Unresolved references are reported and the created workflow remains inactive
or unpublished for review.

## Execute Sub-workflow Dependency Mapping Requirements

Execute Sub-workflow nodes contain a source-instance workflow identifier. The
workflow service must inspect all selected workflows before creation, order
acyclic dependencies so referenced children are created before their parents,
record each new destination workflow ID, and rewrite deterministic references.

| Status | Meaning |
|---|---|
| `mapped-migrated` | The referenced selected workflow was created earlier in dependency order. |
| `unresolved-not-selected` | The referenced source workflow exists but was not selected. |
| `unresolved-migration-failed` | The referenced workflow was selected but export or creation failed. |
| `unresolved-not-found` | The referenced source workflow could not be found. |
| `unresolved-cycle` | A dependency cycle prevents deterministic create-time mapping. |

Cycles are created in stable selection order, remain inactive or unpublished,
and retain any reference that could not yet be rewritten. Every unresolved
reference must be rendered for operator review.

## Guided Profile Management Requirements

Source and destination selection must list configured profiles plus actions to
create and delete profiles.

- When no profiles exist, offer profile creation immediately.
- A newly created profile is automatically selected and connection-tested.
- Source and destination must be different profiles.
- The selected source cannot be deleted while choosing the destination.
- Create and delete behavior must reuse a profile service shared with direct
  commands.
- Profile creation must roll back the new config entry if API-key storage
  fails.
- Profile deletion removes config and attempts keyring cleanup, warning if
  secret deletion fails.

## Full Guided Migration Requirements

The guided full migration order is mandatory:

```text
Credentials → Data-Tables → Workflows
```

This ensures workflow references can be rewritten using destination asset IDs.

The guided flow is:

1. Select or create a source profile.
2. Select or create a different destination profile.
3. Test both connections and required capabilities.
4. Inventory source and destination assets.
   Workflow inventories used for migration selection, counts, and destination
   nuke must exclude workflows already marked as archived.
5. Optionally choose destination nuke; default to no.
6. Select credentials, Data Tables, and workflows.
7. Resolve credential actions and dependency mappings.
8. Display and confirm the complete plan.
9. If selected, execute destination nuke and stop on any failure.
10. Prompt for and recreate planned credentials.
11. Migrate Data Tables and record ID mappings.
12. Dependency-order workflows, rewrite dependencies, and migrate workflows.
13. Display Destination Nuke Results, when applicable, followed by Migration
    Results.

No secret prompt may interrupt steps 11 or 12.

After the plan is confirmed, long-running work must display a live progress
indicator containing the current stage or asset and the completed/total asset
count. The indicator must cover credential recreation, Data Tables, workflows,
and destination nuke operations in both guided and applicable direct commands.
It must pause cleanly while credential values are being entered and resume as
soon as the prompt completes, so operator input remains readable and continued
background work is never indistinguishable from a frozen process.

## Migration Results Requirements

The on-screen output remains named **Migration Results**. Phase 2 does not
generate a report file.

Render these sections only when the corresponding asset type was attempted:

1. `Credentials`
2. `Data-Tables`
3. `Workflows`

The Credentials section includes credential recreation results and a
credential-reference table with one row per credential-bearing workflow node:

```text
Workflow ID | Workflow | Node | Type | Source | Destination | Status
```

Credential-bearing nodes are always listed, including for workflows whose
creation fails and when mapping is disabled. Workflow IDs disambiguate source
workflows that have the same name.

The Data-Tables section must show, for each table:

```text
Source ID | Name | Destination ID | Source Rows | Copied Rows | Status | Error
```

Successful row counts must survive partial batch failures. If export fails,
Source Rows is unknown and Copied Rows is zero. The section may also include a
workflow Data Table reference table:

```text
Workflow | Node | Source Table | Destination Table | Status
```

The Workflows section preserves the established Phase 1 fields:

```text
Source ID | Name | Destination ID | Status | Error
```

One asset failure must not prevent remaining assets in an already-confirmed
migration plan from being attempted, except that a failed destination nuke
prevents migration from starting.

## Destination Nuke Requirements

The direct command is:

```powershell
n8n-migrate migration nuke-destination --destination <profile>
```

The guided flow offers the same operation as an optional clean-slate step and
defaults to no.

Before confirmation, the tool must:

- Resolve and display the destination profile URL
- Verify authentication, required endpoint availability, and the read access
  needed to inventory all accessible supported assets
- Inventory exact counts and identify all accessible supported assets
- Explain that the operation is destructive and not a backup

Archive and delete authorization is validated only when those mutations are
executed. The Public API provides no reliable non-mutating check that proves a
particular API key can perform every planned archive or deletion.

The operator must type the exact phrase:

```text
NUKE <profile>
```

There is no `--yes`, force, or non-interactive confirmation bypass in Phase 2.

The operation processes all accessible supported assets in this order:

1. Archive workflows
2. Delete Data Tables, including their rows
3. Delete accessible/owned credentials

It does not permanently delete workflows or remove projects, users, tags,
executions, instance settings, folders, or local profiles.

Already archived workflows are excluded from inventory, displayed counts, and
archive operations. An asset that disappears after inventory may count as
removed when the API provides an unambiguous not-found response. Any other
failure causes a failed nuke result, and a guided migration must not begin.

Nuke output is a separate **Destination Nuke Results** table:

```text
Asset Type | Action | Attempted | Succeeded | Failed
```

The tool must describe the outcome as covering all *accessible supported
assets*. It must not claim a clean slate when permissions or API capabilities
prevent a complete inventory or operation.

## Direct Command Requirements

Phase 2 adds or extends these direct operations:

```powershell
n8n-migrate credentials list <profile>
n8n-migrate credentials recreate --source <source-profile> --destination <destination-profile> [--credential-id <id>]
n8n-migrate workflows migrate --source <source-profile> --destination <destination-profile> --workflow-id <id> [--map-credentials / --no-map-credentials]
n8n-migrate migration nuke-destination --destination <profile>
```

Final option names for selecting multiple credentials should follow existing
workflow and Data Table command conventions. Direct and guided operations must
call the same services.

## Compatibility and Failure Requirements

Before a Phase 2 operation, the tool must safely check authentication, endpoint
availability, and required read access where the Public API permits it.
Mutation authorization that cannot be proven non-destructively is validated
during execution. Capability and authorization failures are human-readable;
any nuke mutation failure produces an unsuccessful result and prevents a
guided migration from beginning.

Expected Phase 2 failure categories include:

- Insufficient credential list, create, or delete permission
- Unsupported credential type or missing schema information
- Credential creation or authorization failure
- Ambiguous or missing dependency mapping
- Partial Data Table row-copy failure
- Workflow archive failure
- Destination nuke inventory or deletion failure

No error message may include a credential secret.

## Testing Requirements

Add unit and CLI tests for:

- Credential selection, recreation, validation, and secret redaction
- Credential mapping precedence and every rendered status
- Data Table ID mapping and node rewriting
- Source and copied row counts, including partial failures
- Dependency-ordered orchestration
- Conditional Migration Results sections
- Guided profile creation and deletion
- Nuke inventory, typed confirmation, ordering, permissions, idempotency, and
  abort-on-failure behavior
- The default-on and explicit-off credential mapping options
- Preservation of inactive or unpublished workflow state

Tests must mock API and keyring operations and must not use real credentials.

## Acceptance Criteria

Phase 2 is complete when:

1. A new operator can create/select and test both profiles inside guided
   migration.
2. The operator can prepare all or selected credentials without source secret
   extraction.
3. Credential secrets are prompted only during the confirmed credential stage
   and never appear in logs, config, mappings, or results.
4. Workflow credential mapping is on by default and can be explicitly disabled.
5. Credential and Data Table references are rewritten only from deterministic
   mappings and every reference outcome is visible.
6. A full migration runs Credentials, Data-Tables, then Workflows.
7. Migration Results render only attempted asset sections and include approved
   credential and Data Table detail.
8. Destination nuke verifies safe preflight capabilities, inventories assets,
   requires `NUKE <profile>`, reports every mutation failure, and aborts a
   guided migration after any failure.
9. Workflows remain inactive or unpublished and folder structure is explicitly
   not preserved.
10. The full unit suite passes and documentation matches the implementation.

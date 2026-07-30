# ADR-0008: Require Safeguards for Destination Nuke

## Status

Accepted

## Date

2026-07-19

## Context

An interrupted or exploratory migration can leave many workflows, Data Tables,
and credentials in a destination. Removing them one at a time through the n8n
interface is impractical. Conflict-aware resume, selective cleanup, and
last-run tracking would solve broader problems but require more product design
than Phase 2 permits.

A blunt clean-slate operation is useful, but it carries an obvious risk of
irreversible data loss and must not be easy to invoke accidentally.

## Decision

Phase 2 will add:

```powershell
n8n-migrate migration nuke-destination --destination <profile>
```

The same service is optionally available in guided migration and defaults to
no.

Before confirmation, the tool displays the resolved destination URL, safe
capability results, exact counts, and an inventory of all accessible supported
assets. Preflight verifies authentication, endpoint availability, and required
read access. It must stop if that inventory cannot be completed.

Archive and delete authorization cannot be conclusively tested without making
a mutation. Those permissions are therefore validated during execution. Every
failure is reported, the nuke is unsuccessful, and a guided migration does not
continue. Operators performing a complete nuke are responsible for configuring
an API key with all required workflow, Data Table, and credential permissions.

The operator must type the exact phrase:

```text
NUKE <profile>
```

There is no `--yes`, force, or non-interactive bypass in Phase 2.

After confirmation, the service operates in this order:

1. Archive all accessible workflows that are not already archived
2. Delete all accessible Data Tables and their rows
3. Delete all accessible/owned credentials

It does not permanently delete workflows. It does not remove folders,
projects, users, tags, executions, instance settings, or local profiles.

Already archived workflows are excluded from inventory, displayed counts, and
archive operations. An unambiguous not-found response after inventory may be
treated as already removed. Any other failure makes the
nuke unsuccessful. When used as part of guided migration, any unsuccessful
nuke prevents migration execution.

The CLI renders a separate **Destination Nuke Results** table with asset type,
action, attempted, succeeded, and failed counts. The tool describes its scope
as all *accessible supported assets* and never claims a clean slate when
permissions or capabilities are incomplete.

## Consequences

### Positive

- Operators can quickly prepare a disposable or dedicated destination for a
  fresh migration.
- Inventory, URL display, safe capability checks, and typed confirmation reduce
  the chance of targeting the wrong tenant.
- Archiving workflows is safer and more recoverable than hard deletion.
- A failed cleanup cannot silently lead into a migration against a partial
  destination state.

### Negative

- Data Tables and credentials are deleted and may not be recoverable.
- Credential deletion depends on API-key ownership and permissions.
- Mutation permissions may fail only after earlier nuke operations have
  succeeded because they cannot be proven safely during preflight.
- The operation intentionally has no fine-grained asset selection.
- A single failure prevents the following guided migration from starting.

## Alternatives Considered

### Select individual assets to remove

Deferred with conflict-aware cleanup. Phase 2 intentionally provides only an
all-accessible-supported-assets operation.

### Track and remove the previous run

Deferred because it requires persistent migration session history and clear
resume semantics.

### Permanently delete workflows

Rejected in favor of the Public API archive operation, which provides the
needed clean active workspace with lower recovery risk.

### Allow a force or `--yes` flag

Rejected for Phase 2 because this command is explicitly destructive and meant
for a human operator.

## Related Decisions

- ADR-0003: Support interactive and one-shot CLI modes
- ADR-0007: Use dependency-ordered full migration and structured results

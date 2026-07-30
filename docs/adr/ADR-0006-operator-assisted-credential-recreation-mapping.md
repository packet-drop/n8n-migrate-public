# ADR-0006: Use Operator-Assisted Credential Recreation and Deterministic Mapping

## Status

Accepted

## Date

2026-07-19

## Context

Migrated workflows retain credential references in their node definitions, but
credential identifiers are instance-specific. The n8n Public API does not
provide source credential secret values, so the tool cannot safely copy a
complete credential from one tenant to another.

The omission applies to the complete credential `data` object. Consequently,
settings such as allowed HTTP request domains are also unavailable even though
an operator may not consider them secrets.

Prompting for secrets while workflows are being created would also make a
large migration slow and unpredictable. Operators need to prepare credentials
once, then let workflow migration run without interruption.

Data Table nodes have the same identity problem: their resource locators refer
to source table IDs that change when tables are recreated in the destination.

## Decision

Phase 2 will treat credential handling as operator-assisted recreation, not
secret migration.

Before asset execution, the operator chooses whether each source credential is
recreated, mapped to a compatible existing destination credential, or left
unresolved. A unique exact destination match by credential name and type may
be accepted automatically after operator confirmation.

Secret values are requested only for credentials selected for recreation and
only after the complete plan is confirmed. Secrets are never logged, stored in
TOML, persisted in mappings, or displayed in results.

Workflow credential mapping is enabled by default. Resolution precedence is:

1. Recreated destination credential
2. Explicitly selected existing destination credential
3. Unique exact destination name-and-type match
4. Unresolved

Direct workflow migration exposes:

```powershell
--map-credentials / --no-map-credentials
```

The guided flow asks once and defaults to mapping enabled.

Mappings are identifier-to-identifier records with non-secret metadata. A full
guided migration carries these records in its plan and execution context. This
does not introduce persisted migration session history or resumability.

Data Table migrations likewise record source table ID to destination table ID.
Workflow normalization rewrites a credential or Data Table reference only when
there is one deterministic mapping. The tool never guesses between ambiguous
candidates.

Every credential-bearing node receives one of these terminal statuses:

- `mapped-recreated`
- `mapped-existing`
- `mapped-by-name-and-type`
- `unresolved-not-found`
- `unresolved-ambiguous`
- `authorization-required`
- `mapping-disabled`

Data Table references use `mapped-migrated`, `unresolved-not-selected`,
`unresolved-migration-failed`, or `unresolved-not-found`.

Unresolved dependencies do not automatically prevent workflow creation. The
workflow remains inactive or unpublished and the terminal results identify the
nodes requiring attention. When mapping is enabled, unresolved credential
references are omitted from the destination create payload; otherwise n8n may
reject the complete workflow because the source-instance credential ID is not
accessible in the destination. Disabling mapping explicitly preserves source
references.

## Consequences

### Positive

- Workflow migration remains fast and free of mid-run secret prompts.
- Source secrets are never extracted or persisted.
- Recreated and existing credentials can both be used safely.
- Mapping precedence and ambiguity behavior are deterministic and testable.
- Data Table nodes can reference the correct destination table after a full
  migration.

### Negative

- Operators must enter credential values manually.
- OAuth credentials may still require manual authorization in n8n.
- Standalone workflow migrations can only use available explicit context or a
  unique name-and-type match; Phase 2 does not retain migration sessions.
- Workflows with unresolved dependencies require manual review.

## Alternatives Considered

### Copy source credential secrets

Rejected because the Public API does not expose them and the tool must not use
unsupported internal endpoints to extract secrets.

### Prompt during each workflow migration

Rejected because the number and timing of prompts would be unpredictable and
would undermine unattended execution after plan confirmation.

### Map by name alone

Rejected because credentials with the same name can have different types and
multiple matches must not be guessed.

### Fail workflow creation on every unresolved dependency

Rejected because n8n can accept inactive workflows that need follow-up, and a
single unresolved node should not discard the rest of an otherwise useful
migration.

## Related Decisions

- ADR-0002: Use keyring for secret storage
- ADR-0004: Scope Phase 1 to workflow and Data Table migration
- ADR-0007: Use dependency-ordered full migration and structured results

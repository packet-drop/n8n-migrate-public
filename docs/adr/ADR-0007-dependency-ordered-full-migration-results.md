# ADR-0007: Use Dependency-Ordered Full Migration and Structured Results

## Status

Accepted

## Date

2026-07-19

## Context

Phase 1 guided migration handles one asset type at a time. In a complete
migration, workflows depend on credentials and Data Tables whose identifiers
change in the destination. Migrating workflows first would leave avoidable
unresolved references.

The Phase 1 terminal summary also loses some asset-specific detail, including
Data Table row counts. Phase 2 needs one coherent result model without turning
the on-screen summary into a separate report artifact.

A first-time operator should also be able to create profiles without leaving
the guided flow.

## Decision

The full guided migration will execute in this fixed order:

```text
Credentials → Data-Tables → Workflows
```

The complete plan is built and confirmed before credential secret prompts or
destination mutations begin. Credential preparation produces credential ID
mappings; Data Table migration produces table ID mappings; workflow migration
then consumes both.

Guided profile selectors will include create and delete actions. They will call
a shared profile service also used by direct profile commands. A newly created
profile is selected and tested immediately, source and destination must differ,
and the selected source cannot be deleted during destination selection.

Execution returns structured results and the CLI renders **Migration Results**.
It renders `Credentials`, `Data-Tables`, and `Workflows` sections only when the
corresponding asset type was attempted.

During execution, the CLI renders live per-asset progress with the current
operation and completed/total count. The display pauses while credential input
is requested and resumes immediately afterward. Direct migration and
destination nuke commands use the same progress callbacks, so a slow API
operation is visibly active rather than appearing frozen.

The Credentials section includes both recreation outcomes and one row for every
credential-bearing workflow node. The Data-Tables section preserves source and
copied row counts even after partial failure and may include workflow-node
reference outcomes. The Workflows section retains the established Phase 1
source ID, name, destination ID, status, and error fields.

Phase 2 does not generate an external report file.

Folder structure will not be migrated. Public API testing exposed folder
hierarchy and workflow counts but not verifiable membership for individual
workflows. Workflows are created at the destination root and the operator is
warned.

## Consequences

### Positive

- Dependencies exist before workflows are normalized and created.
- Operators confirm one predictable plan and are not interrupted during
  workflow execution.
- Direct and guided flows share services and structured result models.
- Terminal results contain enough detail for immediate remediation.
- New users can configure profiles without restarting the migration flow.

### Negative

- Full migration orchestration becomes more complex than the Phase 1
  single-asset flow.
- Result models must represent both asset outcomes and per-node dependency
  outcomes.
- Folder placement remains a manual follow-up task.

## Alternatives Considered

### Migrate assets in the order selected by the operator

Rejected because workflows require destination credential and Data Table IDs
to resolve dependencies reliably.

### Prompt for dependencies during workflow creation

Rejected because it makes execution time and operator involvement
unpredictable.

### Generate a report file

Deferred. Phase 2 calls the terminal output Migration Results; a durable report
artifact can be designed in a later phase.

### Recreate folders using undocumented endpoints

Rejected because workflow-folder membership could not be verified through the
supported Public API. The tool will not depend on private `/rest` endpoints.

## Related Decisions

- ADR-0003: Support interactive and one-shot CLI modes
- ADR-0005: Guided migration orchestration
- ADR-0006: Operator-assisted credential recreation and deterministic mapping
- ADR-0008: Require safeguards for destination nuke

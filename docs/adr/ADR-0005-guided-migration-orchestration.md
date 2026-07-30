# ADR-0005: Guided Migration Orchestration

## Status

Accepted

## Context

Phase 1 of `n8n-migrate` focuses on workflow and Data Table migration between compatible n8n instances.

The project already supports direct CLI commands for individual operations, such as profile management, workflow and Data Table listing, export, import, and migration.

Examples:

```powershell
n8n-migrate profiles list
n8n-migrate profiles test cloud
n8n-migrate workflows list cloud
n8n-migrate workflows migrate --source cloud --destination railway --workflow-id abc123
```

Direct commands are useful for precise, repeatable operations. However, the primary user experience for Phase 1 should be a guided, human-run asset migration.

A user migrating from one n8n instance to another should not need to manually remember every required step. The tool should be able to guide the operator through source selection, destination selection, connectivity testing, asset selection, migration confirmation, execution, and summary output.

The guided command should be:

```powershell
n8n-migrate migration start
```

This follows the CLI pattern:

```text
n8n-migrate <area> <action>
```

Examples:

```powershell
n8n-migrate profiles list
n8n-migrate workflows list
n8n-migrate migration start
```

The main architectural concern is avoiding a large, tightly coupled wizard implementation that duplicates migration logic already needed by direct commands.

## Decision

`n8n-migrate` will include a guided migration flow started by:

```powershell
n8n-migrate migration start
```

The guided migration flow will walk an operator through:

1. Selecting or creating a source profile
2. Selecting or creating a destination profile
3. Testing connectivity to both n8n instances
4. Selecting an asset type
5. Listing assets from the source instance
6. Selecting one, multiple, or all assets
7. Building a migration plan
8. Confirming the migration plan
9. Migrating the selected assets
10. Displaying a migration summary
11. Warning about credentials and manual follow-up for workflow migrations

The guided migration command must not contain migration business logic directly.

Instead, it should orchestrate reusable functions from lower layers of the application.

The intended architecture is:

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

Direct commands and guided migration flows should share the same underlying service functions for the selected asset type.

For example, these commands should both rely on the same workflow migration service:

```powershell
n8n-migrate workflows migrate --source cloud --destination railway --workflow-id abc123
```

```powershell
n8n-migrate migration start
```

The difference is how the inputs are gathered.

Direct commands receive inputs from CLI options and arguments.

The guided migration flow gathers inputs interactively from the operator.

## Consequences

### Positive

The project gains a clearer Phase 1 product experience.

Instead of being only a collection of low-level commands, `n8n-migrate` becomes a guided migration tool that can help an operator complete an end-to-end workflow or Data Table migration.

The architecture remains reusable because migration logic lives in service-layer functions rather than inside the guided CLI command.

Direct commands and guided flows will behave consistently because they use the same underlying migration functions.

This also makes the code easier to test. Workflow migration behavior can be tested independently from interactive CLI prompts.

The guided flow can provide a safer operator experience by confirming the migration plan before making changes to the destination instance.

### Negative

The guided migration flow adds more implementation work than direct commands alone.

The project will need a migration orchestration layer or module to coordinate multi-step flows.

The interactive flow may require additional testing patterns compared to simple one-shot commands.

There is some risk that the guided flow grows too large over time if orchestration logic, user prompts, and migration logic are not kept separate.

### Neutral

The guided migration flow does not replace direct commands.

Both models are supported:

- Direct commands for precise, scriptable operations
- Guided flow for human-run end-to-end migration

## Implementation Notes

The Typer command for the guided flow should remain thin.

It should call orchestration functions rather than implementing the full migration process inline.

Potential command module:

```text
src/n8n_migrate/commands/migration.py
```

Potential orchestration module:

```text
src/n8n_migrate/services/migration.py
```

Potential orchestration functions:

```text
build_workflow_migration_plan(source, destination, selected_workflows)
execute_workflow_migration_plan(plan)
summarize_migration_results(results)
```

The workflow service layer should continue to own workflow-specific operations.

Potential workflow service functions:

```text
export_workflow(source_client, workflow_id)
normalize_workflow_for_import(workflow)
import_workflow(destination_client, workflow)
migrate_workflow(source_client, destination_client, workflow_id)
```

The n8n API client should remain focused on direct API interaction.

Potential client functions:

```text
test_connection()
list_workflows()
get_workflow(id)
create_workflow(payload)
```

## Credential Handling

Phase 1 does not migrate credentials.

The guided migration flow should clearly warn the operator that migrated workflows may require manual credential reassignment in the destination n8n instance.

The migration summary should include a reminder that imported workflows should be reviewed before activation.

## Alternatives Considered

### Only direct commands

One option was to keep Phase 1 limited to direct commands such as workflow export, workflow import, and workflow migrate.

This would be simpler to implement, but it would create a weaker user experience.

The operator would need to manually perform and remember each migration step.

This option was rejected because the desired Phase 1 experience is a guided, human-run workflow migration.

### Put all guided flow logic inside the CLI command

Another option was to implement the entire guided migration process directly inside the Typer command function.

This would be fast initially, but it would create duplicated business logic and make the command difficult to test and maintain.

This option was rejected because the guided flow should orchestrate reusable service-layer functions.

### Use `start migration` instead of `migration start`

Another option was to name the command:

```powershell
n8n-migrate start migration
```

This was rejected because the rest of the CLI follows an area/action pattern.

The selected command is:

```powershell
n8n-migrate migration start
```

## Related Decisions

- ADR-0001: Use TOML profiles
- ADR-0002: Use keyring for secrets
- ADR-0003: Support interactive and one-shot CLI
- ADR-0004: Phase 1 workflow and Data Table migration
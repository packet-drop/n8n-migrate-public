# ADR-0003: Support Interactive and One-Shot CLI Modes

## Status

Accepted - 2026-07-04

## Context

The primary user experience is expected to be human-driven. A user should be able to launch the tool, remain inside an interactive prompt, and execute migration commands.

However, one-shot commands remain valuable for repeatability, documentation, troubleshooting, and future automation.

## Decision

Support both interaction styles.

### Interactive Mode

```text
n8n-migrate
n8n-migrate> profiles
n8n-migrate> test cloud
n8n-migrate> workflows migrate cloud railway
```

### One-Shot Mode

```text
n8n-migrate workflows export --source cloud
n8n-migrate workflows import --destination railway
n8n-migrate workflows migrate --source cloud --destination railway
```

Both interfaces must call the same underlying service layer to avoid duplicating business logic.

## Consequences

### Positive

- Human-friendly primary experience
- Scriptable when needed
- Avoids duplicate migration logic
- Provides flexibility for future integrations

### Negative

- Slightly more implementation complexity
- Requires keeping both interfaces behaviorally consistent

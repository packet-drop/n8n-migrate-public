# ADR-0002: Use Keyring for Secret Storage

## Status

Accepted - 2026-07-04

## Context

The migration tool requires API keys for source and destination n8n instances.

Storing API keys in Git, TOML files, command-line arguments, or persistent environment variables creates unnecessary security risk.

## Decision

Use the Python `keyring` package to retrieve API keys from the operating system's native credential store.

Profiles reference the secret name but do not contain the secret value.

## Consequences

### Positive

- Avoids storing secrets in Git
- Avoids exposing secrets in CLI history
- Uses native credential stores
- Works across Windows, macOS, and Linux
- Keeps configuration and secrets separate

### Negative

- Adds a dependency
- Requires setup instructions for storing credentials
- Behavior may vary slightly by operating system

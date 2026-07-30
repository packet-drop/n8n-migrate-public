# ADR-0001: Use TOML Profiles

## Status

Accepted - 2026-07-04

## Context

The tool needs to support multiple n8n environments, such as n8n Cloud and a self-hosted destination.

Hardcoding source and destination details would make the tool difficult to reuse. Passing URLs repeatedly through command-line options would be tedious and error-prone.

## Decision

Use a TOML configuration file to define named profiles.

Profiles store non-secret environment metadata, such as instance URL and the keyring secret name.

Example:

```toml
[profiles.cloud]
url = "https://example.app.n8n.cloud"
api_key_secret = "n8n-migrate/cloud/api-key"

[profiles.railway]
url = "https://flows.packetdrop.io"
api_key_secret = "n8n-migrate/railway/api-key"
```

## Consequences

### Positive

- Cleaner CLI experience
- Reusable profile names
- Avoids hardcoding URLs
- Keeps secrets out of Git
- Supports future environments like development, staging, and production

### Negative

- Requires configuration loading logic
- Requires users to understand the profile file format

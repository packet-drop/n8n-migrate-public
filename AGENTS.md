# n8n-migrate Agent Instructions

Read these first when working in this repo:

- [docs/architecture.md](docs/architecture.md)
- [docs/phase-1-requirements.md](docs/phase-1-requirements.md)
- [README.md](README.md)

Keep this file short. Link to the docs above instead of repeating their content.

## What This Repo Is

`n8n-migrate` is a Python CLI for human-run migration between compatible n8n instances.
Phase 1 centers on workflows and Data Tables, with profiles and guided migration as the main supporting flows.

## Code Organization

- CLI entry point: [src/n8n_migrate/cli.py](src/n8n_migrate/cli.py)
- Typer command modules: [src/n8n_migrate/commands/](src/n8n_migrate/commands/)
- Migration and asset logic: [src/n8n_migrate/services/](src/n8n_migrate/services/)
- Raw n8n REST access: [src/n8n_migrate/n8n/client.py](src/n8n_migrate/n8n/client.py)
- Config and secrets: [src/n8n_migrate/config.py](src/n8n_migrate/config.py), [src/n8n_migrate/secret_store.py](src/n8n_migrate/secret_store.py)

## Working Rules

- Keep Typer commands thin; put business logic in services and HTTP details in the client.
- Preserve the current command surface: `profiles`, `projects`, `workflows`, `data-tables`, and `migration`.
- Treat profile config as TOML under `~/.n8n-migrate/profiles.toml`, overridable with `N8N_MIGRATE_CONFIG_DIR`.
- Prefer small, local edits that fit the existing command/service split.
- When changing behavior, update or add tests in [tests/](tests/) rather than relying only on manual checks.

## Validation

- Run the unit suite with `.venv\\Scripts\\python.exe -m unittest discover -s tests`.
- Keep targeted checks narrow when possible; the repo already uses `unittest` and `CliRunner` patterns.
- If CLI output assertions become brittle, account for Rich/ANSI output in tests.

## Domain Notes

- Workflow migration has a strict create allowlist; avoid reintroducing extra payload fields.
- Profile create/delete behavior is intentional: secret-store failure on create should roll back the new profile, while delete should warn if keyring cleanup fails.
- Guided migration should reuse the same underlying services as direct commands.

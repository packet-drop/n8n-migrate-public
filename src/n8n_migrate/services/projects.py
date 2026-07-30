from __future__ import annotations

from typing import Any

from n8n_migrate.n8n.models import ProjectSummary


class ProjectServiceError(Exception):
    """Base exception for project service failures."""


def summarize_projects(items: list[dict[str, Any]]) -> list[ProjectSummary]:
    """Normalize and sort project payloads for CLI display and selection."""

    summaries: list[ProjectSummary] = []

    for item in items:
        if not isinstance(item, dict):
            raise ProjectServiceError("Project payload entries must be objects.")

        project_id = item.get("id")
        if project_id is None:
            continue

        name = str(item.get("name") or project_id)
        project_type = str(item.get("type") or "unknown")
        updated_at = str(item.get("updatedAt") or "")

        summaries.append(
            ProjectSummary(
                id=str(project_id),
                name=name,
                type=project_type,
                updated_at=updated_at,
            )
        )

    return sorted(summaries, key=_project_sort_key)


def _project_sort_key(project: ProjectSummary) -> tuple[int, str, str]:
    return (
        0 if project.type == "personal" else 1,
        project.name.lower(),
        project.id,
    )

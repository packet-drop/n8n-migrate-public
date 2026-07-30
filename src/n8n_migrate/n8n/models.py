from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProjectSummary:
    """Normalized project metadata for display and selection."""

    id: str
    name: str
    type: str
    updated_at: str
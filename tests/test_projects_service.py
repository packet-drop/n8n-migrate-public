from __future__ import annotations

import unittest

from n8n_migrate.services.projects import ProjectServiceError, summarize_projects


class ProjectsServiceTests(unittest.TestCase):
    def test_summarize_projects_sorts_personal_first_then_name(self) -> None:
        projects = summarize_projects(
            [
                {"id": "team-2", "name": "Zeta", "type": "team", "updatedAt": ""},
                {"id": "team-1", "name": "Alpha", "type": "team", "updatedAt": ""},
                {"id": "personal-1", "name": "Personal", "type": "personal", "updatedAt": ""},
            ]
        )

        self.assertEqual(["personal-1", "team-1", "team-2"], [project.id for project in projects])

    def test_summarize_projects_rejects_non_object_entries(self) -> None:
        with self.assertRaises(ProjectServiceError):
            summarize_projects([123])  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()

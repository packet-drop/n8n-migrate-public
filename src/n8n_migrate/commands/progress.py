from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)


class MigrationProgress:
    """A reusable migration progress display that can pause cleanly for prompts."""

    def __init__(self, console: Console, description: str = "Preparing migration") -> None:
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeElapsedColumn(),
            console=console,
            transient=True,
        )
        self._description = description
        self._task_id: int | None = None
        self._running = False

    def __enter__(self) -> MigrationProgress:
        self._progress.start()
        self._running = True
        self._task_id = self._progress.add_task(self._description, total=1)
        return self

    def __exit__(self, *args: object) -> None:
        if self._running:
            self._progress.stop()
            self._running = False

    def update(self, message: str, completed: int, total: int) -> None:
        if self._task_id is None:
            return
        display_total = max(total, 1)
        self._progress.update(
            self._task_id,
            description=message,
            completed=min(completed, display_total),
            total=display_total,
            refresh=True,
        )

    @contextmanager
    def paused(self) -> Iterator[None]:
        """Temporarily clear the live display while the operator is prompted."""

        was_running = self._running
        if was_running:
            self._progress.stop()
            self._running = False
        try:
            yield
        finally:
            if was_running:
                self._progress.start()
                self._running = True

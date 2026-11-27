"""Progress while organisations are checked. The table stays on stdout."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn


@contextmanager
def auditing(total: int) -> Iterator[Callable[[str], None]]:
    """Show a progress bar on a terminal, or one line per organisation otherwise."""
    console = Console(stderr=True)
    if total <= 0:
        yield _ignore
        return
    if not console.is_terminal:
        seen = 0

        def emit(name: str) -> None:
            nonlocal seen
            seen += 1
            console.print(f"{name}  {seen}/{total}", markup=False)

        yield emit
        return
    progress = Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    )
    with progress:
        task = progress.add_task("Checking organisations", total=total)
        done = 0

        def update(name: str) -> None:
            nonlocal done
            done += 1
            progress.update(task, completed=done, description=f"{name}  {done}/{total}")

        yield update


def _ignore(_name: str) -> None:
    """Drop progress when there is nothing to check."""

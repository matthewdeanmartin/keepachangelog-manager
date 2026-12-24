# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Disposable working-copy index for KATL ticket files."""

from __future__ import annotations

import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

from changelogmanager.task_fragments import parse_fragment_file

_SKIP = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".tox",
    ".cache",
    ".idea",
    ".angular",
    "dist",
    "build",
    "target",
    "vendor",
}


def cache_path(directory: str | None) -> Path:
    """Locate the cache independently of any checkout."""
    root = Path(directory) if directory else Path.home() / ".cache" / "kaclm"
    return root / "workspace-v1.sqlite3"


def _plain(path: Path, warnings: list[str]) -> bool:
    """Skip symbolic links and Windows junctions even on Python 3.11."""
    try:
        info = path.lstat()
    except OSError as exc:
        warnings.append(str(exc))
        return False
    return not stat.S_ISLNK(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _discover(root: Path, warnings: list[str]) -> Iterator[tuple[Path, Path]]:
    """Find conventional ticket directories under Git checkouts and worktrees."""
    if not root.is_dir():
        raise ValueError(f"Workspace root is not a directory: {root}")
    for directory, dirs, files in os.walk(
        root, onerror=lambda exc: warnings.append(str(exc))
    ):
        folder = Path(directory)
        dirs[:] = sorted(
            name
            for name in dirs
            if name not in _SKIP and _plain(folder / name, warnings)
        )
        if folder.name != "tickets":
            continue
        repo = next(
            (parent for parent in folder.parents if (parent / ".git").exists()), None
        )
        if repo is None:
            continue
        for name in sorted(files):
            path = folder / name
            if (
                name.lower().endswith(".md")
                and not name.lower().startswith(("readme", "_"))
                and _plain(path, warnings)
                and path.is_file()
            ):
                yield repo, path


def rebuild(database: Path, roots: list[Path]) -> tuple[int, list[str]]:
    """Replace the previous snapshot atomically, tolerating individual unreadable tickets."""
    warnings: list[str] = []
    database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""CREATE TABLE IF NOT EXISTS tickets (
            path TEXT PRIMARY KEY, repo TEXT, task_id TEXT, title TEXT,
            status TEXT, category TEXT, searchable TEXT)""")
        conn.execute("DELETE FROM tickets")
        for root in roots:
            for repo, path in _discover(root.resolve(), warnings):
                try:
                    ticket = parse_fragment_file(path)
                except (OSError, UnicodeError) as exc:
                    warnings.append(f"{path}: {exc}")
                    continue
                warnings.extend(f"{path}: {warning}" for warning in ticket.lint)
                searchable = " ".join(
                    [
                        str(path),
                        ticket.task_id,
                        ticket.title,
                        ticket.body_md,
                        *ticket.labels,
                        *ticket.assignees,
                    ]
                ).casefold()
                conn.execute(
                    "INSERT OR IGNORE INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        str(path),
                        str(repo),
                        ticket.task_id,
                        ticket.title,
                        ticket.status,
                        ticket.category,
                        searchable,
                    ),
                )
        count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        conn.commit()
    return count, warnings


def search(database: Path, query: str, status: str | None) -> list[dict[str, Any]]:
    """Read the latest snapshot without traversing the source tree."""
    if not database.is_file():
        raise ValueError("No local index. Run 'kaclm workspace scan ROOT' first.")
    with closing(
        sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT path, repo, task_id, title, status, category FROM tickets
               WHERE instr(searchable, ?) AND (? IS NULL OR status = ?)
               ORDER BY repo, path""",
            (query.casefold(), status, status),
        )
        return [dict(row) for row in rows]

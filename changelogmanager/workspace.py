# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Disposable working-copy index for KATL ticket files."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from collections import deque
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from changelogmanager.config import clear_configuration_cache
from changelogmanager.file_updates import atomic_write_text
from changelogmanager.task_fragments import TaskFragment, parse_fragment_text
from changelogmanager.workspace_sources import Checkout, ancestor_checkout, checkout

SKIP_DIRECTORIES = {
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
    return root / "workspace-v5.sqlite3"


def registry_path() -> Path:
    """Keep the root list independent of disposable caches."""
    return Path.home() / ".config" / "kaclm" / "workspace.json"


def registered(action: str = "list", paths: list[str] | None = None) -> list[Path]:
    """Only explicit add/remove actions change the configured scan roots."""
    path = registry_path()
    if path.is_symlink():
        raise ValueError(f"Refusing linked workspace configuration: {path}")
    roots: list[Path] = []
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not all(
            isinstance(item, str) and Path(item).is_absolute() for item in data
        ):
            raise ValueError(f"Invalid workspace roots in {path}")
        roots = [Path(item) for item in data]
    if action == "list":
        return roots
    for item in paths or []:
        root = Path(item).expanduser().resolve()
        if action == "add":
            if not root.is_dir():
                raise ValueError(f"Workspace root is not a directory: {root}")
            if root not in roots:
                roots.append(root)
        elif action == "remove":
            if root not in roots:
                raise ValueError(f"Unregistered root: {root}")
            roots.remove(root)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps([str(root) for root in roots], indent=2) + "\n")
    return roots


def is_plain(path: Path, warnings: list[str]) -> bool:
    """Skip symbolic links and Windows junctions even on Python 3.11."""
    try:
        info = path.lstat()
    except OSError as exc:
        warnings.append(str(exc))
        return False
    return not stat.S_ISLNK(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


@dataclass
class ScanStats:
    parsed: int = 0
    reused: int = 0


def _discover(
    root: Path, warnings: list[str], excluded: set[Path], targets: dict[Path, Checkout]
) -> Iterator[tuple[Checkout, Path]]:
    """Walk only requested trees. Configured paths never expand the scan boundary."""
    if not root.is_dir():
        raise ValueError(f"Workspace root is not a directory: {root}")
    owners: dict[Path, Checkout] = {}
    if not (root / ".git").exists():
        ancestor = ancestor_checkout(root)
        if ancestor:
            owners[root] = checkout(ancestor, warnings)
    for directory, dirs, files in os.walk(
        root, onerror=lambda exc: warnings.append(str(exc))
    ):
        folder = Path(directory)
        if folder in excluded:
            dirs.clear()
            continue
        if ".git" in dirs or ".git" in files:
            owners[folder] = checkout(folder, warnings)
        owner = owners.pop(folder, None)
        dirs[:] = sorted(
            name
            for name in dirs
            if name not in SKIP_DIRECTORIES and is_plain(folder / name, warnings)
        )
        if owner is None:
            continue
        owners.update((folder / name, owner) for name in dirs)
        if folder == owner.root:
            defaults = set(owner.directories) or {folder / "tickets"}
            for target in defaults:
                if not target.exists() and not any(
                    target.is_relative_to(skip) for skip in excluded
                ):
                    targets[target] = owner
        if folder.name != "tickets" and folder not in owner.directories:
            continue
        targets[folder] = owner
        for name in sorted(files):
            if name.lower().endswith(".md") and not name.lower().startswith(
                ("readme", "_")
            ):
                yield owner, folder / name


@dataclass
class Source:
    owner: Checkout
    path: Path
    fingerprint: str
    digest: str = ""

    def parse(self) -> TaskFragment:
        raw = self.path.read_bytes()
        self.digest = hashlib.sha256(raw).hexdigest()
        text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return parse_fragment_text(text, stem=self.path.stem, source_file=self.path)


def _changed(
    conn: sqlite3.Connection, source: Source, stats: ScanStats, warnings: list[str]
) -> bool:
    key = str(source.path)
    owner = source.owner
    conn.execute(
        "INSERT INTO scanned VALUES (?, ?, ?, ?)",
        (key, str(owner.root), owner.branch, owner.directories.get(source.path.parent)),
    )
    row = conn.execute(
        "SELECT fingerprint, lint FROM tickets WHERE path=?", (key,)
    ).fetchone()
    if not row or row[0] != source.fingerprint:
        return True
    stats.reused += 1
    warnings.extend(f"{key}: {message}" for message in json.loads(row[1]))
    return False


def _store(
    conn: sqlite3.Connection,
    source: Source,
    future: Future[TaskFragment],
    stats: ScanStats,
    warnings: list[str],
) -> None:
    key = str(source.path)
    try:
        ticket = future.result()
    except (OSError, UnicodeError) as exc:
        warnings.append(f"{key}: {exc}")
        conn.execute("DELETE FROM scanned WHERE path=?", (key,))
        return
    store_ticket(conn, source, ticket)
    stats.parsed += 1
    warnings.extend(f"{key}: {message}" for message in ticket.lint)


def store_ticket(
    conn: sqlite3.Connection, source: Source, ticket: TaskFragment
) -> None:
    """Update a single cached document after scanning or saving a checkout file."""
    key = str(source.path)
    searchable = " ".join(
        [
            key,
            *sorted(ticket.references),
            ticket.title,
            ticket.body_md,
            *ticket.labels,
            *ticket.assignees,
        ]
    ).casefold()
    conn.execute(
        """INSERT OR REPLACE INTO tickets
        (path, task_id, title, status, category, searchable, stable_id, fingerprint, lint, detail,
         release, priority, created, archived, digest)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            key,
            ticket.task_id,
            ticket.title,
            ticket.status,
            ticket.category,
            searchable,
            ticket.custom.get("KATL-ID"),
            source.fingerprint,
            json.dumps(ticket.lint),
            json.dumps(
                {
                    "body": ticket.body_md,
                    "assignees": ticket.assignees,
                    "labels": ticket.labels,
                    "milestone": ticket.milestone,
                    "tracker": ticket.tracker,
                    "history": ticket.custom.get("KATL-History", ""),
                }
            ),
            ticket.milestone,
            ticket.custom.get("Priority", "").strip().lower() or "normal",
            ticket.custom.get("Created", ""),
            int(bool(ticket.custom.get("KATL-Archived"))),
            source.digest,
        ),
    )


def fingerprint(info: os.stat_result) -> str:
    """Metadata key for warm scans."""
    return f"{info.st_ino}:{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}"


def _sources(
    roots: list[Path],
    excluded: set[Path],
    warnings: list[str],
    targets: dict[Path, Checkout],
) -> Iterator[Source]:
    visited: set[Path] = set()
    for root in roots:
        resolved = root.expanduser().resolve()
        if any(resolved.is_relative_to(prefix) for prefix in excluded):
            continue
        for owner, path in _discover(resolved, warnings, excluded, targets):
            if path in visited:
                continue
            visited.add(path)
            try:
                info = path.lstat()
            except OSError as exc:
                warnings.append(f"{path}: {exc}")
                continue
            if (
                not stat.S_ISREG(info.st_mode)
                or getattr(info, "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                continue
            yield Source(owner, path, fingerprint(info))


def _prepare(conn: sqlite3.Connection, full: bool) -> None:
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("""CREATE TABLE IF NOT EXISTS tickets (
        path TEXT PRIMARY KEY, task_id TEXT, title TEXT, status TEXT, category TEXT,
        searchable TEXT, stable_id TEXT, fingerprint TEXT, lint TEXT, detail TEXT,
        release TEXT, priority TEXT, created TEXT, archived INTEGER, digest TEXT)""")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS targets (folder TEXT PRIMARY KEY, repo TEXT, branch TEXT, component TEXT)"
    )
    conn.execute("DELETE FROM targets")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS locations (
        path TEXT PRIMARY KEY, repo TEXT, branch TEXT, component TEXT, scanned_at TEXT)"""
    )
    conn.execute("""CREATE TEMP TABLE scanned (
        path TEXT PRIMARY KEY, repo TEXT, branch TEXT, component TEXT)""")
    if full:
        conn.execute("DELETE FROM tickets")


def _finish(conn: sqlite3.Connection, warnings: list[str]) -> int:
    conn.execute("DELETE FROM tickets WHERE path NOT IN (SELECT path FROM scanned)")
    conn.execute("DELETE FROM locations")
    conn.execute(
        "INSERT INTO locations SELECT *, ? FROM scanned",
        (datetime.now(UTC).isoformat(),),
    )
    for identity, paths in conn.execute(
        """SELECT stable_id, group_concat(path, ', ') FROM tickets JOIN locations USING(path)
           WHERE stable_id IS NOT NULL GROUP BY repo, stable_id HAVING count(*) > 1"""
    ):
        warnings.append(f"Duplicate KATL-ID {identity}: {paths}")
    count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    conn.commit()
    return int(count)


def rebuild(
    database: Path,
    roots: list[Path],
    *,
    exclude: list[str] | None = None,
    full: bool = False,
    stats: ScanStats | None = None,
) -> tuple[int, list[str]]:
    """Refresh membership and refs each scan, reusing only unchanged parsed Markdown."""
    warnings: list[str] = []
    stats = stats or ScanStats()
    excluded = {Path(item).expanduser().resolve() for item in exclude or []}
    if not roots:
        raise ValueError(
            "Supply scan roots or register a directory with 'workspace add ROOT'."
        )
    clear_configuration_cache()
    database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Bound outstanding reads and serialize SQLite access on the calling thread.
    pending: deque[tuple[Source, Future[TaskFragment]]] = deque()
    with (
        closing(sqlite3.connect(database)) as conn,
        ThreadPoolExecutor(max_workers=8) as pool,
    ):
        _prepare(conn, full)
        targets: dict[Path, Checkout] = {}
        for source in _sources(roots, excluded, warnings, targets):
            if not _changed(conn, source, stats, warnings):
                continue
            pending.append((source, pool.submit(source.parse)))
            if len(pending) >= 32:
                _store(conn, *pending.popleft(), stats, warnings)
        while pending:
            _store(conn, *pending.popleft(), stats, warnings)
        conn.executemany(
            "INSERT INTO targets VALUES (?, ?, ?, ?)",
            [
                (
                    str(folder),
                    str(owner.root),
                    owner.branch,
                    owner.directories.get(folder),
                )
                for folder, owner in targets.items()
            ],
        )
        return _finish(conn, warnings), warnings


def search(
    database: Path,
    query: str,
    status: str | None,
    *,
    component: str | None = None,
    branch: str | None = None,
    repo: str | None = None,
    category: str | None = None,
    release: str | None = None,
    scope: str | None = None,
    priority: str | None = None,
) -> list[dict[str, Any]]:
    """Search cached metadata and content without traversing the checkout."""
    if not database.is_file():
        raise ValueError("No local index. Run 'kaclm workspace scan ROOT' first.")
    with closing(
        sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT path, repo, branch, component, scanned_at, task_id, stable_id, title,
               status, category, release, priority, created, archived FROM tickets JOIN locations USING(path)
               WHERE instr(searchable, :query) AND (:status IS NULL OR status = :status)
               AND (:component IS NULL OR component = :component)
               AND (:branch IS NULL OR branch = :branch)
               AND (:category IS NULL OR category = :category)
               AND (:release IS NULL OR release = :release)
               AND (:priority IS NULL OR priority=:priority)
               AND (:scope='all' OR (:scope='closed' AND status IN ('done','wontfix'))
                   OR (:scope='archived' AND archived=1) OR (:scope='current' AND archived=0)
                   OR (:scope='open' AND archived=0 AND status NOT IN ('done','wontfix')))
               AND (:repo IS NULL OR repo = :repo) ORDER BY repo, path""",
            {
                "query": query.casefold(),
                "category": category,
                "release": release,
                "priority": priority,
                "scope": scope or "current",
                "status": status,
                "component": component,
                "branch": branch,
                "repo": (
                    os.path.normpath(Path(repo).expanduser().absolute())
                    if repo
                    else None
                ),
            },
        )
        return [dict(row) for row in rows]

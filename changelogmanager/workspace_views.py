# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Named filters shared by the local CLI and browser across index rebuilds."""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from changelogmanager import workspace
from changelogmanager.file_updates import atomic_write_text

FIELDS = (
    "repo",
    "status",
    "component",
    "branch",
    "category",
    "release",
    "priority",
    "scope",
)
_LOCK = threading.Lock()


def _path(database: Path) -> Path:
    # Scope to the cache directory so changing the SQLite schema preserves views.
    folder = str(database.parent.resolve())
    key = hashlib.sha256(folder.encode("utf-8")).hexdigest()[:20]
    path = workspace.registry_path().with_name(f"views-{key}.json")
    if path.is_symlink():
        raise ValueError("Refusing linked view storage")
    return path


def _validate(name: str, filters: dict[str, str]) -> None:
    if (
        not isinstance(name, str)
        or not 1 <= len(name) <= 80
        or name.strip() != name
        or not name.isprintable()
    ):
        raise ValueError(
            "Use a view name of 1 to 80 printable characters without surrounding spaces."
        )
    if not isinstance(filters, dict) or not all(
        field in (*FIELDS, "q")
        and isinstance(value, str)
        and value
        and len(value) <= 4096
        for field, value in filters.items()
    ):
        raise ValueError("Invalid saved filters")
    if "repo" in filters and not Path(filters["repo"]).is_absolute():
        raise ValueError("Saved repository paths must be absolute")


def load(database: Path) -> dict[str, dict[str, str]]:
    """Return filters only. Results and browser sessions never enter this file."""
    path = _path(database)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid saved views file")
    for name, filters in data.items():
        _validate(name, filters)
    return data


def change(
    database: Path, name: str, filters: dict[str, str], *, remove: bool = False
) -> None:
    """Reject duplicate names and stale deletes from other browser tabs."""
    _validate(name, filters)
    with _LOCK:
        views = load(database)
        if remove:
            if views.get(name) != filters:
                raise ValueError("View changed or missing. Refresh before deleting.")
            del views[name]
        else:
            if name in views:
                raise ValueError("View already exists. Choose another name.")
            views[name] = filters
        path = _path(database)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps(views, sort_keys=True, indent=2) + "\n")

# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Short-lived local edit sessions scoped to registered, scanned destinations."""

from __future__ import annotations

import difflib
import hashlib
import os
import secrets
import sqlite3
import stat
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any

from changelogmanager import ticket_edits, workspace
from changelogmanager.config import clear_configuration_cache
from changelogmanager.workspace_sources import Checkout, ancestor_checkout, checkout

_CONFLICT = (
    "Checkout or ticket changed. Run workspace scan, refresh and reopen before editing."
)


@dataclass
class Draft:
    path: Path
    repo: Path
    branch: str
    component: str | None
    original: str
    creating: bool
    reviewed: str = ""
    approval: str = ""


def _check(conn: sqlite3.Connection, draft: Draft) -> Checkout:
    folder = draft.path.parent
    row = conn.execute(
        "SELECT repo, branch, component FROM targets WHERE folder=?", (str(folder),)
    ).fetchone()
    if not row or tuple(row) != (str(draft.repo), draft.branch, draft.component):
        raise ValueError(_CONFLICT)
    if (
        not draft.path.is_absolute()
        or ".." in draft.path.parts
        or draft.path.suffix.lower() != ".md"
    ):
        raise ValueError("Invalid ticket destination.")
    if not any(folder.is_relative_to(root) for root in workspace.registered()):
        raise ValueError("Destination is no longer registered.")
    if (
        not folder.is_relative_to(draft.repo)
        or ancestor_checkout(draft.path) != draft.repo
    ):
        raise ValueError(_CONFLICT)
    for part in (draft.path, *draft.path.parents):
        if part.is_symlink() or (part.exists() and not workspace.is_plain(part, [])):
            raise ValueError("Refusing linked ticket paths.")
    if any(
        name.casefold() in workspace.SKIP_DIRECTORIES
        for name in folder.relative_to(draft.repo).parts
    ):
        raise ValueError("Excluded ticket destination.")
    clear_configuration_cache()
    warnings: list[str] = []
    owner = checkout(draft.repo, warnings)
    if not owner.branch or owner.branch != draft.branch or warnings:
        raise ValueError("Cannot verify checkout. Check scan warnings and branch.")
    if owner.directories.get(folder) != draft.component or (
        folder.name != "tickets" and folder not in owner.directories
    ):
        raise ValueError(_CONFLICT)
    if draft.creating:
        if draft.path.exists():
            raise ValueError("Ticket already exists.")
    elif not draft.path.is_file() or draft.path.stat().st_nlink != 1:
        raise ValueError(_CONFLICT)
    return owner


def _verify(conn: sqlite3.Connection, draft: Draft) -> Checkout:
    owner = _check(conn, draft)
    if not draft.creating and draft.path.read_bytes() != draft.original.encode("utf-8"):
        raise ValueError(_CONFLICT)
    return owner


def _begin(conn: sqlite3.Connection, body: dict[str, str]) -> Draft:
    creating = body["action"] == "new"
    if creating:
        row = conn.execute(
            "SELECT * FROM targets WHERE folder=?", (body["folder"],)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM locations JOIN tickets USING(path) WHERE path=?",
            (body["path"],),
        ).fetchone()
    if not row:
        raise ValueError(_CONFLICT)
    if creating:
        path, text = ticket_edits.draft(Path(row["folder"]), body["title"])
    else:
        path, text = Path(row["path"]), ""
    draft = Draft(
        path, Path(row["repo"]), row["branch"], row["component"], text, creating
    )
    _check(conn, draft)
    if not creating:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != row["digest"]:
            raise ValueError(_CONFLICT)
        draft.original = raw.decode("utf-8")
    if len(draft.original.encode("utf-8")) > 256 * 1024:
        raise ValueError("Use a local editor for tickets over 256 KiB.")
    return draft


def _write(conn: sqlite3.Connection, draft: Draft) -> None:
    conn.execute("BEGIN IMMEDIATE")
    _verify(conn, draft)
    if draft.creating:
        draft.path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=draft.path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(draft.reviewed.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        owner = _verify(conn, draft)
        if draft.creating:
            # Exclusive publication of complete bytes. Never replace a concurrent create.
            os.link(temporary, draft.path)
        else:
            temporary.chmod(stat.S_IMODE(draft.path.stat().st_mode))
            temporary.replace(draft.path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    try:
        _refresh(conn, owner, draft)
    except (OSError, sqlite3.Error, UnicodeError) as exc:
        raise ValueError(
            "File saved but index refresh failed. Run workspace scan before continuing."
        ) from exc


def _refresh(conn: sqlite3.Connection, owner: Checkout, draft: Draft) -> None:
    info = draft.path.stat()
    source = workspace.Source(owner, draft.path, workspace.fingerprint(info))
    workspace.store_ticket(conn, source, source.parse())
    conn.execute(
        "INSERT OR REPLACE INTO locations VALUES (?, ?, ?, ?, ?)",
        (
            str(draft.path),
            str(draft.repo),
            draft.branch,
            draft.component,
            datetime.now(UTC).isoformat(),
        ),
    )
    conn.commit()


class Editor:
    """A save consumes a server-side preview once. Clients never choose write paths."""

    def __init__(self, database: Path) -> None:
        self.database = database
        self.drafts: dict[str, Draft] = {}
        self.lock = Lock()

    def handle(self, body: dict[str, str]) -> dict[str, Any]:
        """Serialize browser submissions and recheck disk on every operation."""
        if not all(isinstance(value, str) for value in body.values()):
            raise ValueError("Expected text fields")
        with (
            self.lock,
            closing(
                sqlite3.connect(self.database.resolve().as_uri() + "?mode=rw", uri=True)
            ) as conn,
        ):
            conn.row_factory = sqlite3.Row
            action = body["action"]
            if action in ("new", "open"):
                draft = _begin(conn, body)
                token = secrets.token_urlsafe(24)
                if len(self.drafts) >= 32:
                    del self.drafts[next(iter(self.drafts))]
                self.drafts[token] = draft
                return {
                    "token": token,
                    "text": draft.original,
                    "path": str(draft.path),
                    "branch": draft.branch,
                }
            token = body["token"]
            if token not in self.drafts:
                raise ValueError("Edit session expired. Reopen the ticket.")
            draft = self.drafts[token]
            if action == "preview":
                draft.approval = ""
                _verify(conn, draft)
                draft.reviewed = ticket_edits.revise(
                    draft.path, draft.original, body, creating=draft.creating
                )
                if len(draft.reviewed.encode("utf-8")) > 256 * 1024:
                    raise ValueError("Use a local editor for tickets over 256 KiB.")
                draft.approval = secrets.token_urlsafe(24)
                old = "" if draft.creating else draft.original
                diff = difflib.unified_diff(
                    old.splitlines(True),
                    draft.reviewed.splitlines(True),
                    fromfile="/dev/null" if draft.creating else draft.path.name,
                    tofile=draft.path.name,
                )
                return {
                    "diff": "".join(
                        (
                            line
                            if line.endswith("\n")
                            else line + "\n\\ No newline at end of file\n"
                        )
                        for line in diff
                    ),
                    "approval": draft.approval,
                }
            if (
                action == "save"
                and draft.approval
                and body.get("approval") == draft.approval
            ):
                _write(conn, draft)
                del self.drafts[token]
                return {"path": str(draft.path)}
            raise ValueError("Review the current diff before saving.")

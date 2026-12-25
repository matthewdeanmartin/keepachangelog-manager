# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Optional per-note links and collection receipts, outside public Markdown."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import changelogmanager.llvm_diagnostics as logging
from changelogmanager.file_updates import atomic_write_text, rollback_file_updates
from changelogmanager.fragments import ChangelogFragment, parse_fragment_path
from changelogmanager.task_fragments import valid_identity


def _encode(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def link_note(
    directory: Path, filename: str, ids: list[str], reason: str | None, *, dry_run: bool
) -> Path:
    """Create a link for one existing fragment without touching its public text."""
    note = directory / filename
    if (
        note.name != filename
        or not parse_fragment_path(note)
        or note.is_symlink()
        or not note.is_file()
    ):
        raise logging.Error(
            message=f"Expected an existing fragment filename in {directory}"
        )
    ids = sorted(set(ids))
    reason = (reason or "").strip()
    if bool(ids) == bool(reason) or not all(
        valid_identity(identity) for identity in ids
    ):
        raise logging.Error(
            message="Supply KATL-ID UUIDs or a nonempty standalone reason"
        )
    path = note.with_suffix(".katl.json")
    if path.exists() or path.is_symlink():
        raise logging.Error(message=f"Link already exists: {path}")
    record = {
        "fragment": filename,
        "tickets": ids,
        "state": "pending",
        "standalone": reason,
    }
    if not dry_run:
        try:
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(_encode(record))
        except OSError as exc:
            raise logging.Error(message=str(exc)) from exc
    return path


def _read(path: Path, filename: str) -> dict[str, Any]:
    if path.is_symlink():
        raise logging.Error(message=f"Refusing symlinked note link: {path}")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise logging.Error(message=f"Cannot read {path}: {exc}") from exc
    if not isinstance(record, dict) or record.get("fragment") != filename:
        raise logging.Error(message=f"Wrong fragment in {path}")
    ids = record.get("tickets")
    reason = record.get("standalone")
    if (
        not isinstance(ids, list)
        or not isinstance(reason, str)
        or bool(reason.strip()) == bool(ids)
        or not all(isinstance(item, str) and valid_identity(item) for item in ids)
        or record.get("state") not in ("pending", "collected")
    ):
        raise logging.Error(message=f"Invalid ticket link in {path}")
    digest = record.get("sha256")
    if record["state"] == "collected" and (
        not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest)
    ):
        raise logging.Error(message=f"Invalid collection digest in {path}")
    return record


def manifest(directory: Path) -> list[dict[str, Any]]:
    """Read durable evidence even after the source fragments have been removed."""
    records = []
    for path in sorted(directory.glob("*.katl.json")):
        filename = path.name.removesuffix(".katl.json") + ".md"
        record = _read(path, filename)
        if not parse_fragment_path(Path(filename)):
            raise logging.Error(message=f"Invalid fragment name in {path}")
        if record["state"] == "pending" and not (directory / filename).is_file():
            raise logging.Error(message=f"Missing pending fragment: {filename}")
        records.append(record)
    return records


def plan_receipts(
    fragments: list[ChangelogFragment], component: str | None
) -> tuple[dict[Path, str], set[Path]]:
    """Validate the whole batch before writing the changelog or consuming notes."""
    updates = {}
    collected = set()
    for fragment in fragments:
        path = fragment.path.with_suffix(".katl.json")
        if not path.exists() and not path.is_symlink():
            continue
        record = _read(path, fragment.path.name)
        digest = hashlib.sha256(fragment.text.encode("utf-8")).hexdigest()
        if record["state"] == "collected":
            if record.get("sha256") != digest or record.get("component") != component:
                raise logging.Error(
                    message=f"Previously collected note changed. Choose a new filename: {path}"
                )
            collected.add(fragment.path)
            continue
        record.update(state="collected", sha256=digest, component=component)
        updates[path] = _encode(record)
    return updates, collected


def write_collection(
    changelog: Path,
    write_changelog: Callable[[], None] | None,
    receipts: dict[Path, str],
) -> None:
    """Save the changelog and linked evidence together before archive or deletion."""
    try:
        with rollback_file_updates([changelog, *receipts]):
            if write_changelog:
                write_changelog()
            for path, content in receipts.items():
                atomic_write_text(path, content)
    except OSError as exc:
        raise logging.Error(message=f"Failed to record collection: {exc}") from exc

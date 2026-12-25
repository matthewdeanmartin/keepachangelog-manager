# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Reviewed Markdown changes. Preserve user formatting outside managed lines."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from changelogmanager import task_fragments as tasks
from changelogmanager.fragments import slugify

CLOSED = {"done", "wontfix"}
PRIORITIES = ("urgent", "high", "normal", "low")
PROTECTED = ("KATL-ID", "KATL-Alias", "KATL-History", "KATL-Archived", "Created")


def draft(folder: Path, title: str) -> tuple[Path, str]:
    """Allocate identity without reserving a file or advancing a shared counter."""
    if not title.strip() or not title.isprintable() or len(title) > 250:
        raise ValueError("Use a single-line title of at most 250 characters.")
    identity = str(uuid4())
    stem = f"katl-{identity[:8]}-{slugify(title)}"
    ticket = tasks.TaskFragment(
        stem,
        title.strip(),
        category="added",
        custom={
            "KATL-ID": identity,
            "Created": datetime.now(UTC).date().isoformat(),
            "Priority": "normal",
        },
    )
    return folder / f"{stem}.md", tasks.render_fragment(ticket) + "\n---\n\n"


def _set(text: str, key: str, value: str) -> str:
    """Patch only a unique head bullet. Never edit a fenced example or body."""
    head, _ = tasks.split_head_body(text)
    lines = text.splitlines(keepends=True)
    found = []
    fence = ""
    for i, line in enumerate(head.splitlines()):
        match = tasks.FENCE_RE.match(line)
        if match:
            token = match.group(2)
            if not fence:
                fence = token
            elif token.startswith(fence) and not line[match.end() :].strip():
                fence = ""
            continue
        meta = tasks.META_RE.match(line)
        if not fence and meta and meta["key"].strip().casefold() == key.casefold():
            found.append(i)
    if len(found) > 1:
        raise ValueError(f"Resolve duplicate {key} fields before editing.")
    if found:
        index = found[0]
        if not value:
            del lines[index]
        else:
            old = lines[index]
            lines[index] = f"- **{key}:** {value}" + (
                "\n" if old.endswith("\n") else ""
            )
    elif value:
        lines.insert(1, f"- **{key}:** {value}\n")
        if len(lines) > 1 and not lines[0].endswith("\n"):
            lines[0] += "\n"
    return "".join(lines)


def revise(
    path: Path, original: str, request: dict[str, str], *, creating: bool
) -> str:
    """Record lifecycle transitions while keeping durable links and delivery data."""
    newline = "\r\n" if "\r\n" in original else "\n"
    baseline = original.replace("\r\n", "\n")
    if "\r" in baseline or (newline == "\r\n" and "\n" in original.replace("\r\n", "")):
        raise ValueError("Normalize mixed line endings in your editor first.")
    text = request["text"].replace("\r\n", "\n")
    if "\r" in text or "\x00" in text:
        raise ValueError("Invalid Markdown text.")
    before = tasks.parse_fragment_text(baseline, stem=path.stem)
    action = request.get("transition", "")
    if action not in ("", "archive", "reopen"):
        raise ValueError("Unknown transition")
    if action and (creating or before.status not in CLOSED):
        raise ValueError("Only closed tickets can be archived or reopened.")
    if before.custom.get("KATL-Archived") and action != "reopen":
        raise ValueError("Reopen the archived ticket first.")
    status = request.get("status")
    priority = request.get("priority")
    if status:
        if status not in tasks.KNOWN_STATUSES:
            raise ValueError("Invalid status")
        text = _set(text, "Status", status)
    if priority:
        if priority not in PRIORITIES:
            raise ValueError("Invalid priority")
        text = _set(text, "Priority", priority)
    after = tasks.parse_fragment_text(text, stem=path.stem)
    if (
        not text.startswith("# ")
        or not after.title
        or after.task_id != before.task_id
        or after.status not in tasks.KNOWN_STATUSES
    ):
        raise ValueError("Keep the ticket heading, ID and a valid status.")
    if any(before.custom.get(k) != after.custom.get(k) for k in PROTECTED) or any(
        "KATL-" in warning for warning in after.lint
    ):
        raise ValueError(
            "Keep the original identity, creation date and history fields."
        )
    now = datetime.now(UTC).isoformat(timespec="seconds")
    if action == "archive":
        if after.status not in CLOSED:
            raise ValueError("Close the ticket first.")
        text = _set(text, "KATL-Archived", now)
    if action == "reopen":
        text = _set(_set(text, "KATL-Archived", ""), "Status", "accepted")
        after.status = "accepted"
    if before.status in CLOSED and after.status not in CLOSED:
        action = "reopen"
    if action or before.status != after.status or creating:
        if creating:
            event = f"{now} created {after.status}"
        elif action == "archive":
            event = f"{now} archived {after.status}"
        else:
            event = f"{now} {action or 'status'} {before.status} → {after.status}"
        history = before.custom.get("KATL-History", "")
        text = _set(text, "KATL-History", f"{history} | {event}" if history else event)
    if not creating and text == baseline:
        raise ValueError("No changes to review.")
    return text.replace("\n", newline)

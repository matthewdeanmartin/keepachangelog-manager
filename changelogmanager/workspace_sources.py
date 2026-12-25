# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Read working-copy metadata once per checkout, without fetching or changing refs."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import changelogmanager.llvm_diagnostics as diagnostics
from changelogmanager.components import ticket_directories
from changelogmanager.config import (
    CONFIG_FILE_CANDIDATES,
    PYPROJECT_FILE,
    auto_detect_config,
)


@dataclass(frozen=True)
class Checkout:
    root: Path
    branch: str | None
    directories: dict[Path, str | None]


def _head(root: Path) -> str | None:
    """Read symbolic HEAD or a detached commit. Never treat it as a remote ref."""
    marker = root / ".git"
    if marker.is_symlink():
        return None
    admin = marker
    if marker.is_file():
        pointer = marker.read_text(encoding="utf-8").strip()
        if not pointer.startswith("gitdir: "):
            return None
        value = pointer.removeprefix("gitdir: ")
        if value.startswith(("//", "\\\\")):
            return None
        admin = root / value
        if admin.parent.name != "worktrees" or admin.parent.parent.name != ".git":
            return None
        # Check Git's reciprocal link before following a worktree pointer.
        back = admin / "gitdir"
        if not back.is_file() or back.is_symlink():
            return None
        target = back.read_text(encoding="utf-8").strip()
        if Path(os.path.normpath(admin / target)) != marker:
            return None
    head = admin / "HEAD"
    if head.is_symlink() or not head.is_file():
        return None
    with head.open(encoding="utf-8") as stream:
        ref = stream.readline(4096).strip()
    if ref.startswith("ref: refs/heads/"):
        return ref.removeprefix("ref: refs/heads/")
    if re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", ref):
        return "detached@" + ref[:12]
    return None


def _routes(root: Path, warnings: list[str]) -> dict[Path, str | None]:
    paths: dict[Path, str | None] = {}
    for name in (*CONFIG_FILE_CANDIDATES, PYPROJECT_FILE):
        if (root / name).is_symlink():
            warnings.append(f"{root}: ignoring linked configuration {name}")
            return paths
    config = auto_detect_config(root)
    if config:
        for name, folder in ticket_directories(config).items():
            if not folder.is_relative_to(root):
                warnings.append(f"{root}: ignoring external ticket directory {folder}")
            elif folder in paths:
                paths[folder] = None
                warnings.append(
                    f"{folder}: shared ticket directory, component is ambiguous"
                )
            else:
                paths[folder] = name
    return paths


def checkout(root: Path, warnings: list[str]) -> Checkout:
    """One bad repository should not prevent unrelated work from being indexed."""
    try:
        branch = _head(root)
    except (OSError, UnicodeError) as exc:
        warnings.append(f"{root}: cannot read HEAD: {exc}")
        branch = None
    directories: dict[Path, str | None]
    try:
        directories = _routes(root, warnings)
    except (diagnostics.Error, OSError, ValueError) as exc:
        warnings.append(f"{root}: cannot route tickets: {exc}")
        directories = {}
    return Checkout(root, branch, directories)


def ancestor_checkout(root: Path) -> Path | None:
    """When scanning only a component, retain its checkout identity."""
    for parent in root.parents:
        if (parent / ".git").exists():
            return parent
    return None

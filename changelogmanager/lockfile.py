# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Keeps a project's *own* version in ``uv.lock`` in step with its bump.

Only the entry for the local project is touched, as text, so no dependency is
resolved and nothing else in the lockfile moves. ``uv sync --frozen`` never
notices a stale entry, which is how releases came to ship one.
"""

from __future__ import annotations

import re
from pathlib import Path

import tomlkit
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

LOCKFILE = "uv.lock"
PACKAGE_RE = re.compile(
    r'(?m)^\[\[package\]\]\nname = "(?P<name>[^"]+)"\nversion = "(?P<version>[^"]+)"\n'
    r'source = \{ (?:editable|virtual|directory) = "(?P<source>[^"]+)" \}$'
)


def local_versions(text: str) -> dict[tuple[str, str], str]:
    """Returns ``{(package name, relative source): version}`` for local packages."""
    normalized = text.replace("\r\n", "\n")
    return {
        (match["name"], match["source"]): match["version"]
        for match in PACKAGE_RE.finditer(normalized)
    }


def set_local_version(text: str, key: tuple[str, str], version: str) -> str:
    """Returns ``text`` with one local package's version replaced."""
    newline = "\r\n" if "\r\n" in text else "\n"

    def replace(match: re.Match[str]) -> str:
        if (match["name"], match["source"]) != key:
            return match[0]
        start, end = match.start("version"), match.end("version")
        offset = match.start()
        return match[0][: start - offset] + version + match[0][end - offset :]

    return PACKAGE_RE.sub(replace, text.replace("\r\n", "\n")).replace("\n", newline)


def project_name(pyproject: Path) -> str | None:
    """Returns ``[project].name``, or ``None`` when there is no such project."""
    try:
        name = (
            tomlkit.parse(pyproject.read_text(encoding="utf-8"))
            .get("project", {})
            .get("name")
        )
    except (OSError, ValueError, AttributeError):
        return None
    return str(name) if name else None


def find_lock(pyproject: Path) -> tuple[Path, tuple[str, str]] | None:
    """Finds the lockfile entry that describes ``pyproject``'s own project.

    A workspace member is locked by an ancestor directory, so walk up, but never
    past the repository that contains the project.
    """
    name = project_name(pyproject)
    if not name:
        return None
    directory = pyproject.resolve().parent
    for root in (directory, *directory.parents):
        lock = root / LOCKFILE
        if lock.is_file():
            source = directory.relative_to(root).as_posix()
            key = (canonicalize_name(name), source)
            if key in local_versions(lock.read_text(encoding="utf-8")):
                return lock, key
            return None
        if (root / ".git").exists():
            return None
    return None


def lock_version(version: str) -> str:
    """uv records the PEP 440 spelling (``1.0.0-rc.1`` becomes ``1.0.0rc1``)."""
    try:
        return str(Version(version))
    except InvalidVersion:
        return version


def restore_local_versions(before: str, after: str, current: str) -> str | None:
    """Undoes a bump of local versions; ``None`` when they have since changed."""
    old, new, now = (local_versions(text) for text in (before, after, current))
    for key, bumped in new.items():
        previous = old.get(key, bumped)
        if previous == bumped or now.get(key) == previous:
            continue
        if now.get(key) != bumped:
            return None
        current = set_local_version(current, key, previous)
    return current

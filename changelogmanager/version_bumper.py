# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Plan and apply explicit version targets and Python source updates."""

from __future__ import annotations

from pathlib import Path

import tomlkit

import changelogmanager.llvm_diagnostics as logging
from changelogmanager.file_updates import atomic_write_text, rollback_file_updates
from changelogmanager.lockfile import find_lock, lock_version, set_local_version
from changelogmanager.runtime_logging import get_logger
from changelogmanager.vendor.jiggle_version import (
    find_source_files,
    update_pyproject_toml,
    update_python_file,
)
from changelogmanager.vendor.jiggle_version.update import has_editable_python_version
from changelogmanager.version_targets import ADAPTERS, render_targets, targets_for
from changelogmanager.versioning import parse_version

logger = get_logger(__name__)

# The version-bump helpers are now vendored (changelogmanager.vendor.jiggle_version),
# so they are always importable. Kept as a module constant for backwards
# compatibility with callers/tests that reference it.
HAS_JIGGLE = True


def jiggle_available() -> bool:
    """Returns True; the version-bump helpers are vendored and always available."""
    return HAS_JIGGLE


def version_file_issue(
    path: Path, root: Path | None = None, patterns: tuple[tuple[Path, str], ...] = ()
) -> str | None:
    """Check explicit version ownership without changing the file."""
    if not path.is_file():
        return f"Version file does not exist: {path}"
    try:
        if path.name in ADAPTERS or path in dict(patterns):
            render_targets(targets_for([path], root or path.parent, dict(patterns)))
            return None
        content = path.read_text(encoding="utf-8")
        if path.name == "pyproject.toml":
            document = tomlkit.parse(content)
            tables = (
                document.get("project", {}),
                document.get("tool", {}).get("setuptools", {}),
            )
            editable = any(isinstance(table.get("version"), str) for table in tables)
        else:
            editable = has_editable_python_version(content, filename=path.name)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return f"Cannot read version file {path}: {exc}"
    return (
        None if editable else f"Explicit version file has no editable version: {path}"
    )


def plan_version_files(
    *,
    project_root: Path | None = None,
    pyproject_only: bool = False,
    version_files: tuple[Path, ...] | None = None,
    patterns: tuple[tuple[Path, str], ...] = (),
) -> list[Path]:
    """Returns the files a bump would consider, without writing anything.

    This is what ``--dry-run`` enumerates. A path listed here is a *candidate*:
    :func:`bump_version_files` may still decline to write it (no version
    assignment, or a build-backend-generated file), so the real bump can touch
    fewer files than this lists -- never more.
    """
    if version_files is not None:
        for path in version_files:
            if not path.is_file():
                raise logging.Error(message=f"Version file does not exist: {path}")
            if not pyproject_only or path.name == "pyproject.toml":
                issue = version_file_issue(path, project_root or Path.cwd(), patterns)
                if issue:
                    raise logging.Error(message=issue)
        return [
            path
            for path in version_files
            if (not pyproject_only or path.name == "pyproject.toml")
            and (
                path.name not in ADAPTERS
                or ADAPTERS[path.name](path, project_root or Path.cwd())
            )
        ]
    root = project_root or Path.cwd()
    candidates: list[Path] = []

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        candidates.append(pyproject)

    if not pyproject_only:
        for path in find_source_files(root):
            if path != pyproject and path.suffix == ".py":
                candidates.append(path)

    return candidates


def plan_lock_files(paths: list[Path], root: Path | None = None) -> list[Path]:
    """Returns lockfiles recording the version of any project in ``paths``."""
    located = [find_lock(path) for path in paths if path.name == "pyproject.toml"]
    locks = [item[0] for item in located if item]
    try:
        locks.extend(
            t.path
            for t in targets_for(paths, root or Path.cwd(), {})
            if t.path not in paths
        )
    except ValueError as exc:
        raise logging.Error(message=str(exc)) from exc
    return list(dict.fromkeys(locks))


def bump_version_files(
    new_version: str,
    *,
    project_root: Path | None = None,
    pyproject_only: bool = False,
    version_files: tuple[Path, ...] | None = None,
    patterns: tuple[tuple[Path, str], ...] = (),
    versioning_scheme: str = "semver",
) -> list[Path]:
    """Bump selected manifests, their lockfiles and Python version assignments.

    The search deliberately never descends into virtualenvs, ``site-packages``,
    package caches, or gitignored directories, and refuses files a build backend
    marks as generated -- rewriting an installed third-party package's
    ``__version__`` corrupts the environment (and any cache it was seeded from).

    Returns the list of files that were actually modified.
    """
    try:
        parse_version(new_version, versioning_scheme)
    except ValueError as exc:
        raise logging.Error(
            message=f"Invalid {versioning_scheme} version: {new_version}"
        ) from exc
    paths = plan_version_files(
        project_root=project_root,
        pyproject_only=pyproject_only,
        version_files=version_files,
        patterns=patterns,
    )
    bumped: list[Path] = []
    try:
        targets = targets_for(paths, project_root or Path.cwd(), dict(patterns))
        _, edits = render_targets(targets, new_version)
    except ValueError as exc:
        raise logging.Error(message=str(exc)) from exc
    with rollback_file_updates([*paths, *plan_lock_files(paths, project_root)]):
        for path, text in edits.items():
            if path.read_bytes() != text.encode("utf-8"):
                atomic_write_text(path, text)
                bumped.append(path)
        for path in paths:
            if path.name in ADAPTERS or path in dict(patterns):
                continue
            before = path.read_bytes()
            updated = (
                update_pyproject_toml(path, new_version)
                if path.name == "pyproject.toml"
                else update_python_file(path, new_version)
            )
            if version_files is not None and updated is False:
                raise logging.Error(
                    message=f"Explicit version file has no editable version: {path}"
                )
            if path.read_bytes() != before:
                bumped.append(path)
        for path in [item for item in bumped if item.name == "pyproject.toml"]:
            located = find_lock(path)
            if not located:
                continue
            lock, key = located
            text = lock.read_bytes().decode("utf-8")
            locked = set_local_version(text, key, lock_version(new_version))
            if locked != text:
                atomic_write_text(lock, locked)
                if lock not in bumped:
                    bumped.append(lock)
    return bumped

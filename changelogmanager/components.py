"""Resolved component settings and read-only configuration inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import changelogmanager.llvm_diagnostics as logging
from changelogmanager import fragments, task_fragments, tasks
from changelogmanager.config import (
    get_component_from_config,
    get_components_from_config,
    get_effective_configuration,
    get_fragments_options,
    resolve_config_file,
)
from changelogmanager.release_scope import resolve_release_scopes


def ticket_directories(config: str) -> dict[str, Path]:
    """Resolve each component's ticket source relative to its configuration."""
    project = get_effective_configuration(config)["project"]
    options = project.get("tasks", {})
    default = options.get("tickets_directory") if isinstance(options, dict) else None
    root = Path(config).resolve().parent
    candidates = [root / name for name in task_fragments.TICKETS_DIR_CANDIDATES]
    fallback = next((path for path in candidates if path.is_dir()), candidates[0])
    result = {}
    for item in project["components"]:
        configured = item.get("tickets_directory") or default
        result[item["name"]] = (root / configured if configured else fallback).resolve()
    return result


def resolve_ticket_directory(
    config: str | None, component: str, explicit: str | None = None
) -> Path:
    """CLI overrides are relative to cwd. Require an explicit choice for shared paths."""
    if explicit or not config:
        return task_fragments.discover_tickets_dir(explicit)
    paths = ticket_directories(config)
    if component not in paths:
        raise logging.Error(
            message=f"Unknown component name: {component}. Select --component or --tickets-dir."
        )
    path = paths[component]
    owners = [owner for owner, candidate in paths.items() if candidate == path]
    if len(owners) > 1:
        raise logging.Error(
            message=f"Shared ticket directory {path} ({', '.join(owners)}). Set tickets_directory per component or pass --tickets-dir explicitly."
        )
    return path


def resolve_task_path(
    config: str | None,
    component: str,
    explicit: str | None = None,
    *,
    assembling: bool = False,
) -> Path:
    """Resolve a checklist without accidentally assembling different components into it."""
    if explicit or not config:
        return tasks.discover_task_file(explicit)
    project = get_effective_configuration(config)["project"]
    root = Path(config).resolve().parent
    candidates = [root / name for name in tasks.TASK_FILE_CANDIDATES]
    fallback = next(
        (candidate for candidate in candidates if candidate.is_file()), candidates[0]
    )
    options = project.get("tasks", {})
    default = options.get("file") if isinstance(options, dict) else None
    paths = {}
    for item in project["components"]:
        configured = item.get("tasks_file") or default
        paths[item["name"]] = root / configured if configured else fallback
    path = paths.get(component, root / default if default else fallback)
    if (
        assembling
        and sum(candidate.resolve() == path.resolve() for candidate in paths.values())
        > 1
    ):
        raise logging.Error(
            message=f"Shared assembly output {path}. Set tasks_file per component or pass --tasks-file explicitly."
        )
    return path


def resolve_fragment_directory(
    config: str | None, component: str, explicit: str | None = None
) -> Path:
    """CLI paths use cwd; component and global paths use the config directory."""
    settings: dict[str, Any] = (
        get_component_from_config(config, component) if config else {}
    )
    if explicit:
        return Path(explicit)
    options = get_fragments_options(config)
    directory = settings.get("fragment_directory") or options.get("directory")
    if directory:
        return Path(resolve_config_file(config, directory))
    root = Path(config).resolve().parent if config else Path.cwd()
    for candidate in fragments.FRAGMENT_DIR_CANDIDATES:
        path = root / candidate
        if path.is_dir():
            return path
    return root / fragments.FRAGMENT_DIR_CANDIDATES[0]


def inspect_components(config: str) -> list[dict[str, Any]]:
    """Expose effective paths, inherited settings, and readiness without mutations."""
    from changelogmanager.commit_routing import component_match_globs
    from changelogmanager.version_bumper import version_file_issue

    components = get_components_from_config(config)
    scopes = resolve_release_scopes(config, components)
    project = get_effective_configuration(config)["project"]
    inherited = {
        key: project.get(key, {})
        for key in ("versioning", "validation", "defaults", "tasks", "fragments")
    }
    for key, fields in (
        ("github", ("repository",)),
        ("gitlab", ("project", "url")),
        ("pypi", ("package",)),
    ):
        inherited[key] = {
            field: project.get(key, {})[field]
            for field in fields
            if field in project.get(key, {})
        }
    fallbacks = [item["name"] for item in components if not component_match_globs(item)]
    tickets = ticket_directories(config)
    result = []
    for item in components:
        name = item["name"]
        scope = scopes[name]
        changelog = Path(resolve_config_file(config, item["changelog"])).resolve()
        tasks_path = resolve_task_path(config, name)
        fragment_dir = resolve_fragment_directory(config, name).resolve()
        issues = []
        warnings = []
        bump_issues = []
        if not changelog.is_file():
            issues.append(f"Changelog file does not exist: {changelog}")
        if scope.monorepo and scope.version_files is None:
            bump_issues.append(
                "Version bumps require explicit version_files in a multi-component project"
            )
        for path in scope.version_files or ():
            issue = version_file_issue(path, scope.root, scope.patterns)
            if issue:
                bump_issues.append(issue)
        if scope.version_files is not None or project.get("defaults", {}).get(
            "bump_versions", False
        ):
            issues.extend(bump_issues)
        else:
            warnings.extend(bump_issues)
        if (
            tickets[name].is_dir()
            or item.get("tickets_directory")
            or project.get("tasks", {}).get("tickets_directory")
        ) and list(tickets.values()).count(tickets[name]) > 1:
            warnings.append(
                "Shared ticket directory. Pass --tickets-dir or set a unique tickets_directory."
            )
        routing_issues = (
            [
                f"Commit routing needs at most one fallback component (without 'match'); found multiple: {', '.join(fallbacks)}"
            ]
            if len(fallbacks) > 1
            else []
        )
        result.append(
            {
                "name": name,
                "changelog": str(changelog),
                "tasks_file": str(tasks_path.resolve()),
                "tickets_directory": str(tickets[name]),
                "fragment_directory": str(fragment_dir),
                "fragment_source": (
                    "component"
                    if item.get("fragment_directory")
                    else (
                        "global"
                        if project.get("fragments", {}).get("directory")
                        else "discovery"
                    )
                ),
                "match": component_match_globs(item),
                "fallback": not component_match_globs(item),
                "artifacts": list(scope.artifacts),
                "version_files": (
                    [str(path) for path in scope.version_files]
                    if scope.version_files is not None
                    else None
                ),
                "version_file_selection": (
                    "explicit"
                    if scope.version_files is not None
                    else "required" if scope.monorepo else "automatic"
                ),
                "tag_template": scope.tag_template,
                "example_tag": scope.tag("0.1.0"),
                "release_branch_template": (
                    f"release/{name}/bump-{{version}}"
                    if scope.monorepo
                    else "release/bump-{version}"
                ),
                "inherited": inherited,
                "issues": issues,
                "warnings": warnings,
                "version_bump_ready": not bump_issues,
                "routing_issues": routing_issues,
            }
        )
    return result

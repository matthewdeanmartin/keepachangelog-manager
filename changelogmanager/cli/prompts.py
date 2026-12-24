# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Interactive prompting helpers (the ``inquirer`` front-end).

Everything that asks the user a question lives here, isolated from the
orchestration logic in :mod:`changelogmanager.services` so non-interactive
front-ends (the GUI, CI) never pull prompting code into their decision paths.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import changelogmanager.llvm_diagnostics as logging
from changelogmanager.change_types import TYPES_OF_CHANGE
from changelogmanager.changelog import Changelog
from changelogmanager.config import VERSIONING_SCHEMES, get_components_from_config
from changelogmanager.runtime_logging import VERBOSE, get_logger
from changelogmanager.skill_bundle import (
    CLAUDE_PERSONAL_SKILLS_DIR,
    CLAUDE_PROJECT_SKILLS_DIR,
    COPILOT_SKILLS_DIR,
)

if TYPE_CHECKING:
    from changelogmanager.tasks import TaskItem

BACKFILL_SOURCES = (
    "tags",
    "commits",
    "local",
    "github-releases",
    "github-prs",
    "pypi",
    "all",
)

logger = get_logger(__name__)

# Module-level cache so we only pay the import cost once per process.
_inquirer_module: Any = None


def _get_inquirer() -> Any:
    global _inquirer_module  # noqa: PLW0603
    if _inquirer_module is None:
        import inquirer as _inq  # type: ignore[import-untyped] # noqa: PLC0415

        _inquirer_module = _inq
    return _inquirer_module


def interactive_enabled() -> bool:
    """Returns True when prompting the user for missing input is appropriate."""

    return bool(sys.stdin and sys.stdin.isatty())


def require_terminal(args: argparse.Namespace, hint: str) -> None:
    """Guard new prompts so batch jobs never wait for input."""
    if args.json or args.quiet or not interactive_enabled():
        raise logging.Error(message=f"Interactive input is unavailable. {hint}.")


def choose(label: str, choices: list[str], default: str | None = None) -> str:
    inq = _get_inquirer()
    answers = inq.prompt(
        [inq.List("selection", message=label, choices=choices, default=default)]
    )
    if not answers:
        raise logging.Info(message="Selection cancelled")
    return str(answers["selection"])


def choose_component(args: argparse.Namespace, config: str | None) -> None:
    require_terminal(args, "Supply --component NAME")
    if not config:
        raise logging.Error(message="--choose-component requires a configuration file")
    if getattr(args, "all_components", False) or (
        args.command == "components"
        and (args.components_command != "show" or args.name)
    ):
        raise logging.Error(
            message="--choose-component requires a single component command without an explicit name"
        )
    choices = {
        f"{item['name']}  ({item['changelog']})": item["name"]
        for item in get_components_from_config(config)
    }
    args.component = choices[choose("Choose a component", list(choices))]


def explicit_value(positional: str | None, option: str | None, flag: str) -> str | None:
    if positional is not None and option is not None:
        raise logging.Error(message=f"Supply {flag} or its positional value only once")
    return option if option is not None else positional


def sidecar_entry(args: argparse.Namespace, path: Path) -> tuple[str, str]:
    """Prompt for just the missing fields of a task or fragment."""
    kind = explicit_value(args.change_type, args.type_option, "--change-type")
    text = explicit_value(args.message, args.message_option, "--message")
    if not kind or not text:
        require_terminal(args, "Supply --change-type and --message")
        entry = prompt_for_missing_add_arguments(kind, text, target=str(path))
        if entry["confirm"] != "Yes":
            raise logging.Info(message="Adding entry cancelled")
        kind, text = entry["change_type"], entry["message"]
    if not text.strip():
        raise logging.Error(message="Entry text cannot be empty")
    return kind, text


def pick_task(tasks: list[TaskItem], checking: bool) -> str:
    choices = {
        f"{task.line} [{task.change_type or 'unknown'}] {task.text}": str(task.line)
        for task in tasks
        if task.checked != checking
    }
    if not choices:
        raise logging.Info(
            message="No unchecked tasks" if checking else "No checked tasks"
        )
    label = "Which task is done?" if checking else "Which task should be reopened?"
    return choices[choose(label, list(choices))]


def guide_backfill(args: argparse.Namespace) -> None:
    """Collect missing inputs, then use the ordinary read-only planning path."""
    require_terminal(args, "Use backfill --source SOURCE --dry-run")
    args.dry_run = True
    if not args.include_unreleased:
        if "source" not in getattr(args, "explicit_options", ()):
            args.source = choose(
                "History source", list(BACKFILL_SOURCES), default="local"
            )
        if (
            args.source in {"github-releases", "github-prs", "all"}
            and not args.repository
        ):
            args.repository = prompt_text("GitHub repository (owner/repo)")
            if not args.repository:
                raise logging.Error(message="Supply --repository owner/repo")
        if args.source == "pypi" and not args.package:
            args.package = prompt_text("PyPI package name")
    if not args.since:
        args.since = prompt_text("Start ref (blank for default)") or None
    if not args.include_unreleased and not args.until:
        args.until = prompt_text("End ref (blank for default)") or None


def config_prompt_choices(
    options: Mapping[str, str],
) -> tuple[list[str], dict[str, str]]:
    reverse = {label: value for value, label in options.items()}
    return list(options.values()), reverse


def component_defaults(config: Mapping[str, Any]) -> tuple[str, str]:
    components = config.get("project", {}).get("components", []) or []
    first = components[0] if components else {}
    name = str(first.get("name", "default"))
    changelog = str(first.get("changelog", "CHANGELOG.md"))
    return name, changelog


def skill_location_choices() -> tuple[list[str], dict[str, Path]]:
    cwd = Path.cwd()
    mapping = {
        f"GitHub Copilot project ({cwd / COPILOT_SKILLS_DIR})": cwd
        / COPILOT_SKILLS_DIR,
        f"Claude project ({cwd / CLAUDE_PROJECT_SKILLS_DIR})": cwd
        / CLAUDE_PROJECT_SKILLS_DIR,
        f"Claude personal ({CLAUDE_PERSONAL_SKILLS_DIR})": CLAUDE_PERSONAL_SKILLS_DIR,
        f"Current directory ({cwd})": cwd,
        "Other path": Path(),
    }
    return list(mapping.keys()), mapping


def prompt_for_skill_export_path(path: str | None) -> Path:
    """Returns the destination root for a bundled skill export."""

    if path:
        logger.info("Using explicit skill export path %s", path)
        return Path(path).expanduser()
    if not sys.stdin.isatty():
        raise logging.Error(
            message="skill export requires --path in non-interactive mode",
        )

    inq = _get_inquirer()
    choices, choice_map = skill_location_choices()
    answers = inq.prompt(
        [
            inq.List(
                "location",
                message="Where should the bundled skill be exported?",
                choices=choices,
                default=choices[0],
            )
        ]
    )
    if not answers:
        raise logging.Info(message="Skill export cancelled by user")

    selected = str(answers["location"])
    destination = choice_map[selected]
    if selected != "Other path":
        logger.info("Selected interactive skill export destination %s", destination)
        return destination

    custom = inq.prompt(
        [
            inq.Text(
                "path",
                message="Skill export path",
                default=str(Path.cwd()),
            )
        ]
    )
    if not custom or not str(custom.get("path", "")).strip():
        raise logging.Info(message="Skill export cancelled by user")
    destination = Path(str(custom["path"]).strip()).expanduser()
    logger.info("Selected custom skill export destination %s", destination)
    return destination


def prompt_for_config_init(  # pylint: disable=too-many-locals
    config: Mapping[str, Any],
    *,
    default_format: str,
    prompt_for_format: bool,
) -> dict[str, Any]:
    """Prompts for config values using the existing inquirer library."""

    inq = _get_inquirer()
    logger.info("Prompting for configuration initialization values")
    prompts: list[Any] = []
    version_choices, version_reverse = config_prompt_choices(
        {scheme: data["label"] for scheme, data in VERSIONING_SCHEMES.items()}
    )
    component_name, changelog_path = component_defaults(config)
    components = config.get("project", {}).get("components", []) or []
    versioning_scheme = str(
        config.get("project", {}).get("versioning", {}).get("scheme", "semver")
    )

    standalone_label = "changelogmanager.toml"
    if prompt_for_format:
        prompts.append(
            inq.List(
                "config_format",
                message="Where should the config live?",
                choices=["pyproject.toml", standalone_label],
                default=(
                    "pyproject.toml"
                    if default_format == "pyproject"
                    else standalone_label
                ),
            )
        )
    prompts.extend(
        [
            inq.List(
                "versioning_scheme",
                message="Which versioning scheme should the changelog mention?",
                choices=version_choices,
                default=VERSIONING_SCHEMES.get(
                    versioning_scheme, VERSIONING_SCHEMES["semver"]
                )["label"],
            ),
            inq.List(
                "enforce_preamble",
                message="Require the canonical changelog preamble during validation?",
                choices=["No", "Yes"],
                default=(
                    "Yes"
                    if bool(
                        config.get("project", {})
                        .get("validation", {})
                        .get("enforce_preamble", False)
                    )
                    else "No"
                ),
            ),
        ]
    )
    if len(components) <= 1:
        prompts.extend(
            [
                inq.Text(
                    "component_name",
                    message="Default component name",
                    default=component_name,
                ),
                inq.Text(
                    "changelog_path",
                    message="Default changelog path",
                    default=changelog_path,
                ),
            ]
        )

    answers = inq.prompt(prompts)
    if not answers:
        raise logging.Info(message="Config init cancelled by user")

    selected_format = (
        "pyproject"
        if answers.get("config_format", "pyproject.toml") == "pyproject.toml"
        else "toml"
    )
    selected_version_label = str(answers["versioning_scheme"])

    return {
        "config_format": selected_format,
        "versioning_scheme": version_reverse[selected_version_label],
        "enforce_preamble": answers["enforce_preamble"] == "Yes",
        "component_name": answers.get("component_name", component_name),
        "changelog_path": answers.get("changelog_path", changelog_path),
        "prompted_components": len(components) <= 1,
    }


def prompt_for_missing_add_arguments(
    change_type: str | None, message: str | None, *, target: str = "CHANGELOG.md"
) -> dict[str, str]:
    """Prompts for any missing add arguments."""

    logger.log(
        VERBOSE,
        "Resolving add arguments change_type=%s message_provided=%s",
        change_type,
        message is not None,
    )
    changelog_entry: dict[str, str] = {}
    prompts: list[Any] = []

    if not change_type:
        inq = _get_inquirer()
        prompts.append(
            inq.List(
                "change_type",
                message="Specify the type of your change",
                choices=TYPES_OF_CHANGE,
            )
        )

    if not message:
        inq = _get_inquirer()
        prompts.append(inq.Text("message", message="Entry text"))

    if prompts:
        inq = _get_inquirer()
        prompts.append(
            inq.List(
                "confirm",
                message=f"Apply changes to {target}?",
                choices=["Yes", "No"],
                default="Yes",
            )
        )
        changelog_entry = inq.prompt(prompts) or {}
        if not changelog_entry:
            raise logging.Info(message="Adding entry cancelled")

    if change_type:
        changelog_entry.setdefault("change_type", change_type)
    if message:
        changelog_entry.setdefault("message", message)
    changelog_entry.setdefault("confirm", "Yes")
    return changelog_entry


def prompt_for_unreleased_entry(
    changelog: Changelog, *, action: str
) -> tuple[str, int]:
    """Lets the user pick an [Unreleased] entry, returning (change_type, index)."""

    entries = changelog.list_unreleased()
    if not entries:
        raise logging.Error(
            file_path=changelog.get_file_path(),
            message="No [Unreleased] entries to choose from",
        )

    choices: list[str] = []
    choice_map: dict[str, tuple[str, int]] = {}
    for change_type, index, message in entries:
        label = f"[{change_type}] {index}: {message}"
        choices.append(label)
        choice_map[label] = (change_type, index)

    inq = _get_inquirer()
    answers = inq.prompt(
        [
            inq.List(
                "entry",
                message=f"Which entry should be {action}?",
                choices=choices,
            )
        ]
    )
    if not answers:
        raise logging.Info(
            file_path=changelog.get_file_path(),
            message=f"{action.capitalize()} cancelled by user",
        )
    return choice_map[str(answers["entry"])]


def resolve_entry_selection(
    args: Any, changelog: Changelog, *, action: str
) -> tuple[str, int]:
    """Returns (change_type, index), prompting interactively when both are absent."""

    if args.change_type and args.index is not None:
        return args.change_type, args.index
    if interactive_enabled():
        return prompt_for_unreleased_entry(changelog, action=action)
    raise logging.Error(
        file_path=changelog.get_file_path(),
        message="--change-type and --index are required",
    )


def prompt_text(message: str, *, default: str | None = None) -> str:
    """Prompts for a single line of text, returning the stripped answer."""

    inq = _get_inquirer()
    answers = inq.prompt([inq.Text("value", message=message, default=default or "")])
    if not answers:
        raise logging.Info(message=f"{message} cancelled by user")
    return str(answers.get("value", "")).strip()


def resolve_required_value(
    provided: str | None, *, env_var: str | None, message: str
) -> str | None:
    """Returns ``provided``/env value, prompting interactively when both are blank."""

    if provided:
        return provided
    env_value = os.environ.get(env_var, "").strip() if env_var else ""
    if env_value:
        return env_value
    if interactive_enabled():
        return prompt_text(message) or None
    return None

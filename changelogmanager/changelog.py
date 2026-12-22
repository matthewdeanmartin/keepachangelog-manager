# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Changelog"""

import html
import re
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import suppress
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, cast

import changelogmanager.llvm_diagnostics as logging
from changelogmanager import _json_compat as json_compat
from changelogmanager import _re_compat as re2
from changelogmanager.change_types import (
    CATEGORIES,
    DEFAULT_CHANGELOG_FILE,
    UNRELEASED_ENTRY,
    VersionCore,
)
from changelogmanager.config import get_versioning_markdown
from changelogmanager.document import DocumentParts, split_document
from changelogmanager.file_updates import atomic_write_text
from changelogmanager.release_plan import (
    PLAN_KEY,
    get_plan,
    render_plan,
    suggest_pep440,
    validate_override,
    validate_plan,
)
from changelogmanager.runtime_logging import VERBOSE, get_logger
from changelogmanager.schema_validation import (
    DEFAULT_SCHEMA_VERSION,
    SchemaVersion,
    validate_changelog_export,
)
from changelogmanager.vendor import keepachangelog
from changelogmanager.versioning import (
    VersionValue,
    bump_version,
    initial_version,
    normalize_scheme,
    parse_version,
    version_metadata,
    version_scheme_label,
)

INITIAL_VERSION = parse_version("0.0.1", "semver")
logger = get_logger(__name__)


def require_string_entries(
    entries: object, *, file_path: str, change_type: str
) -> list[str]:
    if not isinstance(entries, list):
        raise logging.Error(
            file_path=file_path,
            message=f"Invalid '{change_type}' entries in [Unreleased]",
        )
    for entry in entries:
        if not isinstance(entry, str):
            raise logging.Error(
                file_path=file_path,
                message=f"Invalid '{change_type}' entries in [Unreleased]",
            )
    return cast(list[str], entries)


class Changelog:
    """Changelog"""

    def __init__(
        self,
        file_path: str = DEFAULT_CHANGELOG_FILE,
        changelog: Optional[dict[str, Any]] = None,
        versioning_scheme: str = "semver",
        initial_version: Optional[str] = None,  # pylint: disable=redefined-outer-name
        source_text: Optional[str] = None,
    ) -> None:
        """Constructor.

        ``initial_version`` optionally overrides the version proposed for a
        project's very first release (default ``0.0.1`` for semver). Configure
        it via ``[versioning].initial_version`` to start at, say, ``0.1.0``.

        ``source_text`` is the file this changelog was read from. Its header and
        unrelated link references are reproduced verbatim when rendering; without
        it (a new changelog) the standard header is generated.
        """
        self.document: DocumentParts | None = (
            split_document(source_text) if source_text else None
        )
        self.changelog_file_path = file_path
        self.changelog = changelog if changelog else {}
        self.versioning_scheme = normalize_scheme(versioning_scheme)
        self.initial_version_override = initial_version
        logger.log(
            VERBOSE,
            "Initialized changelog object for %s with %d version entries",
            self.changelog_file_path,
            len(self.changelog),
        )

    def get_file_path(self) -> str:
        """Returns the path to the changelog file"""
        return self.changelog_file_path

    def get_versioning_scheme(self) -> str:
        """Returns the configured versioning scheme for this changelog."""
        return self.versioning_scheme

    def has_unreleased_section(self) -> bool:
        """Returns True when an [Unreleased] heading is present, even if empty."""
        return UNRELEASED_ENTRY in self.changelog

    def has_unreleased(self) -> bool:
        """Returns True when an [Unreleased] section with entries is present.

        The metadata-only stub created by :meth:`add` does not count; there must
        be at least one change-type bucket holding entries.
        """
        unreleased = self.changelog.get(UNRELEASED_ENTRY)
        if not isinstance(unreleased, Mapping):
            return False
        plan = get_plan(self.changelog)
        if (
            plan is not None
            and plan.get("phase") == "final"
            and self.versioning_scheme == "pep440"
            and not self.has_only_unreleased_version()
        ):
            return bool(self.version().parsed.is_prerelease) or any(
                change_type != "metadata" and entries
                for change_type, entries in unreleased.items()
            )
        return any(
            change_type != "metadata" and entries
            for change_type, entries in unreleased.items()
        )

    def set_release_plan(self, phase: str | None, target: str | None = None) -> None:
        """Set or clear the upcoming release instructions without changing entries."""
        if phase is None:
            entry = self.changelog.get(UNRELEASED_ENTRY, {})
            entry.get("metadata", {}).pop(PLAN_KEY, None)
            return
        values = {"phase": phase}
        if target:
            values["target"] = target
        plan = validate_plan(values, self.versioning_scheme)
        previous = deepcopy(self.changelog)
        entry = self.changelog.setdefault(
            UNRELEASED_ENTRY, {"metadata": {"version": UNRELEASED_ENTRY}}
        )
        entry.setdefault("metadata", {"version": UNRELEASED_ENTRY})[PLAN_KEY] = plan
        self.changelog = {UNRELEASED_ENTRY: entry, **self.changelog}
        try:
            self.suggest_future_version()
        except Exception:
            self.changelog = previous
            raise

    def set_data(self, data: dict[str, Any]) -> None:
        """Replaces the in-memory changelog data (used by autofix)."""
        logger.info(
            "Replacing in-memory changelog data for %s with %d version entries",
            self.changelog_file_path,
            len(data),
        )
        self.changelog = data

    def add(self, change_type: str, message: str) -> None:
        """Adds a new message to the specified change identifier in the Changelog"""
        logger.info(
            "Adding unreleased entry of type '%s' to %s",
            change_type,
            self.changelog_file_path,
        )

        changelog: OrderedDict[str, Any] = OrderedDict(self.changelog.copy())

        changelog.setdefault(
            UNRELEASED_ENTRY,
            {
                "metadata": {
                    "version": UNRELEASED_ENTRY,
                    "release_date": None,
                }
            },
        )
        changelog[UNRELEASED_ENTRY].setdefault(change_type, [])
        changelog[UNRELEASED_ENTRY][change_type].append(message)

        # Ensure that the new entry is on top
        changelog.move_to_end(UNRELEASED_ENTRY, last=False)

        self.changelog = dict(changelog)

    def add_many(self, entries: list[tuple[str, str]]) -> None:
        """Adds multiple (change_type, message) pairs in a single copy."""
        if not entries:
            return
        changelog: OrderedDict[str, Any] = OrderedDict(self.changelog.copy())
        changelog.setdefault(
            UNRELEASED_ENTRY,
            {"metadata": {"version": UNRELEASED_ENTRY, "release_date": None}},
        )
        for change_type, message in entries:
            changelog[UNRELEASED_ENTRY].setdefault(change_type, []).append(message)
        changelog.move_to_end(UNRELEASED_ENTRY, last=False)
        self.changelog = dict(changelog)

    def list_unreleased(self) -> list[tuple[str, int, str]]:
        """Lists every entry in [Unreleased] as (change_type, index, message)."""

        logger.log(
            VERBOSE, "Listing unreleased entries for %s", self.changelog_file_path
        )
        unreleased = self.changelog.get(UNRELEASED_ENTRY, {})
        result: list[tuple[str, int, str]] = []
        for change_type, messages in unreleased.items():
            if change_type == "metadata":
                continue
            if not isinstance(messages, list):
                continue
            for index, message in enumerate(messages):
                result.append((str(change_type), int(index), str(message)))
        return result

    def released_versions(self) -> list[str]:
        """Returns released versions in file order, excluding [Unreleased]."""

        return [
            str(version) for version in self.changelog if version != UNRELEASED_ENTRY
        ]

    def summarize_release(self, version: str) -> str:
        """Summarizes a release section for diagnostics and runtime logging."""

        release = self.changelog.get(version)
        if not isinstance(release, Mapping):
            return "invalid release payload"

        change_sections = [
            (change_type, entries)
            for change_type, entries in release.items()
            if change_type != "metadata"
        ]
        if not change_sections:
            return "no change sections"

        populated_sections = 0
        total_entries = 0
        empty_sections: list[str] = []
        invalid_sections: list[str] = []
        for change_type, entries in change_sections:
            if not isinstance(entries, list):
                invalid_sections.append(change_type)
                continue
            if not entries:
                empty_sections.append(change_type)
                continue
            populated_sections += 1
            total_entries += len(entries)

        parts = [
            f"{populated_sections} populated change section(s)",
            f"{total_entries} {'entry' if total_entries == 1 else 'entries'}",
        ]
        if empty_sections:
            parts.append(f"empty sections: {', '.join(empty_sections)}")
        if invalid_sections:
            parts.append(f"invalid sections: {', '.join(invalid_sections)}")
        return "; ".join(parts)

    def summarize_release_position(self, version: str) -> str:
        """Describes a release's neighbors in file order."""

        released_versions = self.released_versions()
        if version not in released_versions:
            return "section not present in release order"

        index = released_versions.index(version)
        neighbors: list[str] = []
        if index > 0:
            neighbors.append(f"above it: {released_versions[index - 1]}")
        if index + 1 < len(released_versions):
            neighbors.append(f"below it: {released_versions[index + 1]}")
        return ", ".join(neighbors) if neighbors else "only released version in file"

    def current_release_text(self) -> str:
        """Returns the latest released version, or a human-readable placeholder."""

        try:
            return str(self.version())
        except logging.Warning as exc_info:
            return exc_info.message

    def remove(self, change_type: str, index: int) -> str:
        """Removes the entry at ``index`` for ``change_type`` from [Unreleased]."""
        logger.info(
            "Removing unreleased entry %s[%d] from %s",
            change_type,
            index,
            self.changelog_file_path,
        )

        if UNRELEASED_ENTRY not in self.changelog:
            raise logging.Error(
                file_path=self.get_file_path(),
                message="Unable to remove without [Unreleased] section",
            )
        unreleased = self.changelog[UNRELEASED_ENTRY]
        entries = require_string_entries(
            unreleased.get(change_type),
            file_path=self.get_file_path(),
            change_type=change_type,
        )
        if not entries:
            raise logging.Error(
                file_path=self.get_file_path(),
                message=f"No '{change_type}' entries in [Unreleased]",
            )
        if index < 0 or index >= len(entries):
            raise logging.Error(
                file_path=self.get_file_path(),
                message=(
                    f"Index {index} out of range for '{change_type}' (0..{len(entries) - 1})"
                ),
            )
        removed = entries.pop(index)
        if not entries:
            del unreleased[change_type]
        return removed

    def edit(
        self,
        change_type: str,
        index: int,
        new_message: Optional[str] = None,
        new_change_type: Optional[str] = None,
    ) -> None:
        """Edits an entry in [Unreleased]; can also recategorise it."""
        logger.info(
            "Editing unreleased entry %s[%d] in %s",
            change_type,
            index,
            self.changelog_file_path,
        )

        if UNRELEASED_ENTRY not in self.changelog:
            raise logging.Error(
                file_path=self.get_file_path(),
                message="Unable to edit without [Unreleased] section",
            )
        unreleased = self.changelog[UNRELEASED_ENTRY]
        entries = require_string_entries(
            unreleased.get(change_type),
            file_path=self.get_file_path(),
            change_type=change_type,
        )
        if not entries:
            raise logging.Error(
                file_path=self.get_file_path(),
                message=f"No '{change_type}' entries in [Unreleased]",
            )
        if index < 0 or index >= len(entries):
            raise logging.Error(
                file_path=self.get_file_path(),
                message=(
                    f"Index {index} out of range for '{change_type}' (0..{len(entries) - 1})"
                ),
            )

        message = new_message if new_message is not None else entries[index]

        if new_change_type and new_change_type != change_type:
            if new_change_type not in CATEGORIES:
                raise logging.Error(
                    file_path=self.get_file_path(),
                    message=f"Unknown change type '{new_change_type}'",
                )
            entries.pop(index)
            if not entries:
                del unreleased[change_type]
            unreleased.setdefault(new_change_type, []).append(message)
        else:
            entries[index] = message

    def exists(self) -> bool:
        """Verifies if the Changelog file exists"""
        exists = Path(self.changelog_file_path).is_file()
        logger.log(
            VERBOSE,
            "Checked whether changelog exists at %s: %s",
            self.changelog_file_path,
            exists,
        )
        return exists

    def get(self, version: Optional[str] = None) -> Mapping[str, Any]:
        """Returns the specified version"""
        logger.log(
            VERBOSE,
            "Retrieving changelog data from %s for version %s",
            self.changelog_file_path,
            version or "<all>",
        )

        if not version:
            return self.changelog

        if str(version) not in self.changelog:
            raise logging.Warning(
                file_path=self.get_file_path(),
                message=f"Version '{version}' not available in the Changelog",
            )

        res: Mapping[str, Any] = self.changelog[str(version)]
        return res

    def release(self, override_version: Optional[str] = None) -> None:
        """Releases the Unreleased version"""
        logger.info(
            "Preparing release for %s with override version %s",
            self.changelog_file_path,
            override_version or "<auto>",
        )
        logger.debug(
            "Release order for %s: %s",
            self.changelog_file_path,
            ", ".join(self.released_versions()) or "<none>",
        )
        if self.has_unreleased_section():
            logger.info(
                "Unreleased summary for %s: %s",
                self.changelog_file_path,
                self.summarize_release(UNRELEASED_ENTRY),
            )

        if UNRELEASED_ENTRY not in self.changelog:
            raise logging.Error(
                file_path=self.get_file_path(),
                message="Unable to release without [Unreleased] section",
            )

        # Strip `v` from the provided version tag
        if override_version and re.match(r"v[0-9]", override_version):
            override_version = override_version[1:]

        try:
            target_version = (
                parse_version(override_version, self.versioning_scheme)
                if override_version
                else self.suggest_future_version()
            )
        except ValueError as exc_info:
            msg = f"Version '{override_version}' is not {version_scheme_label(self.versioning_scheme)} compliant"
            logger.error(
                "Rejected invalid release version %s for %s",
                override_version,
                self.changelog_file_path,
            )
            raise logging.Error(message=msg) from exc_info

        validate_override(get_plan(self.changelog), target_version)
        logger.info(
            "Resolved release target %s for %s (latest release: %s)",
            target_version,
            self.changelog_file_path,
            self.current_release_text(),
        )

        existing_version = next(
            (
                version
                for version in self.released_versions()
                if parse_version(version, self.versioning_scheme) == target_version
            ),
            None,
        )
        if existing_version is not None:
            existing_summary = self.summarize_release(existing_version)
            existing_position = self.summarize_release_position(existing_version)
            logger.warning(
                "Refusing release %s for %s because that version already exists (%s; %s)",
                target_version,
                self.changelog_file_path,
                existing_summary,
                existing_position,
            )
            raise logging.Error(
                file_path=self.get_file_path(),
                message=(
                    f"Unable to release an already released version '{target_version}' "
                    f"(latest release: {self.current_release_text()}; "
                    f"existing section summary: {existing_summary}; "
                    f"file order: {existing_position})"
                ),
            )

        if not self.has_only_unreleased_version() and target_version < self.version():
            logger.warning(
                "Refusing release %s for %s because it is older than current release %s",
                target_version,
                self.changelog_file_path,
                self.version(),
            )
            raise logging.Error(
                file_path=self.get_file_path(),
                message=(
                    f"Unable to release a version older than the last release '{self.version()}' (requested '{target_version}')"
                ),
            )

        def update_unreleased_version(
            changelog_in: dict[str, Any], new_version: VersionValue
        ) -> OrderedDict[str, Any]:
            changelog_out = OrderedDict(changelog_in.copy())
            changelog_out[str(new_version)] = changelog_out.pop(UNRELEASED_ENTRY)
            metadata = {
                "version": str(new_version),
                "release_date": datetime.now().strftime("%Y-%m-%d"),
            }
            metadata.update(version_metadata(new_version))
            changelog_out[str(new_version)]["metadata"] = metadata

            # Ensure that the new entry is on top
            changelog_out.move_to_end(str(new_version), last=False)

            return changelog_out

        self.changelog = dict(update_unreleased_version(self.changelog, target_version))
        logger.info(
            "Prepared release %s for %s", target_version, self.changelog_file_path
        )

    def fold_unreleased(self, version: str) -> int:
        """Moves [Unreleased] into the prepared-but-unpublished ``version``.

        Used when a release attempt failed and the fix should ship under the
        version that was already bumped. Returns the number of entries added.
        """
        target = self.changelog.get(version)
        if target is None or self.released_versions()[0] != version:
            raise logging.Error(
                file_path=self.get_file_path(),
                message=f"Version '{version}' is not the newest section, so it cannot take new entries",
            )
        unreleased = self.changelog.get(UNRELEASED_ENTRY, {})
        added = 0
        for change_type, entries in list(unreleased.items()):
            if change_type == "metadata":
                continue
            bucket = target.setdefault(change_type, [])
            new = [entry for entry in entries if entry not in bucket]
            bucket.extend(new)
            added += len(new)
        if get_plan(self.changelog) is None:
            self.changelog.pop(UNRELEASED_ENTRY, None)
        else:
            self.changelog[UNRELEASED_ENTRY] = {"metadata": unreleased["metadata"]}
        target["metadata"]["release_date"] = datetime.now().strftime("%Y-%m-%d")
        return added

    def version(self) -> VersionValue:
        """Returns the last released version"""
        logger.log(
            VERBOSE, "Calculating current version for %s", self.changelog_file_path
        )
        if len(self.changelog) == 0:
            raise logging.Warning(
                file_path=self.get_file_path(), message="No versions available"
            )

        if UNRELEASED_ENTRY in self.changelog:
            if len(self.changelog) <= 1:
                raise logging.Warning(
                    file_path=self.get_file_path(),
                    message="Only an Unreleased version is available",
                )

            return parse_version(list(self.changelog)[1], self.versioning_scheme)

        return parse_version(list(self.changelog)[0], self.versioning_scheme)

    def previous_version(self) -> VersionValue:
        """Returns the previously released version"""
        logger.log(
            VERBOSE,
            "Calculating previous released version for %s",
            self.changelog_file_path,
        )

        if len(self.changelog) <= 1:
            raise logging.Warning(
                file_path=self.get_file_path(), message="No previous versions available"
            )

        if UNRELEASED_ENTRY in self.changelog:
            if len(self.changelog) <= 2:
                raise logging.Warning(
                    file_path=self.get_file_path(),
                    message="No previous versions available",
                )

            return parse_version(list(self.changelog)[2], self.versioning_scheme)

        return parse_version(list(self.changelog)[1], self.versioning_scheme)

    def suggest_future_version(self) -> VersionValue:
        """Suggests a future version based on the [Unreleased]-changes"""
        logger.info("Suggesting future version for %s", self.changelog_file_path)

        if self.versioning_scheme == "pep440":
            first = initial_version("pep440")
            if self.initial_version_override:
                with suppress(ValueError):
                    first = parse_version(self.initial_version_override, "pep440")
            return suggest_pep440(self.changelog, first)

        if self.versioning_scheme == "any":
            raise logging.Error(
                file_path=self.get_file_path(),
                message=(
                    'versioning.scheme = "any" cannot suggest the next version; pass it explicitly (--version or --override-version)'
                ),
            )

        if self.has_only_unreleased_version():
            if self.initial_version_override:
                try:
                    return parse_version(
                        self.initial_version_override, self.versioning_scheme
                    )
                except Exception:  # noqa: BLE001 - fall back to the scheme default
                    logger.warning(
                        "Ignoring invalid initial_version %r for %s; using default",
                        self.initial_version_override,
                        self.versioning_scheme,
                    )
            return initial_version(self.versioning_scheme)

        def determine_version(
            unreleased: Mapping[str, Any], prev_version: VersionValue
        ) -> VersionValue:
            bump_type = VersionCore.PATCH
            for identifier, category in CATEGORIES.items():
                if identifier in unreleased and category.bump.value > bump_type.value:
                    bump_type = category.bump

            return bump_version(prev_version, bump_type)

        return determine_version(self.get(UNRELEASED_ENTRY), self.version())

    def write_to_json(
        self,
        file: str,
        version: Optional[str] = None,
        schema_version: SchemaVersion = DEFAULT_SCHEMA_VERSION,
    ) -> None:
        """Stores the Changelog file in JSON format"""
        logger.info("Writing JSON export for %s to %s", self.changelog_file_path, file)

        rendered = self.to_json(version=version, schema_version=schema_version)
        with Path(file).open("w", encoding="UTF-8") as file_handle:
            file_handle.write(rendered)

    def to_json(
        self,
        version: Optional[str] = None,
        schema_version: SchemaVersion = DEFAULT_SCHEMA_VERSION,
    ) -> str:
        """Returns the Changelog file in JSON format"""
        logger.log(
            VERBOSE,
            "Rendering JSON export for %s (%s)",
            self.changelog_file_path,
            version or "<all>",
        )

        content = self.get(version=version)
        json_data = [content] if version else [value for _, value in content.items()]
        validate_changelog_export(
            json_data,
            schema_version=schema_version,
            file_path=self.changelog_file_path,
        )
        # dumps returns bytes; decode to str. OPT_INDENT_2 provides pretty printing.
        return json_compat.dumps(json_data, option=json_compat.OPT_INDENT_2).decode()

    def write_to_html(self, file: str, version: Optional[str] = None) -> None:
        """Stores the Changelog file in HTML format."""
        logger.info("Writing HTML export for %s to %s", self.changelog_file_path, file)

        with Path(file).open("w", encoding="UTF-8") as file_handle:
            file_handle.write(self.to_html(version=version))

    def to_html(self, version: Optional[str] = None) -> str:
        """Returns the Changelog file rendered as HTML."""
        logger.log(
            VERBOSE,
            "Rendering HTML export for %s (%s)",
            self.changelog_file_path,
            version or "<all>",
        )

        content = self.get(version=version)
        parts: list[str] = [
            "<!DOCTYPE html>",
            '<html><head><meta charset="utf-8"><title>Changelog</title></head>',
            "<body>",
            "<h1>Changelog</h1>",
        ]
        for ver, release in content.items():
            metadata = release.get("metadata", {}) if isinstance(release, dict) else {}
            release_date = metadata.get("release_date")
            heading = html.escape(str(ver))
            if release_date:
                heading += f" - {html.escape(str(release_date))}"
            parts.append(f"<h2>{heading}</h2>")
            for change_type, category in CATEGORIES.items():
                entries = (
                    release.get(change_type) if isinstance(release, dict) else None
                )
                if not entries:
                    continue
                parts.append(f"<h3>{html.escape(category.title)}</h3>")
                parts.append("<ul>")
                for entry in entries:
                    parts.append(f"<li>{html.escape(str(entry))}</li>")
                parts.append("</ul>")
        parts.append("</body></html>")
        return "\n".join(parts) + "\n"

    def render(
        self,
        formatter: "Optional[Any]" = None,
        format_options: "Optional[dict[str, Any]]" = None,
    ) -> str:
        """Returns the changelog as a Markdown string, with an optional format pass."""
        text = str(self)
        if formatter is not None:
            from changelogmanager.formatting import format_markdown

            text = format_markdown(text, formatter, format_options)
        return text

    def write_to_file(
        self,
        formatter: "Optional[Any]" = None,
        format_options: "Optional[dict[str, Any]]" = None,
    ) -> None:
        """Updates CHANGELOG.md based on the Keep a Changelog standard."""
        logger.info("Writing changelog file %s", self.changelog_file_path)

        rendered = self.render(formatter=formatter, format_options=format_options)
        atomic_write_text(Path(self.changelog_file_path), rendered)

    def has_only_unreleased_version(self) -> bool:
        """Returns True when the changelog only contains an Unreleased version"""
        return UNRELEASED_ENTRY in self.changelog and len(self.changelog) == 1

    def __str__(self) -> str:
        """String representation"""

        rendered = str(keepachangelog.from_dict(self.changelog))
        if self.document is None:
            rendered = self.render_preamble(rendered)
        else:
            body = rendered.removeprefix(keepachangelog.PREAMBLE).lstrip("\n")
            if self.document.links:
                # Join an existing block of version links, or start a new block.
                has_links = any(
                    release.get("metadata", {}).get("url")
                    for release in self.changelog.values()
                )
                body += "" if has_links else "\n"
                body += "\n".join(self.document.links) + "\n"
            rendered = self.document.header + body
        return render_plan(rendered, get_plan(self.changelog))

    def render_preamble(self, rendered: str) -> str:
        if self.versioning_scheme == "semver":
            return rendered

        logger.log(
            VERBOSE,
            "Rewriting Keep a Changelog preamble for versioning scheme %s",
            self.versioning_scheme,
        )
        if self.versioning_scheme == "any":
            # Claim nothing about version numbers the project does not control.
            return rendered.split(",\nand this project adheres to ", 1)[0] + (
                ".\n" + rendered.removeprefix(keepachangelog.PREAMBLE)
            )
        replacement = f"and this project adheres to {get_versioning_markdown(self.versioning_scheme)}."
        semver_preamble = (
            r"and this project adheres to "
            r"\[Semantic Versioning\]\(https://semver\.org/spec/v2\.0\.0\.html\)\."
        )
        return str(
            re2.sub(
                semver_preamble,
                replacement,
                rendered,
                count=1,
            )
        )

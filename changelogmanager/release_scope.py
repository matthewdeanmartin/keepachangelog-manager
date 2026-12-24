"""Component ownership of version files and release tag namespaces."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from string import Formatter
from typing import Any

import changelogmanager.llvm_diagnostics as logging
from changelogmanager.version_targets import ADAPTERS, LOCKS


@dataclass(frozen=True)
class ReleaseScope:
    component: str = "default"
    root: Path = Path()
    version_files: tuple[Path, ...] | None = None
    tag_template: str = "v{version}"
    monorepo: bool = False
    # versioning.scheme = "any": versions need not start with a digit.
    free_versions: bool = False
    patterns: tuple[tuple[Path, str], ...] = ()
    artifacts: tuple[str, ...] = ()

    def version_pattern(self) -> str:
        first = "[0-9A-Za-z]" if self.free_versions else "[0-9]"
        return first + r"[0-9A-Za-z._!+-]*"

    def tag(self, version: str) -> str:
        return self.tag_template.format(component=self.component, version=version)

    def tag_parts(self) -> tuple[str, str]:
        prefix, suffix = self.tag_template.replace("{component}", self.component).split(
            "{version}"
        )
        return prefix, suffix

    def tag_pattern(self) -> str:
        prefix, suffix = self.tag_parts()
        return re.escape(prefix) + self.version_pattern() + re.escape(suffix)

    def owns_tag(self, tag: str) -> bool:
        return re.fullmatch(self.tag_pattern(), tag) is not None

    def tag_glob(self) -> str:
        return self.tag_template.replace("{component}", self.component).replace(
            "{version}", "*"
        )

    def version(self, value: str) -> str:
        prefix, suffix = self.tag_parts()
        if re.fullmatch(self.tag_pattern(), value):
            return value[len(prefix) : len(value) - len(suffix) if suffix else None]
        if re.fullmatch(self.version_pattern(), value):
            return value
        raise logging.Error(
            message=f"Version/tag {value!r} does not match component {self.component!r} ({self.tag_template})"
        )

    def require_version_files(self) -> None:
        if self.monorepo and self.version_files is None:
            raise logging.Error(
                message=f"Component {self.component!r} requires explicit version_files in a multi-component project"
            )


def release_scope(config: str | None, component: str = "default") -> ReleaseScope:
    """Resolve paths from the config directory, never from an incidental working directory."""
    if not config:
        return ReleaseScope(root=Path.cwd())
    from changelogmanager.config import (
        get_components_from_config,
        get_versioning_scheme,
    )

    scopes = resolve_release_scopes(config, get_components_from_config(config))
    if component not in scopes:
        raise logging.Error(message=f"Unknown component name: {component}")
    return replace(
        scopes[component], free_versions=get_versioning_scheme(config) == "any"
    )


def resolve_release_scopes(
    config: str, components: Sequence[Mapping[str, Any]]
) -> dict[str, ReleaseScope]:
    """Validate release ownership without loading configuration recursively."""
    root = Path(config).resolve().parent
    scopes: dict[str, ReleaseScope] = {}
    owned: dict[Path, str] = {}
    tags: dict[str, str] = {}
    for item in components:
        name = item["name"]
        if name in scopes:
            raise logging.Error(
                file_path=config, message=f"Duplicate component name: {name}"
            )
        if len(components) > 1 and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
            raise logging.Error(
                message=f"Component {name!r} needs a simple identifier (letters, digits, hyphens, underscores) for release branches"
            )
        template = item.get(
            "tag_template",
            "{component}-v{version}" if len(components) > 1 else "v{version}",
        )
        try:
            fields = [
                field
                for literal, field, spec, conversion in Formatter().parse(template)
                if field is not None
            ]
            valid_fields = fields.count("version") == 1 and set(fields) <= {
                "version",
                "component",
            }
            plain_fields = all(
                not spec and not conversion
                for literal, field, spec, conversion in Formatter().parse(template)
            )
            sample = template.format(component=name, version="0.1.0")
            if (
                not valid_fields
                or not plain_fields
                or re.search(r"[\s~^:?*\[\\]|\.\.|@\{|//", sample)
            ):
                raise ValueError()
            if any(
                part.startswith(".") or part.endswith((".", ".lock")) or not part
                for part in sample.split("/")
            ):
                raise ValueError()
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise logging.Error(
                message=f"Invalid tag_template for component {name!r}: use {{version}} once and optionally {{component}}"
            ) from None
        if sample in tags:
            raise logging.Error(
                message=f"Components {tags[sample]!r} and {name!r} have colliding tag templates"
            )
        tags[sample] = name
        paths = None
        patterns = []
        artifacts = item.get("artifacts", [])
        if not isinstance(artifacts, list) or not all(
            isinstance(x, str)
            and x
            and not Path(x).anchor
            and ".." not in Path(x).parts
            for x in artifacts
        ):
            raise logging.Error(
                message=f"Component {name!r} artifacts must be a list of relative glob patterns"
            )
        if "version_files" in item:
            values = item["version_files"]
            if not isinstance(values, list) or not values:
                raise logging.Error(
                    message=f"Component {name!r} version_files must be a nonempty list of paths"
                )
            resolved = []
            for entry in values:
                value = entry.get("path") if isinstance(entry, dict) else entry
                if not isinstance(value, str) or not value:
                    raise logging.Error(message=f"Invalid version file in {name!r}")

                path = (root / value).resolve()
                if Path(value).is_absolute() or not path.is_relative_to(root):
                    raise logging.Error(
                        message=f"Version file escapes the configuration directory: {value}"
                    )
                builtin = (
                    path.name in ADAPTERS
                    or path.name == "pyproject.toml"
                    or path.suffix == ".py"
                )
                if isinstance(entry, dict):
                    pattern = entry.get("pattern")
                    if (
                        not isinstance(pattern, str)
                        or pattern.count("{version}") != 1
                        or pattern == "{version}"
                        or builtin
                        or path.name in LOCKS | {"uv.lock"}
                    ):
                        raise logging.Error(
                            message=f"Invalid version pattern for {value}, use one {{version}} in a custom file"
                        )
                    patterns.append((path, pattern))
                elif not builtin:
                    raise logging.Error(message=f"Unsupported version file: {value}")
                if path in owned:
                    raise logging.Error(
                        message=f"Version file {value!r} is owned by both {owned[path]!r} and {name!r}"
                    )
                owned[path] = name
                resolved.append(path)
            paths = tuple(resolved)
        scope = ReleaseScope(
            name,
            root,
            paths,
            template,
            len(components) > 1,
            patterns=tuple(patterns),
            artifacts=tuple(artifacts),
        )
        for other in scopes.values():
            prefix = max((scope.tag_parts()[0], other.tag_parts()[0]), key=len)
            suffix = max((scope.tag_parts()[1], other.tag_parts()[1]), key=len)
            witness = prefix + "0.1.0" + suffix
            if other.owns_tag(witness) and scope.owns_tag(witness):
                raise logging.Error(
                    file_path=config,
                    message=f"Components {other.component!r} and {name!r} have colliding tag templates",
                )
        scopes[name] = scope
    return scopes

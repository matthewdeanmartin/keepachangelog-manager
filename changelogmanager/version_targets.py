"""Explicit release targets. Only file_updates writes the rendered text."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomlkit

LOCKS = {"package-lock.json", "Cargo.lock"}


def read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def json_field(text: str, keys: tuple[str, ...]) -> tuple[int, int, str]:
    """Locate a string by key path without serializing unrelated JSON values."""
    decoder = json.JSONDecoder()
    start = 0
    value = decoder.decode(text)
    for key in keys:
        if not isinstance(value, dict):
            raise ValueError(f"Expected object containing {key!r}")
        pos = text.index("{", start) + 1
        found = None
        for _ in value:
            name, pos = decoder.raw_decode(text, text.index('"', pos))
            pos = text.index(":", pos) + 1
            while text[pos].isspace():
                pos += 1
            item, end = decoder.raw_decode(text, pos)
            if name == key:
                found = (pos, end, item)
            pos = end
        if not text[pos:].lstrip().startswith("}"):
            raise ValueError("Duplicate JSON keys")
        if found is None:
            raise ValueError(f"No editable version at {keys}")
        start, end, value = found
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"No editable version at {keys}")
    return start, end, value


@dataclass(frozen=True)
class Target:
    path: Path
    keys: tuple[str, ...] = ()
    pattern: str = ""

    def render(self, text: str, version: str | None = None) -> tuple[str, str]:
        """Read the current version and optionally return updated file contents."""
        if self.pattern:
            left, right = self.pattern.split("{version}")
            version_pattern = r"[0-9A-Za-z][0-9A-Za-z._!+-]*"
            matches = list(
                re.finditer(
                    re.escape(left) + f"({version_pattern})" + re.escape(right), text
                )
            )
            if len(matches) != 1:
                raise ValueError("Expected exactly one version pattern match")
            match = matches[0]
            return (
                match[1],
                text[: match.start(1)] + (version or match[1]) + text[match.end(1) :],
            )
        if self.path.suffix == ".json":
            start, end, old = json_field(text, self.keys)
            if version is None or old == version:
                return old, text
            return old, text[:start] + json.dumps(version) + text[end:]

        document = tomlkit.parse(text)
        table: Any = document
        if self.path.name == "Cargo.lock":
            candidates = [
                p
                for p in document.get("package", [])
                if p.get("name") == self.keys[0] and "source" not in p
            ]
            if len(candidates) != 1:
                raise ValueError(f"Expected one local crate named {self.keys[0]}")
            table = candidates[0]
        else:
            for key in self.keys:
                table = table.get(key, {})
        old = table.get("version")
        if not isinstance(old, str) or not old:
            raise ValueError("No editable version in " + ".".join(self.keys))
        if version is None or old == version:
            return old, text
        table["version"] = tomlkit.string(
            version, literal=table["version"].as_string().startswith("'")
        )
        return str(old), document.as_string()


def companion(path: Path, root: Path, name: str) -> Path | None:
    for folder in path.parents:
        if not folder.is_relative_to(root):
            break
        lock = folder / name
        if lock.is_symlink():
            raise ValueError(f"Refusing linked lockfile {lock}")
        if lock.is_file():
            return lock
    return None


def npm_targets(path: Path, root: Path) -> list[Target]:
    result = [Target(path, ("version",))]
    lock = companion(path, root, "package-lock.json")
    if not lock:
        return result
    data = json.loads(read(lock))
    packages = data.get("packages", {})
    if path.parent == lock.parent:
        result.append(Target(lock, ("version",)))
        if "packages" in data:
            result.append(Target(lock, ("packages", "", "version")))
    else:
        member = path.parent.relative_to(lock.parent).as_posix()
        if (
            member in packages
            and "node_modules" not in path.relative_to(lock.parent).parts
        ):
            result.append(Target(lock, ("packages", member, "version")))
    return result


def workspace_crates(path: Path, workspace: Any, root: Path) -> list[str]:
    """Read only declared workspace members to identify inherited local lock entries."""
    names = []
    for member in workspace.get("members", []):
        if ".." in Path(member).parts or Path(member).is_absolute() or "**" in member:
            raise ValueError(f"Unsupported workspace member {member}")
        for folder in path.parent.glob(member):
            manifest = (folder / "Cargo.toml").resolve()
            if not manifest.is_relative_to(root) or not manifest.is_file():
                continue
            if any(
                folder.relative_to(path.parent).match(p)
                for p in workspace.get("exclude", [])
            ):
                continue
            package = tomlkit.parse(read(manifest)).get("package", {})
            if package.get("version") == {"workspace": True}:
                names.append(package["name"])
    return names


def cargo_targets(path: Path, root: Path) -> list[Target]:
    doc = tomlkit.parse(read(path))
    package = doc.get("package", {})
    workspace = doc.get("workspace", {})
    inherited = package.get("version") == {"workspace": True}
    if inherited and "package" not in workspace:
        owner = next(
            (
                p / "Cargo.toml"
                for p in path.parents[1:]
                if p.is_relative_to(root)
                and (p / "Cargo.toml").is_file()
                and "workspace" in tomlkit.parse(read(p / "Cargo.toml"))
            ),
            None,
        )
        raise ValueError(
            f"Inherited version, list {owner or 'the workspace Cargo.toml'} instead"
        )
    shared = not package or inherited
    result = [Target(path, ("workspace", "package") if shared else ("package",))]
    lock = companion(path, root, "Cargo.lock")
    if lock and lock.parent != path.parent:
        # An unrelated enclosing project can have a local crate with the same name.
        owner = lock.parent / "Cargo.toml"
        if not owner.is_file() or owner.is_symlink():
            return result
        parent = tomlkit.parse(read(owner)).get("workspace", {})
        relative = path.parent.relative_to(lock.parent)

        def matches(pattern: str) -> bool:
            return len(relative.parts) == len(Path(pattern).parts) and relative.match(
                pattern
            )

        if not any(matches(p) for p in parent.get("members", [])) or any(
            matches(p) for p in parent.get("exclude", [])
        ):
            return result
    if lock:
        names = [package["name"]] if package else []
        if shared:
            names.extend(workspace_crates(path, workspace, root))
        result.extend(Target(lock, (name,)) for name in dict.fromkeys(names))
    return result


def tauri_targets(path: Path, _root: Path) -> list[Target]:
    value = json.loads(read(path)).get("version")
    if (
        isinstance(value, str)
        and value.replace("\\", "/").split("/")[-1] == "package.json"
    ):
        return []
    return [Target(path, ("version",))]


ADAPTERS = {
    "package.json": npm_targets,
    "Cargo.toml": cargo_targets,
    "tauri.conf.json": tauri_targets,
}


def targets_for(
    paths: Iterable[Path], root: Path, patterns: Mapping[Path, str]
) -> list[Target]:
    result = []
    for path in paths:
        try:
            if path in patterns:
                result.append(Target(path, pattern=patterns[path]))
            elif path.name in ADAPTERS:
                result.extend(ADAPTERS[path.name](path, root))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    return result


def render_targets(
    targets: Iterable[Target], version: str | None = None
) -> tuple[dict[Target, str], dict[Path, str]]:
    values = {}
    edits: dict[Path, str] = {}
    for target in targets:
        path = target.path
        try:
            text = edits[path] if path in edits else read(path)
            values[target], edits[path] = target.render(text, version)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    return values, edits


def restore_targets(
    targets: list[Target], before: str, after: str, current: str
) -> str:
    """Reverse only the fields owned by this component, preserving subsequent edits."""
    expected = before
    for target in targets:
        old, _ = target.render(before)
        new, _ = target.render(after)
        if old == new:
            continue
        found, restored = target.render(current, old)
        if found not in (old, new):
            raise ValueError("Version has changed since the bump")
        current = restored
        _, expected = target.render(expected, new)
    if expected != after:
        raise ValueError("Changes outside the selected version fields")
    return current

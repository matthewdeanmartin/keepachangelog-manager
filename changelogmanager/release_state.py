# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Where the newest version stands between "bumped" and "on the package index".

A release is prepared first (the bump merges) and tagged second, so a failure can
leave a version bumped but unpublished. That version is still usable: these
helpers let every command find it and finish it, rather than bump past it.
"""

from __future__ import annotations

import glob
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import tomlkit
from packaging.utils import (
    InvalidSdistFilename,
    InvalidWheelFilename,
    canonicalize_name,
    parse_sdist_filename,
    parse_wheel_filename,
)
from packaging.version import InvalidVersion, Version

import changelogmanager.llvm_diagnostics as logging
from changelogmanager import recovery
from changelogmanager.changelog import Changelog
from changelogmanager.lockfile import find_lock, local_versions, project_name
from changelogmanager.recovery import git, manifest_name, tag_sha
from changelogmanager.release_scope import ReleaseScope
from changelogmanager.vendor.jiggle_version.update import has_editable_python_version
from changelogmanager.version_targets import render_targets, targets_for

PYTHON_VERSION_RE = re.compile(
    r"^(?:__version__|version)(?:\s*:\s*str)?\s*=\s*['\"]([^'\"]+)['\"]", re.M
)


def newest_version(changelog: Changelog) -> str | None:
    """Returns the newest numbered section, whether or not it was ever tagged."""
    return next(iter(changelog.released_versions()), None)


def prepared_version(changelog: Changelog, scope: ReleaseScope) -> str | None:
    """Returns the newest version if ``release-bump`` prepared it.

    The manifest is what distinguishes a prepared release from old history that
    simply was never tagged, so adopting this tool cannot revive ancient versions.
    """
    version = newest_version(changelog)
    if version is None:
        return None
    try:
        root = Path(git("rev-parse", "--show-toplevel"))
    except logging.Error:
        return None
    tag = scope.tag(version)
    try:
        manifest = json.loads((root / manifest_name(tag)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    matches = isinstance(manifest, dict) and manifest.get("tag") == tag
    return version if matches else None


def pending_version(
    changelog: Changelog,
    scope: ReleaseScope,
    remote: str = "origin",
    package: str | None = None,
) -> str | None:
    """Returns the newest version if it still has to be tagged and published.

    A manifest proves ``release-bump`` prepared it. Without one (an older process,
    or a hand-made bump), absence from the package index is the evidence, so that
    is only considered when ``package`` says where to look. A version already on the
    index is finished, whatever its manifest or a missing tag suggests.
    """
    version = prepared_version(changelog, scope)
    if package:
        version = version or newest_version(changelog)
        if version and recovery.pypi_published(package, version):
            return None
    if version is None or tag_sha(scope.tag(version), remote):
        return None
    return version


def package_name(scope: ReleaseScope) -> str | None:
    """Returns the Python distribution name this component publishes."""
    for path in project_files(scope):
        name = project_name(path)
        if name:
            return name
    return None


def index_package(scope: ReleaseScope, requested: str | None) -> str | None:
    """Returns the package whose PyPI history decides what is published.

    ``None`` means no check was requested, and an empty string means "whatever this
    project is called". A name that contradicts the project is refused: PyPI answers
    "not found" for it, which reads exactly like a version that was never published.
    """
    if requested is None:
        return None
    names = [name for path in project_files(scope) if (name := project_name(path))]
    if not requested:
        if not names:
            raise logging.Error(
                message="--check-pypi found no [project] name in pyproject.toml; pass --check-pypi PACKAGE"
            )
        return names[0]
    if names and canonicalize_name(requested) not in map(canonicalize_name, names):
        raise logging.Error(
            message=(
                f"--check-pypi {requested} is not this project, which publishes {' or '.join(names)}. "
                "Pass --check-pypi without a name to use the one in pyproject.toml"
            )
        )
    return requested


def project_files(scope: ReleaseScope) -> list[Path]:
    if scope.version_files is None:
        return [scope.root / "pyproject.toml"]
    return [path for path in scope.version_files if path.name == "pyproject.toml"]


def same_version(left: str, right: str, scheme: str = "pep440") -> bool:
    """For Python distributions treat ``1.0.0-rc.1`` and ``1.0.0rc1`` as equal."""
    if scheme != "pep440":
        return left == right
    try:
        return Version(left) == Version(right)
    except InvalidVersion:
        return left == right


@dataclass
class Verification:
    """What was compared, and every disagreement found."""

    version: str
    checked: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    commit: str = ""

    def compare(self, label: str, found: str, scheme: str = "pep440") -> None:
        self.checked.append(f"{label}: {found}")
        if not same_version(found, self.version, scheme):
            self.problems.append(f"{label} is {found}, expected {self.version}")


def verify_release(
    changelog: Changelog,
    scope: ReleaseScope,
    version: str,
    *,
    tag: str | None = None,
    dist: Path | None = None,
    artifacts: list[str] | None = None,
    check_artifacts: bool = True,
) -> Verification:
    """Checks that everything carrying a version agrees before anything is uploaded."""
    result = Verification(version=version)

    if not any(
        same_version(item, version, changelog.versioning_scheme)
        for item in changelog.released_versions()
    ):
        result.problems.append(
            f"{changelog.get_file_path()} has no section for {version}; was the version bump merged before tagging?"
        )
    else:
        result.checked.append(f"changelog section: {version}")

    if tag:
        head = git("rev-parse", "HEAD")
        target = git("rev-parse", f"refs/tags/{tag}^{{commit}}") if tag_sha(tag) else ""
        if not target:
            result.problems.append(f"Tag {tag} is not available in this checkout")
        elif target != head:
            result.problems.append(
                f"This checkout ({head[:12]}) is not the tagged commit ({target[:12]})"
            )
        else:
            result.commit = head
            result.checked.append(f"tag {tag}: {head[:12]}")

    for path in project_files(scope):
        verify_project(result, path)
    for path in scope.version_files or ():
        if path.suffix == ".py":
            verify_python_file(result, path)
    try:
        targets = targets_for(
            scope.version_files or (), scope.root, dict(scope.patterns)
        )
        values, _ = render_targets(targets)
        for field_target, found in values.items():
            label = f"{field_target.path} {'.'.join(field_target.keys)}"
            result.compare(label, found, changelog.versioning_scheme)
    except ValueError as exc:
        result.problems.append(str(exc))
    if check_artifacts:
        for pattern in scope.artifacts:
            verify_artifacts(result, str(Path(glob.escape(str(scope.root))) / pattern))
        for pattern in artifacts or ():
            verify_artifacts(result, pattern)
    if dist is not None:
        verify_distributions(result, dist, package_name(scope))
    return result


def verify_artifacts(result: Verification, pattern: str) -> None:
    """Check each glob independently, accepting platform and extension suffixes."""
    token = re.compile(
        r"(?<![A-Za-z0-9.])v?"
        + re.escape(result.version)
        + r"(?![A-Za-z0-9+]|\.\d|-(?:alpha|beta|rc|dev|pre)(?:[.\d_-]|$))"
    )
    matches = glob.iglob(pattern, recursive=True)  # noqa: PTH207 - absolute CLI globs
    files = sorted(path for path in map(Path, matches) if path.is_file())
    if not files:
        result.problems.append(f"No artifacts matched {pattern}")
    for path in files:
        result.checked.append(str(path))
        if not token.search(path.name):
            result.problems.append(
                f"{path.name} does not contain version {result.version}"
            )


def verify_project(result: Verification, path: Path) -> None:
    if not path.is_file():
        return
    try:
        document = tomlkit.parse(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        result.problems.append(f"Cannot read {path}: {exc}")
        return
    found = document.get("project", {}).get("version")
    if isinstance(found, str):
        result.compare(f"{path.name} version", str(found))
    located = find_lock(path)
    if located:
        lock, key = located
        result.compare(
            f"{lock.name} version for {key[0]}",
            local_versions(lock.read_text(encoding="utf-8"))[key],
        )


def verify_python_file(result: Verification, path: Path) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        result.problems.append(f"Cannot read {path}: {exc}")
        return
    match = PYTHON_VERSION_RE.search(text)
    if match and has_editable_python_version(text, filename=path.name):
        result.compare(f"{path.name} version", match[1])


def verify_distributions(result: Verification, dist: Path, name: str | None) -> None:
    files = sorted([*dist.glob("*.whl"), *dist.glob("*.tar.gz")])
    if not files:
        result.problems.append(f"No wheels or source distributions found in {dist}")
    for path in files:
        try:
            if path.suffix == ".whl":
                project, found, _, _ = parse_wheel_filename(path.name)
            else:
                project, found = parse_sdist_filename(path.name)
        except (InvalidWheelFilename, InvalidSdistFilename) as exc:
            result.problems.append(str(exc))
            continue
        if name and project != canonicalize_name(name):
            result.problems.append(f"{path.name} is not a build of {name}")
        result.compare(path.name, str(found))

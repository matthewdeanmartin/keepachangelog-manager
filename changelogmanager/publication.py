# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Confirm the exact uploaded distributions and retain matching note evidence."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

from packaging.utils import canonicalize_name
from packaging.version import Version

import changelogmanager.llvm_diagnostics as logging
from changelogmanager import note_links, release_state
from changelogmanager.changelog import Changelog
from changelogmanager.fragments import parse_fragment_path
from changelogmanager.release_scope import ReleaseScope


def _published(name: str, version: str) -> dict[str, str]:
    """Returns the SHA256 of every file PyPI holds for exactly this version."""
    url = f"https://pypi.org/pypi/{quote(name, safe='')}/{quote(str(Version(version)), safe='')}/json"
    with urlopen(url, timeout=15) as response:  # nosec B310
        data = json.loads(response.read().decode("utf-8"))
    info = data["info"]
    if canonicalize_name(info["name"]) != canonicalize_name(name) or Version(
        info["version"]
    ) != Version(version):
        raise ValueError("unexpected PyPI project or version")
    return {item["filename"]: item["digests"]["sha256"] for item in data["urls"]}


def _local_hashes(dist: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted([*dist.glob("*.whl"), *dist.glob("*.tar.gz")]):
        with path.open("rb") as stream:
            hashes[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return hashes


def check_uploadable(result: release_state.Verification, name: str, dist: Path) -> None:
    """Records a problem if PyPI already holds different files for this version.

    Upload jobs usually skip files that exist, so without this a reused version
    uploads nothing and still succeeds. Files identical to ours are fine: they are
    the finished part of an interrupted upload.
    """
    try:
        published: dict[str, str] = _published(name, result.version)
    except HTTPError as exc:
        if exc.code != 404:
            raise logging.Error(message=f"PyPI check failed: {exc}") from exc
        published = {}
    except (OSError, HTTPException, KeyError, TypeError, ValueError) as exc:
        raise logging.Error(message=f"PyPI check failed: {exc}") from exc
    local = _local_hashes(dist)
    foreign = [item for item, digest in published.items() if local.get(item) != digest]
    if foreign:
        result.problems.append(
            f"{name} {result.version} is already on PyPI with different files ({', '.join(foreign)}); release a new version"
        )
    else:
        result.checked.append(f"PyPI {name}: {len(published)} of these files uploaded")


def _confirm(name: str, version: str, hashes: dict[str, str]) -> None:
    try:
        published = _published(name, version)
        for filename, digest in hashes.items():
            if published.get(filename) != digest:
                raise ValueError(f"missing file or SHA256 mismatch for {filename}")
    except (OSError, HTTPException, KeyError, TypeError, ValueError) as exc:
        raise logging.Error(
            message=f"PyPI publication unconfirmed: {exc}. Check PyPI and retry verification."
        ) from exc


def _matches(
    log: Changelog, directory: Path, component: str, version: str
) -> list[dict[str, Any]]:
    records = [
        r
        for r in note_links.manifest(directory)
        if r["state"] == "collected" and r.get("component") == component
    ]
    if not records:
        return []
    counts: Counter[tuple[str, str]] = Counter()
    target = set()
    for release in log.released_versions():
        current = release_state.same_version(release, version, log.versioning_scheme)
        for category, entries in log.get(release).items():
            if category == "metadata":
                continue
            for text in entries:
                key = category, hashlib.sha256(text.strip().encode("utf-8")).hexdigest()
                counts[key] += 1
                if current:
                    target.add(key)
    candidates = {}
    for record in records:
        parsed = parse_fragment_path(Path(record["fragment"]))
        if parsed:
            key = parsed[1], record["sha256"]
            if key in target and counts[key] == 1:
                # Two receipts for identical prose cannot establish which shipped.
                candidates[key] = record if key not in candidates else None
    return [
        {k: r[k] for k in ("fragment", "sha256", "tickets")}
        for r in candidates.values()
        if r is not None
    ]


def _save(output: Path, content: bytes) -> None:
    """Expose complete receipts atomically, without replacing prior evidence."""
    with NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_bytes(content)
        try:
            os.link(temp, output)
        except FileExistsError:
            if (
                output.is_symlink()
                or not output.is_file()
                or output.read_bytes() != content
            ):
                raise logging.Error(
                    message=f"Conflicting publication receipt: {output}"
                ) from None
    finally:
        temp.unlink()


def confirm_publication(
    log: Changelog,
    scope: ReleaseScope,
    version: str,
    *,
    tag: str,
    commit: str,
    dist: Path,
    directory: Path,
    output: Path,
) -> None:
    """Run after local release verification has checked the tag and dist names."""
    name = release_state.package_name(scope)
    if not name:
        raise logging.Error(message="PyPI confirmation requires a project name")
    try:
        hashes = _local_hashes(dist)
        if not hashes:
            raise logging.Error(message="Missing distributions for confirmation")
        receipt = {
            "schema": 1,
            "state": "published",
            "package": name,
            "version": version,
            "tag": tag,
            "component": scope.component,
            "commit": commit,
            "artifacts": hashes,
            "notes": _matches(log, directory, scope.component, version),
        }
        _confirm(name, version, hashes)
        _save(
            output,
            (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode("utf-8"),
        )
    except OSError as exc:
        raise logging.Error(message=f"Cannot record publication: {exc}") from exc

# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Gives a newly released version a link in the style its changelog already uses.

Strict validation requires every version to be linked once any version is, so a
release that added a section without its link could never pass.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from changelogmanager.change_types import UNRELEASED_ENTRY

FORGE_LINK = re.compile(
    r"^(?P<repo>https?://[^/]+/.+?)/(?P<gitlab>-/)?"
    r"(?:compare/(?P<start>.+?)\.\.\.?(?P<end>[^.].*)"
    r"|(?:releases/tag|releases|tags|tree|commit)/(?P<ref>.+?))/?$"
)
PYPI_LINK = re.compile(r"^(?P<project>https://pypi\.org/project/[^/]+)/[^/]+/?$")


def link_of(release: Any) -> str:
    if not isinstance(release, Mapping):
        return ""
    return str(release.get("metadata", {}).get("url") or "")


def tag_for(data: Mapping[str, Any], version: str, default: str) -> str:
    """Follows the tag spelling of existing links (``v1.0``, ``1.0``, ``api-v1.0``)."""
    for name, release in data.items():
        match = FORGE_LINK.match(link_of(release))
        ref = (match["end"] or match["ref"]) if match else ""
        if name != UNRELEASED_ENTRY and ref.endswith(name):
            return ref.removesuffix(name) + version
    return default


def release_link(data: Mapping[str, Any], version: str, default_tag: str) -> str | None:
    """Returns the link for ``version``, given the changelog *before* its release.

    ``None`` when the changelog does not link its versions, or links them in a way
    that says nothing about where this one would be.
    """
    linked = [link for link in map(link_of, data.values()) if link]
    if not linked:
        return None
    tag = tag_for(data, version, default_tag)

    unreleased = FORGE_LINK.match(link_of(data.get(UNRELEASED_ENTRY)))
    if unreleased and unreleased["start"]:
        # "What changed since X" stays true; only its end is now known.
        prefix = unreleased["gitlab"] or ""
        return f"{unreleased['repo']}/{prefix}compare/{unreleased['start']}...{tag}"

    newest = next((item for item in data.items() if item[0] != UNRELEASED_ENTRY), None)
    for link in linked:
        match = FORGE_LINK.match(link)
        if match:
            prefix = match["gitlab"] or ""
            previous = FORGE_LINK.match(link_of(newest[1])) if newest else None
            if previous and previous["end"]:
                return f"{match['repo']}/{prefix}compare/{previous['end']}...{tag}"
            kind = "tags" if prefix else "releases/tag"
            return f"{match['repo']}/{prefix}{kind}/{tag}"
        pypi = PYPI_LINK.match(link)
        if pypi:
            return f"{pypi['project']}/{version}/"
    return None

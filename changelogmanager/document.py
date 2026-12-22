# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""The parts of a changelog file that belong to its authors, not to this tool.

The changelog model only holds releases. Everything above the first ``## ``
heading, and every link reference that does not name a release, is prose the
project wrote about itself. It is carried through a rewrite verbatim.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from changelogmanager.vendor.keepachangelog import (
    LINK_PATTERN,
    is_release_link,
    is_section_heading,
    section_name,
)


@dataclass(frozen=True)
class DocumentParts:
    """Author-owned text surrounding the release sections."""

    header: str = ""
    links: tuple[str, ...] = ()


def split_document(text: str) -> DocumentParts | None:
    """Returns the author-owned parts of ``text``, or ``None`` for an empty file."""

    if not text.strip():
        return None
    lines = text.splitlines(keepends=True)
    start = next(
        (index for index, line in enumerate(lines) if is_section_heading(line)),
        None,
    )
    if start is None:
        # No releases yet: the whole file is header, ready for a first section.
        return DocumentParts(header=text.rstrip() + "\n\n")

    body = lines[start:]
    versions = {section_name(line) for line in body if is_section_heading(line)}
    return DocumentParts(
        header="".join(lines[:start]), links=tuple(free_links(body, versions))
    )


def free_links(lines: Iterable[str], versions: set[str]) -> Iterable[str]:
    """Yields link references that are not attached to a release section."""

    for raw_line in lines:
        line = raw_line.strip(" \n")
        match = LINK_PATTERN.fullmatch(line)
        if match and not is_release_link(match.group(1).lower(), versions):
            yield line

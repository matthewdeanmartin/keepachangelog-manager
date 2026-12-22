"""A released version gets a link when, and only when, its siblings have one."""

from pathlib import Path

import pytest

from changelogmanager.cli import main

REPO = "https://github.com/o/r"


def changelog(*links: str) -> str:
    return (
        "# Changelog\n\n## [Unreleased]\n### Added\n- New\n\n"
        "## [1.0.0] - 2026-01-01\n### Added\n- Old\n\n" + "\n".join(links) + "\n"
    )


@pytest.mark.parametrize(
    ("links", "expected"),
    [
        (
            [
                f"[Unreleased]: {REPO}/compare/v1.0.0...HEAD",
                f"[1.0.0]: {REPO}/releases/tag/v1.0.0",
            ],
            f"{REPO}/compare/v1.0.0...v1.1.0",
        ),
        (
            [
                f"[Unreleased]: {REPO}/compare/1.0.0...HEAD",
                f"[1.0.0]: {REPO}/compare/0.9.0...1.0.0",
            ],
            f"{REPO}/compare/1.0.0...1.1.0",
        ),
        (
            [f"[1.0.0]: {REPO}/compare/v0.9.0...v1.0.0"],
            f"{REPO}/compare/v1.0.0...v1.1.0",
        ),
        (
            [f"[1.0.0]: {REPO}/releases/tag/api-v1.0.0"],
            f"{REPO}/releases/tag/api-v1.1.0",
        ),
        ([f"[1.0.0]: {REPO}/tree/37adfa08"], f"{REPO}/releases/tag/v1.1.0"),
        (
            ["[1.0.0]: https://gitlab.com/g/s/r/-/compare/v0.9.0...v1.0.0"],
            "https://gitlab.com/g/s/r/-/compare/v1.0.0...v1.1.0",
        ),
        (
            ["[1.0.0]: https://gitlab.com/g/r/-/tags/v1.0.0"],
            "https://gitlab.com/g/r/-/tags/v1.1.0",
        ),
        (
            ["[1.0.0]: https://pypi.org/project/demo/1.0.0/"],
            "https://pypi.org/project/demo/1.1.0/",
        ),
    ],
)
def test_new_version_follows_existing_link_style(links, expected):
    Path("CHANGELOG.md").write_text(changelog(*links), encoding="utf-8")
    assert main(["release", "--yes"]) == 0
    text = Path("CHANGELOG.md").read_text(encoding="utf-8")
    assert f"[1.1.0]: {expected}\n" in text
    assert "[Unreleased]" not in text
    assert main(["validate", "--strict"]) == 0


@pytest.mark.parametrize(
    "links", [[], ["[docs]: https://example.com"], ["[1.0.0]: https://example.com/x"]]
)
def test_no_link_is_invented(links):
    Path("CHANGELOG.md").write_text(changelog(*links), encoding="utf-8")
    assert main(["release", "--yes"]) == 0
    assert "[1.1.0]:" not in Path("CHANGELOG.md").read_text(encoding="utf-8")

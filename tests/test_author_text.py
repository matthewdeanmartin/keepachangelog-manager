"""A rewrite must not change what a project says about itself."""

from pathlib import Path

import pytest

from changelogmanager.cli import main
from changelogmanager.tasks import canonical_change_type

HEADER = """\
# Release history of Foo

<!-- reviewed by legal -->
Loosely based on [Keep a Changelog][kac].
We do NOT follow Semantic Versioning: upstream dictates our version numbers.

- **(upstream)** entries are copied from the vendor
1. numbered rules are fine here too

#### Even deep headings

[kac]: https://keepachangelog.com/en/1.1.0/

"""
BODY = """\
## [Unreleased]
### Added
- One, see [docs]

## [1.0.0] - 2026-01-01
### Added
- Zero

[1.0.0]: https://example.com/1.0.0
[docs]: https://example.com/Docs
"""


def write(text: str, config: str = "") -> None:
    Path("CHANGELOG.md").write_text(text, encoding="utf-8")
    if config:
        Path("changelogmanager.toml").write_text(config, encoding="utf-8")


def read() -> str:
    return Path("CHANGELOG.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "command",
    [
        ["add", "--change-type", "fixed", "--message", "Two"],
        ["release", "--override-version", "1.1.0", "--yes"],
        ["edit", "--change-type", "added", "--index", "0", "--message", "New"],
    ],
)
def test_header_and_ordinary_links_survive_every_rewrite(command):
    write(HEADER + BODY)
    assert main(command) == 0
    result = read()
    assert result.startswith(HEADER)
    assert result.count("adheres to") == 0
    assert result.endswith(
        "[1.0.0]: https://example.com/1.0.0\n[docs]: https://example.com/Docs\n"
    )


def test_rewriting_twice_is_stable():
    write(HEADER + BODY)
    assert main(["edit", "--change-type", "added", "--index", "0", "-m", "One"]) == 0
    once = read()
    assert main(["edit", "--change-type", "added", "--index", "0", "-m", "One"]) == 0
    assert read() == once


def test_strict_accepts_an_honest_header_and_fix_leaves_it_alone():
    header = "# Changelog\n\nHouse rules:\n\n### changes\n- 1. be kind\n\n"
    body = BODY.replace("- Zero", "- Zero\n- Zero")
    write(
        header
        + body.replace(
            "https://example.com/1.0.0", "https://github.com/o/r/releases/tag/v1.0.0"
        )
    )
    assert main(["validate", "--fix", "--strict", "--no-format"]) == 0
    assert read().startswith(header)
    assert read().count("- Zero") == 1
    assert main(["validate", "--strict"]) == 0


def test_enforce_preamble_remains_available_as_an_opt_in():
    write(
        "# Changelog\n\nHouse rules apply.\n\n" + BODY,
        "[validation]\nenforce_preamble = true\n",
    )
    assert main(["validate"]) == 1
    assert main(["validate", "--fix"]) == 0
    assert "House rules apply." in read()
    assert main(["validate"]) == 0


def test_new_changelog_still_gets_the_standard_header():
    assert main(["create"]) == 0
    assert "adheres to [Semantic Versioning]" in read()


def test_first_entry_is_added_to_a_file_with_only_a_header():
    write("# Changelog\n\nOur own words.\n")
    assert main(["add", "--change-type", "added", "--message", "One"]) == 0
    assert read() == (
        "# Changelog\n\nOur own words.\n\n## [Unreleased]\n### Added\n- One\n"
    )


ANY = '[versioning]\nscheme = "any"\n'


def test_any_scheme_accepts_versions_the_project_does_not_choose():
    versions = ["r17", "2024A", "1.2.3.4", "99", "1.2"]
    text = "# Changelog\n\n## [Unreleased]\n### Added\n- One\n\n"
    text += "".join(
        f"## [{version}] - 2026-01-01\n### Added\n- {version}\n\n"
        for version in versions
    )
    write(text, ANY)
    assert main(["validate", "--strict"]) == 0
    assert main(["validate", "--fix"]) == 0
    assert main(["release", "--yes"]) == 1, "the next version cannot be guessed"
    assert main(["release", "--override-version", "Zeta-2", "--yes"]) == 0
    headings = [line for line in read().splitlines() if line.startswith("## ")]
    assert [line.split("]")[0][4:] for line in headings] == ["Zeta-2", *versions]


def test_any_scheme_refuses_a_duplicate_and_new_files_claim_no_scheme():
    write("# Changelog\n\n## [r1] - 2026-01-01\n### Added\n- One\n", ANY)
    assert main(["add", "--change-type", "added", "--message", "Two"]) == 0
    assert main(["release", "--override-version", "r1", "--yes"]) == 1
    Path("CHANGELOG.md").unlink()
    assert main(["create"]) == 0
    assert "Keep a Changelog" in read()
    assert "adheres" not in read()


def test_semver_still_rejects_other_versions():
    write("# Changelog\n\n## [r17] - 2026-01-01\n### Added\n- One\n")
    assert main(["validate"]) == 1


def test_loose_text_is_reported_with_its_line(capfd):
    write("# Changelog\n\n## [1.0.0] - 2026-01-01\n\nA theme.\n\n### Added\n- One\n")
    assert main(["validate"]) == 1
    error = capfd.readouterr().err
    assert "line 5: Text is not supported between a version heading" in error
    assert "uncategorized" not in error


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("fixes", "fixed"),
        ("Additions", "added"),
        ("changes", "changed"),
        ("removals", "removed"),
        ("deprecations", "deprecated"),
        ("nonsense", None),
    ],
)
def test_everyday_change_type_names(alias, expected):
    assert canonical_change_type(alias) == expected

# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.
"""Stable ticket references survive Git renames and migrations."""

from pathlib import Path
from uuid import UUID

from changelogmanager import cli, workspace
from changelogmanager.task_fragments import parse_fragment_file, scaffold_fragment


def test_new_id_and_rename_after_promotion():
    Path(".git").mkdir()
    path = scaffold_fragment(Path("tickets"), "Fix links", category="fixed")
    identity = parse_fragment_file(path).identity
    assert UUID(identity).version == 4
    path.write_text(
        path.read_text(encoding="utf-8").replace("proposed", "done"), encoding="utf-8"
    )
    Path("CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n", encoding="utf-8"
    )
    assert cli.main(["tasks", "assemble"]) == 0
    assert cli.main(["tasks", "promote"]) == 0
    renamed = path.rename(path.with_name("renamed.md"))
    renamed.write_text(
        renamed.read_text(encoding="utf-8").replace(path.stem, "renamed"),
        encoding="utf-8",
    )
    assert cli.main(["tasks", "assemble"]) == 0
    assert "Fix links" not in Path("TASKS.md").read_text(encoding="utf-8")
    database = workspace.cache_path("cache")
    assert workspace.rebuild(database, [Path.cwd()])[0] == 1
    assert workspace.search(database, identity, None)[0]["task_id"] == "renamed"


def test_legacy_migration_preserves_bytes_and_promotions():
    path = Path("tickets/old.md")
    path.parent.mkdir()
    original = "# old — Fix links\r\n\r\n- **Status:** done\r\n- **Category:** fixed\r\n---\r\nCafé  \r\n".encode()
    path.write_bytes(original)
    Path("CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n", encoding="utf-8"
    )
    assert cli.main(["tasks", "assemble"]) == 0
    assert cli.main(["tasks", "promote"]) == 0
    migrate = ["tasks", "fragments", "migrate-ids"]
    assert cli.main([*migrate, "--dry-run"]) == 0
    assert path.read_bytes() == original
    assert cli.main(migrate) == 0
    migrated = path.read_bytes()
    assert migrated.endswith(original[original.index(b"\r\n") :])
    assert cli.main(migrate) == 0
    assert path.read_bytes() == migrated
    renamed = path.rename(path.with_name("new-name.md"))
    renamed.write_bytes(migrated.replace(b"# old ", b"# new-name "))
    assert cli.main(["tasks", "assemble"]) == 0
    assert "Fix links" not in Path("TASKS.md").read_text(encoding="utf-8")


def test_duplicate_id_blocks_assembly_before_writing():
    first = scaffold_fragment(Path("tickets"), "one")
    second = scaffold_fragment(Path("tickets"), "two")
    second.write_bytes(
        first.read_bytes().replace(first.stem.encode(), second.stem.encode())
    )
    assert cli.main(["tasks", "fragments", "lint", "--strict"]) == 1
    assert cli.main(["tasks", "assemble"]) == 1
    assert not Path("TASKS.md").exists()

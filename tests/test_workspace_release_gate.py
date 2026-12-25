# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.
"""Offline single-developer release gate with neighboring repositories and components."""

import sqlite3
from contextlib import closing
from pathlib import Path

from changelogmanager import cli, note_links, workspace, workspace_views
from changelogmanager.workspace_editor import Editor


def test_registered_checkout_through_release_and_cache_rollback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        workspace, "registry_path", lambda: tmp_path / "settings/roots.json"
    )
    mono, solo = tmp_path / "product", tmp_path / "standalone"
    for root in [mono, solo]:
        (root / ".git").mkdir(parents=True)
        (root / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    for folder in [mono / "api", mono / "web", solo]:
        folder.mkdir(exist_ok=True)
        (folder / "CHANGELOG.md").write_text(
            "# Changelog\n\n## [Unreleased]\n", encoding="utf-8"
        )
    (mono / "changelogmanager.toml").write_text(
        '[[components]]\nname="api"\nchangelog="api/CHANGELOG.md"\ntickets_directory="api/issues"\nfragment_directory="api/notes"\ntag_template="api-v{version}"\n'
        '[[components]]\nname="web"\nchangelog="web/CHANGELOG.md"\ntickets_directory="web/issues"\nfragment_directory="web/notes"\ntag_template="web-v{version}"\n',
        encoding="utf-8",
    )
    old = tmp_path / "cache/workspace-v4.sqlite3"
    old.parent.mkdir()
    with closing(sqlite3.connect(old)) as conn, conn:
        conn.execute("CREATE TABLE tickets(path TEXT PRIMARY KEY,title TEXT)")
        conn.execute("INSERT INTO tickets VALUES('old.md','Previous snapshot')")
    previous = old.read_bytes()
    db = workspace.cache_path(str(old.parent))
    workspace_views.change(old, "Ready", {"status": "done"})
    workspace.registered("add", [str(mono), str(solo)])
    workspace.rebuild(db, workspace.registered())
    editor = Editor(db)
    releases = [
        (mono, mono / "api/issues", mono / "api/notes", "api"),
        (solo, solo / "tickets", solo / "changelog.d", "default"),
    ]
    for root, folder, notes, component in releases:
        draft = editor.handle(
            {"action": "new", "title": "Private investigation", "folder": str(folder)}
        )
        review = editor.handle(
            {
                "action": "preview",
                "token": draft["token"],
                "text": draft["text"],
                "status": "done",
            }
        )
        editor.handle(
            {"action": "save", "token": draft["token"], "approval": review["approval"]}
        )
        monkeypatch.chdir(root)
        (ticket,) = workspace.search(db, "Private", "done", repo=str(root))
        prefix = ["--component", component]
        notes.mkdir()
        (notes / "login.fixed.md").write_text(
            f"Restored {component} login.", encoding="utf-8"
        )
        assert (
            cli.main(
                [
                    *prefix,
                    "fragments",
                    "link",
                    "login.fixed.md",
                    "--ticket",
                    ticket["stable_id"],
                ]
            )
            == 0
        )
        assert cli.main([*prefix, "fragments", "collect", "--consume", "delete"]) == 0
        assert (
            cli.main([*prefix, "release", "--override-version", "1.0.0", "--yes"]) == 0
        )
        assert cli.main([*prefix, "release-verify", "--version", "1.0.0"]) == 0
        assert cli.main([*prefix, "fragments", "collect"]) == 0
        log = (notes.parent / "CHANGELOG.md").read_text(encoding="utf-8")
        assert log.count(f"Restored {component} login.") == 1
        assert "Private" not in log and ticket["stable_id"] not in log
        (receipt,) = note_links.manifest(notes)
        assert receipt["state"] == "collected" and receipt["tickets"] == [
            ticket["stable_id"]
        ]
        assert receipt["component"] == component
    assert (mono / "web/CHANGELOG.md").read_text(
        encoding="utf-8"
    ) == "# Changelog\n\n## [Unreleased]\n"
    assert len(workspace.search(db, "", "done")) == 2
    db.unlink()
    assert old.read_bytes() == previous
    with closing(sqlite3.connect(old)) as conn:
        assert conn.execute("SELECT title FROM tickets").fetchone() == (
            "Previous snapshot",
        )
    workspace.rebuild(db, workspace.registered())
    assert (
        len(workspace.search(db, "", workspace_views.load(db)["Ready"]["status"])) == 2
    )

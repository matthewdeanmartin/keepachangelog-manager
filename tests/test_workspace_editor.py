# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Exercise reviewed edits across disposable checkouts and closed ticket history."""

import os
from pathlib import Path
from uuid import UUID

import pytest

from changelogmanager import cli, workspace, workspace_ui
from changelogmanager.task_fragments import parse_fragment_file
from changelogmanager.workspace_editor import Editor


@pytest.fixture
def editor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        workspace, "registry_path", lambda: tmp_path / "settings/roots.json"
    )
    for root in [tmp_path, tmp_path / "other"]:
        (root / ".git").mkdir(parents=True)
        (root / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    workspace.registered("add", [str(tmp_path)])
    folder = tmp_path / "tickets"
    folder.mkdir()
    (folder / "old.md").write_bytes(
        (
            "# old — Résumé\r\n- **Category:** fixed\r\n- **Status:** proposed\r\n"
            "~~~\r\n- **Status:** done\r\n~~~\r\n* **Team**: North  \r\n---\r\nCafé  \r\n"
        ).encode()
    )
    db = workspace.cache_path("cache")
    workspace.rebuild(db, [tmp_path])
    return Editor(db)


def begin(editor, path):
    return editor.handle({"action": "open", "path": str(path)})


def preview(editor, draft, **changes):
    return editor.handle(
        {"action": "preview", "token": draft["token"], "text": draft["text"], **changes}
    )


def save(editor, draft, review):
    return editor.handle(
        {"action": "save", "token": draft["token"], "approval": review["approval"]}
    )


def test_new_destination_preview_and_no_overwrite(editor, tmp_path):
    folder = tmp_path / "other/tickets"
    assert not folder.exists()
    request = {"action": "new", "folder": str(folder), "title": "Fix login"}
    with pytest.raises(ValueError):
        editor.handle({**request, "folder": str(tmp_path / "outside")})
    draft = editor.handle(request)
    path = Path(draft["path"])
    assert not path.exists() and path.parent == folder
    review = preview(editor, draft, priority="urgent")
    assert "+- **Priority:** urgent" in review["diff"]
    with pytest.raises(ValueError):
        save(editor, draft, {"approval": "unreviewed"})
    save(editor, draft, review)
    assert UUID(parse_fragment_file(path).identity).version == 4
    assert workspace_ui.query(editor.database, {"board": "1"})["tickets"][0][
        "path"
    ] == str(path)
    other = editor.handle(request)
    review = preview(editor, other)
    Path(other["path"]).write_bytes(b"external")
    with pytest.raises(ValueError):
        save(editor, other, review)
    assert Path(other["path"]).read_bytes() == b"external"


@pytest.mark.parametrize("change", ["content", "branch", "registration", "hardlink"])
def test_changed_since_preview(editor, tmp_path, change):
    path = tmp_path / "tickets/old.md"
    draft = begin(editor, path)
    review = preview(editor, draft, status="blocked")
    if change == "content":
        path.write_bytes(path.read_bytes().replace(b"North", b"South"))
    elif change == "branch":
        (tmp_path / ".git/HEAD").write_text("ref: refs/heads/other", encoding="utf-8")
    elif change == "registration":
        workspace.registered("remove", [str(tmp_path)])
    else:
        os.link(path, tmp_path / "copy")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        save(editor, draft, review)
    assert path.read_bytes() == before


def test_new_in_configured_component(editor, tmp_path):
    (tmp_path / "changelogmanager.toml").write_text(
        '[[components]]\nname="api"\nchangelog="api/CHANGELOG.md"\ntickets_directory="api/issues"\n'
        '[[components]]\nname="web"\nchangelog="web/CHANGELOG.md"\ntickets_directory="web/issues"\n',
        encoding="utf-8",
    )
    workspace.rebuild(editor.database, [tmp_path], exclude=[str(tmp_path / "web")])
    targets = workspace_ui.query(editor.database, {"summary": "1"})["targets"]
    assert not any(t["component"] == "web" for t in targets)
    (folder,) = [t["folder"] for t in targets if t["component"] == "api"]
    draft = editor.handle({"action": "new", "folder": folder, "title": "API timeout"})
    save(editor, draft, preview(editor, draft))
    assert Path(draft["path"]).parent == tmp_path / "api/issues"
    assert workspace_ui.query(editor.database, {"component": "api"})["matches"] == 1
    assert not (tmp_path / "web").exists()


def test_board_filters_order_and_age(editor, tmp_path):
    for filename, created in [("recent", "2026-07-01"), ("oldest", "2025-04-01")]:
        (tmp_path / f"tickets/{filename}.md").write_text(
            f"# {filename} — Example\n- **Created:** {created}\n- **Priority:** high\n",
            encoding="utf-8",
        )
    workspace.rebuild(editor.database, [tmp_path])
    board = workspace_ui.query(
        editor.database, {"board": "1", "scope": "open", "priority": "high"}
    )
    assert [row["task_id"] for row in board["tickets"]] == ["oldest", "recent"]
    assert workspace_ui.query(editor.database, {"scope": "closed"})["matches"] == 0
    assert len(workspace.search(editor.database, "", None, priority="normal")) == 1


def test_preserve_markdown_and_reject_stale_review(editor, tmp_path):
    path = tmp_path / "tickets/old.md"
    draft = begin(editor, path)
    with pytest.raises(ValueError):
        preview(editor, draft, transition="archive")
    review = preview(editor, draft, status="blocked")
    latest = preview(editor, draft, status="accepted")
    with pytest.raises(ValueError):
        save(editor, draft, review)
    save(editor, draft, latest)
    data = path.read_bytes()
    assert b"**Status:** accepted\r\n" in data
    assert data.endswith(draft["text"].split("proposed")[1].encode())
    assert not data.replace(b"\r\n", b"").count(b"\n")
    path.write_bytes(data + b"changed")
    with pytest.raises(ValueError):
        begin(editor, path)


def test_archive_reopen_and_reclose_preserves_promotion(editor, tmp_path):
    draft = editor.handle(
        {"action": "new", "folder": str(tmp_path / "tickets"), "title": "Restore login"}
    )
    path = Path(draft["path"])
    save(editor, draft, preview(editor, draft, status="done"))
    identity = parse_fragment_file(path).identity
    log = tmp_path / "CHANGELOG.md"
    log.write_text("# Changelog\n\n## [Unreleased]\n", encoding="utf-8")
    assert cli.main(["tasks", "assemble"]) == 0
    assert cli.main(["tasks", "promote"]) == 0
    assert cli.main(["release", "--override-version", "1.0.0", "--yes"]) == 0
    original = log.read_bytes()
    draft = begin(editor, path)
    with pytest.raises(ValueError):
        editor.handle(
            {
                "action": "preview",
                "token": draft["token"],
                "text": draft["text"].replace(identity, "changed"),
            }
        )
    save(editor, draft, preview(editor, draft, transition="archive"))
    assert not workspace.search(editor.database, identity, None)
    for scope in ["closed", "archived", "all"]:
        result = workspace_ui.query(editor.database, {"scope": scope, "q": identity})
        assert result["matches"] == 1 and "body" not in result["tickets"][0]
        assert workspace.search(editor.database, identity, None, scope=scope)[0][
            "archived"
        ]
    workspace.rebuild(editor.database, [tmp_path], full=True)
    draft = begin(editor, path)
    save(editor, draft, preview(editor, draft, transition="reopen"))
    assert cli.main(["tasks", "assemble"]) == 0
    assert "- [ ] Restore login" in Path("TASKS.md").read_text(encoding="utf-8")
    draft = begin(editor, path)
    save(editor, draft, preview(editor, draft, status="done"))
    assert cli.main(["tasks", "assemble"]) == 0
    assert cli.main(["tasks", "promote"]) == 0
    assert b"Restore login" in original
    assert original == log.read_bytes()
    ticket = parse_fragment_file(path)
    assert ticket.identity == identity
    assert (
        "archive" in ticket.custom["KATL-History"]
        and "reopen" in ticket.custom["KATL-History"]
    )

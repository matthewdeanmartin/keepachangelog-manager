# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Local workspaces never contact GitHub or mutate ticket sources."""

import json
from pathlib import Path

from changelogmanager import cli, workspace


def ticket(folder: Path) -> Path:
    folder.mkdir(parents=True)
    path = folder / "0001-demo.md"
    path.write_text(
        "# 0001-demo — Login\n\n- **Status:** done\n- **Category:** fixed\n\n---\nRésumé",
        encoding="utf-8",
    )
    return path


def test_disposable_index(tmp_path, capsys):
    (tmp_path / "a/.git").mkdir(parents=True)
    (tmp_path / "b").mkdir()
    (tmp_path / "b/.git").write_text("gitdir: ../a/.git/worktrees/b", encoding="utf-8")
    first = ticket(tmp_path / "a/tickets")
    second = ticket(tmp_path / "b/api/.changelogmanager/tickets")
    ticket(tmp_path / "b/node_modules/demo/tickets")
    ticket(tmp_path / "other/tickets")
    for name in ["README.md", "_template.md"]:
        (first.parent / name).write_text("ignored", encoding="utf-8")
    args = ["--json", "workspace", "--cache-dir", "cache"]
    assert cli.main([*args, "search"]) == 1
    capsys.readouterr()
    for _ in range(2):
        assert cli.main([*args, "scan", str(tmp_path), str(tmp_path / "a")]) == 0
        assert json.loads(capsys.readouterr().out)["count"] == 2
        assert cli.main([*args, "search", "RÉSUMÉ", "--status", "done"]) == 0
        rows = json.loads(capsys.readouterr().out)["tickets"]
        assert [row["path"] for row in rows] == [str(first), str(second)]
        workspace.cache_path("cache").unlink()
    assert first.read_bytes() == second.read_bytes()


def test_registered_roots_are_separate_from_cache(tmp_path, monkeypatch, capsys):
    config = tmp_path / "settings/roots.json"
    monkeypatch.setattr(workspace, "registry_path", lambda: config)
    (tmp_path / "repo/.git").mkdir(parents=True)
    source = ticket(tmp_path / "repo/tickets")
    ticket(tmp_path / "repo/private/tickets")
    args = ["--json", "workspace", "--cache-dir", "cache"]
    assert cli.main([*args, "add", str(tmp_path / "repo")]) == 0
    capsys.readouterr()
    assert cli.main([*args, "scan", "--exclude", str(tmp_path / "repo/private")]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1
    workspace.cache_path("cache").unlink()
    assert cli.main([*args, "scan"]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 2
    assert cli.main([*args, "remove", str(tmp_path / "repo")]) == 0
    assert not workspace.registered()
    assert source.is_file()
    assert cli.main([*args, "scan"]) == 1


def test_rescan_prunes_removed_files_and_rolls_back_bad_root(tmp_path):
    (tmp_path / ".git").mkdir()
    path = ticket(tmp_path / "tickets")
    (path.parent / "bad.md").write_bytes(b"\xff")
    database = workspace.cache_path("cache")
    count, warnings = workspace.rebuild(database, [tmp_path])
    assert count == 1 and len(warnings) == 1
    path.unlink()
    assert cli.main(["workspace", "--cache-dir", "cache", "scan", "missing"]) == 1
    assert len(workspace.search(database, "", None)) == 1
    assert workspace.search(database, "", "blocked") == []
    assert workspace.rebuild(database, [tmp_path])[0] == 0
    assert workspace.search(database, "", None) == []

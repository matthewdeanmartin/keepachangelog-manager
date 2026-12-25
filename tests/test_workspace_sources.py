# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.
"""Cross-check component ticket commands, workspace discovery and scan freshness."""

import json
from pathlib import Path

from changelogmanager import cli, workspace

CONFIG = """[tasks]
tickets_directory = "web/backlog"
[[components]]
name = "api"
changelog = "api/CHANGELOG.md"
tasks_file = "api/TASKS.md"
tickets_directory = "api/issues"
fragment_directory = "api/notes"
match = ["api/**"]
[[components]]
name = "web"
changelog = "web/CHANGELOG.md"
tasks_file = "web/TASKS.md"
match = ["web/**"]
"""


def make_repo(root: Path) -> Path:
    (root / ".git").mkdir(parents=True)
    (root / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    config = root / "changelogmanager.toml"
    config.write_text(CONFIG, encoding="utf-8")
    return config


def test_monorepo_from_another_directory(tmp_path, capsys):
    root = tmp_path / "product"
    config = make_repo(root)
    for name in ("api", "web"):
        prefix = ["--config", str(config), "--component", name]
        assert cli.main([*prefix, "tasks", "new", name]) == 0
        assert cli.main([*prefix, "tasks", "assemble"]) == 0
        assert f"0001-{name}.md" in [p.name for p in root.rglob("*.md")]
        assert f"[ ] {name} " in (root / name / "TASKS.md").read_text(encoding="utf-8")
    assert not Path("tickets").exists()
    capsys.readouterr()
    assert (
        cli.main(["--config", str(config), "--json", "components", "show", "api"]) == 0
    )
    item = json.loads(capsys.readouterr().out)["components"][0]
    assert Path(item["tickets_directory"]) == root / "api/issues"
    assert Path(item["fragment_directory"]) == root / "api/notes"
    assert Path(item["changelog"]) == root / "api/CHANGELOG.md"
    args = ["--json", "workspace", "--cache-dir", "cache"]
    assert cli.main([*args, "scan", str(root)]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 2
    assert (
        cli.main(
            [
                *args,
                "search",
                "--component",
                "web",
                "--branch",
                "main",
                "--repo",
                str(root),
            ]
        )
        == 0
    )
    (row,) = json.loads(capsys.readouterr().out)["tickets"]
    assert Path(row["path"]) == root / "web/backlog/0001-web.md"
    assert row["scanned_at"] and row["component"] == "web"
    assert cli.main([*args, "scan", str(root / "api")]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1


def test_shared_paths_need_explicit_override(tmp_path):
    root = tmp_path / "shared"
    config = make_repo(root)
    config.write_text(
        CONFIG.replace('tickets_directory = "api/issues"', "").replace(
            "api/TASKS", "web/TASKS"
        ),
        encoding="utf-8",
    )
    prefix = ["--config", str(config), "--component", "api", "tasks"]
    assert cli.main([*prefix, "new", "blocked"]) == 1
    assert not (root / "web/backlog").exists()
    assert cli.main([*prefix, "new", "allowed", "--tickets-dir", "custom"]) == 0
    assert Path("custom/0001-allowed.md").is_file()
    assert cli.main([*prefix, "assemble", "--tickets-dir", "custom"]) == 1
    assert (
        cli.main(
            [
                *prefix,
                "assemble",
                "--tickets-dir",
                "custom",
                "--tasks-file",
                "review.md",
            ]
        )
        == 0
    )
    assert Path("review.md").is_file()


def test_refresh_linked_worktree_and_changed_metadata(tmp_path):
    root = tmp_path / "repo"
    other = tmp_path / "draft"
    config = make_repo(root)
    admin = root / ".git/worktrees/draft"
    admin.mkdir(parents=True)
    other.mkdir()
    (other / ".git").write_text(f"gitdir: {admin}\n", encoding="utf-8")
    (admin / "gitdir").write_text(f"{other / '.git'}\n", encoding="utf-8")
    (admin / "HEAD").write_text("ref: refs/heads/topic/login\n", encoding="utf-8")
    for checkout in (root, other):
        path = checkout / "tickets/0001-demo.md"
        path.parent.mkdir()
        path.write_text(
            "# 0001-demo - Duplicate across checkouts\n- **Category:** fixed\n",
            encoding="utf-8",
        )
    db = workspace.cache_path("cache")
    assert workspace.rebuild(db, [tmp_path]) == (2, [])
    assert len(workspace.search(db, "", None, branch="topic/login")) == 1
    (admin / "HEAD").write_text("a" * 40, encoding="utf-8")
    config.write_text(CONFIG.replace("api/issues", "tickets"), encoding="utf-8")
    stats = workspace.ScanStats()
    assert workspace.rebuild(db, [tmp_path], stats=stats) == (2, [])
    assert (stats.reused, stats.parsed) == (2, 0)
    assert len(workspace.search(db, "", None, branch="detached@aaaaaaaaaaaa")) == 1
    assert len(workspace.search(db, "", None, component="api")) == 1
    path.write_text("# 0001-demo - Updated\n- **Category:** fixed\n", encoding="utf-8")
    stats = workspace.ScanStats()
    workspace.rebuild(db, [tmp_path], stats=stats)
    assert (stats.reused, stats.parsed) == (1, 1)
    assert len(workspace.search(db, "updated", None)) == 1
    stats = workspace.ScanStats()
    workspace.rebuild(db, [tmp_path], stats=stats, full=True)
    assert (stats.reused, stats.parsed) == (0, 2)


def test_invalid_repo_does_not_hide_other_checkouts(tmp_path):
    config = make_repo(tmp_path / "bad")
    config.write_text("invalid =", encoding="utf-8")
    good = make_repo(tmp_path / "good")
    path = good.parent / "api/issues/0001-ok.md"
    path.parent.mkdir(parents=True)
    path.write_text("# 0001-ok - Good\n- **Category:** fixed\n", encoding="utf-8")
    count, warnings = workspace.rebuild(workspace.cache_path("cache"), [tmp_path])
    assert count == 1
    assert any("cannot route" in warning for warning in warnings)


def test_workspace_ignores_invalid_ambient_config(tmp_path, capsys):
    Path("changelogmanager.toml").write_text("invalid =", encoding="utf-8")
    config = make_repo(tmp_path / "other")
    path = config.parent / "api/issues/0001-app.md"
    path.parent.mkdir(parents=True)
    path.write_text("# 0001-app - App\n- **Category:** fixed\n", encoding="utf-8")
    args = ["--json", "workspace", "--cache-dir", "cache"]
    assert cli.main([*args, "scan", str(config.parent)]) == 0
    capsys.readouterr()
    assert cli.main(["--component", "web", *args, "search"]) == 0
    assert json.loads(capsys.readouterr().out)["tickets"] == []

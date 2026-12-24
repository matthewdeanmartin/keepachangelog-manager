"""Prompted and fully scripted CLI paths share the same file operations."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from changelogmanager import services
from changelogmanager.cli import prompts
from tests.cli_test import run_cli, write_changelog


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr(prompts, "interactive_enabled", lambda: True)
    prompt = Mock(side_effect=AssertionError("Unexpected prompt"))
    monkeypatch.setattr(prompts._get_inquirer(), "prompt", prompt)
    return prompt


@pytest.mark.parametrize("command", ["tasks", "fragments"])
def test_add_prompts_only_for_missing_fields(terminal, command):
    terminal.side_effect = [{"message": "Fix the button", "confirm": "Yes"}]
    assert run_cli([command, "add", "-t", "fixed"]).exit_code == 0
    assert [q.name for q in terminal.call_args.args[0]] == ["message", "confirm"]
    assert "Fix the button" in run_cli([command, "list"]).stdout


@pytest.mark.parametrize("command", ["tasks", "fragments"])
def test_declined_and_cancelled_add_leave_no_files(terminal, command):
    terminal.side_effect = [
        None,
        {"change_type": "added", "message": "Skip me", "confirm": "No"},
    ]
    for _ in range(2):
        assert run_cli([command, "add"]).exit_code == 0
        assert not list(Path.cwd().rglob("*.md"))


def test_task_picker_filters_status_and_disambiguates_duplicate_text(terminal):
    path = Path("TASKS.md")
    path.write_text("## Added\n- [ ] same\n- [ ] same\n- [x] done\n", encoding="utf-8")

    def select(questions):
        return {"selection": questions[0].choices[-1]}

    terminal.side_effect = select
    assert run_cli(["tasks", "check"]).exit_code == 0
    assert terminal.call_args.args[0][0].choices == ["2 [added] same", "3 [added] same"]
    assert run_cli(["tasks", "uncheck"]).exit_code == 0
    assert terminal.call_args.args[0][0].choices == ["3 [added] same", "4 [added] done"]
    assert path.read_text(encoding="utf-8").endswith("- [ ] done\n")


def test_scripted_flags_and_positionals_do_not_prompt(terminal):
    for command in ["tasks", "fragments"]:
        assert run_cli([command, "add", "added", "First"]).exit_code == 0
        assert (
            run_cli(
                [
                    "--json",
                    command,
                    "add",
                    "--change-type",
                    "fixed",
                    "--message",
                    "Second",
                ]
            ).exit_code
            == 0
        )
        assert (
            run_cli([command, "add", "fixed", "Second", "-m", "Other"]).exit_code != 0
        )
    assert run_cli(["tasks", "check", "--selector", "First"]).exit_code == 0
    assert run_cli(["tasks", "uncheck", "First"]).exit_code == 0
    terminal.assert_not_called()


@pytest.mark.parametrize("mode", ["--quiet", "--json", None])
def test_missing_fields_do_not_prompt_in_automation(terminal, monkeypatch, mode):
    if not mode:
        monkeypatch.setattr(prompts, "interactive_enabled", lambda: False)
    for args in (
        ["add"],
        ["tasks", "add"],
        ["tasks", "check"],
        ["tasks", "uncheck"],
        ["fragments", "add"],
        ["backfill", "--interactive"],
        ["--choose-component", "validate"],
    ):
        assert run_cli(([mode] if mode else []) + args).exit_code != 0
    terminal.assert_not_called()
    assert not list(Path.cwd().rglob("*.md"))


def test_component_picker_routes_task_before_file_discovery(terminal):
    Path("changelogmanager.toml").write_text(
        """[[components]]
name = "default"
changelog = "CHANGELOG.md"
tasks_file = "root.md"
[[components]]
name = "sdk"
changelog = "sdk/CHANGELOG.md"
tasks_file = "sdk/tasks.md"
""",
        encoding="utf-8",
    )
    terminal.side_effect = lambda questions: {"selection": questions[0].choices[1]}
    assert (
        run_cli(["--choose-component", "tasks", "add", "added", "API"]).exit_code == 0
    )
    assert "API" in Path("sdk/tasks.md").read_text(encoding="utf-8")
    assert not Path("root.md").exists()
    assert (
        run_cli(["--component", "default", "tasks", "add", "added", "Web"]).exit_code
        == 0
    )
    assert Path("root.md").exists()
    terminal.assert_called_once()


def test_guided_backfill_uses_flags_and_only_previews(terminal, monkeypatch):
    path = Path("CHANGELOG.md")
    write_changelog(path)
    original = path.read_bytes()
    terminal.side_effect = [
        {"selection": "github-prs"},
        {"value": "owner/repo"},
        {"value": "v1.0.0"},
    ]
    plan = Mock(
        changelog_path=path,
        added_versions=[],
        merged_versions=[],
        skipped_versions=[],
        skipped_tags=[],
    )
    plan.to_json.return_value = {}
    planner = Mock(return_value=plan)
    monkeypatch.setattr(services, "plan_changelog_backfill", planner)
    monkeypatch.setattr(
        services, "apply_changelog_backfill", lambda *_: pytest.fail("Unexpected write")
    )
    monkeypatch.setattr("changelogmanager.credentials.get_token", lambda **_: None)
    result = run_cli(["backfill", "--interactive", "--until", "HEAD"])
    assert result.exit_code == 0, result.output
    assert "Dry run" in result.stdout
    options = planner.call_args.kwargs
    assert options["source"] == "github-prs"
    assert options["repository"] == "owner/repo"
    assert options["since"] == "v1.0.0" and options["until"] == "HEAD"
    assert options["dry_run"]
    assert (
        run_cli(
            [
                "backfill",
                "--interactive",
                "--source",
                "local",
                "--since",
                "v1.0.0",
                "--until",
                "HEAD",
            ]
        ).exit_code
        == 0
    )
    assert terminal.call_count == 3
    assert path.read_bytes() == original

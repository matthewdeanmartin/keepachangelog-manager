"""Releases that go right, and releases that fail and must reuse their version.

Everything runs against real git repositories with a local bare remote; only
GitHub and PyPI are faked.
"""

import json
import subprocess
from pathlib import Path

import pytest

from changelogmanager import github, recovery, services
from tests.test_release_bump_and_lint_message import run_cli

CHANGELOG = """\
# Changelog

Our own words.

## [Unreleased]
### Added
- Feature

## [1.0.0] - 2025-01-01
### Added
- Initial
"""
LOCK = """\
version = 1

[[package]]
name = "other"
version = "1.0.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "my-demo"
version = "1.0.0"
source = { editable = "." }
dependencies = [
    { name = "other" },
]
"""


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout.strip()


class FakeGitHub:
    """Keeps releases and creates the tag on publication, as GitHub does."""

    def __init__(self):
        self.releases = []

    def request(self, _client, api, method, data=None):
        if api.startswith("git/matching-refs/tags/"):
            prefix = "refs/tags/" + api.rsplit("/", 1)[1]
            refs = git("ls-remote", "--refs", "origin", prefix + "*").splitlines()
            return [{"ref": line.split()[1]} for line in refs]
        if method is github.HttpMethods.GET:
            return self.releases if data["page"] == 1 else []
        if method is github.HttpMethods.POST:
            self.releases.append({"id": len(self.releases) + 1, **data})
            return self.releases[-1]
        release = next(r for r in self.releases if api == f"releases/{r['id']}")
        release.update(data)
        return release

    def publish(self) -> str:
        (draft,) = [item for item in self.releases if item["draft"]]
        draft["draft"] = False
        ref = f"refs/tags/{draft['tag_name']}"
        git("push", "origin", f"{draft['target_commitish']}:{ref}")
        git("fetch", "--tags", "origin")
        return draft["tag_name"]


@pytest.fixture
def hub(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    git("init", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    Path("CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    Path("pyproject.toml").write_text(
        '[project]\nname = "My.Demo"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    Path("uv.lock").write_text(LOCK, encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "initial")
    git("init", "--bare", str(tmp_path / "remote.git"))
    git("remote", "add", "origin", str(tmp_path / "remote.git"))
    git("push", "origin", "main")
    fake = FakeGitHub()
    monkeypatch.setenv("GITHUB_TOKEN", "token")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(
        github.GitHub, "github_request", lambda *a, **k: fake.request(*a, **k)
    )
    fake.on_pypi = {"1.0.0"}
    monkeypatch.setattr(
        recovery, "pypi_published", lambda _package, version: version in fake.on_pypi
    )
    return fake


def bump(version="auto", *extra):
    result = run_cli(
        ["--json", "release-bump", "--version", version, "--no-skip-ci", "--yes"]
        + ["--check-pypi", "My.Demo", *extra]
    )
    return result, (json.loads(result.stdout) if result.exit_code == 0 else None)


def merge(branch: str) -> None:
    """Squash-merges like GitHub's button, so the bump gets a new commit."""
    git("checkout", "main")
    git("merge", "--squash", branch)
    git("commit", "-m", f"merge {branch}")
    git("push", "origin", "main")


def draft():
    result = run_cli(["github-release", "--repository", "o/r", "--pending-only"])
    assert result.exit_code == 0, result.output
    return result.stdout


def commit_fix(message: str, *, note: bool = True) -> None:
    if note:
        assert (
            run_cli(["add", "--change-type", "fixed", "--message", message]).exit_code
            == 0
        )
    Path("code.txt").write_text(message, encoding="utf-8")
    git("add", ".")
    git("commit", "-m", message)
    git("push", "origin", "main")


def retry(tag: str, *extra):
    return run_cli(
        ["release-rollback", "--tag", tag, "--repository", "o/r"]
        + ["--no-github", "--retry", "--yes", *extra]
    )


def headings() -> list[str]:
    text = Path("CHANGELOG.md").read_text(encoding="utf-8")
    return [line.split("]")[0][4:] for line in text.splitlines() if line[:3] == "## "]


def test_the_published_tag_contains_its_own_version(hub):
    assert "Skipping" in draft()
    assert not hub.releases, "nothing publishable exists before the bump"
    result, data = bump()
    assert result.exit_code == 0, result.output
    assert data["version"] == "1.1.0"
    assert "[skip ci]" not in git("log", "-1", "--format=%B")
    merge(data["branch"])
    draft()
    tag = hub.publish()
    assert tag == "v1.1.0"
    assert 'version = "1.1.0"' in git("show", f"{tag}:pyproject.toml")
    lock = git("show", f"{tag}:uv.lock")
    assert (
        lock
        == LOCK.replace(
            'name = "my-demo"\nversion = "1.0.0"', 'name = "my-demo"\nversion = "1.1.0"'
        ).strip()
    ), "only the project's own entry changes"
    assert "Our own words." in git("show", f"{tag}:CHANGELOG.md")
    assert run_cli(["release-verify", "--tag", tag]).exit_code == 0


def test_repeated_failures_never_consume_a_second_version(hub):
    _, data = bump()
    merge(data["branch"])
    for attempt in range(1, 4):
        draft()
        tag = hub.publish()
        # The upload failed: PyPI still lacks 1.1.0. Going straight on is refused.
        commit_fix(f"Fix {attempt}")
        result, _ = bump()
        assert result.exit_code == 1
        assert retry(tag).exit_code == 0
        hub.releases.clear()
        result, data = bump()
        assert result.exit_code == 0, result.output
        assert data["version"] == "1.1.0"
        merge(data["branch"])
    draft()
    tag = hub.publish()
    hub.on_pypi.add("1.1.0")
    assert run_cli(["release-verify", "--tag", tag]).exit_code == 0
    assert headings() == ["1.1.0", "1.0.0"]
    assert "Fix 3" in git("show", f"{tag}:code.txt")
    assert "* Fix 3" in hub.releases[0]["body"]
    commit_fix("Next")
    _, data = bump()
    assert data["version"] == "1.1.1", "a published version is followed normally"


def test_workflow_only_fix_needs_no_new_bump(hub):
    _, data = bump()
    merge(data["branch"])
    draft()
    tag = hub.publish()
    commit_fix("workflow fix", note=False)
    assert retry(tag).exit_code == 0
    hub.releases.clear()
    draft()
    assert hub.releases[0]["target_commitish"] == git("rev-parse", "HEAD")
    result, data = bump()
    assert result.exit_code == 0
    assert data["committed"] is False
    assert data["branch"] == "main"


def test_failed_check_before_merge_reuses_the_version_and_branch(hub):
    _, first = bump()
    git("checkout", "main")
    commit_fix("Make it build")
    _, second = bump()
    assert (first["version"], first["branch"]) == (second["version"], second["branch"])
    merge(second["branch"])
    assert headings() == ["1.1.0", "1.0.0"]


def test_an_unpublished_version_is_not_skipped_by_accident(hub):
    _, data = bump()
    merge(data["branch"])
    commit_fix("More")
    before = Path("CHANGELOG.md").read_bytes()
    result, _ = bump("1.2.0")
    assert result.exit_code == 1
    assert Path("CHANGELOG.md").read_bytes() == before
    result, data = bump("1.2.0", "--allow-unpublished")
    assert result.exit_code == 0, result.output
    assert data["version"] == "1.2.0"


def test_draft_follows_main_until_published(hub):
    _, data = bump()
    merge(data["branch"])
    draft()
    first = hub.releases[0]["target_commitish"]
    commit_fix("late fix", note=False)
    draft()
    assert len(hub.releases) == 1
    assert hub.releases[0]["target_commitish"] == git("rev-parse", "HEAD") != first


def test_retry_and_rebump_refuse_a_version_already_on_pypi(hub):
    _, data = bump()
    merge(data["branch"])
    draft()
    tag = hub.publish()
    hub.on_pypi.add("1.1.0")
    assert retry(tag).exit_code == 1
    assert recovery.tag_sha(tag, "origin")
    assert bump("1.1.0")[0].exit_code == 1


def test_a_version_bumped_by_an_older_process_is_finished(hub):
    # As left by tag-first workflows: bumped by hand, no manifest, tag or upload.
    text = Path("CHANGELOG.md").read_text(encoding="utf-8")
    Path("CHANGELOG.md").write_text(
        text.replace("## [Unreleased]", "## [1.1.0] - 2025-02-01"), encoding="utf-8"
    )
    git("commit", "-am", "old bump that missed pyproject.toml")
    git("push", "origin", "main")
    commit_fix("Late fix")
    result, data = bump()
    assert result.exit_code == 0, result.output
    assert data["version"] == "1.1.0"
    merge(data["branch"])
    draft()
    tag = hub.publish()
    assert tag == "v1.1.0"
    assert run_cli(["release-verify", "--tag", tag]).exit_code == 0
    assert "* Late fix" in hub.releases[0]["body"]


def test_an_older_unpublished_version_can_be_skipped_on_purpose(hub):
    hub.on_pypi.clear()
    assert bump("1.1.0")[0].exit_code == 1
    result, data = bump("auto", "--allow-unpublished")
    assert result.exit_code == 0, result.output
    assert data["version"] == "1.1.0"


def test_dry_run_reports_the_pending_version(hub):
    _, data = bump()
    merge(data["branch"])
    result, data = bump("auto", "--dry-run")
    assert result.exit_code == 0, result.output
    assert data["version"] == "1.1.0"


def test_rollback_restores_the_lockfile_after_a_squash_merge(hub):
    _, data = bump()
    commit = git("rev-parse", "HEAD")
    git("checkout", "main")
    commit_fix("landed meanwhile", note=False)
    merge(data["branch"])
    assert commit != git("rev-parse", "HEAD")
    result = run_cli(
        ["release-rollback", "--tag", "v1.1.0", "--repository", ""]
        + ["--no-github", "--no-remote-tag", "--no-local-tag"]
        + ["--restore-unreleased", "--restore-versions", "--yes"]
    )
    assert result.exit_code == 0, result.output
    assert Path("uv.lock").read_text(encoding="utf-8") == LOCK
    assert headings() == ["Unreleased", "1.0.0"]
    assert "Our own words." in Path("CHANGELOG.md").read_text(encoding="utf-8")


def test_old_unmanaged_history_is_never_treated_as_pending(hub):
    # 1.0.0 has no tag, but release-bump did not prepare it either.
    result = run_cli(["--json", "github-release", "--repository", "o/r"])
    assert result.exit_code == 0
    assert hub.releases[0]["tag_name"] == "v1.1.0"
    assert "target_commitish" not in hub.releases[0]


def test_existing_tag_first_workflow_still_works(hub):
    git("tag", "v1.1.0")
    git("push", "origin", "v1.1.0")
    result = run_cli(
        ["--json", "release-bump", "--version", "v1.1.0", "--release-id", "7", "--yes"]
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["branch"] == "release/bump-7"
    result = run_cli(["release-verify", "--tag", "v1.1.0"])
    assert result.exit_code == 1, "the tag predates the bump"
    assert run_cli(["release-verify", "--version", "1.1.0"]).exit_code == 0


def test_verify_checks_builds_by_normalized_version(hub, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    assert run_cli(["release-verify", "--dist", str(dist)]).exit_code == 1
    (dist / "my_demo-1.0.0-py3-none-any.whl").touch()
    (dist / "my_demo-1.0.0.tar.gz").touch()
    assert run_cli(["release-verify", "--dist", str(dist)]).exit_code == 0
    (dist / "my_demo-11.0.0-py3-none-any.whl").touch()
    assert run_cli(["release-verify", "--dist", str(dist)]).exit_code == 1


def test_verify_finds_a_stale_lockfile(hub):
    Path("uv.lock").write_text(LOCK.replace("1.0.0", "0.9.0"), encoding="utf-8")
    result = run_cli(["--json", "release-verify"])
    assert result.exit_code == 1


def test_actions_credentials_reach_git_without_touching_config(hub, monkeypatch):
    from changelogmanager.actions_git import actions_git

    git("config", "--unset", "user.name")
    git("config", "--unset", "user.email")
    git("remote", "set-url", "origin", "https://github.com/o/r")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(Path("none").resolve()))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    with actions_git("secret"):
        assert services._run_git(["config", "user.name"], check=False).stdout == ""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("GITHUB_SERVER_URL", raising=False)
    before = Path(".git/config").read_bytes()
    with actions_git("secret"):
        assert git("config", "user.name") == "github-actions[bot]"
        header = git("config", "http.https://github.com/.extraheader")
        assert header.startswith("AUTHORIZATION: basic ")
        assert "secret" not in header
    assert Path(".git/config").read_bytes() == before
    assert services._run_git(["config", "user.name"], check=False).stdout == ""


def test_a_package_name_that_contradicts_the_project_is_refused(hub):
    before = Path("CHANGELOG.md").read_bytes()
    wrong = ["release-bump", "--version", "auto", "--yes", "--check-pypi", "old-name"]
    assert run_cli(wrong).exit_code == 1
    assert Path("CHANGELOG.md").read_bytes() == before
    assert git("branch", "--list", "release/*") == ""
    drafted = run_cli(
        ["github-release", "--repository", "o/r", "--check-pypi", "old-name"]
    )
    assert drafted.exit_code == 1
    assert not hub.releases


def test_the_package_name_defaults_to_the_project(hub, monkeypatch):
    asked = []
    monkeypatch.setattr(
        recovery,
        "pypi_published",
        lambda package, version: asked.append(package) or version in hub.on_pypi,
    )
    result = run_cli(
        ["release-bump", "--version", "auto", "--check-pypi", "--no-skip-ci", "--yes"]
    )
    assert result.exit_code == 0, result.output
    assert set(asked) == {"My.Demo"}
    Path("pyproject.toml").unlink()
    result = run_cli(["release-bump", "--version", "auto", "--check-pypi", "--yes"])
    assert result.exit_code == 1


def test_draft_refuses_a_version_already_on_pypi(hub):
    _, data = bump()
    merge(data["branch"])
    command = ["github-release", "--repository", "o/r", "--pending-only"]
    hub.on_pypi.add("1.1.0")
    assert run_cli([*command, "--check-pypi"]).exit_code == 1
    assert not hub.releases
    hub.on_pypi.remove("1.1.0")
    assert run_cli([*command, "--check-pypi"]).exit_code == 0
    assert len(hub.releases) == 1


def test_a_published_but_untagged_version_is_followed_normally(hub):
    _, data = bump()
    merge(data["branch"])
    hub.on_pypi.add("1.1.0")
    commit_fix("Next")
    result, data = bump()
    assert result.exit_code == 0, result.output
    assert data["version"] == "1.1.1"

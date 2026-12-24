"""Exercise mixed releases without a Git checkout or external package managers."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from changelogmanager import recovery, services, version_bumper
from changelogmanager.cli.loaders import load_changelog
from changelogmanager.release_scope import release_scope
from changelogmanager.release_state import Verification, verify_artifacts
from changelogmanager.version_targets import restore_targets, targets_for
from tests.cli_test import run_cli, write_changelog


def put(name, content):
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return path


def setup_project(files, extra=""):
    write_changelog(Path("CHANGELOG.md"))
    put(
        "changelogmanager.toml",
        f"""[versioning]
scheme = "semver"
[[components]]
name = "default"
changelog = "CHANGELOG.md"
version_files = [{files}]
{extra}
""",
    )


RELEASE = ["release", "--yes", "--bump-versions", "--override-version", "2.0.0"]


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_mixed_release_and_restore(nl):
    setup_project(
        '"package.json", "src/Cargo.toml", "src/tauri.conf.json", "about.py", { path="app.iss", pattern="AppVersion={version}" }'
    )
    originals = {
        "package.json": '{\n\t"name":"app", "version": "1.0.0","dependencies":{"lib":"1.0.0"}}',
        "package-lock.json": '{"version":"1.0.0","packages":{"":{"version":"1.0.0"},"node_modules/lib":{"version":"1.0.0"}}}\n',
        "src/Cargo.toml": "[package]\nname = 'app'\nversion = '1.0.0' # local\n[dependencies]\nlib = '1.0.0'\n",
        "src/Cargo.lock": 'version = 4\n\n[[package]]\nname = "app"\nversion = "1.0.0"\n\n[[package]]\nname = "app"\nversion = "1.0.0"\nsource = "registry+test"\n',
        "src/tauri.conf.json": '{"version":"1.0.0","other":{"version":"1.0.0"}}',
        "app.iss": "[Setup]\nAppVersion=1.0.0\n",
    }
    put("about.py", '__version__ = "1.0.0"\n')
    for name, content in originals.items():
        put(name, content.replace("\n", nl))
    preview = run_cli(["--json", *RELEASE, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    candidates = json.loads(preview.stdout)["bump_candidates"]
    assert {Path(p).name for p in candidates} >= {"Cargo.lock", "package-lock.json"}
    result = run_cli(RELEASE)
    assert result.exit_code == 0, result.output
    assert "2.0.0" in Path("about.py").read_text(encoding="utf-8")
    targets = targets_for(
        [Path(p).resolve() for p in originals],
        Path.cwd(),
        {Path("app.iss").resolve(): "AppVersion={version}"},
    )
    for name, content in originals.items():
        before = content.replace("\n", nl)
        after = Path(name).read_bytes().decode("utf-8")
        assert after == before.replace(
            "1.0.0", "2.0.0", 2 if name == "package-lock.json" else 1
        )
        fields = [t for t in targets if t.path == Path(name).resolve()]
        assert restore_targets(fields, before, after, after) == before
        assert restore_targets(fields, before, after, before) == before
    verified = run_cli(["release-verify"])
    assert verified.exit_code == 0, verified.output
    put("package-lock.json", originals["package-lock.json"])
    assert run_cli(["release-verify"]).exit_code == 1


def test_independent_workspace_members():
    setup_project(
        '"ui/package.json", "native/Cargo.toml"',
        """[[components]]
name = "other"
changelog = "other.md"
version_files = ["other/package.json"]""",
    )
    write_changelog(Path("other.md"))
    for name in ("ui", "other"):
        put(f"{name}/package.json", '{"version":"1.0.0"}')
    lock = put(
        "package-lock.json",
        '{"packages":{"ui":{"version":"1.0.0"},"other":{"version":"1.0.0"}}}',
    )
    put("native/Cargo.toml", '[package]\nname="native"\nversion="1.0.0"\n')
    put("Cargo.toml", '[workspace]\nmembers=["native"]\n')
    cargo = put("Cargo.lock", '[[package]]\nname="native"\nversion="1.0.0"\n')
    result = run_cli(["--component", "default", *RELEASE])
    assert result.exit_code == 0, result.output
    assert "2.0.0" in cargo.read_text(encoding="utf-8")
    assert json.loads(lock.read_bytes())["packages"] == {
        "ui": {"version": "2.0.0"},
        "other": {"version": "1.0.0"},
    }
    assert "1.0.0" in Path("other/package.json").read_text(encoding="utf-8")


def test_workspace_inheritance():
    setup_project('"Cargo.toml"')
    put(
        "Cargo.toml",
        '[workspace]\nmembers=["crates/*"]\n[workspace.package]\nversion="1.0.0"\n',
    )
    member = put("crates/a/Cargo.toml", '[package]\nname="a"\nversion.workspace=true\n')
    lock = put("Cargo.lock", '[[package]]\nname="a"\nversion="1.0.0"\n')
    assert str(Path("Cargo.toml").resolve()) in version_bumper.version_file_issue(
        member.resolve(), Path.cwd()
    )
    result = run_cli(RELEASE)
    assert result.exit_code == 0, result.output
    assert "2.0.0" in lock.read_text(encoding="utf-8")


def test_invalid_file_fails_before_writes():
    setup_project('"package.json", "tauri.conf.json"')
    put("package.json", '{"version":"1.0.0"}')
    put("tauri.conf.json", '{"other":{"version":"1.0.0"}}')
    before = {p: p.read_bytes() for p in Path.cwd().iterdir() if p.is_file()}
    for args in [RELEASE, [*RELEASE, "--dry-run"], ["components", "validate"]]:
        assert run_cli(args).exit_code == 1
        assert all(p.read_bytes() == content for p, content in before.items())


def test_tauri_reference_and_artifact_patterns():
    setup_project('"tauri.conf.json"', 'artifacts = ["dist/*.exe"]')
    path = put("tauri.conf.json", '{"version":"../package.json"}')
    result = run_cli(RELEASE)
    assert result.exit_code == 0, result.output
    assert path.read_bytes() == b'{"version":"../package.json"}'
    args = ["release-verify", "--artifacts", "dist/*.deb", "--artifacts", "dist/*.tgz"]
    put("dist/App_2.0.0_x64-setup.exe", "")
    put("dist/app-2.0.0.deb", "")
    assert run_cli(args).exit_code == 1
    put("dist/app-2.0.0.tgz", "")
    assert run_cli(args).exit_code == 0
    put("dist/app-1.0.0.exe", "")
    assert run_cli(args).exit_code == 1


@pytest.mark.parametrize("bad", ["10.1.0", "0.1.01", "0.1.0.1"])
def test_exact_artifact_version(bad):
    put(f"app_{bad}_x64.exe", "")
    result = Verification("0.1.0")
    verify_artifacts(result, "*.exe")
    assert result.problems


def test_bump_manifest_and_recovery_preserve_later_workspace_edits(monkeypatch):
    setup_project('"ui/package.json", "Cargo.toml"')
    put("ui/package.json", '{"version":"1.0.0"}')
    lock = put(
        "package-lock.json",
        '{"packages":{"ui":{"version":"1.0.0"},"api":{"version":"1.0.0"}}}',
    )
    put("Cargo.toml", '[package]\nname="app"\nversion="1.0.0"\n')
    put("Cargo.lock", '[[package]]\nname="app"\nversion="1.0.0"\n')
    config = "changelogmanager.toml"
    scope = release_scope(config)
    files = {"ui/package.json", "package-lock.json", "Cargo.toml", "Cargo.lock"}

    def snapshot():
        return {
            name: Path(name).read_text(encoding="utf-8")
            for name in files | {"CHANGELOG.md"}
        }

    history = {"base": snapshot()}

    def fake_git(argv, **kwargs):
        assert argv[0] in {"status", "rev-parse", "checkout", "add", "diff"}
        return SimpleNamespace(
            stdout="base" if argv[0] == "rev-parse" else "",
            returncode=int(argv[0] == "diff"),
        )

    monkeypatch.setattr(services, "_run_git", fake_git)
    monkeypatch.setattr(
        services, "require_no_abandoned_release", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(services, "_commit_and_push_bump", lambda **kwargs: kwargs)
    monkeypatch.setattr(recovery, "root_path", Path.cwd)
    monkeypatch.setattr(recovery, "tag_sha", lambda tag: None)
    prepared = services.release_bump(
        changelog=load_changelog(config, "default", None),
        version="2.0.0",
        base="main",
        branch="test",
        repository="demo/repo",
        scope=scope,
    )
    manifest = json.loads(Path(recovery.manifest_name("v2.0.0")).read_bytes())
    assert set(manifest["version_files"]) == files
    assert files <= {
        Path(p).resolve().relative_to(Path.cwd()).as_posix() for p in prepared["files"]
    }
    history["bump"] = snapshot()
    put(
        lock,
        history["bump"]["package-lock.json"].replace(
            '"api":{"version":"1.0.0"', '"api":{"version":"3.0.0"'
        ),
    )
    monkeypatch.setattr(
        recovery,
        "git",
        lambda command, *args: {
            "status": "",
            "log": "bump",
            "rev-parse": "bump",
            "rev-list": "bump base",
            "merge-base": "",
            "diff-tree": "\n".join(files),
        }[command],
    )
    monkeypatch.setattr(recovery, "read_at", lambda sha, name: history[sha][name])
    plan = recovery.plan_recovery(
        tag="v2.0.0",
        scope=scope,
        changelog="CHANGELOG.md",
        scheme="semver",
        bump_commit=None,
        restore_unreleased=False,
        restore_versions=True,
    )
    restored = {item["path"]: item["after"] for item in plan["files"]}
    assert set(restored) == files
    assert json.loads(restored.pop("package-lock.json"))["packages"] == {
        "ui": {"version": "1.0.0"},
        "api": {"version": "3.0.0"},
    }
    assert all(text == history["base"][name] for name, text in restored.items())


def test_write_failure_restores_all_original_bytes(monkeypatch):
    setup_project('"package.json", "Cargo.toml"')
    put("package.json", '{"version":"1.0.0"}')
    put("package-lock.json", '{"version":"1.0.0"}')
    put("Cargo.toml", '[package]\nname="demo"\nversion="1.0.0"\n')
    before = {p: p.read_bytes() for p in Path.cwd().iterdir() if p.is_file()}
    write = version_bumper.atomic_write_text

    def fail_last(path, text):
        if path.name == "Cargo.toml":
            raise OSError("failed write")
        write(path, text)

    monkeypatch.setattr(version_bumper, "atomic_write_text", fail_last)
    with pytest.raises(OSError, match="failed write"):
        services.release_changelog(
            load_changelog("changelogmanager.toml", "default", None),
            "2.0.0",
            bump_versions=True,
            scope=release_scope("changelogmanager.toml"),
        )
    assert all(p.read_bytes() == content for p, content in before.items())

# keepachangelog-manager

[Keep a Changelog Manager](https://matthewdeanmartin.github.io/keepachangelog-manager/)
helps you collect changes, validate [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
files and prepare releases. The Python package includes a library, a CLI and a desktop app.

| To get started | Use |
| --- | --- |
| Write your first entry | [Quick start](quickstart.md) and `kaclm add` |
| Run checks in CI | [CLI options](cli.md) and [scripting examples](scripting.md) |
| Edit and release from a desktop | [Tkinter](gui.md) with `kaclm gui` |
| Plan work in a browser | [KATL](katl.md), a separately hosted task board |

**Unreleased** — [Group Python, Node.js, Rust and Tauri packages](non-python.md)
by release schedule, or use the [CLI prompts](cli.md) to choose a component,
stage tasks and preview a backfill. See the [changelog](CHANGELOG.md) for availability.

This project is a fork of the original `keepachangelog-manager`, and it also
vendors a small subset of the upstream `keepachangelog` parser internally. If
you want that implementation split explained, see [Vendored code and forks](vendored.md).

## What keepachangelog-manager adds

On top of the base parser/serializer, this tool provides:

- **Validation + autofix** with `validate` and `validate --fix`
- **Interactive and scripted editing** of `[Unreleased]`
- **Automatic version calculation** for `semver`, `pep440`, and `calver`, plus `any` for versions you do not control
- **Release promotion** from `[Unreleased]` into dated version sections
- **Version string syncing** with `release --bump-versions`
- **Backfill from local and online sources** including git tags, commit intervals, GitHub Releases, merged GitHub PRs, and PyPI history
- **Commit-message linting** with `lint-commits`
- **Unpushed rewrite planning** with `rewrite-messages`
- **Task and fragment staging workflows** using `TASKS.md`, `changelog.d/`, and `tickets/`
- **JSON and HTML export**
- **Bundled skill export**
- **GitHub and GitLab release automation**, including bump-first releases on GitHub and retrying a failed release under the same version
- **Stored credential support** through the OS keyring
- **Independent component releases** for repositories with multiple packages
- **Tkinter GUI** for editing, staging, auditing, backfill, release, and export flows

## Next steps

- [Quick start](quickstart.md)
- [Installation](installation.md)
- [Key Workflows](workflows.md)
- [Releasing](releases.md)
- [Changelog fragments](fragments.md)
- [Tasks and fragments](tasks.md)
- [Component Workflows](components.md) for independently released packages in one repository
- [Scripting and CI integration](scripting.md)
- [CLI reference](cli.md)
- [Desktop GUI](gui.md)
- [Pre-commit](precommit.md)
- [Generic CI](CI.md)
- [GitHub automation](github.md)
- [Failed release recovery](release-recovery.md)
- [GitLab automation](gitlab.md)
- [Vendored code and forks](vendored.md)
- [Contributing](contributing.md)

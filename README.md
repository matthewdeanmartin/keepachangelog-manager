# (Keep a) Changelog Manager

[Product page](https://matthewdeanmartin.github.io/keepachangelog-manager/) ·
[Documentation](https://keepachangelog-manager.readthedocs.io/en/latest/) ·
[KATL browser app](https://matthewdeanmartin.github.io/keepachangelog-manager/app/)

Write changes in `[Unreleased]`, validate `CHANGELOG.md` in CI and turn a dated
section into release notes for GitHub or GitLab. Start with an empty file or
backfill your history from tags, commits and pull requests.

- **Terminal** — Run `kaclm add` for prompts or supply `--change-type` and `--message` in scripts.
- **Desktop** — The desktop app ships with the CLI. Run `kaclm gui` with Tkinter installed.
- **Browser** — Use [KATL](docs/katl.md) to manage tasks and changelog fragments in Markdown. The web app is hosted separately.

**Unreleased** — [Release Python, Node.js, Rust and Tauri components](docs/non-python.md)
together or on independent schedules. Check the [changelog](CHANGELOG.md) for changes since the last PyPI release.

It supports these standards

- [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), also known as KACL
- Semantic Version, PEP 440, Calver, or your own version numbers
- Conventional Commits, Gitmoji (for backfill from commit messages)

This is a fork of `keepachangelog-manager`, originally mostly written by KevinDeJong at TomTom International, but now
archived.

## Install

```sh
uv tool install keepachangelog-manager-fork
```

The package name on PyPI is `keepachangelog-manager-fork`. The installed command is `kaclm` (short, canonical) or the
longer `changelogmanager`; both are equivalent. The examples below use `changelogmanager`, but `kaclm` works
everywhere in its place.

> **Deprecated aliases:** `keepachangelog-manager` and `kacl-gui` still work but print a deprecation warning — use
> `kaclm`/`changelogmanager` and `kaclm gui` instead. (`kacl` and `kacl-cli` are separate, unrelated tools on PyPI.)

Supports pre-commit, CLI, and GitHub Actions workflows.

## GUI

```sh
changelogmanager gui
```

Use the [desktop GUI](docs/gui.md) to edit `[Unreleased]`, manage tasks, backfill history,
and validate components. You can also configure version files, preview a release,
verify build artifacts and manage GitHub or GitLab releases.

![gui](https://raw.githubusercontent.com/matthewdeanmartin/keepachangelog-manager/main/resources/gui_edit_page.png)

## What it does

`keepachangelog-manager` helps you:

Edit entries

- create and validate changelogs
- add, edit, list, and remove `[Unreleased]` entries
- keep future release notes in `TASKS.md` and promote finished items into `[Unreleased]`
- work with multi-component repositories (multiple changelog) via TOML config files

Flip Unreleased Changelog to a Released Changelog

- infer the next release from change types for SemVer, PEP 440, or CalVer projects
- release `[Unreleased]` with an optional confirmation guard

Initialize or bulk update Changelog

- seed `[Unreleased]` from git history using Conventional Commit subjects
- backfill missing released versions from local git tags
- support fragment-file workflows for teams that prefer `changelog.d` over direct changelog edits

Many features for bash scripting ergonomics.

Online integration with Git Forge Release pages

- create or update GitHub and GitLab releases
- open or update a GitHub pull request for release automation
- bump before tagging, so tags contain the right version, and retry failed releases without using up version numbers

## Examples

These are the happy-path workflows. For alternate paths and extra flags, use the [documentation](https://keepachangelog-manager.readthedocs.io/en/latest/).

### 1. Initialize a new repo

Start with config if you want to lock in Semantic Versioning and defaults up front, then create the changelog:

```sh
changelogmanager config init
changelogmanager create
```

That gives you a clean `CHANGELOG.md` with an `[Unreleased]` section and the standard preamble.

### 2. Backfill released history from local tags

If the repo already has releases, let the tool build the missing version sections before you start editing new work:

```sh
changelogmanager backfill --source local --dry-run
changelogmanager backfill --source local
```

This is the "adopt the tool in an existing repo" path. It uses local tags and commit intervals, and falls back to an
honest placeholder when old release notes are not recoverable.

### 3. Backfill `[Unreleased]` from commits since the last tag

If your release history is already fine and you only want today's work pulled into `[Unreleased]`:

```sh
changelogmanager backfill --source local --include-unreleased
```

That is the quickest "catch me up from git" workflow.

### 4. Edit or update `[Unreleased]`

Use direct changelog editing when you want polished wording instead of whatever came from commit subjects:

```sh
changelogmanager add --change-type added --message "Support draft release previews"
changelogmanager remove --list
changelogmanager edit --change-type added --index 0 --message "Support draft GitHub release previews"
```

The day-to-day model is simple: add entries as work lands, list them when you need context, and edit them before
release.

### 5. Validate and update commit messages

If you want commit subjects that backfill cleanly, use Keep a Changelog-style subjects such as:

```text
Added: support release PR automation
Fixed: preserve tag ordering during backfill
```

Audit the range you already have:

```sh
changelogmanager lint-commits --strict
```

Then get a rewrite plan for unpushed commits that need cleanup:

```sh
changelogmanager rewrite-messages --plan-out rewrite-plan.tsv
```

The rewrite command is intentionally plan-only today, which is perfect for reviewing the suggested subjects before you
amend or rebase.

### 6. Validate and autofix the changelog

Before you cut a release, make sure the file is structurally clean:

```sh
changelogmanager validate
changelogmanager validate --fix
```

`--fix` handles the safe cleanup work: heading normalization, version ordering, duplicate removal, and other common Keep
a Changelog paper cuts.

### 7. Preview the semantic version bump and release

See what the next release would be:

```sh
changelogmanager version --reference future
```

Then promote `[Unreleased]` into a real release:

```sh
changelogmanager release --yes
```

To update version files in the same step, use the following commands instead. See the [release guide](docs/releases.md).

```sh
changelogmanager release --bump-versions --dry-run
changelogmanager release --bump-versions --yes
```

Commit that change before you create the release tag, so the tag contains the new version. To automate this with GitHub
Actions, see [GitHub automation](https://keepachangelog-manager.readthedocs.io/en/latest/github/). If a release fails, see
[failed release recovery](https://keepachangelog-manager.readthedocs.io/en/latest/release-recovery/).

### 8. Start the next round of tasks

After a release, it is usually time to collect the next set of user-facing changes that will eventually land in
`[Unreleased]`:

```sh
changelogmanager tasks add added "Support release task docs"
changelogmanager tasks add fixed "Keep promoted task text out of TASKS.md"
changelogmanager tasks list
```

When tasks are complete, mark them checked and promote them into the changelog. If your team prefers fragment files
instead of a shared task list, the tool also supports changelog fragments; see the [tasks and fragments guide](https://keepachangelog-manager.readthedocs.io/en/latest/tasks/).

## CLI Visuals

![gif](https://raw.githubusercontent.com/matthewdeanmartin/keepachangelog-manager/main/resources/usage.gif)

## Credits

### Vendored

- Forked from [keepachangelog-manager](https://github.com/tomtom-international/keepachangelog-manager) Apache 2.0
- Vendored [`Colin-b/keepachangelog`](https://github.com/Colin-b/keepachangelog) MIT 
- Vendored [llvm_diagnostics](https://pypi.org/project/llvm-diagnostics/) Apache 2.0
- Vendored [jiggle_version](https://github.com/matthewdeanmartin/jiggle_version) MIT

## Documentation

- [Generic CI](https://keepachangelog-manager.readthedocs.io/en/latest/CI/)
- [GitHub automation](https://keepachangelog-manager.readthedocs.io/en/latest/github/)
- [GitLab automation](https://keepachangelog-manager.readthedocs.io/en/latest/gitlab/)
- [Quick start](https://keepachangelog-manager.readthedocs.io/en/latest/quickstart/)
- [Installation](https://keepachangelog-manager.readthedocs.io/en/latest/installation/)
- [Key workflows](https://keepachangelog-manager.readthedocs.io/en/latest/workflows/)
- [Releasing](https://keepachangelog-manager.readthedocs.io/en/latest/releases/)
- [Tasks and fragments](https://keepachangelog-manager.readthedocs.io/en/latest/tasks/)
- [Scripting and CI integration](https://keepachangelog-manager.readthedocs.io/en/latest/scripting/)
- [CLI reference](https://keepachangelog-manager.readthedocs.io/en/latest/cli/)
- [Desktop GUI](https://keepachangelog-manager.readthedocs.io/en/latest/gui/)

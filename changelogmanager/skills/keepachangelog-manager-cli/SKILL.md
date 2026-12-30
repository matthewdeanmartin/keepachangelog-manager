---
name: keepachangelog-manager-cli
description: Use changelogmanager CLI commands correctly for changelog, config, export, release, and skill workflows.
---

# keepachangelog-manager CLI

Prefer the `changelogmanager` CLI over manual changelog edits when the task maps to a command.

## Core commands

- `create` create a new changelog
- `add` add an `[Unreleased]` entry
- `remove --list` list unreleased entries with indexes
- `remove --change-type TYPE --index N` remove an unreleased entry
- `edit --change-type TYPE --index N` edit or move an unreleased entry
- `validate` check format
- `validate --fix` apply safe cleanup
- `version --reference {current|previous|future}` print a version
- `release --yes` release non-interactively

## Config

- `config` show effective config and where it came from
- `config init` create or update config interactively
- Config lives in `[tool.changelogmanager]` in `pyproject.toml` or a standalone `changelogmanager.toml`

## Other exports

- `to-json`, `to-html` export structured changelog output
- `skill export` exports this bundled skill to Copilot, Claude, or a custom path

## Commit seeding

- `from-commits` seeds `[Unreleased]` from git subjects
- `--strict` skips non-Conventional Commit messages

## Guidance

- The text above the first `## ` heading belongs to the project and is never rewritten. Make it true: if the project does not follow Semantic Versioning, or adds its own conventions, say so there. Do not add claims the project does not meet.
- When a project cannot choose its version numbers, set `versioning.scheme = "any"` instead of forcing them into SemVer. Releasing then needs an explicit version.
- Bump before tagging: `release-bump --version auto`, merge, then `github-release --pending-only` drafts a release whose tag contains the bumped version.
- When a release fails, never bump again to get past it. Fix the problem, run `release-rollback --tag TAG --retry`, and release the same version. Use `release-verify --tag TAG --dist dist` before uploading.
- For PyPI projects pass a bare `--check-pypi` to `release-bump`, `github-release` and `release-verify --dist`. It takes the name from `pyproject.toml`; do not hard-code a name that can go stale.
- For failed GitHub releases, use `release-rollback --dry-run` before applying. Add `--restore-unreleased --restore-versions` to recover files, `--bump-commit SHA` for older releases without manifests, and `--commit --push` only when requested. `--no-github`, `--no-local-tag`, and `--no-remote-tag` select deletion steps. Use `--resume PATH` with the original action flags after a partial failure. `--check-pypi PACKAGE` checks publication before applying; dry-run remains offline. Read current `release-rollback --help` because older installed releases support deletion only.

- List `package.json`, `Cargo.toml`, `tauri.conf.json` and Python version files together in a component's `version_files` for a shared release. Use separate components for independent releases. Companion lockfiles update automatically. Run `components validate` and preview with `release --bump-versions --dry-run`.
- Verify installer or archive names with repeatable `release-verify --artifacts "dist/*.exe"` patterns. Every pattern must match and each file must carry the release version.
- Use `--dry-run` before mutating files when preview helps
- Use `--json` or `--quiet` for automation
- Pass `--input-file` for non-default changelog paths
- Pass `--config` and `--component` for multi-component repos
- Use `release --yes` in CI; plain `release` prompts interactively

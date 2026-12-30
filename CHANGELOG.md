# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [6.14.0] - 2026-12-30
### Added
- Browse tickets from all your repositories in a local web page with `workspace ui`: search, saved filters and a priority board. It is read-only unless you start it with `--edit`, which shows a diff before each write.
- Register folders once with `workspace add`, then run `workspace scan` without paths. Skip folders with `--exclude`, and force a fresh parse with `--full`.
- Filter `workspace search` by component, branch, repository, priority, category, target release or lifecycle, and keep a search with `--save NAME`.
- Give each component its own `tickets_directory`, so a monorepo can route tickets and checklists per package.
- Link release notes to tickets with `fragments link`, or record why a note has none with `--standalone`. `fragments manifest` lists pending and released links.
- Add stable IDs to existing tickets with `tasks migrate-ids`. The old IDs keep working.
- Confirm an upload with `release-verify --publication-receipt`, which compares your files with the hashes on PyPI and saves a receipt. The release workflow now does this after publishing.
- In KATL, archive and reopen tickets, see their history, and group or filter the board by priority.
- Python 3.15 support.
- Stop a version that is already on PyPI from being released again: add `--check-pypi` to `github-release` and `release-verify --dist`. Upload steps with `skip-existing` would otherwise skip every file and still succeed.

### Changed
- `workspace scan` reuses tickets that have not changed. Run one scan after upgrading to build the new index.
- `release-bump --check-pypi` reads the package name from `pyproject.toml` when you leave it out, and refuses a name that does not match the project. PyPI's "not found" for a wrong name used to count as "never published".

### Fixed
- `release-bump --check-pypi` moves on to the next version when the newest one is on PyPI but has no tag, instead of preparing it again.

## [6.13.0] - 2026-12-24
### Added
- Pick a component with `--choose-component`, select tasks to check or reopen, and fill in missing fields for `tasks add` and `fragments add` interactively. Existing positional arguments and new named options support scripts.
- Preview history imports with `backfill --interactive`. The guided preview leaves the changelog unchanged.
- Release Node.js, Rust, Tauri and Python packages together or on independent schedules. List each component's version files to update its manifests, matching npm and Cargo lockfile entries, and custom version strings.
- Check installers and archives with `release-verify --artifacts` or configure artifact globs per component. Each pattern must match files carrying the release version.
- In Tkinter, configure the active component's version files, tag template and artifact globs, override the release version, verify builds and limit GitHub releases to pending versions.

### Changed
- KATL, the separately deployed web app, now uses Angular 22 and Node.js 26.15.1.

### Fixed
- KATL production builds exclude the local development connection file.
- Saving Tkinter settings preserves sibling components and their release settings. Opening a configuration selects a configured changelog even when no component is named `default`.
- Previewing or cancelling a release in Tkinter leaves the changelog and unsaved edits intact.

## [6.12.0] - 2026-12-22
### Fixed
- `release-bump --check-pypi` finishes a newest version that an older process bumped but never tagged or published, instead of blocking the next release.

### Security
- Stop using `orjson`, which has published memory-safety and data-forgery flaws and no fixed release. JSON now always uses the standard library, and the `fast` and `all` extras no longer install it.

## [6.11.1] - 2026-12-22
### Fixed
- Releasing a version adds its link reference when the changelog links its other versions, so `validate --strict` passes after a bump.

## [6.11.0] - 2026-12-22
### Added
- Selective failed-release recovery with version and Unreleased restoration, release manifests, resumable receipts, and optional recovery commits and pushes.
- `release-rollback --retry` removes a failed release's tag but keeps its version for another attempt, and refuses if that version is already on PyPI.
- `release-bump --version auto` finishes an unpublished version, folding in new entries, before starting another. Bumping past an unpublished version is refused without `--allow-unpublished`; `--check-pypi` extends this to versions that were tagged but never uploaded.
- `release-verify` checks that the tag, changelog, version files, `uv.lock` and built distributions agree before upload.
- `versioning.scheme = "any"` for projects that do not choose their own version numbers.
- `release-bump` supplies the git author and push credentials inside GitHub Actions.

### Changed
- Releases are bumped before they are tagged, so a tag contains the version it names. `github-release` drafts a merged, untagged bump first and targets its commit; `--pending-only` never drafts an unprepared release. The tag-first `release-bump` options still work.
- `validate --strict` no longer requires, and `--fix --strict` no longer inserts, a claim to follow Keep a Changelog and Semantic Versioning. Set `enforce_preamble = true` to require it.

### Fixed
- Editing a changelog no longer replaces its header with a claim to follow Semantic Versioning. Text above the first version heading is kept exactly.
- Version bumps update the project's own version in `uv.lock`, and recovery restores it.
- Ordinary link references such as `[docs]: https://...` are preserved instead of crashing.
- Text under a version heading that belongs to no change type is reported with its line number.
- Recovery finds a bump that was squash-merged after other commits landed.
- Version headings keep their letter case, and "fixes", "additions" and similar names are recognised as change types.

## [6.10.1] - 2026-10-14
### Fixed
- Preserve the intended GitHub draft tag on refresh so repeated runs do not create duplicate releases. Rerunning `kaclm github-release` recovers the newest untagged draft with the matching generated title and release-note markers, preserving human notes, assets, and older drafts; recovery logs the older draft IDs for manual review.

## [6.10.0] - 2026-10-13
### Changed
- Requires Python 3.11 or newer; Python 3.9-3.10 are no longer supported.
- Single-component and batch commit imports route changes by touched files and use each component's own release tag as the default history boundary.

### Added
- Inspect resolved component paths, routing, release tags, inherited settings, and readiness with components list, show, and validate.

### Fixed
- Honor per-component fragment directories in fragments commands and add --fragment, resolving configured paths from the configuration directory.
- Keep local and GitHub release-history backfill within the selected component's tag namespace and file routing, without importing older release commits across a requested lower boundary.
- Select the chosen component's release tag for rollback and reject sibling tags before deleting releases or tags.
- Reject duplicate component names, shared changelog or version-file ownership, invalid routing settings, and overlapping release tag namespaces when loading configuration.
- Keep desktop fragment operations on the selected component and display CLI configuration errors in desktop command output.

## [6.9.0] - 2026-09-11
### Added
- Changelog-owned Release Phase and optional Target metadata for opt-in PEP 440 prerelease progression, with desktop editing and validation; preserve SemVer and CalVer behavior.
- Component-scoped version files and independent release tags for monorepos.
- Explicit GitHub release versions and existing-section publication, including configured PEP 440 prereleases, with direct GitHub Actions outputs from release-bump.

### Fixed
- Refresh GitHub releases in place, preserving assets and human notes outside generated sections; handle prerelease publication events.
- Preserve TOML comments and release ownership settings, and restore changelog and companion files when release updates fail.
- Use configured component paths consistently in validation and GUI releases; reject missing changelogs and equivalent already-released versions.
- Correct SemVer prerelease ordering, preserve PEP 440 epochs, respect explicit CLI defaults, and constrain recursive component globs correctly.
- Exclude web dependencies, build caches, and local connection data from Python source distributions.
- Preserve sibling components during version bumps, draft cleanup, and release commits.
- Version bumping no longer descends into virtualenvs, site-packages, package caches (.uv-cache), node_modules, or gitignored directories, and refuses files a build backend marks as generated. Previously 'release --bump-versions' could rewrite __version__ in installed third-party packages.
- A bumped file keeps its version_tuple in step with its version string instead of leaving the two disagreeing.
- 'release --bump-versions --dry-run' now enumerates every candidate file instead of only naming pyproject.toml.
- Restored the bundled SKILL.md YAML frontmatter, which a bare mdformat run had folded into a heading, leaving the skill's description unreadable so agents never selected it.

## [6.8.0] - 2026-09-09
### Fixed
- Release workflow now publishes successfully: pinned `pypa/gh-action-pypi-publish` to v1.14.2, whose bundled Twine v7 accepts Metadata-Version 2.5. Hatchling emits 2.5 for PEP 639 license metadata (`license` + `license-files`), and the previously pinned v1.14.0 rejected it with `InvalidDistribution: Invalid distribution metadata: '2.5' is not a valid metadata version`, so 6.7.0 built and tagged but never reached PyPI.
- Restored `pyrefly` clean-check under newer pyrefly releases, which flag returning a bare `Any` from the JSON-decoding helpers in `github.py`/`gitlab.py` (`no-any-return-explicit`). The decoded payloads are genuinely dynamic, so the return types are unchanged and the values are now widened with an explicit `cast`, which both pyrefly and mypy accept.

### Added
- Release pipeline now validates distribution metadata with `twine check --strict` in the build job (and via `make build` / `make check-dist`), so a package the PyPI upload would reject fails at build time instead of after the release is tagged.

## [6.7.0] - 2026-09-09
### Added
- `release-rollback` now auto-detects the latest git tag and the repository slug from the git remote URL so no flags are required when running from the project root; the `gh` CLI is preferred over the REST API when available, removing the need for an explicit GitHub token in interactive workflows.

### Fixed
- Pluralization
- Preserve pending edits during web saves, report filesystem failures, and check GitHub files for conflicting edits.
- Prevent completed tickets from being promoted again after a release and align browser and Python ticket parsing.

### Changed
- orjson and re2 less mandatory so people can upgrade to the latest python without waiting for wheels

## [6.6.0] - 2026-07-05
### Added
- `kaclm` console script: short canonical CLI name that keeps the keep-a-changelog-manager mnemonic without clashing with the unrelated `kacl` PyPI project or python-kacl's `kacl-cli` command.
- `release-bump` subcommand: bumps the changelog and version files, creates the release branch, commits with `[skip ci]` (per `[defaults].skip_ci`), force-with-lease pushes, and opens the release PR — replacing ~80 lines of inline shell in `release.yml` with one testable command.
- `lint-message` subcommand: the commit-message linter is now reachable as `kaclm lint-message` in addition to the fast-start `changelogmanager-lint-message` hook script.
- `release-rollback` subcommand: undoes a failed release by deleting the GitHub release and its git tag (local + remote) in one command, replacing the manual `gh release delete` / `git tag -d` / `git push --delete` dance. Each step is independently guarded (missing release/tag is reported, not fatal), supports `--dry-run`, requires `--yes` to confirm the deletion non-interactively, and has `--no-github` / `--no-local-tag` / `--no-remote-tag` opt-outs.

### Changed
- `keepachangelog-manager` and `kacl-gui` console scripts are deprecated (they print a warning then delegate); use `kaclm` and `kaclm gui`. Removal planned a release after 6.6.0.

### Fixed
- Bug where GUI would blank out entire change log if it had validation errors
- Bug where valid Markdown (nested bulleted list) failed to validate. "Spec" is unclear how much markdown is supported in change entries.

## [6.5.0] - 2026-06-29
### Added
- validate --fix now backfills a missing `[Unreleased]:` link reference, deriving the compare URL (host, repo, and tag prefix like `v`) from the existing released-version links instead of a hardcoded template, and leaving all other link lines unchanged. Plain validate stays lenient (exit 0) but prints an advisory naming the exact line to add, so output can be made to satisfy strict consumers like upstream `kacl-cli verify`
- validate --strict (and a `project.validation.strict` config key) enforces the strictest community standard as hard errors: missing version link references, version ordering/empty-section/duplicate-entry issues, and a missing canonical preamble. Combine with --fix to bring a changelog up to standard in one pass ( `validate --fix --strict --no-format` round-trips clean); strict exits non-zero only for problems --fix cannot mechanically repair

## [6.4.0] - 2026-06-26
### Added
- GUI Workspace: Component field is now a dropdown of configured components with a 'New…' button to add a component to the config file
- CLI autodetects GitHub Actions and defaults --error-format to github (inline annotations); explicit -f and config still take precedence
- GUI Components/Batch screen: 'Add component' button and clickable component rows that set the active workspace component (component drives the changelog)
- Per-component task files: components can declare a 'tasks_file' key; tasks commands resolve it via --tasks-file > component tasks_file > [tasks].file > discovery, selected with --component. GUI New… dialog prompts for it and selecting a component repoints the Tasks-file picker

### Changed
- kacl-gui console script now launches the GUI directly instead of requiring the 'gui' subcommand
- GUI Tasks screen: the tasks file is now a prefilled primary Tasks-file picker in the Workspace panel (mirrors the Changelog picker) instead of a 'blank = auto' box with a hint label
- Version bumping (release --bump-versions) is now built in: a minimal subset of jiggle-version is vendored ( changelogmanager/vendor/jiggle_version, stdlib-only — no pathspec/tomlkit). The optional [jiggle] extra and jiggle-version dependency are removed

## [6.3.0] - 2026-06-15
### Fixed
- Soft-wrapped (multi-line) changelog entries are no longer split into separate bullets when parsed; continuation lines are now folded back into their entry, so rendered output (e.g. GitHub release bodies) keeps each entry as a single bullet

### Added
- Tkinter GUI: new Tasks, Fragments, Commit Lint, and Tools/Export screens surface the tasks, fragments, lint-commits, rewrite-messages, version, to-json, to-html, skill export, and credentials check commands; the Edit screen's Release dialog now offers --bump-versions and --pyproject-only

## [6.2.0] - 2026-06-07
### Added
- Support TASKS.md files for lightweight changelog tasks and promotion into `[Unreleased]`
- Support changelog fragments with collection and opt-in add --fragment writing

## [6.1.1] - 2026-06-06
### Fixed
- Readme improvements

## [6.1.0] - 2026-06-05
### Changed
- backfill: gather commits in a single git log pass instead of one subprocess per tag (~15x faster on tag-heavy repos)

### Added
- backfill --max-commits guard refuses runaway histories and caps per-release entries to keep the changelog usable
- All mutations run validation and warn on invalid initial and final states

## [6.0.0] - 2026-06-04
### Added
- Support for pep440 and calver
- Implemented backfill
- Interactive (inquirer) prompts for remove, edit, github-release, github-pr, and gitlab-release when required arguments
- are omitted in a TTY
- backfill --include-unreleased seeds [Unreleased] from commits since the latest release tag
- from-commits --all routes commits to components by the files they touch, using per-component match globs
- Configuration in [tool.changelogmanager] (pyproject.toml) or a standalone
- changelogmanager.toml; [defaults]/[github]/[gitlab] tables back CLI flag defaults (flag > env > config > built-in
- default)

### Changed
- Configuration is now TOML-only; YAML config files are no longer read or written
- config command now displays the effective configuration as TOML
- Backfill `--strategy replace` is now an explicit unsupported error: changelog entries have no stable identity, so
- replacing them is unsafe
- Backfill `--strategy merge` additively fills entries into existing versions while preserving existing text (idempotent
- on re-runs)
- Lazy imports cut CLI startup time by ~45%

### Removed
- to-yaml export command (use to-json or to-html)
- pyyaml runtime dependency
- Unused commits.style configuration key and the never-implemented component-is-substring option

### Fixed
- config init --config <new-path> no longer crashes when the target config file does not exist yet
- Schema validation no longer rejects metadata url fields added by the keepachangelog vendor parser
- Schema validation no longer requires release_date in metadata (vendor parser omits it for unreleased-only-URL entries)
- Validation no longer warns about empty [Unreleased] sections — having no pending changes after a release is valid

## [5.2.0] - 2026-05-30
### Added
- `github-pr` command to open or update a GitHub pull request for a changelog branch, using only stdlib `urllib` (no
- third-party action dependency).
- Optional `mdformat` formatting pass in `validate --fix`: discovers `mdformat` via in-process import or
- `shutil.which`, runs after structural fixes, and is controlled by `--format` / `--no-format` flags and the
- `project.validation.format` config key (`auto` / `true` / `false`). Requires the new `[format]` optional extra
- (`pip install 'keepachangelog-manager-fork[format]'`).
- `Changelog.render(formatter, format_options)` method returns the serialized Markdown string with an optional format
- pass, keeping `write_to_file` composable without coupling discovery logic to the `Changelog` class.
- `project.validation.mdformat_options` config key passes through `wrap` and `number` options to mdformat.

### Changed
- `github-release` now skips cleanly (warning, exit 0) when there are no `[Unreleased]` entries, instead of a confusing
- silent success.
- `release.yml` workflow no longer uses `peter-evans/create-pull-request`; the changelog PR is now created via the
- vendored `github-pr` command with inline git push, satisfying zizmor's `template-injection` and `artipacked` rules.
- `release.yml` now updates an existing generated release bump branch with `--force-with-lease`, so rerunning a release
- after a partial bump failure can continue.

### Fixed
- GitHub API failures now report HTTP status and response body details, making workflow permission errors diagnosable.

## [5.1.0] - 2026-05-30
### Added
- `gitlab-release` command to create or update a GitLab release from `[Unreleased]`.
- `github-pr` command to open or update a GitHub pull request for a changelog branch, using only stdlib `urllib` (no
- third-party action dependency).

### Changed
- Better validation messages.
- `github-release` now skips cleanly (warning, exit 0) when there are no `[Unreleased]` entries, instead of a confusing
- silent success.
- `release.yml` workflow no longer uses `peter-evans/create-pull-request`; the changelog PR is now created via the
- vendored `github-pr` command with inline git push, satisfying zizmor's `template-injection` and `artipacked` rules.

## [5.0.0] - 2026-05-01
### Removed
- Old name. It is now keepachangelog-manager-fork

### Changed
- Project forked. Tomtom International doesn't appear to support it anymore.
- Phased out setup.py in favor of uv, pyproject.toml
- Generated changelog preambles and optional preamble validation now respect the configured versioning scheme, including
- PEP 440 and Calendar Versioning
- pyproject.toml config loading and auto-detection now work on Python 3.9+ via the tomli fallback
- Bundled skill assets now ship in the package for export from installed builds

### Fixed
- Validator now detects indented sub-list items (e.g. `  - nested`) as errors; previously lines with leading whitespace
- were silently skipped by `__validate_entry`
- Validator no longer cascades two errors for a single invalid version heading; after reporting an incompatible SemVer
- version the generator now returns early, preventing a spurious "Missing metadata" error on the same line

### Added
- New 'edit' command to modify or recategorise existing [Unreleased] entries
- New 'remove' command (with '--list') to drop entries from [Unreleased] by index
- New 'from-commits' command that seeds [Unreleased] from git history, parsing Conventional Commits
- New 'to-yaml' and 'to-html' export commands (PyYAML + stdlib html.escape, no new dependencies)
- 'release --yes' (alias '-y') confirmation guard; non-interactive runs without --yes are refused
- 'validate --fix' applies autofixes: reorders versions descending, lowercases change types, drops empty sections,
- dedupes entries
- 'validate --all' iterates over every component declared in the config file
- 'validate --changed-only' (with --all) skips components whose changelog is not modified per git status
- Global '--quiet' flag suppresses human-friendly output for scripting use
- Global '--json' flag emits a single machine-readable JSON object on stdout
- 'github-release' now falls back to the GITHUB_TOKEN environment variable when --github-token is omitted
- Auto-detect '.changelogmanager.yml/.yaml' in the current directory; on Python 3.11+ also
- honour [tool.changelogmanager] in pyproject.toml
- Validator now warns on empty version sections, empty change-type sections, and duplicate entries within a section
- Optional canonical-preamble check, enabled via 'project.validation.enforce_preamble: true' in the config file
- `--dry-run` option to support migration away from Click
- New 'config' and 'config init' commands for viewing and interactively creating or updating YAML or pyproject.toml
- configuration
- New 'skill export' command to export the bundled keepachangelog-manager-cli skill to Copilot, Claude, or a custom
- directory

## [4.0.0] - 2025-06-10
### Removed
- Removed support for Python >=3.7,\<=3.8 in favor of minimum version 3.9

### Changed
- Use `inquirer` instead of decomissioned `inquirer2`

## [3.3.1] - 2022-09-14
### Fixed
- Report an error when using the `release` command without the `[Unreleased]` section being present

### Changed
- The `to-json` output is now prettified

## [3.3.0] - 2022-09-12
### Added
- New option `--input-file` for managing CHANGELOG files in a different location

## [3.2.2] - 2022-08-18
### Changed
- The `CHANGELOG.json` file will now consist of an array of releases instead of having each release as dict-key

## [3.2.1] - 2022-08-18
### Fixed
- The `release` command is working correct again

## [3.2.0] - 2022-08-18
### Added
- The command `to-json` allows you to export the changelog contents in JSON format (useful for external automation
- purposes)

## [3.1.0] - 2022-07-20
### Added
- References to the Homepage and Issue Tracker in the package metadata

## [3.0.0] - 2022-05-18
### Removed
- Removed the `--apply` and `--no-apply` flags from the `add`, `release` and `github-release` command.

### Changed
- Improved user interaction for the `add` command

### Added
- The `github-release` command now supports the `--draft/--release` flags to indicate the GitHub release status

## [2.0.0] - 2022-05-18
### Fixed
- Releasing a Changelog containing no previously released version will now result in version `0.0.1` to be released

### Removed
- Removed the `keepachangelog-draft-release`, `keepachangelog-release` and `keepachangelog-validate` actions as these
- have only been intended for internal use.

## [1.0.3] - 2022-05-17
### Fixed
- The option `--override-version` accepts versions prefixed with v\`

## [1.0.2] - 2022-05-17
### Changed
- GitHub Releases and associated tags are now both prefixed with `v` (i.e. `v1.0.0` iso `1.0.0`)

## [1.0.1] - 2022-05-04
### Changed
- Updated README.md to be compatible with PyPi

## [1.0.0] - 2022-05-04
### Added
- Add support Python for older versions (`>=3.7`)
- Command Line Interface allowing users to add and release changes
- Users can now create an empty `CHANGELOG.md` using the `create` command
- Support for GitHub style error messages
- Added `validate` command to verify CHANGELOG.md consistency
- Support for creating (Draft) releases on GitHub using the `github-release` command
- Workflow to update the draft release notes when new changes are pushed to \`main\`
- <!-- mdformat -->
